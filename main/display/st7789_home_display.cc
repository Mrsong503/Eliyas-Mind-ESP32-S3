#include "st7789_home_display.h"

#include <esp_log.h>
#include <esp_lvgl_port.h>

#include <cmath>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <string>

#include "application.h"
#include "assets.h"
#include "home_weather.h"
#include "lvgl_theme.h"
#include "wifi_manager.h"

#define TAG "St7789HomeDisplay"

namespace {

// 布局常量（320x240，与 UI-Layout-Spec.md 一致）
constexpr int kW = 320;
constexpr int kH = 240;

const char* const kWeekdays[] = {"周日", "周一", "周二", "周三", "周四", "周五", "周六"};

// 这些状态文案会由底部语音槽单独显示，若再写进日期位就会出现两份相同信息。
// 注意只匹配精确前缀："连接中" 不能吃掉 "连接 Keyboard racing..."
bool IsStateEcho(const char* text) {
    static const char* const kEcho[] = {"聆听", "说话", "连接中", "待命", "空闲"};
    for (const char* prefix : kEcho) {
        if (strncmp(text, prefix, strlen(prefix)) == 0) {
            return true;
        }
    }
    return false;
}

}  // namespace

// ---------------------------------------------------------------------------
// 构造 / 析构
// ---------------------------------------------------------------------------

St7789HomeDisplay::St7789HomeDisplay(esp_lcd_panel_io_handle_t panel_io,
                                     esp_lcd_panel_handle_t panel, int width, int height,
                                     int offset_x, int offset_y, bool mirror_x, bool mirror_y,
                                     bool swap_xy, LampStateGetter lamp_state_getter,
                                     TempHumidityGetter temp_humidity_getter)
    : SpiLcdDisplay(panel_io, panel, width, height, offset_x, offset_y, mirror_x, mirror_y,
                    swap_xy),
      lamp_state_getter_(std::move(lamp_state_getter)),
      temp_humidity_getter_(std::move(temp_humidity_getter)) {}

St7789HomeDisplay::~St7789HomeDisplay() {
    if (refresh_timer_ != nullptr) {
        lv_timer_delete(refresh_timer_);
        refresh_timer_ = nullptr;
    }
}

// ---------------------------------------------------------------------------
// 基础构件
// ---------------------------------------------------------------------------

