#ifndef ST7789_HOME_DISPLAY_H
#define ST7789_HOME_DISPLAY_H

#include "device_state.h"
#include "lcd_display.h"

#include <functional>

#include <esp_lcd_panel_io.h>
#include <esp_lcd_panel_ops.h>
#include <lvgl.h>

/**
 * Dark "home panel" UI for a 320x240 (landscape) ST7789 SPI TFT.
 *
 * The panel itself is switched to landscape by the board layer
 * (esp_lcd_panel_swap_xy + mirror, i.e. the ST7789 MADCTL register), so this
 * class always draws on a 320x240 LVGL canvas that maps 1:1 to the panel's
 * address window. No software rotation is involved.
 *
 * Honesty rules baked into this class:
 *  - Wi-Fi status, SSID and IP come from WifiManager; XiaoZhi status comes from
 *    Application::GetDeviceState(). Nothing is hard-coded or fabricated.
 *  - The lamp card shows the *software command* state only. The relay module's
 *    control input is wired to GPIO18, but its VCC rail and the contact-side
 *    load are not yet verified, so the card states that power/load are pending
 *    and never presents the shown state as real lamp feedback.
 *  - No clock is ever drawn (no time source is assumed).
 *  - No temperature/humidity is shown.
 *  - No clickable control is created: this build has no touch panel.
 *  - Status messages expire: a Wi-Fi/OTA notification is never left on screen
 *    as if it were the current state.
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

    // ---- Landscape home layout (320x240) ----
    lv_obj_t* root_ = nullptr;

    // Header: ELIYA | SMART HOME | Wi-Fi state
    lv_obj_t* header_ = nullptr;
    lv_obj_t* title_label_ = nullptr;
    lv_obj_t* subtitle_label_ = nullptr;
    lv_obj_t* wifi_dot_ = nullptr;
    lv_obj_t* wifi_label_ = nullptr;

    // Body: left = lamp, right = XiaoZhi + network
    lv_obj_t* body_ = nullptr;
    lv_obj_t* lamp_card_ = nullptr;
    lv_obj_t* lamp_title_label_ = nullptr;
    lv_obj_t* lamp_state_label_ = nullptr;
    lv_obj_t* lamp_note_label_ = nullptr;

    lv_obj_t* info_card_ = nullptr;
    lv_obj_t* ai_title_label_ = nullptr;
    lv_obj_t* ai_state_label_ = nullptr;
    lv_obj_t* net_state_label_ = nullptr;
    lv_obj_t* net_ip_label_ = nullptr;

    // Footer: transient status message
    lv_obj_t* footer_rule_ = nullptr;
    lv_obj_t* message_label_ = nullptr;

    lv_timer_t* refresh_timer_ = nullptr;

    // Footer message lifetime (a notification must not become permanent state)
    static constexpr uint32_t kDefaultMessageTtlMs = 8000;
    static constexpr uint32_t kMinMessageTtlMs = 2000;
    static constexpr uint32_t kMaxMessageTtlMs = 15000;
    static constexpr const char* kIdleMessage = "等待新消息";
    uint32_t message_set_at_ms_ = 0;
    uint32_t message_ttl_ms_ = kDefaultMessageTtlMs;
    bool message_is_idle_ = true;

    bool last_lamp_state_ = false;
    bool last_lamp_state_valid_ = false;
    bool cjk_font_checked_ = false;

    // Palette (dark, low saturation + a single blue accent)
    static constexpr uint32_t kColorBackground = 0x0A0E14;
    static constexpr uint32_t kColorCard = 0x121821;
    static constexpr uint32_t kColorCardBorder = 0x232C38;
    static constexpr uint32_t kColorText = 0xE8EEF6;
    static constexpr uint32_t kColorMuted = 0x7D8899;
    static constexpr uint32_t kColorAccent = 0x4C8DFF;   // blue accent
    static constexpr uint32_t kColorOk = 0x35C46B;       // connected / lamp ON
    static constexpr uint32_t kColorWarn = 0xD9A23B;     // relay not connected
    static constexpr uint32_t kColorDanger = 0xF0616A;   // error / disconnected

    void BuildHomeUi();
    void RefreshStates();
    void ApplyDarkTheme();
    void LoadTextFontFromAssets();
    void SetFooterMessage(const char* text, uint32_t ttl_ms);
    void SetFooterIdle();
    void CheckCjkFont();

    lv_obj_t* CreateCard(lv_obj_t* parent, lv_coord_t width, lv_coord_t height);
    lv_obj_t* CreateLabel(lv_obj_t* parent, const char* text, uint32_t color);

    const char* DeviceStateText(DeviceState state) const;
    uint32_t DeviceStateColor(DeviceState state) const;

    static void RefreshTimerCallback(lv_timer_t* timer);
};

#endif  // ST7789_HOME_DISPLAY_H
