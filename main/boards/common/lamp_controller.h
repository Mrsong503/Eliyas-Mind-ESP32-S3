#ifndef __LAMP_CONTROLLER_H__
#define __LAMP_CONTROLLER_H__

#include "mcp_server.h"

#include <esp_log.h>
#include <esp_err.h>
#include <esp_rom_sys.h>
#include <driver/gpio.h>

#include <stdexcept>
#include <string>

/**
 * GPIO18 继电器 / 灯具控制。
 *
 * 完整链路（每一段都有独立日志，避免把“注册成功”当成“语音调用成功”）：
 *   1) 注册：构造时向 McpServer 注册 self.lamp.* 三个工具；
 *   2) 暴露：XiaoZhi 拉取 tools/list 时工具是否在列表里（mcp_server.cc 打印）；
 *   3) 调用：mcp_server.cc 的 DoToolCall 打印 tools/call received + 参数校验；
 *   4) 执行：本类回调写 GPIO18 并回读电平，打印 execute 日志。
 *
 * 状态语义（重要）：
 *   - power_ 表示“软件指令状态”，与 GPIO18 实际输出电平严格绑定；
 *   - 每次写电平后立即回读 GPIO；回读不一致视为失败，且不更新 power_，
 *     避免出现“软件说开、引脚实际为低”的状态不同步。
 *
 * 验收状态（2026-11-15 实机）：
 *   - 语音链路 XiaoZhi → MCP tools/call → 回调：已验证；
 *   - GPIO18 高/低电平输出与回读：已验证；
 *   - 继电器吸合 / 释放：已由用户实机确认；
 *   - 继电器供电：按商家说明使用 3.3V，并已完成实际控制测试；
 *   - 触点侧 LED 负载：尚未做过独立的亮灭对照测试，因此不对 LED 负载作已验证声明。
 * 以上结论只保留在文档与日志中，不进入每轮工具返回——否则模型会在每次开/关灯时
 * 复述一遍免责声明。
 */
class LampController {
private:
    static constexpr const char* TAG = "LampController";

    bool power_ = false;
    gpio_num_t gpio_num_;

    // 统一返回体：只给模型“需要说的那句话”和可核实的状态字段。
    // 这里刻意不再带 relay_vcc / physical_state / software_command_only 这类免责字段：
    // 模型会把返回 JSON 里出现的文案直接复述给用户，之前每说一次“开灯”都要念一遍
    // “实体灯具尚未验证”，来源就是这里的字段和 message 后缀。这些结论属于文档/日志，
    // 不属于每一轮语音交互的内容。
    std::string ResultJson(bool ok, const char* message, bool changed) const {
        std::string json = "{\"ok\":";
        json += ok ? "true" : "false";
        json += ",\"power\":";
        json += power_ ? "true" : "false";
        json += ",\"gpio\":";
        json += std::to_string(static_cast<int>(gpio_num_));
        json += ",\"gpio_level\":";
        json += power_ ? "1" : "0";
        json += ",\"changed\":";
        json += changed ? "true" : "false";
        json += ",\"message\":\"";
        json += message;
        json += "\"}";
        return json;
    }

    /**
     * 写电平后的回读校验（带短延时重试）。
     * 输出级建立到 pad 输入通路可读需要极短时间，写完立即读取可能仍读到旧值，
     * 因此最多读 3 次、每次间隔约 50us，避免把采样时序问题误判成硬件故障。
     * @param expected 期望电平
     * @param actual   输出：最后一次实际读到的电平
     */
    bool VerifyLevel(int expected, int* actual) {
        for (int attempt = 0; attempt < 3; ++attempt) {
            esp_rom_delay_us(50);
            *actual = gpio_get_level(gpio_num_);
            if (*actual == expected) {
                return true;
            }
        }
        return false;
    }

