#include "st7789_home_display.h"

#include <esp_log.h>
#include <esp_lvgl_port.h>

#include <cstdio>
#include <cstring>
#include <string>

#include "application.h"
#include "assets.h"
#include "board.h"
#include "lvgl_theme.h"
#include "wifi_manager.h"

#define TAG "St7789HomeDisplay"

namespace {

// A 320x240 landscape panel has very little vertical room, so every row is
// budgeted explicitly instead of relying on content-sized stacks.
// With the 16px/4bpp font (CJK advance = 16px) the card widths below were
// checked so that no label needs ellipsis: lamp card 158 + gap 8 + info 134 = 300.
constexpr int kRootPad = 10;
constexpr int kRootGap = 6;
constexpr int kHeaderHeight = 26;
constexpr int kLampCardWidth = 158;
constexpr int kCardGap = 8;
constexpr int kCardPad = 10;

}  // namespace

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
// Small helpers
// ---------------------------------------------------------------------------

lv_obj_t* St7789HomeDisplay::CreateCard(lv_obj_t* parent, lv_coord_t width, lv_coord_t height) {
    lv_obj_t* card = lv_obj_create(parent);
    lv_obj_set_size(card, width, height);
    lv_obj_set_style_bg_color(card, lv_color_hex(kColorCard), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(card, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_border_color(card, lv_color_hex(kColorCardBorder), LV_PART_MAIN);
    lv_obj_set_style_border_width(card, 1, LV_PART_MAIN);
    lv_obj_set_style_radius(card, 8, LV_PART_MAIN);
    lv_obj_set_style_pad_all(card, kCardPad, LV_PART_MAIN);
    lv_obj_set_style_pad_row(card, 4, LV_PART_MAIN);
    lv_obj_set_flex_flow(card, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(card, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_set_scrollbar_mode(card, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(card, LV_OBJ_FLAG_SCROLLABLE);
    return card;
}

lv_obj_t* St7789HomeDisplay::CreateLabel(lv_obj_t* parent, const char* text, uint32_t color) {
    lv_obj_t* label = lv_label_create(parent);
    lv_label_set_text(label, text);
    lv_obj_set_style_text_color(label, lv_color_hex(color), LV_PART_MAIN);
    lv_obj_set_style_text_opa(label, LV_OPA_COVER, LV_PART_MAIN);
    return label;
}

// ---------------------------------------------------------------------------
// SetupUI
// ---------------------------------------------------------------------------

void St7789HomeDisplay::SetupUI() {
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

    // The built-in font only ships the "basic" charset (890 glyphs), which does
    // not cover the Chinese labels used here. The assets partition carries the
    // "common" charset, so apply it now instead of waiting for the network
    // assets check (which only runs once the device is online).
    LoadTextFontFromAssets();

    RefreshStates();

    refresh_timer_ = lv_timer_create(RefreshTimerCallback, 1000, this);
    ESP_LOGI(TAG, "ST7789 home UI ready (landscape %dx%d)", width_, height_);
}

void St7789HomeDisplay::BuildHomeUi() {
    lv_obj_t* screen = lv_screen_active();
    lv_obj_set_style_bg_color(screen, lv_color_hex(kColorBackground), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(screen, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_text_color(screen, lv_color_hex(kColorText), LV_PART_MAIN);
    lv_obj_set_style_pad_all(screen, 0, LV_PART_MAIN);
    lv_obj_remove_flag(screen, LV_OBJ_FLAG_SCROLLABLE);

    // Root: vertical stack -> header / body / footer
    root_ = lv_obj_create(screen);
    lv_obj_set_size(root_, width_, height_);
    lv_obj_set_pos(root_, 0, 0);
    lv_obj_set_style_radius(root_, 0, LV_PART_MAIN);
    lv_obj_set_style_border_width(root_, 0, LV_PART_MAIN);
    lv_obj_set_style_bg_color(root_, lv_color_hex(kColorBackground), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(root_, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_pad_all(root_, kRootPad, LV_PART_MAIN);
    lv_obj_set_style_pad_row(root_, kRootGap, LV_PART_MAIN);
    lv_obj_set_flex_flow(root_, LV_FLEX_FLOW_COLUMN);
    lv_obj_set_flex_align(root_, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_set_scrollbar_mode(root_, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(root_, LV_OBJ_FLAG_SCROLLABLE);

    // ---------------- Header: ELIYA | SMART HOME | Wi-Fi ----------------
    header_ = lv_obj_create(root_);
    lv_obj_set_size(header_, LV_PCT(100), kHeaderHeight);
    lv_obj_set_style_bg_opa(header_, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_border_width(header_, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(header_, 0, LV_PART_MAIN);
    lv_obj_set_flex_flow(header_, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(header_, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER,
                          LV_FLEX_ALIGN_CENTER);
    lv_obj_set_scrollbar_mode(header_, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(header_, LV_OBJ_FLAG_SCROLLABLE);

    lv_obj_t* brand = lv_obj_create(header_);
    lv_obj_set_size(brand, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(brand, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_border_width(brand, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(brand, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_column(brand, 8, LV_PART_MAIN);
    lv_obj_set_flex_flow(brand, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(brand, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
    lv_obj_remove_flag(brand, LV_OBJ_FLAG_SCROLLABLE);

    title_label_ = CreateLabel(brand, "ELIYA", kColorAccent);
    subtitle_label_ = CreateLabel(brand, "SMART HOME", kColorMuted);

    // Wi-Fi state: coloured dot + real status text
    lv_obj_t* wifi_box = lv_obj_create(header_);
    lv_obj_set_size(wifi_box, LV_SIZE_CONTENT, LV_SIZE_CONTENT);
    lv_obj_set_style_bg_opa(wifi_box, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_border_width(wifi_box, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(wifi_box, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_column(wifi_box, 6, LV_PART_MAIN);
    lv_obj_set_flex_flow(wifi_box, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(wifi_box, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_CENTER,
                          LV_FLEX_ALIGN_CENTER);
    lv_obj_remove_flag(wifi_box, LV_OBJ_FLAG_SCROLLABLE);

    wifi_dot_ = lv_obj_create(wifi_box);
    lv_obj_set_size(wifi_dot_, 8, 8);
    lv_obj_set_style_radius(wifi_dot_, LV_RADIUS_CIRCLE, LV_PART_MAIN);
    lv_obj_set_style_border_width(wifi_dot_, 0, LV_PART_MAIN);
    lv_obj_set_style_bg_color(wifi_dot_, lv_color_hex(kColorMuted), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(wifi_dot_, LV_OPA_COVER, LV_PART_MAIN);

    wifi_label_ = CreateLabel(wifi_box, "读取中", kColorMuted);

    // ---------------- Body: lamp card | info card ----------------
    body_ = lv_obj_create(root_);
    lv_obj_set_size(body_, LV_PCT(100), 1);
    lv_obj_set_flex_grow(body_, 1);
    lv_obj_set_style_bg_opa(body_, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_border_width(body_, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(body_, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_column(body_, kCardGap, LV_PART_MAIN);
    lv_obj_set_flex_flow(body_, LV_FLEX_FLOW_ROW);
    lv_obj_set_flex_align(body_, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
    lv_obj_set_scrollbar_mode(body_, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(body_, LV_OBJ_FLAG_SCROLLABLE);

    // Left: lamp (software command state only)
    lamp_card_ = CreateCard(body_, kLampCardWidth, LV_PCT(100));
    lamp_title_label_ = CreateLabel(lamp_card_, "灯光控制", kColorMuted);
    lamp_state_label_ = CreateLabel(lamp_card_, "软件指令：读取中", kColorText);
    lv_label_set_long_mode(lamp_state_label_, LV_LABEL_LONG_DOT);
    lv_obj_set_width(lamp_state_label_, LV_PCT(100));

    // 只陈述可核实的事实：模块控制端已接 GPIO18，供电与负载仍待确认。
    // 不写“继电器尚未接入”（与当前硬件不符），也不写“灯已亮/灭”（无物理反馈）。
    lamp_note_label_ =
        CreateLabel(lamp_card_, "继电器已接入\n供电/负载待确认", kColorWarn);
    lv_label_set_long_mode(lamp_note_label_, LV_LABEL_LONG_WRAP);
    lv_obj_set_width(lamp_note_label_, LV_PCT(100));

    // Right: XiaoZhi state + network details
    info_card_ = CreateCard(body_, 1, LV_PCT(100));
    lv_obj_set_flex_grow(info_card_, 1);

    ai_title_label_ = CreateLabel(info_card_, "XiaoZhi", kColorMuted);
    ai_state_label_ = CreateLabel(info_card_, "读取中", kColorText);
    lv_label_set_long_mode(ai_state_label_, LV_LABEL_LONG_DOT);
    lv_obj_set_width(ai_state_label_, LV_PCT(100));

    net_state_label_ = CreateLabel(info_card_, "网络 读取中", kColorText);
    lv_label_set_long_mode(net_state_label_, LV_LABEL_LONG_DOT);
    lv_obj_set_width(net_state_label_, LV_PCT(100));

    net_ip_label_ = CreateLabel(info_card_, "", kColorMuted);
    lv_label_set_long_mode(net_ip_label_, LV_LABEL_LONG_DOT);
    lv_obj_set_width(net_ip_label_, LV_PCT(100));

    // ---------------- Footer: transient status message ----------------
    footer_rule_ = lv_obj_create(root_);
    lv_obj_set_size(footer_rule_, LV_PCT(100), 1);
    lv_obj_set_style_bg_color(footer_rule_, lv_color_hex(kColorCardBorder), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(footer_rule_, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_border_width(footer_rule_, 0, LV_PART_MAIN);
    lv_obj_set_style_radius(footer_rule_, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(footer_rule_, 0, LV_PART_MAIN);

    message_label_ = CreateLabel(root_, kIdleMessage, kColorMuted);
    lv_label_set_long_mode(message_label_, LV_LABEL_LONG_DOT);
    lv_obj_set_width(message_label_, LV_PCT(100));
    lv_obj_set_style_text_align(message_label_, LV_TEXT_ALIGN_LEFT, LV_PART_MAIN);
}

// ---------------------------------------------------------------------------
// Fonts
// ---------------------------------------------------------------------------

void St7789HomeDisplay::LoadTextFontFromAssets() {
    auto& assets = Assets::GetInstance();
    if (!assets.partition_valid()) {
        ESP_LOGW(TAG, "Assets partition unavailable; Chinese glyphs may be missing");
        return;
    }
    // refresh_display_theme=false: this only needs the "common" text font, the
    // theme itself is already applied above.
    if (assets.Apply(false)) {
        ESP_LOGI(TAG, "Text font applied from assets partition");
    } else {
        ESP_LOGW(TAG, "Failed to apply assets text font");
    }
}

void St7789HomeDisplay::CheckCjkFont() {
    if (cjk_font_checked_ || root_ == nullptr) {
        return;
    }
    const lv_font_t* font = lv_obj_get_style_text_font(root_, LV_PART_MAIN);
    if (font == nullptr) {
        return;
    }
    lv_font_glyph_dsc_t dsc = {};
    // '灯' (U+706F): present only in the "common" charset, absent from "basic".
    if (lv_font_get_glyph_dsc(font, &dsc, 0x706F, 0)) {
        cjk_font_checked_ = true;
        ESP_LOGI(TAG, "CJK glyph available: font line_height=%d box_w=%d", font->line_height,
                 dsc.box_w);
    }
}

// ---------------------------------------------------------------------------
// State refresh (all values come from real runtime APIs)
// ---------------------------------------------------------------------------

void St7789HomeDisplay::RefreshStates() {
    if (!setup_ui_called_ || root_ == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);

    auto& wifi = WifiManager::GetInstance();

    // ---- Header Wi-Fi badge (real state) -------------------------------
    const char* wifi_text = "未连接";
    uint32_t wifi_color = kColorDanger;
    if (wifi.IsConfigMode()) {
        wifi_text = "配网中";
        wifi_color = kColorWarn;
    } else if (wifi.IsConnected()) {
        wifi_text = "已连接";
        wifi_color = kColorOk;
    } else if (wifi.IsInitialized()) {
        wifi_text = "连接中";
        wifi_color = kColorWarn;
    }

    if (wifi_label_ != nullptr && strcmp(lv_label_get_text(wifi_label_), wifi_text) != 0) {
        lv_label_set_text(wifi_label_, wifi_text);
    }
    if (wifi_label_ != nullptr) {
        lv_obj_set_style_text_color(wifi_label_, lv_color_hex(wifi_color), LV_PART_MAIN);
    }
    if (wifi_dot_ != nullptr) {
        lv_obj_set_style_bg_color(wifi_dot_, lv_color_hex(wifi_color), LV_PART_MAIN);
    }

    // ---- XiaoZhi device state (real enum) ------------------------------
    if (ai_state_label_ != nullptr) {
        DeviceState state = Application::GetInstance().GetDeviceState();
        const char* state_text = DeviceStateText(state);
        if (strcmp(lv_label_get_text(ai_state_label_), state_text) != 0) {
            lv_label_set_text(ai_state_label_, state_text);
        }
        lv_obj_set_style_text_color(ai_state_label_, lv_color_hex(DeviceStateColor(state)),
                                    LV_PART_MAIN);
    }

    // ---- Network details (real SSID / IP) ------------------------------
    if (net_state_label_ != nullptr) {
        static char net_buf[56];
        const char* prefix = "网络 ";
        if (wifi.IsConfigMode()) {
            snprintf(net_buf, sizeof(net_buf), "%s配置模式", prefix);
        } else if (wifi.IsConnected()) {
            snprintf(net_buf, sizeof(net_buf), "%s已连接", prefix);
        } else {
            snprintf(net_buf, sizeof(net_buf), "%s未连接", prefix);
        }
        if (strcmp(lv_label_get_text(net_state_label_), net_buf) != 0) {
            lv_label_set_text(net_state_label_, net_buf);
        }
        lv_obj_set_style_text_color(net_state_label_,
                                    lv_color_hex(wifi.IsConnected() ? kColorOk : wifi_color),
                                    LV_PART_MAIN);
    }

    if (net_ip_label_ != nullptr) {
        // The card is narrow (~114px inner): show the bare address, no "IP "
        // prefix, so the value never has to be ellipsised.
        static char ip_buf[32];
        std::string ip = wifi.IsConnected() ? wifi.GetIpAddress() : std::string();
        snprintf(ip_buf, sizeof(ip_buf), "%s", ip.c_str());
        if (strcmp(lv_label_get_text(net_ip_label_), ip_buf) != 0) {
            lv_label_set_text(net_ip_label_, ip_buf);
        }
    }

    // ---- Lamp: software command state only -----------------------------
    if (lamp_state_label_ != nullptr && lamp_state_getter_) {
        bool on = lamp_state_getter_();
        if (!last_lamp_state_valid_ || on != last_lamp_state_) {
            last_lamp_state_ = on;
            last_lamp_state_valid_ = true;
            lv_label_set_text(lamp_state_label_, on ? "软件指令：开" : "软件指令：关");
            lv_obj_set_style_text_color(lamp_state_label_, lv_color_hex(on ? kColorOk : kColorMuted),
                                        LV_PART_MAIN);
        }
    }

    // ---- Footer message lifetime ---------------------------------------
    if (!message_is_idle_ && message_label_ != nullptr) {
        uint32_t elapsed = lv_tick_get() - message_set_at_ms_;
        if (elapsed >= message_ttl_ms_) {
            SetFooterIdle();
        }
    }

    CheckCjkFont();
}

void St7789HomeDisplay::SetFooterMessage(const char* text, uint32_t ttl_ms) {
    if (message_label_ == nullptr || text == nullptr) {
        return;
    }
    if (ttl_ms < kMinMessageTtlMs) {
        ttl_ms = kMinMessageTtlMs;
    } else if (ttl_ms > kMaxMessageTtlMs) {
        ttl_ms = kMaxMessageTtlMs;
    }
    message_ttl_ms_ = ttl_ms;
    message_set_at_ms_ = lv_tick_get();
    message_is_idle_ = false;
    lv_label_set_text(message_label_, text);
    lv_obj_set_style_text_color(message_label_, lv_color_hex(kColorText), LV_PART_MAIN);
}

void St7789HomeDisplay::SetFooterIdle() {
    if (message_label_ == nullptr) {
        return;
    }
    message_is_idle_ = true;
    lv_label_set_text(message_label_, kIdleMessage);
    lv_obj_set_style_text_color(message_label_, lv_color_hex(kColorMuted), LV_PART_MAIN);
    // Proof that a transient notification did not become permanent state.
    ESP_LOGI(TAG, "footer message expired, back to idle");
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
            return kColorWarn;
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
    // Statuses are events, not permanent state: expire them like notifications.
    SetFooterMessage(status, kDefaultMessageTtlMs);
    ESP_LOGI(TAG, "status: %s", status);
}

void St7789HomeDisplay::ShowNotification(const char* notification, int duration_ms) {
    if (notification == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);
    uint32_t ttl = (duration_ms > 0) ? static_cast<uint32_t>(duration_ms) : kDefaultMessageTtlMs;
    SetFooterMessage(notification, ttl);
    ESP_LOGI(TAG, "notification: %s", notification);
}

void St7789HomeDisplay::SetChatMessage(const char* role, const char* content) {
    if (role == nullptr || content == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);

    // Keep the footer to a single short line: cut on a UTF-8 boundary.
    constexpr size_t kMaxBytes = 60;
    char text[kMaxBytes + 1];
    size_t len = strlen(content);
    if (len > kMaxBytes) {
        len = kMaxBytes;
        // Do not split a multi-byte sequence.
        while (len > 0 && (static_cast<unsigned char>(content[len]) & 0xC0) == 0x80) {
            --len;
        }
    }
    memcpy(text, content, len);
    text[len] = '\0';

    static char msg_buf[96];
    const char* prefix = "";
    if (strcmp(role, "assistant") == 0) {
        prefix = "小智：";
    } else if (strcmp(role, "user") == 0) {
        prefix = "我：";
    }
    snprintf(msg_buf, sizeof(msg_buf), "%s%s", prefix, text);
    SetFooterMessage(msg_buf, 10000);
}

void St7789HomeDisplay::SetEmotion(const char* emotion) {
    // The home panel has no emoji layer; emotions are intentionally not rendered.
    (void)emotion;
}

void St7789HomeDisplay::UpdateStatusBar(bool update_all) {
    // Intentionally NOT calling the base implementation: LvglDisplay::
    // UpdateStatusBar() writes a "HH:MM" clock into the status label, and this
    // UI must never display a time it cannot verify.
    (void)update_all;
    RefreshStates();
}

void St7789HomeDisplay::RefreshTimerCallback(lv_timer_t* timer) {
    auto* self = static_cast<St7789HomeDisplay*>(lv_timer_get_user_data(timer));
    if (self != nullptr) {
        self->RefreshStates();
    }
}
