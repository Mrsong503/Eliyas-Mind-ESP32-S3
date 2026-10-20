#ifndef ST7789_HOME_DISPLAY_H
#define ST7789_HOME_DISPLAY_H

#include "device_state.h"
#include "lcd_display.h"

#include <functional>

#include <esp_lcd_panel_io.h>
#include <esp_lcd_panel_ops.h>
#include <lvgl.h>

/**
 * Dark, minimal "home" UI rendered on a 240x320 ST7789 SPI TFT.
 *
 * Honesty rules baked into this class:
 *  - Wi-Fi and XiaoZhi states are read from the real runtime APIs
 *    (WifiManager / Application). Nothing is hard-coded or fabricated.
 *  - The lamp card shows the *software command* state only. Because no relay
 *    hardware is connected yet, the card states explicitly that GPIO18 is a
 *    software prototype and that the displayed state is NOT real lamp feedback.
 *  - No clock is ever drawn (no time source is assumed).
 *  - No temperature/humidity is shown.
 *  - No clickable button is created: there is no touch hardware on this build.
 */
class St7789HomeDisplay : public SpiLcdDisplay {
public:
    using LampStateGetter = std::function<bool()>;

    St7789HomeDisplay(esp_lcd_panel_io_handle_t panel_io, esp_lcd_panel_handle_t panel, int width,
                      int height, int offset_x, int offset_y, bool mirror_x, bool mirror_y,
                      bool swap_xy, LampStateGetter lamp_state_getter);
    ~St7789HomeDisplay() override;

    void SetupUI() override;
    void SetStatus(const char* status) override;
    void ShowNotification(const char* notification, int duration_ms = 3000) override;
    void SetChatMessage(const char* role, const char* content) override;
    void SetEmotion(const char* emotion) override;
    void UpdateStatusBar(bool update_all = false) override;

private:
    LampStateGetter lamp_state_getter_;

    // Owned widgets for the home layout
    lv_obj_t* root_ = nullptr;
    lv_obj_t* title_label_ = nullptr;
    lv_obj_t* subtitle_label_ = nullptr;
    lv_obj_t* wifi_label_ = nullptr;
    lv_obj_t* ai_state_label_ = nullptr;
    lv_obj_t* lamp_card_ = nullptr;
    lv_obj_t* lamp_state_label_ = nullptr;
    lv_obj_t* relay_note_label_ = nullptr;
    lv_obj_t* message_label_ = nullptr;

    lv_timer_t* refresh_timer_ = nullptr;
    bool last_lamp_state_ = false;
    bool last_lamp_state_valid_ = false;

    // Palette (dark, minimal)
    static constexpr uint32_t kColorBackground = 0x0B0F14;
    static constexpr uint32_t kColorCard = 0x161C24;
    static constexpr uint32_t kColorCardBorder = 0x2A3441;
    static constexpr uint32_t kColorText = 0xE6EDF3;
    static constexpr uint32_t kColorMuted = 0x8B949E;
    static constexpr uint32_t kColorAccent = 0x3FB950;   // lamp ON
    static constexpr uint32_t kColorWarning = 0xD29922;  // relay not connected
    static constexpr uint32_t kColorDanger = 0xF85149;   // error states

    void BuildHomeUi();
    void RefreshStates();
    void ApplyDarkTheme();

    const char* DeviceStateText(DeviceState state) const;
    uint32_t DeviceStateColor(DeviceState state) const;

    static void RefreshTimerCallback(lv_timer_t* timer);
};

#endif  // ST7789_HOME_DISPLAY_H
