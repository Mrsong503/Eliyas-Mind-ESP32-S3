#include "st7789_home_display.h"

#include <esp_log.h>
#include <esp_lvgl_port.h>

#include <cstdio>
#include <cstring>
#include <string>

#include "application.h"
#include "board.h"
#include "lvgl_theme.h"
#include "wifi_manager.h"

#define TAG "St7789HomeDisplay"

// ---------------------------------------------------------------------------
// Construction / destruction
// ---------------------------------------------------------------------------

St7789HomeDisplay::St7789HomeDisplay(esp_lcd_panel_io_handle_t panel_io,
                                     esp_lcd_panel_handle_t panel, int width, int height,
                                     int offset_x, int offset_y, bool mirror_x, bool mirror_y,
                                     bool swap_xy, LampStateGetter lamp_state_getter)
    : SpiLcdDisplay(panel_io, panel, width, height, offset_x, offset_y, mirror_x, mirror_y,
                    swap_xy),
      lamp_state_getter_(std::move(lamp_state_getter)) {}

St7789HomeDisplay::~St7789HomeDisplay() {
    if (refresh_timer_ != nullptr) {
        lv_timer_delete(refresh_timer_);
        refresh_timer_ = nullptr;
    }
}

// ---------------------------------------------------------------------------
// SetupUI
// ---------------------------------------------------------------------------

