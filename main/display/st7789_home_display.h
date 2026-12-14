#ifndef ST7789_HOME_DISPLAY_H
#define ST7789_HOME_DISPLAY_H

#include "device_state.h"
#include "lcd_display.h"

#include <functional>

#include <esp_lcd_panel_io.h>
#include <esp_lcd_panel_ops.h>
#include <lvgl.h>

/**
 * "Desk Weather" 风格首页（320x240 横屏 ST7789）。
 *
 * 面板方向由板级层用 MADCTL（swap_xy + mirror）切到横屏，本类只在 320x240
 * 画布上按像素布局，不做软件旋转。
 *
 * 三个区域：
 *   1) 左上：当前时间（48px）+ 日期星期；右上：城市·天气、天气图标、室外温度、
 *      数据更新时间。
 *   2) 中部卡片：室内温度/湿度，数据来自 AHT20（由 board 注入的取值器）。
 *   3) 底部：灯光状态胶囊（LampController::power()）+ 语音状态槽 + Open-Meteo 署名。
 *
 * 诚实性约束：
 *  - 未同步系统时间时显示 "--:--"，绝不画假时钟（判定同基类：tm_year >= 2025）。
 *  - 天气未配置/未取到时显示"城市待配置""无天气数据"，不填任何假数字。
 *  - 室内数值只来自 AHT20；拿不到就显示 "--"。
 *  - 灯光状态只反映 GPIO18 已回读确认的电平，不声称物理灯状态。
 *  - 状态/通知有时效（TTL），过期回到日期显示，不会永久停留。
 *  - 无触摸，不创建任何可点击控件。
 */
class St7789HomeDisplay : public SpiLcdDisplay {
public:
    using LampStateGetter = std::function<bool()>;
    // 返回 false 表示传感器当前不可用（UI 显示 "--"）
    using TempHumidityGetter = std::function<bool(float* temperature_c, float* humidity)>;

    St7789HomeDisplay(esp_lcd_panel_io_handle_t panel_io, esp_lcd_panel_handle_t panel, int width,
                      int height, int offset_x, int offset_y, bool mirror_x, bool mirror_y,
                      bool swap_xy, LampStateGetter lamp_state_getter,
                      TempHumidityGetter temp_humidity_getter);
    ~St7789HomeDisplay() override;

    void SetupUI() override;
    void SetStatus(const char* status) override;
    void ShowNotification(const char* notification, int duration_ms = 3000) override;
    void SetChatMessage(const char* role, const char* content) override;
    void SetEmotion(const char* emotion) override;
    void UpdateStatusBar(bool update_all = false) override;

private:
    LampStateGetter lamp_state_getter_;
    TempHumidityGetter temp_humidity_getter_;

    // ---- 布局（320x240） ----
    lv_obj_t* root_ = nullptr;

    lv_obj_t* time_label_ = nullptr;
    lv_obj_t* date_label_ = nullptr;

    lv_obj_t* city_label_ = nullptr;
    lv_obj_t* weather_icon_ = nullptr;
    lv_obj_t* temp_label_ = nullptr;
    lv_obj_t* updated_label_ = nullptr;

    lv_obj_t* card_ = nullptr;
    lv_obj_t* card_title_ = nullptr;
    lv_obj_t* indoor_temp_box_ = nullptr;
    lv_obj_t* indoor_temp_ = nullptr;
    lv_obj_t* indoor_temp_unit_ = nullptr;
    lv_obj_t* divider_ = nullptr;
    lv_obj_t* indoor_humi_box_ = nullptr;
    lv_obj_t* indoor_humi_ = nullptr;
    lv_obj_t* indoor_humi_unit_ = nullptr;

    // 底部整条灯带：只用一个颜色表达灯的状态，不显示任何文字
    lv_obj_t* band_ = nullptr;

    lv_timer_t* refresh_timer_ = nullptr;

    // ---- 状态缓存（只在变化时改控件，减少重绘） ----
    bool lamp_valid_ = false;
    bool lamp_on_ = false;
    char last_time_[8] = {0};
    char last_date_[28] = {0};
    char last_city_[40] = {0};
    char last_temp_[12] = {0};
    char last_updated_[16] = {0};
    char last_voice_[40] = {0};
    int last_icon_code_ = -999;
    float last_indoor_t_ = -999.0f;
    float last_indoor_h_ = -999.0f;

    // ---- 通知（占用日期位置，带 TTL，过期恢复日期） ----
    static constexpr uint32_t kDefaultMessageTtlMs = 8000;
    static constexpr uint32_t kMinMessageTtlMs = 2000;
    static constexpr uint32_t kMaxMessageTtlMs = 15000;
    bool note_active_ = false;
    uint32_t note_set_at_ms_ = 0;
    uint32_t note_ttl_ms_ = kDefaultMessageTtlMs;
    char note_text_[72] = {0};

    // ---- 配色 ----
    static constexpr uint32_t kColorBackground = 0x0A0E13;
    static constexpr uint32_t kColorCard = 0x0D1319;      // 卡片底色（渐变下沿）
    static constexpr uint32_t kColorCardTop = 0x141B24;   // 卡片顶部（渐变上沿）
    static constexpr uint32_t kColorCardBorder = 0x1E2733;
    static constexpr uint32_t kColorText = 0xF2F6FA;
    static constexpr uint32_t kColorSub = 0x7D8B9C;
    static constexpr uint32_t kColorMuted = 0x4E5A6A;
    static constexpr uint32_t kColorAttr = 0x3A4452;
    static constexpr uint32_t kColorAccent = 0x4C8DFF;
    // 灯带：开灯 = 暖色光带（亮芯 + 渐变 + 外发光），关灯 = 低饱和灰
    static constexpr uint32_t kColorBandOnCore = 0xFFD083;  // 灯管上沿
    static constexpr uint32_t kColorBandOnTail = 0xB8701C;  // 灯管下沿
    static constexpr uint32_t kColorBandOnGlow = 0xF0B44A;  // 外溢光晕
    static constexpr uint32_t kColorBandOff = 0x1B222B;     // 熄灭：略带蓝的深灰

    void BuildHomeUi();
    void RefreshStates();
    void ApplyDarkTheme();
    void LoadTextFontFromAssets();
    void CheckCjkFont();

    void RefreshWeather();
    void RefreshIndoor();
    void RefreshLamp();
    void RefreshClock();

    void ShowNote(const char* text, uint32_t ttl_ms);
    void EndNote();

    lv_obj_t* MakeSlot(lv_obj_t* parent, int x, int y, int w, int h);
    lv_obj_t* MakeLabel(lv_obj_t* parent, const lv_font_t* font, uint32_t color);

    static void RefreshTimerCallback(lv_timer_t* timer);
};

#endif  // ST7789_HOME_DISPLAY_H
