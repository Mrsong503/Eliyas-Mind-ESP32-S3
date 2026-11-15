#ifndef _BOARD_CONFIG_H_
#define _BOARD_CONFIG_H_

#include <driver/gpio.h>

#define AUDIO_INPUT_SAMPLE_RATE  16000
#define AUDIO_OUTPUT_SAMPLE_RATE 24000

// 如果使用 Duplex I2S 模式，请注释下面一行
#define AUDIO_I2S_METHOD_SIMPLEX

// [Eliya's Mind] 修改：适配实际硬件接线
// INMP441: SCK=GPIO4, WS=GPIO5, SD=GPIO6
// MAX98357A: BCLK=GPIO15, LRC=GPIO16, DIN=GPIO17

#ifdef AUDIO_I2S_METHOD_SIMPLEX

#define AUDIO_I2S_MIC_GPIO_WS   GPIO_NUM_5
#define AUDIO_I2S_MIC_GPIO_SCK  GPIO_NUM_4
#define AUDIO_I2S_MIC_GPIO_DIN  GPIO_NUM_6
#define AUDIO_I2S_SPK_GPIO_DOUT GPIO_NUM_17
#define AUDIO_I2S_SPK_GPIO_BCLK GPIO_NUM_15
#define AUDIO_I2S_SPK_GPIO_LRCK GPIO_NUM_16

#else

#define AUDIO_I2S_GPIO_WS GPIO_NUM_5
#define AUDIO_I2S_GPIO_BCLK GPIO_NUM_4
#define AUDIO_I2S_GPIO_DIN  GPIO_NUM_6
#define AUDIO_I2S_GPIO_DOUT GPIO_NUM_17

#endif


#define BUILTIN_LED_GPIO        GPIO_NUM_48
#define BOOT_BUTTON_GPIO        GPIO_NUM_0
#define TOUCH_BUTTON_GPIO       GPIO_NUM_47
#define VOLUME_UP_BUTTON_GPIO   GPIO_NUM_40
#define VOLUME_DOWN_BUTTON_GPIO GPIO_NUM_39

// [Eliya's Mind] ST7789 SPI TFT（2.4 寸，240x320 面板，使用横屏 320x240）
// 接线：VCC->3.3V, GND->GND, SCLK->GPIO12, MOSI/SDA->GPIO11,
//       CS->GPIO10, DC->GPIO13, RESET->GPIO14, BLK->3.3V（常亮，不占 GPIO）
// 注意：GPIO10-14 与本板型其他外设（音频 4/5/6/15/16/17、AHT20 8/9、
//       按键 0/39/40/47、LED 48）无冲突。
//
// 横屏原理（ESP-IDF 5.5 esp_lcd_panel_st7789）：
//   面板原生坐标系是 240(列) x 320(行)。把 MADCTL 的 MV 位置 1 交换行列后，
//   面板地址窗口变成 320(列) x 240(行)，因此 LVGL 直接按 320x240 作画即可，
//   不需要 LVGL 软件旋转（sw_rotate=0），也不会有每帧重排的开销。
//   esp_lcd 侧的 swap_xy/mirror 与 lvgl_port 的 rotation 配置必须一致，
//   否则会出现“控件横排但坐标仍是竖屏”的花屏/偏移。
//
// 横屏朝向可用下面两个宏微调（MADCTL 的 MX/MY 位）：
//   MIRROR_X=false, MIRROR_Y=true  -> MADCTL 0xA0（顺时针 90°）
//   MIRROR_X=true,  MIRROR_Y=false -> MADCTL 0x60（逆时针 90°）<- 当前使用
// 若实机画面整体旋转 180° 或镜像，只需把这两个宏互换，无需改动代码。
#define LCD_TYPE_ST7789_SERIAL
#define DISPLAY_WIDTH   320
#define DISPLAY_HEIGHT  240
#define DISPLAY_OFFSET_X  0
#define DISPLAY_OFFSET_Y  0
#define DISPLAY_MIRROR_X true
#define DISPLAY_MIRROR_Y false
#define DISPLAY_SWAP_XY  true
#define DISPLAY_INVERT_COLOR false
#define DISPLAY_RGB_ORDER  LCD_RGB_ELEMENT_ORDER_RGB
#define DISPLAY_SPI_MODE 0

#define DISPLAY_MOSI_PIN GPIO_NUM_11
#define DISPLAY_CLK_PIN  GPIO_NUM_12
#define DISPLAY_CS_PIN   GPIO_NUM_10
#define DISPLAY_DC_PIN   GPIO_NUM_13
#define DISPLAY_RST_PIN  GPIO_NUM_14
#define DISPLAY_BACKLIGHT_PIN GPIO_NUM_NC

// A MCP Test: Control a lamp
#define LAMP_GPIO GPIO_NUM_18

// [Eliya's Mind] 室外天气位置（Open-Meteo）
// 用户明确指定的位置：成都市郫都区。不做 IP 定位、不自动推断。
// 若留空/置 0，UI 显示“城市待配置”且不发起任何网络请求。
// 注意：设备中文字库为 6845 字的 common 子集，不含"郫"(U+90EB)，
// 因此显示名用"成都"；经纬度仍为郫都区，数据本身是郫都区的天气。
#define WEATHER_CITY_NAME  "成都"
#define WEATHER_LATITUDE   30.8106
#define WEATHER_LONGITUDE  103.8878

// [Eliya's Mind] AHT20 温湿度传感器
// 使用 GPIO8/9 软件模拟 I2C（bit-bang），与 TFT 的 SPI(GPIO10-14) 及音频 I2S 分离
#define AHT20_SDA_PIN GPIO_NUM_8
#define AHT20_SCL_PIN GPIO_NUM_9
#define AHT20_I2C_PORT I2C_NUM_1

#endif // _BOARD_CONFIG_H_
