#ifndef HOME_WEATHER_H
#define HOME_WEATHER_H

#include <lvgl.h>

#include <ctime>

/**
 * Open-Meteo 当前天气（独立任务拉取，绝不阻塞 LVGL）。
 *
 * 设计要点：
 *  - 只在 Wi-Fi 已连接时请求；每 15 分钟一次（Open-Meteo 的 current 基于
 *    15 分钟粒度模型数据），失败后退避 60 秒重试。
 *  - 失败或断网时保留上一次成功数据，不改写为 0；从未成功则 valid=false，
 *    UI 显示"无天气数据"，不伪造天气。
 *  - 数据经互斥锁发布，UI 侧只做一次结构体拷贝。
 *  - 署名：Open-Meteo 数据为 CC-BY 4.0，UI 固定显示 "Open-Meteo"。
 */
class WeatherService {
public:
    struct Snapshot {
        bool valid = false;
        int code = -1;              // WMO weather code
        float temperature_c = 0.0f; // 2m 气温
        bool is_day = true;
        time_t fetched_at = 0;      // 成功获取的本机时间
    };

    static WeatherService& GetInstance();

    /** 启动拉取任务。city 仅用于 UI 显示；lat/lon 由用户明确配置。 */
    void Start(const char* city, double latitude, double longitude);

    /** 线程安全拷贝当前快照。 */
    bool Get(Snapshot* out) const;

    /** UI 显示用城市名（未配置时为"城市待配置"）。 */
    const char* CityName() const { return city_; }

    /** 是否已配置经纬度。 */
    bool Configured() const { return configured_; }

    /** WMO 天气代码 → 简短中文。 */
    static const char* CodeToText(int code);

    /** WMO 天气代码 → 图标资源。 */
    static const lv_image_dsc_t* CodeToIcon(int code);

private:
    WeatherService() = default;
    WeatherService(const WeatherService&) = delete;
    WeatherService& operator=(const WeatherService&) = delete;

    static void TaskEntry(void* arg);
    void RunLoop();
    bool FetchOnce(Snapshot* out);

    char city_[24] = "城市待配置";
    double latitude_ = 0.0;
    double longitude_ = 0.0;
    bool configured_ = false;
    bool started_ = false;
    void* mutex_ = nullptr;
    Snapshot cache_;
};

#endif  // HOME_WEATHER_H
