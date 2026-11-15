#include "home_weather.h"

#include <cJSON.h>
#include <esp_crt_bundle.h>
#include <esp_http_client.h>
#include <esp_timer.h>
#include <esp_wifi.h>
#include <esp_log.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>

#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>

#include "weather_icons.h"
#include "wifi_manager.h"

#define TAG "HomeWeather"

namespace {
constexpr uint32_t kFetchIntervalSec = 15 * 60;  // 正常刷新周期：15 分钟
// 说明：Open-Meteo 的 current 上游数据本身每 15 分钟才更新一次，
// 更高频只会重复下载同一份数据并消耗免费额度（10000 次/天）。
constexpr uint32_t kRetryIntervalSec = 30;       // 失败退避
constexpr int kHttpTimeoutMs = 15000;  // 冷启动时 DNS + TLS 握手可能超过 8s
constexpr size_t kMaxBodyBytes = 4096;
constexpr uint32_t kTaskStackBytes = 6144;
}  // namespace

WeatherService& WeatherService::GetInstance() {
    static WeatherService instance;
    return instance;
}

void WeatherService::Start(const char* city, double latitude, double longitude) {
    if (started_) {
        return;
    }
    if (city != nullptr && city[0] != '\0') {
        snprintf(city_, sizeof(city_), "%s", city);
    }
    latitude_ = latitude;
    longitude_ = longitude;
    configured_ = (std::fabs(latitude_) > 0.0001 || std::fabs(longitude_) > 0.0001);

    if (mutex_ == nullptr) {
        mutex_ = static_cast<void*>(xSemaphoreCreateMutex());
        if (mutex_ == nullptr) {
            ESP_LOGE(TAG, "failed to create mutex, weather disabled");
            return;
        }
    }

    if (!configured_) {
        ESP_LOGW(TAG, "weather location not configured, UI will show 城市待配置");
        started_ = true;
        return;
    }

    BaseType_t ok = xTaskCreate(TaskEntry, "weather", kTaskStackBytes, this, 2, nullptr);
    if (ok != pdPASS) {
        ESP_LOGE(TAG, "failed to create weather task");
        return;
    }
    started_ = true;
    ESP_LOGI(TAG, "weather task started: %s (%.4f, %.4f)", city_, latitude_, longitude_);
}

void WeatherService::TaskEntry(void* arg) {
    static_cast<WeatherService*>(arg)->RunLoop();
    vTaskDelete(nullptr);
}

void WeatherService::RunLoop() {
    // 先等 Wi-Fi 就绪，避免开机瞬间的无效请求
    while (!WifiManager::GetInstance().IsConnected()) {
        vTaskDelay(pdMS_TO_TICKS(2000));
    }
    // 错峰：开机时 MQTT/OTA 正在抢占 TLS 与射频，先把首次请求推迟 8 秒，
    // 否则冷启动的 DNS + 握手很容易超过超时时间（实测首个请求即失败）。
    vTaskDelay(pdMS_TO_TICKS(8000));

    while (true) {
        Snapshot fresh;
        int64_t started_ms = esp_timer_get_time() / 1000;
        bool ok = FetchOnce(&fresh);
        uint32_t wait_sec = kFetchIntervalSec;
        if (ok) {
            if (mutex_ != nullptr) {
                xSemaphoreTake(static_cast<SemaphoreHandle_t>(mutex_), portMAX_DELAY);
                cache_ = fresh;
                xSemaphoreGive(static_cast<SemaphoreHandle_t>(mutex_));
            }
            ESP_LOGI(TAG, "weather updated: %.1f°C code=%d is_day=%d", fresh.temperature_c,
                     fresh.code, fresh.is_day ? 1 : 0);
        } else {
            // 失败不动 cache_：保留上一次成功数据，由 UI 判断新鲜度
            wait_sec = kRetryIntervalSec;
            ESP_LOGW(TAG, "weather fetch failed, keep last good data, retry in %us", wait_sec);
        }
        // 减去本次请求耗时，保持"每 10 秒一次"的实际节奏（至少留 1 秒）
        int64_t elapsed_ms = esp_timer_get_time() / 1000 - started_ms;
        int64_t remain_ms = static_cast<int64_t>(wait_sec) * 1000 - elapsed_ms;
        if (remain_ms < 1000) {
            remain_ms = 1000;
        }
        vTaskDelay(pdMS_TO_TICKS(remain_ms));
    }
}

