#ifndef WEATHER_ICONS_H
#define WEATHER_ICONS_H

#include <lvgl.h>

/**
 * 天气图标资源（40x40，ARGB8888，自带 alpha）。
 * 由 weather_icons.py 生成，供首页 UI 按 WMO 天气代码切换。
 */
#ifdef __cplusplus
extern "C" {
#endif

extern const lv_image_dsc_t weather_icon_sunny;
extern const lv_image_dsc_t weather_icon_partly;
extern const lv_image_dsc_t weather_icon_cloudy;
extern const lv_image_dsc_t weather_icon_fog;
extern const lv_image_dsc_t weather_icon_rain;
extern const lv_image_dsc_t weather_icon_snow;
extern const lv_image_dsc_t weather_icon_thunder;
extern const lv_image_dsc_t weather_icon_unknown;

#ifdef __cplusplus
}
#endif

#endif  // WEATHER_ICONS_H
