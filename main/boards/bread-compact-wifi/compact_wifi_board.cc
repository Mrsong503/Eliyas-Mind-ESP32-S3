#include "wifi_board.h"
#include "codecs/no_audio_codec.h"
#include "display/st7789_home_display.h"
#include "system_reset.h"
#include "application.h"
#include "button.h"
#include "config.h"
#include "mcp_server.h"
#include "lamp_controller.h"
#include "led/single_led.h"
#include "assets/lang_config.h"
#include "aht20_sensor.h"
#include "display/home_weather.h"

#include <esp_log.h>
#include <esp_lcd_panel_io.h>
#include <esp_lcd_panel_ops.h>
#include <esp_lcd_panel_vendor.h>
#include <driver/spi_common.h>
#include <driver/spi_master.h>
#include <esp_timer.h>

#include <memory>

#define TAG "CompactWifiBoard"

class CompactWifiBoard : public WifiBoard {
private:
    Button boot_button_;
    Button touch_button_;
    Button volume_up_button_;
    Button volume_down_button_;
    AHT20Sensor aht20_sensor_;
    // AHT20 为 GPIO bit-bang，单次测量约几十毫秒，不能每个 LVGL 帧都读。
    // 这里做 10 秒节流 + 缓存（与室外天气同节奏），屏上是最近一次成功测量值。
    int64_t aht20_last_read_ms_ = 0;
    float aht20_last_t_ = 0.0f;
    float aht20_last_h_ = 0.0f;
    bool aht20_cache_valid_ = false;
    Display* display_ = nullptr;
    std::unique_ptr<LampController> lamp_;

    void InitializeSpi() {
        spi_bus_config_t buscfg = {};
        buscfg.mosi_io_num = DISPLAY_MOSI_PIN;
        buscfg.miso_io_num = GPIO_NUM_NC;
        buscfg.sclk_io_num = DISPLAY_CLK_PIN;
        buscfg.quadwp_io_num = GPIO_NUM_NC;
        buscfg.quadhd_io_num = GPIO_NUM_NC;
        buscfg.max_transfer_sz = DISPLAY_WIDTH * DISPLAY_HEIGHT * sizeof(uint16_t);
        ESP_ERROR_CHECK(spi_bus_initialize(SPI3_HOST, &buscfg, SPI_DMA_CH_AUTO));
        ESP_LOGI(TAG, "SPI bus initialized for ST7789 (MOSI=%d, SCLK=%d, CS=%d, DC=%d, RST=%d)",
                 DISPLAY_MOSI_PIN, DISPLAY_CLK_PIN, DISPLAY_CS_PIN, DISPLAY_DC_PIN,
                 DISPLAY_RST_PIN);
    }

    void InitializeSt7789Display() {
        esp_lcd_panel_io_handle_t panel_io = nullptr;
        esp_lcd_panel_handle_t panel = nullptr;

        ESP_LOGI(TAG, "Install ST7789 panel IO");
        esp_lcd_panel_io_spi_config_t io_config = {};
        io_config.cs_gpio_num = DISPLAY_CS_PIN;
        io_config.dc_gpio_num = DISPLAY_DC_PIN;
        io_config.spi_mode = DISPLAY_SPI_MODE;
        io_config.pclk_hz = 40 * 1000 * 1000;
        io_config.trans_queue_depth = 10;
        io_config.lcd_cmd_bits = 8;
        io_config.lcd_param_bits = 8;
        ESP_ERROR_CHECK(esp_lcd_new_panel_io_spi(SPI3_HOST, &io_config, &panel_io));

        ESP_LOGI(TAG, "Install ST7789 panel driver (%dx%d landscape, swap_xy=%d mirror_x=%d "
                      "mirror_y=%d)",
                 DISPLAY_WIDTH, DISPLAY_HEIGHT, DISPLAY_SWAP_XY, DISPLAY_MIRROR_X,
                 DISPLAY_MIRROR_Y);
        esp_lcd_panel_dev_config_t panel_config = {};
        panel_config.reset_gpio_num = DISPLAY_RST_PIN;
        panel_config.rgb_ele_order = DISPLAY_RGB_ORDER;
        panel_config.bits_per_pixel = 16;
        ESP_ERROR_CHECK(esp_lcd_new_panel_st7789(panel_io, &panel_config, &panel));

        ESP_ERROR_CHECK(esp_lcd_panel_reset(panel));
        ESP_ERROR_CHECK(esp_lcd_panel_init(panel));
        ESP_ERROR_CHECK(esp_lcd_panel_invert_color(panel, DISPLAY_INVERT_COLOR));

        // Landscape orientation is done in hardware (ST7789 MADCTL): MV swaps
        // rows/columns so the panel address window becomes 320x240. This must
        // match the swap_xy/mirror passed to the display below, otherwise LVGL
        // coordinates and panel coordinates disagree.
        ESP_ERROR_CHECK(esp_lcd_panel_swap_xy(panel, DISPLAY_SWAP_XY));
        ESP_ERROR_CHECK(esp_lcd_panel_mirror(panel, DISPLAY_MIRROR_X, DISPLAY_MIRROR_Y));

        // Backlight (BLK) is wired to a fixed 3.3V rail, so there is no
        // backlight GPIO to drive: the panel is simply assumed to be on.
        esp_err_t on_err = esp_lcd_panel_disp_on_off(panel, true);
        if (on_err == ESP_ERR_NOT_SUPPORTED) {
            ESP_LOGW(TAG, "Panel does not support disp_on_off; assuming ON");
        } else {
            ESP_ERROR_CHECK(on_err);
        }

        display_ = new St7789HomeDisplay(panel_io, panel, DISPLAY_WIDTH, DISPLAY_HEIGHT,
                                         DISPLAY_OFFSET_X, DISPLAY_OFFSET_Y, DISPLAY_MIRROR_X,
                                         DISPLAY_MIRROR_Y, DISPLAY_SWAP_XY,
                                         [this]() { return lamp_ != nullptr && lamp_->power(); },
                                         [this](float* t, float* h) { return ReadIndoorClimate(t, h); });
    }

