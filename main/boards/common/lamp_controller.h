#ifndef __LAMP_CONTROLLER_H__
#define __LAMP_CONTROLLER_H__

#include "mcp_server.h"

#include <esp_log.h>
#include <esp_err.h>

#include <stdexcept>
#include <string>

/**
 * GPIO18 灯具控制（软件原型）。
 *
 * 三个阶段必须分开看，日志里也分别打印，避免把“注册成功”当成“语音调用成功”：
 *   1) 注册：构造时向 McpServer 注册 self.lamp.* 三个工具；
 *   2) 暴露：XiaoZhi 拉取 tools/list 时工具是否真的在列表里（mcp_server.cc 打印）；
 *   3) 调用 + 执行：本文件在被调用时打印工具名与实际写出的 GPIO 电平。
 *
 * 硬件现状：GPIO18 只接到软件输出，继电器模块尚未接入实物，
 * 因此任何返回值都只能代表“软件指令状态”，不能代表真实灯具亮灭。
 */
class LampController {
private:
    static constexpr const char* TAG = "LampController";

    bool power_ = false;
    gpio_num_t gpio_num_;

    // 统一的返回体：既说明软件指令结果，也明确标注继电器未接入。
    std::string ResultJson(bool ok, const char* action) const {
        std::string json = "{\"ok\":";
        json += ok ? "true" : "false";
        json += ",\"power\":";
        json += power_ ? "true" : "false";
        json += ",\"gpio\":";
        json += std::to_string(static_cast<int>(gpio_num_));
        json += ",\"relay_connected\":false";
        json += ",\"status\":\"software_command_only\"";
        json += ",\"message\":\"";
        json += action;
        json += "（软件指令已下发到 GPIO";
        json += std::to_string(static_cast<int>(gpio_num_));
        json += "。继电器模块尚未接入实物，无法确认真实灯具状态。）\"}";
        return json;
    }

    void WriteLevel(int level) {
        esp_err_t err = gpio_set_level(gpio_num_, level);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "gpio_set_level(GPIO%d, %d) failed: %s", static_cast<int>(gpio_num_),
                     level, esp_err_to_name(err));
            throw std::runtime_error(std::string("GPIO write failed: ") + esp_err_to_name(err));
        }
        // 阶段 3/3：真实执行。只有这行日志能证明 GPIO 输出指令被执行。
        ESP_LOGI(TAG, "execute: GPIO%d -> %d (power=%s)", static_cast<int>(gpio_num_), level,
                 power_ ? "true" : "false");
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
            .pull_down_en = GPIO_PULLDOWN_DISABLE,
            .intr_type = GPIO_INTR_DISABLE,
        };
        ESP_ERROR_CHECK(gpio_config(&config));
        gpio_set_level(gpio_num_, 0);

        auto& mcp_server = McpServer::GetInstance();

        // 说明：描述里显式列出中文说法（开灯/打开灯/关灯/关闭灯/查询灯光状态），
        // 并明确告知模型“不要回答没有继电器”，避免模型凭印象拒绝执行。
        mcp_server.AddTool(
            "self.lamp.get_state",
            "查询灯光当前的开关状态（软件指令状态）。\n"
            "当用户说：查询灯光状态、灯现在开着吗、灯关了吗、灯是什么状态、看看灯 时调用本工具。\n"
            "返回 JSON：{power: true/false}。power=true 表示最近一次下发给 GPIO18 的指令是“开”。\n"
            "注意：本设备已具备 GPIO18 灯光控制输出，且已注册开灯/关灯工具。"
            "继电器模块尚未接入实物，因此这里返回的是软件指令状态，不是真实灯具反馈；"
            "请如实说明“已下发开/关指令，但实物继电器尚未接入”，不要回答“没有继电器所以做不到”。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                ESP_LOGI(TAG, "tool call: self.lamp.get_state (power=%s)", power_ ? "true" : "false");
                return ResultJson(true, "查询完成");
            });

        mcp_server.AddTool(
            "self.lamp.turn_on",
            "打开灯 / 开灯。\n"
            "当用户说：开灯、打开灯、把灯打开、开一下灯、帮我开灯、把灯点亮、灯光打开 时调用本工具。\n"
            "执行效果：GPIO18 输出高电平（软件指令）。\n"
            "注意：本设备具备 GPIO18 灯光控制能力，请直接调用本工具，不要回答“没有继电器/无法控制灯”。"
            "由于继电器模块尚未接入实物，调用后请说明“开灯指令已执行（软件输出），"
            "继电器尚未接入，实物灯具是否点亮无法确认”。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                ESP_LOGI(TAG, "tool call: self.lamp.turn_on");
                power_ = true;
                WriteLevel(1);
                return ResultJson(true, "开灯指令已执行");
            });

        mcp_server.AddTool(
            "self.lamp.turn_off",
            "关闭灯 / 关灯。\n"
            "当用户说：关灯、关闭灯、把灯关掉、关一下灯、帮我关灯、灭灯、灯光关闭 时调用本工具。\n"
            "执行效果：GPIO18 输出低电平（软件指令）。\n"
            "注意：本设备具备 GPIO18 灯光控制能力，请直接调用本工具，不要回答“没有继电器/无法控制灯”。"
            "由于继电器模块尚未接入实物，调用后请说明“关灯指令已执行（软件输出），"
            "继电器尚未接入，实物灯具是否熄灭无法确认”。",
            PropertyList(),
            [this](const PropertyList& properties) -> ReturnValue {
                (void)properties;
                ESP_LOGI(TAG, "tool call: self.lamp.turn_off");
                power_ = false;
                WriteLevel(0);
                return ResultJson(true, "关灯指令已执行");
            });

        ESP_LOGI(TAG, "lamp controller ready on GPIO%d (relay not connected)", static_cast<int>(gpio_num_));
    }

    // Read-only accessor: current *software command* state.
    // This does NOT change any GPIO behaviour, level or MCP tool semantics;
    // it only lets the UI report the command state that was last issued.
    bool power() const { return power_; }
};


#endif // __LAMP_CONTROLLER_H__