lv_obj_t* St7789HomeDisplay::MakeSlot(lv_obj_t* parent, int x, int y, int w, int h) {
    lv_obj_t* slot = lv_obj_create(parent);
    lv_obj_set_size(slot, w, h);
    lv_obj_set_pos(slot, x, y);
    lv_obj_set_style_bg_opa(slot, LV_OPA_TRANSP, LV_PART_MAIN);
    lv_obj_set_style_border_width(slot, 0, LV_PART_MAIN);
    lv_obj_set_style_radius(slot, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(slot, 0, LV_PART_MAIN);
    lv_obj_set_scrollbar_mode(slot, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(slot, LV_OBJ_FLAG_SCROLLABLE);
    return slot;
}

lv_obj_t* St7789HomeDisplay::MakeLabel(lv_obj_t* parent, const lv_font_t* font, uint32_t color) {
    lv_obj_t* label = lv_label_create(parent);
    lv_label_set_text(label, "");
    if (font != nullptr) {
        lv_obj_set_style_text_font(label, font, LV_PART_MAIN);
    }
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

    Display::SetupUI();
    DisplayLockGuard lock(this);

    lv_obj_t* screen = lv_screen_active();

    // ------------------------------------------------------------------
    // 基类成员：SetTheme() 与析构会解引用这些控件，必须存在，全部隐藏。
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

    // 必须是 image 控件：LcdDisplay::SetPreviewImage() 会对它调用 lv_image_set_src()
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
    // 真正的首页
    // ------------------------------------------------------------------
    BuildHomeUi();
    ApplyDarkTheme();

    // 内置字体只有 basic 字符集（890 字），中文标签来自 assets 分区的 common 字符集。
    // 必须在隐藏控件创建完成之后再应用（SetTheme 会解引用它们）。
    LoadTextFontFromAssets();

    RefreshStates();

    refresh_timer_ = lv_timer_create(RefreshTimerCallback, 1000, this);
    ESP_LOGI(TAG, "Desk Weather UI ready (landscape %dx%d)", width_, height_);
}

void St7789HomeDisplay::BuildHomeUi() {
    lv_obj_t* screen = lv_screen_active();
    lv_obj_set_style_bg_color(screen, lv_color_hex(kColorBackground), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(screen, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_text_color(screen, lv_color_hex(kColorText), LV_PART_MAIN);
    lv_obj_set_style_pad_all(screen, 0, LV_PART_MAIN);
    lv_obj_remove_flag(screen, LV_OBJ_FLAG_SCROLLABLE);

    root_ = lv_obj_create(screen);
    lv_obj_set_size(root_, kW, kH);
    lv_obj_set_pos(root_, 0, 0);
    lv_obj_set_style_radius(root_, 0, LV_PART_MAIN);
    lv_obj_set_style_border_width(root_, 0, LV_PART_MAIN);
    lv_obj_set_style_bg_color(root_, lv_color_hex(kColorBackground), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(root_, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_pad_all(root_, 0, LV_PART_MAIN);
    lv_obj_set_scrollbar_mode(root_, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(root_, LV_OBJ_FLAG_SCROLLABLE);

    // ---------------- 1) 时间（左上） ----------------
    // 时间：48px，槽位高度按行高给足，避免裁切
    lv_obj_t* time_slot = MakeSlot(root_, 16, 4, 150, 62);
    time_label_ = MakeLabel(time_slot, &lv_font_montserrat_48, kColorText);
    lv_obj_align(time_label_, LV_ALIGN_LEFT_MID, 0, 0);

    // 日期：16px（同时兼作通知位）
    lv_obj_t* date_slot = MakeSlot(root_, 16, 70, 186, 22);
    date_label_ = MakeLabel(date_slot, nullptr, kColorSub);
    lv_obj_set_width(date_label_, LV_PCT(100));
    lv_label_set_long_mode(date_label_, LV_LABEL_LONG_DOT);
    lv_obj_align(date_label_, LV_ALIGN_LEFT_MID, 0, 0);

    // ---------------- 2) 室外天气（右上，右对齐 x=304） ----------------
    lv_obj_t* city_slot = MakeSlot(root_, 140, 4, 164, 22);
    city_label_ = MakeLabel(city_slot, nullptr, kColorSub);
    lv_obj_set_width(city_label_, LV_PCT(100));
    lv_label_set_long_mode(city_label_, LV_LABEL_LONG_DOT);
    lv_obj_set_style_text_align(city_label_, LV_TEXT_ALIGN_RIGHT, LV_PART_MAIN);
    lv_obj_align(city_label_, LV_ALIGN_RIGHT_MID, 0, 0);

    lv_obj_t* icon_slot = MakeSlot(root_, 194, 28, 40, 40);
    weather_icon_ = lv_image_create(icon_slot);
    lv_obj_center(weather_icon_);
    lv_obj_add_flag(weather_icon_, LV_OBJ_FLAG_HIDDEN);

    lv_obj_t* temp_slot = MakeSlot(root_, 238, 26, 66, 52);
    temp_label_ = MakeLabel(temp_slot, &lv_font_montserrat_36, kColorText);
    lv_obj_align(temp_label_, LV_ALIGN_RIGHT_MID, 0, 0);

    lv_obj_t* upd_slot = MakeSlot(root_, 194, 88, 110, 18);
    updated_label_ = MakeLabel(upd_slot, &lv_font_montserrat_14, kColorMuted);
    lv_obj_align(updated_label_, LV_ALIGN_RIGHT_MID, 0, 0);

    // ---------------- 3) 室内温湿度卡片 ----------------
    card_ = lv_obj_create(root_);
    lv_obj_set_pos(card_, 12, 120);
    lv_obj_set_size(card_, 296, 84);
    lv_obj_set_style_radius(card_, 14, LV_PART_MAIN);
    lv_obj_set_style_bg_color(card_, lv_color_hex(kColorCardTop), LV_PART_MAIN);
    lv_obj_set_style_bg_grad_color(card_, lv_color_hex(kColorCard), LV_PART_MAIN);
    lv_obj_set_style_bg_grad_dir(card_, LV_GRAD_DIR_VER, LV_PART_MAIN);
    lv_obj_set_style_bg_opa(card_, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_border_color(card_, lv_color_hex(kColorCardBorder), LV_PART_MAIN);
    lv_obj_set_style_border_width(card_, 1, LV_PART_MAIN);
    lv_obj_set_style_pad_all(card_, 0, LV_PART_MAIN);
    lv_obj_set_scrollbar_mode(card_, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(card_, LV_OBJ_FLAG_SCROLLABLE);

    card_title_ = MakeLabel(card_, nullptr, kColorSub);
    lv_label_set_text(card_title_, "室内 · AHT20");
    lv_obj_set_pos(card_title_, 14, 3);

    // 温度：数值 36px + 单位 16px，单位用 align_to 贴在数值右侧
    indoor_temp_box_ = MakeSlot(card_, 14, 22, 132, 50);
    indoor_temp_ = MakeLabel(indoor_temp_box_, &lv_font_montserrat_36, kColorText);
    lv_label_set_text(indoor_temp_, "--");
    lv_obj_align(indoor_temp_, LV_ALIGN_BOTTOM_LEFT, 0, 0);
    indoor_temp_unit_ = MakeLabel(indoor_temp_box_, nullptr, kColorSub);
    lv_label_set_text(indoor_temp_unit_, "°C");
    lv_obj_align_to(indoor_temp_unit_, indoor_temp_, LV_ALIGN_OUT_RIGHT_BOTTOM, 3, -8);

    // 分隔线
    divider_ = lv_obj_create(card_);
    lv_obj_set_pos(divider_, 148, 28);
    lv_obj_set_size(divider_, 1, 46);
    lv_obj_set_style_radius(divider_, 0, LV_PART_MAIN);
    lv_obj_set_style_border_width(divider_, 0, LV_PART_MAIN);
    lv_obj_set_style_bg_color(divider_, lv_color_hex(kColorCardBorder), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(divider_, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_style_pad_all(divider_, 0, LV_PART_MAIN);

    // 湿度
    indoor_humi_box_ = MakeSlot(card_, 162, 22, 120, 50);
    indoor_humi_ = MakeLabel(indoor_humi_box_, &lv_font_montserrat_36, kColorText);
    lv_label_set_text(indoor_humi_, "--");
    lv_obj_align(indoor_humi_, LV_ALIGN_BOTTOM_LEFT, 0, 0);
    indoor_humi_unit_ = MakeLabel(indoor_humi_box_, nullptr, kColorSub);
    lv_label_set_text(indoor_humi_unit_, "%");
    lv_obj_align_to(indoor_humi_unit_, indoor_humi_, LV_ALIGN_OUT_RIGHT_BOTTOM, 3, -8);

    // ---------------- 4) 底部灯带（圆角胶囊，无文字） ----------------
    // 只用颜色表达灯的状态：开灯 = 暖色光带（亮芯渐变 + 外发光），关灯 = 灰色。
    band_ = lv_obj_create(root_);
    lv_obj_set_pos(band_, 16, 218);
    lv_obj_set_size(band_, 288, 8);
    // 两端全圆角（LV_RADIUS_CIRCLE 会自动取 min(w,h)/2），做出胶囊感
    lv_obj_set_style_radius(band_, LV_RADIUS_CIRCLE, LV_PART_MAIN);
    lv_obj_set_style_border_width(band_, 0, LV_PART_MAIN);
    lv_obj_set_style_pad_all(band_, 0, LV_PART_MAIN);
    lv_obj_set_style_bg_color(band_, lv_color_hex(kColorBandOff), LV_PART_MAIN);
    lv_obj_set_style_bg_opa(band_, LV_OPA_COVER, LV_PART_MAIN);
    lv_obj_set_scrollbar_mode(band_, LV_SCROLLBAR_MODE_OFF);
    lv_obj_remove_flag(band_, LV_OBJ_FLAG_SCROLLABLE);
}

// ---------------------------------------------------------------------------
// 字体
// ---------------------------------------------------------------------------

void St7789HomeDisplay::LoadTextFontFromAssets() {
    auto& assets = Assets::GetInstance();
    if (!assets.partition_valid()) {
        ESP_LOGW(TAG, "Assets partition unavailable; Chinese glyphs may be missing");
        return;
    }
    if (assets.Apply(false)) {
        ESP_LOGI(TAG, "Text font applied from assets partition");
    } else {
        ESP_LOGW(TAG, "Failed to apply assets text font");
    }
}

void St7789HomeDisplay::CheckCjkFont() {
    static bool checked = false;
    if (checked || root_ == nullptr) {
        return;
    }
    const lv_font_t* font = lv_obj_get_style_text_font(root_, LV_PART_MAIN);
    if (font == nullptr) {
        return;
    }
    lv_font_glyph_dsc_t dsc = {};
    // '灯' (U+706F)：只在 common 字符集里，能被解析说明中文字库已生效
    if (lv_font_get_glyph_dsc(font, &dsc, 0x706F, 0)) {
        checked = true;
        ESP_LOGI(TAG, "CJK glyph available: line_height=%d box_w=%d", font->line_height,
                 dsc.box_w);
    }
}

// ---------------------------------------------------------------------------
// 刷新
// ---------------------------------------------------------------------------

void St7789HomeDisplay::RefreshStates() {
    if (!setup_ui_called_ || root_ == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);

    // 通知到期 → 恢复日期
    if (note_active_ && (lv_tick_get() - note_set_at_ms_) >= note_ttl_ms_) {
        EndNote();
    }

    RefreshClock();
    RefreshWeather();
    RefreshIndoor();
    RefreshLamp();
    CheckCjkFont();
}

void St7789HomeDisplay::RefreshClock() {
    if (time_label_ == nullptr || date_label_ == nullptr) {
        return;
    }
    time_t now = time(nullptr);
    struct tm tm_now = {};
    localtime_r(&now, &tm_now);

    char time_buf[8];
    char date_buf[28];
    bool synced = (tm_now.tm_year >= 2025 - 1900);
    if (synced) {
        snprintf(time_buf, sizeof(time_buf), "%02d:%02d", tm_now.tm_hour, tm_now.tm_min);
        snprintf(date_buf, sizeof(date_buf), "%d月%d日 %s", tm_now.tm_mon + 1, tm_now.tm_mday,
                 kWeekdays[tm_now.tm_wday % 7]);
    } else {
        snprintf(time_buf, sizeof(time_buf), "--:--");
        snprintf(date_buf, sizeof(date_buf), "时间未同步");
    }

    if (strcmp(last_time_, time_buf) != 0) {
        snprintf(last_time_, sizeof(last_time_), "%s", time_buf);
        lv_label_set_text(time_label_, time_buf);
        lv_obj_set_style_text_color(
            time_label_, lv_color_hex(synced ? kColorText : kColorAttr), LV_PART_MAIN);
    }

    // 日期位被临时通知占用时，不去覆盖它
    if (!note_active_ && strcmp(last_date_, date_buf) != 0) {
        snprintf(last_date_, sizeof(last_date_), "%s", date_buf);
        lv_label_set_text(date_label_, date_buf);
        lv_obj_set_style_text_color(date_label_, lv_color_hex(synced ? kColorSub : kColorMuted),
                                    LV_PART_MAIN);
    }
}

void St7789HomeDisplay::RefreshWeather() {
    auto& ws = WeatherService::GetInstance();
    WeatherService::Snapshot snap;
    bool has = ws.Get(&snap);

    if (city_label_ != nullptr) {
        char city_buf[40];
        if (has) {
            snprintf(city_buf, sizeof(city_buf), "%s · %s", ws.CityName(),
                     WeatherService::CodeToText(snap.code));
        } else {
            snprintf(city_buf, sizeof(city_buf), "%s", ws.CityName());
        }
        if (strcmp(last_city_, city_buf) != 0) {
            snprintf(last_city_, sizeof(last_city_), "%s", city_buf);
            lv_label_set_text(city_label_, city_buf);
        }
    }

    if (weather_icon_ != nullptr) {
        int key = has ? snap.code : -1;
        if (key != last_icon_code_) {
            last_icon_code_ = key;
            if (has) {
                lv_image_set_src(weather_icon_, WeatherService::CodeToIcon(snap.code));
                lv_obj_remove_flag(weather_icon_, LV_OBJ_FLAG_HIDDEN);
            } else {
                lv_obj_add_flag(weather_icon_, LV_OBJ_FLAG_HIDDEN);
            }
        }
    }

    if (temp_label_ != nullptr) {
        char temp_buf[12];
        if (has) {
            snprintf(temp_buf, sizeof(temp_buf), "%d°",
                     static_cast<int>(lroundf(snap.temperature_c)));
        } else {
            snprintf(temp_buf, sizeof(temp_buf), "--°");
        }
        if (strcmp(last_temp_, temp_buf) != 0) {
            snprintf(last_temp_, sizeof(last_temp_), "%s", temp_buf);
            lv_label_set_text(temp_label_, temp_buf);
            lv_obj_set_style_text_color(temp_label_, lv_color_hex(has ? kColorText : kColorAttr),
                                        LV_PART_MAIN);
        }
    }

    if (updated_label_ != nullptr) {
        char upd_buf[16];
        if (has) {
            struct tm tm_upd = {};
            localtime_r(&snap.fetched_at, &tm_upd);
            snprintf(upd_buf, sizeof(upd_buf), "%02d:%02d 更新", tm_upd.tm_hour, tm_upd.tm_min);
        } else {
            snprintf(upd_buf, sizeof(upd_buf), "无天气数据");
        }
        if (strcmp(last_updated_, upd_buf) != 0) {
            snprintf(last_updated_, sizeof(last_updated_), "%s", upd_buf);
            lv_label_set_text(updated_label_, upd_buf);
        }
    }
}

void St7789HomeDisplay::RefreshIndoor() {
    if (indoor_temp_ == nullptr || indoor_humi_ == nullptr) {
        return;
    }
    float t = 0.0f;
    float h = 0.0f;
    bool ok = temp_humidity_getter_ ? temp_humidity_getter_(&t, &h) : false;

    float t_shown = ok ? t : -999.0f;
    float h_shown = ok ? h : -999.0f;
    if (ok && t_shown == last_indoor_t_ && h_shown == last_indoor_h_) {
        return;
    }
    last_indoor_t_ = t_shown;
    last_indoor_h_ = h_shown;

    char buf[12];
    if (ok) {
        snprintf(buf, sizeof(buf), "%.1f", static_cast<double>(t));
    } else {
        snprintf(buf, sizeof(buf), "--");
    }
    lv_label_set_text(indoor_temp_, buf);
    lv_obj_align(indoor_temp_, LV_ALIGN_BOTTOM_LEFT, 0, 0);
    lv_obj_align_to(indoor_temp_unit_, indoor_temp_, LV_ALIGN_OUT_RIGHT_BOTTOM, 3, -8);

    if (ok) {
        snprintf(buf, sizeof(buf), "%d", static_cast<int>(lroundf(h)));
    } else {
        snprintf(buf, sizeof(buf), "--");
    }
    lv_label_set_text(indoor_humi_, buf);
    lv_obj_align(indoor_humi_, LV_ALIGN_BOTTOM_LEFT, 0, 0);
    lv_obj_align_to(indoor_humi_unit_, indoor_humi_, LV_ALIGN_OUT_RIGHT_BOTTOM, 3, -8);

    lv_obj_set_style_text_color(indoor_temp_, lv_color_hex(ok ? kColorText : kColorAttr),
                                LV_PART_MAIN);
    lv_obj_set_style_text_color(indoor_humi_, lv_color_hex(ok ? kColorText : kColorAttr),
                                LV_PART_MAIN);
}

void St7789HomeDisplay::RefreshLamp() {
    if (band_ == nullptr) {
        return;
    }
    bool on = lamp_state_getter_ ? lamp_state_getter_() : false;
    if (lamp_valid_ && on == lamp_on_) {
        return;
    }
    lamp_valid_ = true;
    lamp_on_ = on;

    if (on) {
        // 竖直渐变：上沿最亮、往下逐渐变深，像一根被点亮的灯管（正面看亮度衰减）；
        // 外加同色柔和光晕，让光"溢"到周围背景上。
        lv_obj_set_style_bg_color(band_, lv_color_hex(kColorBandOnCore), LV_PART_MAIN);
        lv_obj_set_style_bg_grad_color(band_, lv_color_hex(kColorBandOnTail), LV_PART_MAIN);
        lv_obj_set_style_bg_grad_dir(band_, LV_GRAD_DIR_VER, LV_PART_MAIN);
        lv_obj_set_style_shadow_color(band_, lv_color_hex(kColorBandOnGlow), LV_PART_MAIN);
        lv_obj_set_style_shadow_width(band_, 26, LV_PART_MAIN);
        lv_obj_set_style_shadow_spread(band_, 1, LV_PART_MAIN);
        lv_obj_set_style_shadow_opa(band_, LV_OPA_80, LV_PART_MAIN);
        lv_obj_set_style_shadow_ofs_y(band_, 3, LV_PART_MAIN);
    } else {
        // 熄灭：低饱和灰，无渐变、无发光
        lv_obj_set_style_bg_color(band_, lv_color_hex(kColorBandOff), LV_PART_MAIN);
        lv_obj_set_style_bg_grad_dir(band_, LV_GRAD_DIR_NONE, LV_PART_MAIN);
        lv_obj_set_style_shadow_opa(band_, LV_OPA_TRANSP, LV_PART_MAIN);
        lv_obj_set_style_shadow_width(band_, 0, LV_PART_MAIN);
    }
}

// ---------------------------------------------------------------------------
// 通知（占用日期位，带 TTL）
// ---------------------------------------------------------------------------

void St7789HomeDisplay::ShowNote(const char* text, uint32_t ttl_ms) {
    if (date_label_ == nullptr || text == nullptr) {
        return;
    }
    if (ttl_ms < kMinMessageTtlMs) {
        ttl_ms = kMinMessageTtlMs;
    } else if (ttl_ms > kMaxMessageTtlMs) {
        ttl_ms = kMaxMessageTtlMs;
    }
    snprintf(note_text_, sizeof(note_text_), "%s", text);
    note_ttl_ms_ = ttl_ms;
    note_set_at_ms_ = lv_tick_get();
    note_active_ = true;
    lv_label_set_text(date_label_, note_text_);
    lv_obj_set_style_text_color(date_label_, lv_color_hex(kColorText), LV_PART_MAIN);
    // 通知文本变了，强制下次刷新重写日期
    last_date_[0] = '\0';
}

void St7789HomeDisplay::EndNote() {
    note_active_ = false;
    note_text_[0] = '\0';
    last_date_[0] = '\0';  // 让 RefreshClock 重新写入日期
    ESP_LOGI(TAG, "notification expired, restored date line");
}

// ---------------------------------------------------------------------------
// Display 覆盖
// ---------------------------------------------------------------------------

void St7789HomeDisplay::ApplyDarkTheme() {
    auto& theme_manager = LvglThemeManager::GetInstance();
    Theme* dark_theme = theme_manager.GetTheme("dark");
    if (dark_theme != nullptr) {
        SetTheme(dark_theme);
    }
}

void St7789HomeDisplay::SetStatus(const char* status) {
    if (status == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);
    ESP_LOGI(TAG, "status: %s", status);
    if (IsStateEcho(status)) {
        return;  // 底部语音槽已经在显示同一状态
    }
    ShowNote(status, kDefaultMessageTtlMs);
}

void St7789HomeDisplay::ShowNotification(const char* notification, int duration_ms) {
    if (notification == nullptr) {
        return;
    }
    DisplayLockGuard lock(this);
    uint32_t ttl = (duration_ms > 0) ? static_cast<uint32_t>(duration_ms) : kDefaultMessageTtlMs;
    ShowNote(notification, ttl);
    ESP_LOGI(TAG, "notification: %s", notification);
}

void St7789HomeDisplay::SetChatMessage(const char* role, const char* content) {
    // 首页不显示对话内容（用户明确要求：不要显示"我说了什么/它说了什么"）。
    // 只保留串口日志，便于排查；LCD 上不创建任何字幕控件。
    if (role != nullptr && content != nullptr) {
        ESP_LOGI(TAG, "chat[%s]: %s", role, content);
    }
}

void St7789HomeDisplay::SetEmotion(const char* emotion) {
    // 首页没有表情层
    (void)emotion;
}

void St7789HomeDisplay::UpdateStatusBar(bool update_all) {
    // 不调用基类实现：基类会向状态标签写 "HH:MM" 时钟，
    // 而本类自己按真实时间渲染，避免出现两份时间或未同步时的假时钟。
    (void)update_all;
    RefreshStates();
}

void St7789HomeDisplay::RefreshTimerCallback(lv_timer_t* timer) {
    auto* self = static_cast<St7789HomeDisplay*>(lv_timer_get_user_data(timer));
    if (self != nullptr) {
        self->RefreshStates();
    }
}