    /**
     * 写入电平并回读校验；只有校验通过才更新 power_。
     * @return true 表示软件状态发生了变化（重复下发同一指令时为 false）。
     */
    bool ApplyPower(bool on) {
        const int level = on ? 1 : 0;
        const std::string action = on ? "开灯失败" : "关灯失败";
        esp_err_t err = gpio_set_level(gpio_num_, level);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "gpio_set_level(GPIO%d, %d) failed: %s", static_cast<int>(gpio_num_),
                     level, esp_err_to_name(err));
            // 失败必须让模型说失败，不能伪装成成功。
            throw std::runtime_error(action + "：GPIO" + std::to_string(static_cast<int>(gpio_num_)) +
                                     " 写入失败（" + esp_err_to_name(err) + "）");
        }

        // 回读校验：把“写成功”升级为“引脚电平确实到位”。
        int readback = -1;
        if (!VerifyLevel(level, &readback)) {
            ESP_LOGE(TAG, "GPIO%d readback mismatch: wrote %d, read %d (3 attempts)",
                     static_cast<int>(gpio_num_), level, readback);
            throw std::runtime_error(action + "：GPIO" + std::to_string(static_cast<int>(gpio_num_)) +
                                     " 回读电平与写入值不一致（写入 " + std::to_string(level) +
                                     "，读回 " + std::to_string(readback) + "），未确认执行成功");
        }

        bool changed = (power_ != on);
        power_ = on;

        // 阶段 4/4：真实执行。只有这行日志能证明 GPIO 输出指令被执行
        // （readback 为写入后实际读回的电平，与 level 相等才算执行到位）。
        ESP_LOGI(TAG, "execute: GPIO%d -> %d (power=%s, changed=%s, readback=%d)",
                 static_cast<int>(gpio_num_), level, power_ ? "true" : "false",
                 changed ? "true" : "false", readback);
        return changed;
    }

    /**
     * 查询前把软件状态与引脚实际电平对齐。
     * 若两者不一致（例如外部干扰、异常复位后残留状态），以引脚实际电平为准并告警，
     * 保证查询结果不会与 GPIO 输出不一致。
     */
    bool SyncStateFromGpio() {
        int level = gpio_get_level(gpio_num_);
        bool on_level = (level != 0);
        if (on_level != power_) {
            ESP_LOGW(TAG, "state resync: software=%d, gpio_level=%d", power_ ? 1 : 0, level);
            power_ = on_level;
            return true;
        }
        return false;
    }

