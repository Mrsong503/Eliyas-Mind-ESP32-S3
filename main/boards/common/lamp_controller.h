#ifndef __LAMP_CONTROLLER_H__
#define __LAMP_CONTROLLER_H__

#include "mcp_server.h"

#include <esp_log.h>
#include <esp_err.h>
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
 *     避免出现“软件说开、引脚实际为低”的状态不同步；
 *   - 本类不假设继电器模块的 VCC 供电电压（3.3V / 5V 均未核实），
 *     也不假设触点侧负载已接线，因此任何返回值都只代表“已写入 GPIO 的指令”，
 *     不代表物理灯具已验证点亮或熄灭。
 */
class LampController {
private:
    static constexpr const char* TAG = "LampController";

    bool power_ = false;
    gpio_num_t gpio_num_;

    // 统一返回体：明确区分“软件指令状态”和“物理状态（未验证）”。
    std::string ResultJson(bool ok, const char* action, bool changed) const {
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
        json += ",\"relay_vcc\":\"unverified\"";
        json += ",\"physical_state\":\"unverified\"";
        json += ",\"status\":\"software_command_only\"";
        json += ",\"message\":\"";
        json += action;
        json += "（软件指令已写入 GPIO";
        json += std::to_string(static_cast<int>(gpio_num_));
        json += "；继电器模块 VCC 供电电压与触点侧负载接线尚未核实，"
                "物理灯状态未验证。）\"}";
        return json;
    }

    /**
     * 写入电平并回读校验；只有校验通过才更新 power_。
     * @return true 表示软件状态发生了变化（重复下发同一指令时为 false）。
     */
    bool ApplyPower(bool on) {
        const int level = on ? 1 : 0;
        esp_err_t err = gpio_set_level(gpio_num_, level);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "gpio_set_level(GPIO%d, %d) failed: %s", static_cast<int>(gpio_num_),
                     level, esp_err_to_name(err));
            throw std::runtime_error(std::string("GPIO write failed: ") + esp_err_to_name(err));
        }

        // 回读校验：把“写成功”升级为“引脚电平确实到位”。
        int readback = gpio_get_level(gpio_num_);
        if (readback != level) {
            ESP_LOGE(TAG, "GPIO%d readback mismatch: wrote %d, read %d",
                     static_cast<int>(gpio_num_), level, readback);
            throw std::runtime_error("GPIO readback mismatch");
        }

        bool changed = (power_ != on);
        power_ = on;

        // 阶段 4/4：真实执行。只有这行日志能证明 GPIO 输出指令被执行。
        ESP_LOGI(TAG, "execute: GPIO%d -> %d (power=%s, changed=%s)",
                 static_cast<int>(gpio_num_), level, power_ ? "true" : "false",
                 changed ? "true" : "false");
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
            .mode = GPIO_MODE_OUTPUT,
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
        int boot_level = gpio_get_level(gpio_num_);
        if (boot_level == 0) {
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
        // 同时要求模型不要把“软件指令”说成“物理灯已经亮/灭”。
        mcp_server.AddTool(
            "self.lamp.get_state",
            "查询灯光当前的开关状态（软件指令状态）。不接受任何参数。\n"
            "当用户说：查询灯光状态、灯现在开着吗、灯关了吗、灯是什么状态、看看灯 时调用本工具。\n"
            "返回 JSON：{power: true/false, gpio_level: 1/0}。"
            "power=true 表示最近一次下发给 GPIO18 的指令是“开”。\n"
            "注意：本设备具备 GPIO18 灯光控制输出，已注册开灯/关灯工具，请直接查询，"
            "不要回答“没有继电器所以做不到”。"
            "继电器模块控制端已接到 GPIO18，但模块 VCC 供电电压与触点侧负载接线尚未核实，"
            "因此只能确认软件指令状态，不能声称物理灯具已经点亮或熄灭。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                bool resynced = SyncStateFromGpio();
                ESP_LOGI(TAG, "tool call: self.lamp.get_state (power=%s, resynced=%s)",
                         power_ ? "true" : "false", resynced ? "true" : "false");
                return ResultJson(true, resynced ? "查询完成（已按 GPIO 实际电平校正软件状态）"
                                                 : "查询完成",
                                  false);
            });

        mcp_server.AddTool(
            "self.lamp.turn_on",
            "打开灯 / 开灯。不接受任何参数。\n"
            "当用户说：开灯、打开灯、把灯打开、开一下灯、帮我开灯、把灯点亮、灯光打开 时调用本工具。\n"
            "执行效果：GPIO18 输出高电平（软件指令）。\n"
            "注意：本设备具备 GPIO18 灯光控制能力，请直接调用本工具，不要回答“没有继电器/无法控制灯”。"
            "继电器模块控制端已接到 GPIO18，但模块 VCC 供电电压与触点侧负载接线尚未核实，"
            "调用后请说明“开灯指令已写入 GPIO18，物理灯具状态尚未验证”，"
            "不要声称灯已经实际点亮。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                ESP_LOGI(TAG, "tool call: self.lamp.turn_on");
                bool changed = ApplyPower(true);
                return ResultJson(true,
                                  changed ? "开灯指令已执行" : "灯已处于开启状态（重复指令，已确认电平）",
                                  changed);
            });

        mcp_server.AddTool(
            "self.lamp.turn_off",
            "关闭灯 / 关灯。不接受任何参数。\n"
            "当用户说：关灯、关闭灯、把灯关掉、关一下灯、帮我关灯、灭灯、灯光关闭 时调用本工具。\n"
            "执行效果：GPIO18 输出低电平（软件指令）。\n"
            "注意：本设备具备 GPIO18 灯光控制能力，请直接调用本工具，不要回答“没有继电器/无法控制灯”。"
            "继电器模块控制端已接到 GPIO18，但模块 VCC 供电电压与触点侧负载接线尚未核实，"
            "调用后请说明“关灯指令已写入 GPIO18，物理灯具状态尚未验证”，"
            "不要声称灯已经实际熄灭。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                ESP_LOGI(TAG, "tool call: self.lamp.turn_off");
                bool changed = ApplyPower(false);
                return ResultJson(true,
                                  changed ? "关灯指令已执行" : "灯已处于关闭状态（重复指令，已确认电平）",
                                  changed);
            });

        ESP_LOGI(TAG, "lamp controller ready on GPIO%d (relay module present, VCC unverified)",
                 static_cast<int>(gpio_num_));
    }

    // Read-only accessor: current *software command* state.
    // This does NOT change GPIO behaviour, level or MCP tool semantics;
    // it only lets the UI report the command state that was last issued.
    bool power() const { return power_; }
};


#endif // __LAMP_CONTROLLER_H__