    /**
     * 供 UI 读取室内温湿度（AHT20）。
     * 5 秒节流：bit-bang 测量会占用几十毫秒，不能按 LVGL 帧率调用。
     * 返回 false 时 UI 显示 "--"，绝不返回编造数值。
     */
    bool ReadIndoorClimate(float* temperature_c, float* humidity) {
        if (temperature_c == nullptr || humidity == nullptr) {
            return false;
        }
        if (!aht20_sensor_.isAvailable()) {
            return false;
        }
        int64_t now_ms = esp_timer_get_time() / 1000;
        if (now_ms - aht20_last_read_ms_ >= 10000) {
            aht20_last_read_ms_ = now_ms;
            if (aht20_sensor_.update()) {
                aht20_last_t_ = aht20_sensor_.getTemperature();
                aht20_last_h_ = aht20_sensor_.getHumidity();
                aht20_cache_valid_ = true;
            }
        }
        if (!aht20_cache_valid_) {
            return false;
        }
        *temperature_c = aht20_last_t_;
        *humidity = aht20_last_h_;
        return true;
    }

    /**
     * 本机为插电常供，Wi-Fi 始终使用最高性能档（WIFI_PS_NONE，不省电）。
     * application.cc 会在 idle/说话 之间反复请求 LOW_POWER，这里统一改成 PERFORMANCE，
     * 否则省电窗口会拖慢 TLS 握手与 10 秒一次的天气刷新。
     */
    void SetPowerSaveLevel(PowerSaveLevel level) override {
        (void)level;
        WifiBoard::SetPowerSaveLevel(PowerSaveLevel::PERFORMANCE);
    }

    void InitializeButtons() {
        boot_button_.OnClick([this]() {
            auto& app = Application::GetInstance();
            if (app.GetDeviceState() == kDeviceStateStarting) {
                EnterWifiConfigMode();
                return;
            }
            app.ToggleChatState();
        });
        touch_button_.OnPressDown([this]() {
            Application::GetInstance().StartListening();
        });
        touch_button_.OnPressUp([this]() {
            Application::GetInstance().StopListening();
        });

        volume_up_button_.OnClick([this]() {
            auto codec = GetAudioCodec();
            auto volume = codec->output_volume() + 10;
            if (volume > 100) {
                volume = 100;
            }
            codec->SetOutputVolume(volume);
            GetDisplay()->ShowNotification(Lang::Strings::VOLUME + std::to_string(volume));
        });

        volume_up_button_.OnLongPress([this]() {
            GetAudioCodec()->SetOutputVolume(100);
            GetDisplay()->ShowNotification(Lang::Strings::MAX_VOLUME);
        });

        volume_down_button_.OnClick([this]() {
            auto codec = GetAudioCodec();
            auto volume = codec->output_volume() - 10;
            if (volume < 0) {
                volume = 0;
            }
            codec->SetOutputVolume(volume);
            GetDisplay()->ShowNotification(Lang::Strings::VOLUME + std::to_string(volume));
        });

        volume_down_button_.OnLongPress([this]() {
            GetAudioCodec()->SetOutputVolume(0);
            GetDisplay()->ShowNotification(Lang::Strings::MUTED);
        });
    }