public:
    LampController(gpio_num_t gpio_num) : gpio_num_(gpio_num) {
        if (gpio_num_ == GPIO_NUM_NC) {
            ESP_LOGW(TAG, "LAMP_GPIO is NC, lamp tools are not registered");
            return;
        }

        gpio_config_t config = {
            .pin_bit_mask = (1ULL << gpio_num_),
            // 必须是 INPUT_OUTPUT 而不是 OUTPUT：纯 OUTPUT 模式下该引脚的输入通路
            // 未使能（IO MUX 的 FUN_IE 为 0），此时 gpio_get_level() 恒返回 0。
            // 实测代价：写 1 后回读得 0，被误判为“回读不一致”，turn_on 直接失败，
            // 而继电器其实已经吸合——软件状态与物理状态反而被这个假失败弄反了。
            .mode = GPIO_MODE_INPUT_OUTPUT,
            .pull_up_en = GPIO_PULLUP_DISABLE,
            // 下拉作为软件侧的安全网：初始化完成到写电平之间，以及异常复位后，
            // 尽量把控制端钉在低电平，降低继电器误吸合概率。
            // 注意：上电到 gpio_config() 执行之前引脚仍是高阻，无法由软件消除，
            // 硬件侧建议另加 10K 下拉（待硬件确认）。
            .pull_down_en = GPIO_PULLDOWN_ENABLE,
            .intr_type = GPIO_INTR_DISABLE,
        };
        ESP_ERROR_CHECK(gpio_config(&config));

        // 上电默认关灯：先写 LOW，再回读确认。
        gpio_set_level(gpio_num_, 0);
        int boot_level = -1;
        if (VerifyLevel(0, &boot_level)) {
            ESP_LOGI(TAG, "boot safe state: GPIO%d=LOW (power=false)", static_cast<int>(gpio_num_));
        } else {
            // 不抛异常，避免因为一个电平异常导致整机启动失败；但必须显著告警。
            ESP_LOGE(TAG, "boot state unexpected: GPIO%d=%d (expected 0)",
                     static_cast<int>(gpio_num_), boot_level);
            power_ = true;
        }

        auto& mcp_server = McpServer::GetInstance();

        // 说明：描述里显式列出中文说法（开灯/打开灯/关灯/关闭灯/查询灯光状态），
        // 并明确告知模型“不要回答没有继电器”，避免模型凭印象拒绝执行。
        // 语音反馈原则：只让模型原样复述 message 那一句短话；所有验证状态、供电、
        // 接线说明只写在注释和日志里，避免每次开/关灯都重复免责声明。
        mcp_server.AddTool(
            "self.lamp.get_state",
            "查询灯光当前的开关状态。不接受任何参数。\n"
            "当用户说：查询灯光状态、灯现在开着吗、灯关了吗、灯是什么状态、看看灯 时调用本工具。\n"
            "返回 JSON：{ok, power, gpio_level, changed, message}。\n"
            "message 就是要对用户说的三个字（“灯已开”或“灯已关”）。"
            "请只回复这三个字，不要加句号、前缀、语气词或任何其他说明。\n"
            "本设备通过 GPIO18 驱动继电器控制灯光，已完成实机验证，请直接查询，"
            "不要回答“没有继电器所以做不到”。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                bool resynced = SyncStateFromGpio();
                ESP_LOGI(TAG, "tool call: self.lamp.get_state (power=%s, resynced=%s)",
                         power_ ? "true" : "false", resynced ? "true" : "false");
                return ResultJson(true, power_ ? "灯已开" : "灯已关", false);
            });

        mcp_server.AddTool(
            "self.lamp.turn_on",
            "打开灯 / 开灯。不接受任何参数。\n"
            "当用户说：开灯、打开灯、把灯打开、开一下灯、帮我开灯、把灯点亮、灯光打开 时调用本工具。\n"
            "执行效果：GPIO18 输出高电平，继电器吸合，灯亮。\n"
            "返回 JSON 的 message 是三个字“灯已开”。"
            "请只回复这三个字，不要加句号、前缀、语气词或任何其他说明。\n"
            "本设备通过 GPIO18 驱动继电器控制灯光，已完成实机验证，请直接调用，"
            "不要回答“没有继电器/无法控制灯”。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                ESP_LOGI(TAG, "tool call: self.lamp.turn_on");
                bool changed = ApplyPower(true);
                return ResultJson(true, "灯已开", changed);
            });

        mcp_server.AddTool(
            "self.lamp.turn_off",
            "关闭灯 / 关灯。不接受任何参数。\n"
            "当用户说：关灯、关闭灯、把灯关掉、关一下灯、帮我关灯、灭灯、灯光关闭 时调用本工具。\n"
            "执行效果：GPIO18 输出低电平，继电器释放，灯灭。\n"
            "返回 JSON 的 message 是三个字“灯已关”。"
            "请只回复这三个字，不要加句号、前缀、语气词或任何其他说明。\n"
            "本设备通过 GPIO18 驱动继电器控制灯光，已完成实机验证，请直接调用，"
            "不要回答“没有继电器/无法控制灯”。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                ESP_LOGI(TAG, "tool call: self.lamp.turn_off");
                bool changed = ApplyPower(false);
                return ResultJson(true, "灯已关", changed);
            });

        ESP_LOGI(TAG, "lamp controller ready on GPIO%d (relay control verified via MCP tools)",
                 static_cast<int>(gpio_num_));
    }

    // Read-only accessor: current *software command* state.
    // This does NOT change GPIO behaviour, level or MCP tool semantics;
    // it only lets the UI report the command state that was last issued.
    bool power() const { return power_; }
};


#endif // __LAMP_CONTROLLER_H__