bool WeatherService::FetchOnce(Snapshot* out) {
    if (out == nullptr) {
        return false;
    }
    auto& wifi = WifiManager::GetInstance();
    if (!wifi.IsConnected()) {
        return false;
    }

    char url[256];
    snprintf(url, sizeof(url),
             "https://api.open-meteo.com/v1/forecast?latitude=%.4f&longitude=%.4f"
             "&current=temperature_2m,weather_code,is_day&timezone=auto&forecast_days=1",
             latitude_, longitude_);

    esp_http_client_config_t config = {};
    config.url = url;
    config.timeout_ms = kHttpTimeoutMs;
    config.crt_bundle_attach = esp_crt_bundle_attach;
    config.buffer_size = 1024;
    config.buffer_size_tx = 1024;

    esp_http_client_handle_t client = esp_http_client_init(&config);
    if (client == nullptr) {
        ESP_LOGE(TAG, "http client init failed");
        return false;
    }

    // 系统空闲时把 Wi-Fi 设成 LOW_POWER(MAX_MODEM)，TLS 握手（多次往返）极易被
    // 省电窗口拖到超时（实测反复 ESP_ERR_HTTP_CONNECT）。这里在请求期间临时关闭
    // 省电，结束后恢复原设置；只影响这 1 秒左右，不影响常态功耗。
    wifi_ps_type_t prev_ps = WIFI_PS_MIN_MODEM;
    esp_wifi_get_ps(&prev_ps);
    if (prev_ps != WIFI_PS_NONE) {
        esp_wifi_set_ps(WIFI_PS_NONE);
    }
    esp_http_client_set_header(client, "User-Agent", "Eliya-Mind/1.0 (ESP32-S3)");
    esp_http_client_set_header(client, "Accept", "application/json");

    bool ok = false;
    std::string body;
    do {
        esp_err_t err = esp_http_client_open(client, 0);
        if (err != ESP_OK) {
            ESP_LOGW(TAG, "connect failed: %s", esp_err_to_name(err));
            break;
        }
        if (esp_http_client_fetch_headers(client) < 0) {
            ESP_LOGW(TAG, "fetch headers failed");
            break;
        }
        int status = esp_http_client_get_status_code(client);
        if (status != 200) {
            // 429 = 速率/额度超限：交给外层 30 秒退避，避免被 Open-Meteo 封禁
            ESP_LOGW(TAG, "http status %d%s", status, status == 429 ? " (rate limited)" : "");
            break;
        }
        char buf[512];
        while (true) {
            int n = esp_http_client_read(client, buf, sizeof(buf));
            if (n <= 0) {
                break;
            }
            if (body.size() + static_cast<size_t>(n) > kMaxBodyBytes) {
                ESP_LOGW(TAG, "response too large, abort");
                break;
            }
            body.append(buf, static_cast<size_t>(n));
        }
        ok = true;
    } while (false);

    esp_http_client_close(client);
    esp_http_client_cleanup(client);
    if (prev_ps != WIFI_PS_NONE) {
        esp_wifi_set_ps(prev_ps);
    }

    if (!ok || body.empty()) {
        return false;
    }

    cJSON* root = cJSON_Parse(body.c_str());
    if (root == nullptr) {
        ESP_LOGW(TAG, "json parse failed (%u bytes)", static_cast<unsigned>(body.size()));
        return false;
    }

    bool parsed = false;
    cJSON* current = cJSON_GetObjectItem(root, "current");
    if (cJSON_IsObject(current)) {
        cJSON* temp = cJSON_GetObjectItem(current, "temperature_2m");
        cJSON* code = cJSON_GetObjectItem(current, "weather_code");
        cJSON* is_day = cJSON_GetObjectItem(current, "is_day");
        if (cJSON_IsNumber(temp) && cJSON_IsNumber(code)) {
            out->temperature_c = static_cast<float>(temp->valuedouble);
            out->code = code->valueint;
            out->is_day = cJSON_IsNumber(is_day) ? (is_day->valueint != 0) : true;
            out->fetched_at = time(nullptr);
            out->valid = true;
            parsed = true;
        }
    }
    cJSON_Delete(root);

    if (!parsed) {
        ESP_LOGW(TAG, "json missing current fields");
    }
    return parsed;
}

bool WeatherService::Get(Snapshot* out) const {
    if (out == nullptr) {
        return false;
    }
    if (mutex_ == nullptr) {
        *out = Snapshot();
        return false;
    }
    xSemaphoreTake(static_cast<SemaphoreHandle_t>(mutex_), portMAX_DELAY);
    *out = cache_;
    xSemaphoreGive(static_cast<SemaphoreHandle_t>(mutex_));
    return out->valid;
}

const char* WeatherService::CodeToText(int code) {
    switch (code) {
        case 0:
            return "晴";
        case 1:
            return "晴间多云";
        case 2:
            return "多云";
        case 3:
            return "阴";
        case 45:
            return "雾";
        case 48:
            return "雾凇";
        case 51:
            return "小毛雨";
        case 53:
            return "毛毛雨";
        case 55:
            return "密毛雨";
        case 56:
        case 57:
            return "冻毛雨";
        case 61:
            return "小雨";
        case 63:
            return "中雨";
        case 65:
            return "大雨";
        case 66:
        case 67:
            return "冻雨";
        case 71:
            return "小雪";
        case 73:
            return "中雪";
        case 75:
            return "大雪";
        case 77:
            return "米雪";
        case 80:
            return "阵雨";
        case 81:
            return "强阵雨";
        case 82:
            return "暴阵雨";
        case 85:
        case 86:
            return "阵雪";
        case 95:
            return "雷阵雨";
        case 96:
        case 97:
        case 99:
            return "雷暴";
        default:
            return "未知";
    }
}

const lv_image_dsc_t* WeatherService::CodeToIcon(int code) {
    switch (code) {
        case 0:
            return &weather_icon_sunny;
        case 1:
            return &weather_icon_partly;
        case 2:
            return &weather_icon_partly;
        case 3:
            return &weather_icon_cloudy;
        case 45:
        case 48:
            return &weather_icon_fog;
        case 51:
        case 53:
        case 55:
        case 56:
        case 57:
        case 61:
        case 63:
        case 65:
        case 66:
        case 67:
        case 80:
        case 81:
        case 82:
            return &weather_icon_rain;
        case 71:
        case 73:
        case 75:
        case 77:
        case 85:
        case 86:
            return &weather_icon_snow;
        case 95:
        case 96:
        case 97:
        case 99:
            return &weather_icon_thunder;
        default:
            return &weather_icon_unknown;
    }
}