    // 物联网初始化，逐步迁移到 MCP 协议
    void InitializeTools() {
        // GPIO18 继电器：模块控制端（IN/VCC/GND）已接到本板，但模块 VCC 究竟取
        // 3.3V 还是 5V 尚未核实，触点侧负载也尚未最终接线，因此代码只对 GPIO18
        // 负责，不对“物理灯已亮/灭”做任何断言。
        // LampController 在构造时把 GPIO18 配为推挽输出、默认写 LOW 并回读确认，
        // 随后注册 self.lamp.* 三个 MCP 工具（含真实执行回调）。
        lamp_ = std::make_unique<LampController>(LAMP_GPIO);
        // 阶段 1/4：注册。注册成功只代表工具进了 McpServer 的列表，不代表
        // 已经暴露给 XiaoZhi，更不代表语音调用成功；后续阶段分别在
        // mcp_server.cc 的 tools/list（暴露）与 tools/call（调用）、
        // lamp_controller.h 的 ApplyPower（执行 + 回读）打印日志。
        ESP_LOGI(TAG, "MCP tools registered for lamp (GPIO%d): self.lamp.get_state, "
                      "self.lamp.turn_on, self.lamp.turn_off",
                 static_cast<int>(LAMP_GPIO));

        // [Eliya's Mind] AHT20 温湿度传感器
        // 通信方式: GPIO bit-bang（绕过 ESP-IDF 5.x i2c_master 驱动，该驱动在 GPIO8/9 上数据 NACK）
        // SDA=GPIO8, SCL=GPIO9, 地址 0x38
        if (aht20_sensor_.begin()) {
            ESP_LOGI(TAG, "AHT20 sensor initialized");
            // [验证] 单次测量并打印，确认 bit-bang 读取链路完整
            if (aht20_sensor_.update()) {
                ESP_LOGI(TAG, "AHT20 read OK: T=%.1f°C H=%.1f%%",
                         aht20_sensor_.getTemperature(), aht20_sensor_.getHumidity());
            } else {
                ESP_LOGW(TAG, "AHT20 first measurement pending (will retry on MCP query)");
            }
        } else {
            ESP_LOGE(TAG, "AHT20 sensor init failed");
            // 不 return：工具仍然注册，回调时会尝试恢复
        }

        // [Eliya's Mind] 室外天气（Open-Meteo）
        // 城市与经纬度必须在 config.h 中显式配置，不做 IP 定位、不预置虚构城市；
        // 未配置时 UI 显示“城市待配置”，且不会发起请求。
        WeatherService::GetInstance().Start(WEATHER_CITY_NAME, WEATHER_LATITUDE,
                                            WEATHER_LONGITUDE);

        // 注册 MCP 工具：AI 通过此工具查询温湿度
        auto& mcp_server = McpServer::GetInstance();
        // 工具名必须是第一个参数；description 是第二个参数
        mcp_server.AddTool(
            "self.sensor.get_temperature_humidity",
            "获取当前设备的温度和湿度。当用户询问以下内容时使用此工具：\n"
            "- 现在温度多少/温度怎么样/多少度\n"
            "- 现在湿度怎么样/湿度多少/是否潮湿\n"
            "- 室内温湿度/环境温度/天气（室内）\n"
            "返回JSON：{temperature: 温度(°C), humidity: 湿度(%)}。\n"
            "注意：这是室内传感器数据，不是室外天气。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                if (!aht20_sensor_.isAvailable()) {
                    // 启动时初始化失败，回调时尝试恢复一次
                    aht20_sensor_.begin();
                    if (!aht20_sensor_.isAvailable()) {
                        throw std::runtime_error("AHT20 sensor is not available");
                    }
                }
                if (!aht20_sensor_.update()) {
                    throw std::runtime_error("Failed to read AHT20 sensor data");
                }
                cJSON* json = cJSON_CreateObject();
                cJSON_AddNumberToObject(json, "temperature", aht20_sensor_.getTemperature());
                cJSON_AddNumberToObject(json, "humidity", aht20_sensor_.getHumidity());
                return json;
            });
    }

public:
    CompactWifiBoard() :
        boot_button_(BOOT_BUTTON_GPIO),
        touch_button_(TOUCH_BUTTON_GPIO),
        volume_up_button_(VOLUME_UP_BUTTON_GPIO),
        volume_down_button_(VOLUME_DOWN_BUTTON_GPIO) {
        InitializeSpi();
        InitializeSt7789Display();
        InitializeButtons();
        InitializeTools();
    }

    virtual Led* GetLed() override {
        static SingleLed led(BUILTIN_LED_GPIO);
        return &led;
    }

    virtual AudioCodec* GetAudioCodec() override {
#ifdef AUDIO_I2S_METHOD_SIMPLEX
        static NoAudioCodecSimplex audio_codec(AUDIO_INPUT_SAMPLE_RATE, AUDIO_OUTPUT_SAMPLE_RATE,
            AUDIO_I2S_SPK_GPIO_BCLK, AUDIO_I2S_SPK_GPIO_LRCK, AUDIO_I2S_SPK_GPIO_DOUT, AUDIO_I2S_MIC_GPIO_SCK, AUDIO_I2S_MIC_GPIO_WS, AUDIO_I2S_MIC_GPIO_DIN);
#else
        static NoAudioCodecDuplex audio_codec(AUDIO_INPUT_SAMPLE_RATE, AUDIO_OUTPUT_SAMPLE_RATE,
            AUDIO_I2S_GPIO_BCLK, AUDIO_I2S_GPIO_WS, AUDIO_I2S_GPIO_DOUT, AUDIO_I2S_GPIO_DIN);
#endif
        return &audio_codec;
    }

    virtual Display* GetDisplay() override {
        return display_;
    }
};

DECLARE_BOARD(CompactWifiBoard);