void St7789HomeDisplay::SetupUI() {
    // Prevent duplicate calls - if already called, return early
    if (setup_ui_called_) {
        ESP_LOGW(TAG, "SetupUI() called multiple times, skipping duplicate call");
        return;
    }

    Display::SetupUI();  // Mark SetupUI as called
    DisplayLockGuard lock(this);

    lv_obj_t* screen = lv_screen_active();

    // ------------------------------------------------------------------
    // Base-class members.
    //
    // LcdDisplay::SetTheme() and both destructors dereference a fixed set of
    // member widgets. This UI does not use the chat/bubble layout, but the
    // objects still have to exist so those code paths stay safe. Everything
    // created here is hidden.
    // ------------------------------------------------------------------
    container_ = lv_obj_create(screen);
    lv_obj_set_size(container_, width_, height_);
    lv_obj_set_style_radius(container_, 0, 0);
    lv_obj_set_style_border_width(container_, 0, 0);
    lv_obj_set_style_pad_all(container_, 0, 0);
    lv_obj_add_flag(container_, LV_OBJ_FLAG_HIDDEN);

    top_bar_ = lv_obj_create(container_);
    lv_obj_set_size(top_bar_, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(top_bar_, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(top_bar_, 0, 0);

    status_bar_ = lv_obj_create(screen);
    lv_obj_set_size(status_bar_, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(status_bar_, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(status_bar_, 0, 0);

    content_ = lv_obj_create(container_);
    lv_obj_set_size(content_, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(content_, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(content_, 0, 0);

    side_bar_ = lv_obj_create(container_);
    lv_obj_set_size(side_bar_, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(side_bar_, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(side_bar_, 0, 0);

    bottom_bar_ = lv_obj_create(container_);
    lv_obj_set_size(bottom_bar_, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(bottom_bar_, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(bottom_bar_, 0, 0);

    network_label_ = lv_label_create(top_bar_);
    status_label_ = lv_label_create(status_bar_);
    notification_label_ = lv_label_create(status_bar_);
    mute_label_ = lv_label_create(top_bar_);
    battery_label_ = lv_label_create(top_bar_);
    lv_obj_add_flag(network_label_, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(status_label_, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(notification_label_, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(mute_label_, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(battery_label_, LV_OBJ_FLAG_HIDDEN);

    low_battery_popup_ = lv_obj_create(screen);
    lv_obj_set_size(low_battery_popup_, LV_PCT(90), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(low_battery_popup_, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(low_battery_popup_, 0, 0);
    low_battery_label_ = lv_label_create(low_battery_popup_);
    lv_obj_add_flag(low_battery_popup_, LV_OBJ_FLAG_HIDDEN);

    // Must be an image widget (not a plain object): LcdDisplay::SetPreviewImage()
    // calls lv_image_set_src() on it, which asserts on the image class.
    preview_image_ = lv_image_create(screen);
    lv_obj_set_size(preview_image_, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(preview_image_, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(preview_image_, 0, 0);
    lv_obj_add_flag(preview_image_, LV_OBJ_FLAG_HIDDEN);

    emoji_box_ = lv_obj_create(screen);
    lv_obj_set_size(emoji_box_, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(emoji_box_, LV_OPA_TRANSP, 0);
    lv_obj_set_style_border_width(emoji_box_, 0, 0);
    emoji_label_ = lv_label_create(emoji_box_);
    emoji_image_ = lv_image_create(emoji_box_);
    chat_message_label_ = lv_label_create(screen);
    lv_obj_add_flag(emoji_box_, LV_OBJ_FLAG_HIDDEN);
    lv_obj_add_flag(chat_message_label_, LV_OBJ_FLAG_HIDDEN);

    // ------------------------------------------------------------------
    // The actual home UI
    // ------------------------------------------------------------------
    BuildHomeUi();

    // Apply the dark theme only after every base widget exists, because
    // LcdDisplay::SetTheme() touches all of them.
    ApplyDarkTheme();

    RefreshStates();

    refresh_timer_ = lv_timer_create(RefreshTimerCallback, 1000, this);
    ESP_LOGI(TAG, "ST7789 home UI ready (%dx%d)", width_, height_);
}

void St7789HomeDisplay::BuildHomeUi() {
    lv_obj_t* screen = lv_screen_active();
    lv_obj_set_style_bg_color(screen, lv_color_hex(kColorBackground), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(screen, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_text_color(screen, lv_color_hex(kColorText), LV_PART_MAIN);
    lv_obj_set_style_pad_all(screen, 0, LV_PART_MAIN);
    lv_obj_remove_flag(screen, LV_OBJ_FLAG_SCROLLABLE);

    // Root: vertical stack
    root_ = lv_obj_create(screen);
    lv_obj_set_size(root_, width_, height_);
    lv_obj_set_style_radius(root_, 0, LV_PART_MAIN);
    lv_obj_set_style_border_width(root_, 0, LV_PART_MAIN);
    lv_obj_set_style_bg_opa(root_, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_pad_all(root_, 14, LV_PART_MAIN);
    lv_obj_set_style_pad_row(root_, 10, LV_PART_MAIN);
    lv_obj_set_flex_flow(root_, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_scrollbar_mode(root_, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(root_, LV_OBJ_FLAG_SCROLLABLE);

    // --- Title row: "ELIYA"  |  "SMART HOME" -----------------------------
    lv_obj_t* title_row = lv_obj_create(root_);
    lv_obj_set_size(title_row, LV_PCT(100), LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(title_row, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_border_width(title_row, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(title_row, 0, LV_PART_MAIN);
    lv_obj_set_flex_flow(title_row, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(title_row, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER,
                          LV_FLEX_ALIGN_CENTER);
    lv_obj_remove_flag(title_row, LV_OBJ_FLAG_SCROLLABLE);

    title_label_ = lv_label_create(title_row);
    lv_label_set_text(title_label_, "ELIYA");
    lv_obj_set_style_text_color(title_label_, lv_color_hex(kColorText), LV_PART_MAIN);

    subtitle_label_ = lv_label_create(title_row);
    lv_label_set_text(subtitle_label_, "SMART HOME");
    lv_obj_set_style_text_color(subtitle_label_, lv_color_hex(kColorMuted), LV_PART_MAIN);

    // --- Divider ---------------------------------------------------------
    lv_obj_t* divider = lv_obj_create(root_);
    lv_obj_set_size(divider, LV_PCT(100), 1);
    lv_obj_set_style_bg_opa(divider, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_bg_color(divider, lv_color_hex(kColorCardBorder), LV_PART_MAIN);
    lv_obj_set_style_border_width(divider, 0, LV_PART_MAIN);
    lv_obj_set_style_radius(divider, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(divider, 0, LV_PART_MAIN);

    // --- Real Wi-Fi state ------------------------------------------------
    wifi_label_ = lv_label_create(root_);
    lv_label_set_text(wifi_label_, "网络 WiFi：读取中");
    lv_obj_set_style_text_color(wifi_label_, lv_color_hex(kColorText), LV_PART_MAIN);

    // --- Real XiaoZhi state ----------------------------------------------
    ai_state_label_ = lv_label_create(root_);
    lv_label_set_text(ai_state_label_, "XiaoZhi：读取中");
    lv_obj_set_style_text_color(ai_state_label_, lv_color_hex(kColorText), LV_PART_MAIN);

    // --- Lamp card --------------------------------------------------------
    lamp_card_ = lv_obj_create(root_);
    lv_obj_set_width(lamp_card_, LV_PCT(100));
    lv_obj_set_style_bg_color(lamp_card_, lv_color_hex(kColorCard), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(lamp_card_, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_border_color(lamp_card_, lv_color_hex(kColorCardBorder), LV_PART_MAIN);
    lv_obj_set_style_border_width(lamp_card_, 1, LV_PART_MAIN);
    lv_obj_set_style_radius(lamp_card_, 10, LV_PART_MAIN);
    lv_obj_set_style_pad_all(lamp_card_, 12, LV_PART_MAIN);
    lv_obj_set_style_pad_row(lamp_card_, 8, LV_PART_MAIN);
    lv_obj_set_flex_flow(lamp_card_, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_scrollbar_mode(lamp_card_, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(lamp_card_, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t* card_title = lv_label_create(lamp_card_);
    lv_label_set_text(card_title, "灯光控制");
    lv_obj_set_style_text_color(card_title, lv_color_hex(kColorMuted), LV_PART_MAIN);

    lamp_state_label_ = lv_label_create(lamp_card_);
    lv_label_set_text(lamp_state_label_, "软件指令状态：读取中");
    lv_obj_set_style_text_color(lamp_state_label_, lv_color_hex(kColorText), LV_PART_MAIN);
    lv_label_set_long_mode(lamp_state_label_, LV_LABEL_LONG_WRAP);

    relay_note_label_ = lv_label_create(lamp_card_);
    lv_label_set_text(relay_note_label_,
                      "继电器实物尚未接入\n"
                      "GPIO18 仅为软件原型输出，不能代表真实灯具状态。");
    lv_obj_set_style_text_color(relay_note_label_, lv_color_hex(kColorWarning), LV_PART_MAIN);
    lv_label_set_long_mode(relay_note_label_, LV_LABEL_LONG_WRAP);
    lv_obj_set_width(relay_note_label_, LV_PCT(100));

    // --- Footer: latest status / chat message -----------------------------
    message_label_ = lv_label_create(root_);
    lv_label_set_text(message_label_, "");
    lv_obj_set_style_text_color(message_label_, lv_color_hex(kColorMuted), LV_PART_MAIN);
    lv_label_set_long_mode(message_label_, LV_LABEL_LONG_WRAP);
    lv_obj_set_width(message_label_, LV_PCT(100));
    lv_obj_set_style_text_align(message_label_, LV_TEXT_ALIGN_LEFT, LV_PART_MAIN);
}

// ---------------------------------------------------------------------------
// State refresh (all values come from real runtime APIs)
// ---------------------------------------------------------------------------

void St7789HomeDisplay::RefreshStates() {
    if (!setup_ui_called_ || root_ == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);

    // ---- Wi-Fi (WifiManager) -------------------------------------------
    if (wifi_label_ != nullptr) {
        static char wifi_buf[80];
        auto& wifi = WifiManager::GetInstance();
        const char* wifi_state = nullptr;
        uint32_t wifi_color = kColorText;
        if (wifi.IsConfigMode()) {
            wifi_state = "配置模式";
            wifi_color = kColorWarning;
        } else if (!wifi.IsConnected()) {
            wifi_state = "未连接";
            wifi_color = kColorDanger;
        } else {
            wifi_state = "已连接";
            wifi_color = kColorAccent;
        }
        snprintf(wifi_buf, sizeof(wifi_buf), "网络 WiFi：%s", wifi_state);
        if (strcmp(lv_label_get_text(wifi_label_), wifi_buf) != 0) {
            lv_label_set_text(wifi_label_, wifi_buf);
        }
        lv_obj_set_style_text_color(wifi_label_, lv_color_hex(wifi_color), LV_PART_MAIN);
    }

    // ---- XiaoZhi device state (Application) ----------------------------
    if (ai_state_label_ != nullptr) {
        static char ai_buf[80];
        auto& app = Application::GetInstance();
        DeviceState state = app.GetDeviceState();
        const char* state_text = DeviceStateText(state);
        snprintf(ai_buf, sizeof(ai_buf), "XiaoZhi：%s", state_text);
        if (strcmp(lv_label_get_text(ai_state_label_), ai_buf) != 0) {
            lv_label_set_text(ai_state_label_, ai_buf);
        }
        lv_obj_set_style_text_color(ai_state_label_, lv_color_hex(DeviceStateColor(state)),
                                    LV_PART_MAIN);
    }

    // ---- Lamp: software command state only -----------------------------
    if (lamp_state_label_ != nullptr && lamp_state_getter_) {
        bool on = lamp_state_getter_();
        if (!last_lamp_state_valid_ || on != last_lamp_state_) {
            last_lamp_state_ = on;
            last_lamp_state_valid_ = true;
            lv_label_set_text(lamp_state_label_, on ? "软件指令状态：开 (ON)" : "软件指令状态：关 (OFF)");
        }
        lv_obj_set_style_text_color(lamp_state_label_,
                                    lv_color_hex(on ? kColorAccent : kColorMuted), LV_PART_MAIN);
    }
}

void St7789HomeDisplay::ApplyDarkTheme() {
    auto& theme_manager = LvglThemeManager::GetInstance();
    Theme* dark_theme = theme_manager.GetTheme("dark");
    if (dark_theme != nullptr) {
        SetTheme(dark_theme);
    }
}

const char* St7789HomeDisplay::DeviceStateText(DeviceState state) const {
    switch (state) {
        case kDeviceStateUnknown:
            return "未知";
        case kDeviceStateStarting:
            return "启动中";
        case kDeviceStateWifiConfiguring:
            return "配网中";
        case kDeviceStateIdle:
            return "空闲";
        case kDeviceStateConnecting:
            return "连接中";
        case kDeviceStateListening:
            return "聆听中";
        case kDeviceStateSpeaking:
            return "说话中";
        case kDeviceStateUpgrading:
            return "升级中";
        case kDeviceStateActivating:
            return "激活中";
        case kDeviceStateAudioTesting:
            return "音频测试";
        case kDeviceStateFatalError:
            return "错误";
        default:
            return "未知";
    }
}

uint32_t St7789HomeDisplay::DeviceStateColor(DeviceState state) const {
    switch (state) {
        case kDeviceStateListening:
        case kDeviceStateSpeaking:
            return kColorAccent;
        case kDeviceStateFatalError:
            return kColorDanger;
        case kDeviceStateWifiConfiguring:
        case kDeviceStateConnecting:
        case kDeviceStateStarting:
        case kDeviceStateActivating:
        case kDeviceStateUpgrading:
            return kColorWarning;
        default:
            return kColorText;
    }
}

// ---------------------------------------------------------------------------
// Display overrides
// ---------------------------------------------------------------------------

void St7789HomeDisplay::SetStatus(const char* status) {
    if (status == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);
    if (message_label_ != nullptr) {
        lv_label_set_text(message_label_, status);
    }
    ESP_LOGI(TAG, "status: %s", status);
}

void St7789HomeDisplay::ShowNotification(const char* notification, int duration_ms) {
    if (notification == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);
    if (message_label_ != nullptr) {
        lv_label_set_text(message_label_, notification);
    }
    ESP_LOGI(TAG, "notification: %s", notification);
    (void)duration_ms;  // the home UI keeps the last message visible
}

void St7789HomeDisplay::SetChatMessage(const char* role, const char* content) {
    if (role == nullptr || content == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);
    if (message_label_ != nullptr) {
        static char msg_buf[192];
        snprintf(msg_buf, sizeof(msg_buf), "[%s] %s", role, content);
        lv_label_set_text(message_label_, msg_buf);
    }
}

void St7789HomeDisplay::SetEmotion(const char* emotion) {
    // The home UI has no emoji layer; emotions are intentionally not rendered.
    (void)emotion;
}

void St7789HomeDisplay::UpdateStatusBar(bool update_all) {
    // Intentionally NOT calling the base implementation: LvglDisplay::
    // UpdateStatusBar() writes a "HH:MM" clock into the status label, and this
    // UI must never display a time it cannot verify.
    //
    // Network / device / lamp states are refreshed by RefreshStates() on a
    // 1 second timer instead.
    (void)update_all;
    RefreshStates();
}

void St7789HomeDisplay::RefreshTimerCallback(lv_timer_t* timer) {
    auto* self = static_cast<St7789HomeDisplay*>(lv_timer_get_user_data(timer));
    if (self != nullptr) {
        self->RefreshStates();
    }
}
