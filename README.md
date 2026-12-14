# Eliya's Mind

> 基于 ESP32-S3 的 AI 桌面语音助手

Eliya's Mind 是一个基于 ESP32-S3 的个人嵌入式 AI 桌面助手项目。项目以桌面语音交互终端为核心，把 AI 语音对话、音频采集与播放、环境感知、Wi-Fi 网络通信、TFT 显示交互和 MCP 工具扩展整合到一套独立硬件中。

这是一个**长期迭代的个人产品项目**，不是一次性的课程作业。目标不是完成某一项具体任务，而是持续构建一个真正能放在桌面上使用、可继续扩展的 AI 助手。

---

## 1. 项目定位 🎯

Eliya's Mind 的定位是**桌面 AI 助手**，毕业设计只是它的一个功能扩展分支。

核心方向：

- 🗣️ AI 语音助手与自然语言交互
- 🧠 ESP32-S3 嵌入式软硬件开发
- 🎧 音频采集、处理与语音播放
- 📶 Wi-Fi 联网与云端 AI 服务交互
- 🌡️ 温湿度等环境信息采集
- 🖥️ TFT 显示与桌面信息交互
- 🧩 MCP 工具扩展与设备能力集成

智能家居控制（继电器、外部 LED 演示负载、专用载板 PCB）属于**扩展方向**，不是整个项目的定义。相关代码和资料保留在项目中，但 README 主体介绍的是桌面助手本身。

> 📌 当前 GitHub 默认分支为 `master`（Eliya's Mind 主项目），公开分支只有 `master` 与 `graduation-final`（毕业设计扩展），分支关系见第 7 节。

## 2. 核心功能 ✨

### 🗣️ AI 语音交互

基于 [XiaoZhi](https://github.com/78/xiaozhi-esp32) 语音交互框架实现桌面端语音助手：离线唤醒词（ESP-SR AFE）、语音上传、云端大模型对话、语音合成播放。唤醒与会话控制使用板载按键。

### 🎧 音频系统

- **输入**：INMP441 数字麦克风（I2S），L/R 接地选择左声道
- **输出**：MAX98357A I2S 功放驱动 4Ω / 3W 扬声器
- 采用 simplex I2S，麦克风与功放各自占用独立外设

### 📶 网络连接

ESP32-S3 通过 Wi-Fi 接入网络，支撑语音服务的 MQTT / WebSocket 通信与 HTTP 天气请求。Wi-Fi 凭据在运行时配网写入 NVS，**仓库中不含任何账号或密钥**。

### 🌡️ 环境感知

板载 AHT20 温湿度传感器，通过 GPIO8 / GPIO9 软件模拟 I²C 读取，并通过 MCP 工具 `self.sensor.get_temperature_humidity` 向语音助手提供实时室内温湿度查询。

### 🖥️ 桌面显示

2.4 英寸 ST7789 TFT，320×240 横屏，SPI 驱动。当前首页是 Desk Weather 风格的单页仪表盘：

- 48px 时钟与日期星期（时间来自云端授时，未同步时显示 `--:--`，不伪造时间）
- 城市、天气图标、室外温度与数据更新时间（数据来自 Open-Meteo）
- 室内温湿度卡片，明确标注数据来源为 AHT20
- 底部一条圆角灯带，用暖色/灰色表达灯光状态，不显示任何文字

> 显示层代码：`main/display/st7789_home_display.*`。早期版本曾在屏幕上输出对话字幕，已按实际使用需求移除。

### 🧩 可扩展工具能力

通过 MCP 机制向模型暴露设备能力，当前已注册 7 个工具，其中包括：

| 工具 | 能力 | 归属 |
|---|---|---|
| `self.sensor.get_temperature_humidity` | 读取 AHT20 温湿度 | 主项目 |
| `self.audio_speaker.set_volume` | 音量控制 | 主项目 |
| `self.lamp.get_state` / `turn_on` / `turn_off` | 灯光状态与开关 | 毕业设计扩展（继电器） |

## 3. 硬件组成 🔧

| 硬件 | 功能 |
|---|---|
| **ESP32-S3 DevKitC-1**（16MB Flash / 8MB PSRAM） | 主控及 Wi-Fi 通信 |
| **INMP441** | I2S 数字麦克风 |
| **MAX98357A** | I2S 音频功放 |
| 4Ω / 3W 扬声器 | 语音输出 |
| **AHT20** | 温湿度采集 |
| **ST7789 TFT LCD**（2.4"，320×240 横屏） | 桌面信息显示 |
| 按键（BOOT / TOUCH / VOL±） | 会话、按键通话与音量 |
| 外置继电器模块 + 演示 LED | 灯光控制扩展（毕业设计分支） |

### GPIO 对照表

依据当前 `main/boards/bread-compact-wifi/config.h` 与板级初始化代码核对：

| GPIO | 网络标签 | 连接 | 用途 |
|---:|---|---|---|
| 4 | `MIC_SCK` | INMP441 `SCK` | 麦克风位时钟 |
| 5 | `MIC_WS` | INMP441 `WS` | 麦克风字选择 |
| 6 | `MIC_SD` | INMP441 `SD` | 麦克风数据 |
| 8 | `AHT_SDA` | AHT20 `SDA` | I²C 数据 |
| 9 | `AHT_SCL` | AHT20 `SCL` | I²C 时钟 |
| 10 | `LCD_CS` | ST7789 `CS` | SPI 片选 |
| 11 | `LCD_MOSI` | ST7789 `SDA` | SPI 数据 |
| 12 | `LCD_SCLK` | ST7789 `SCL` | SPI 时钟 |
| 13 | `LCD_DC` | ST7789 `DC` | 数据/命令 |
| 14 | `LCD_RES` | ST7789 `RES` | 复位 |
| 15 | `SPK_BCLK` | MAX98357A `BCLK` | 功放位时钟 |
| 16 | `SPK_LRC` | MAX98357A `LRC` | 功放字选择 |
| 17 | `SPK_DIN` | MAX98357A `DIN` | 功放数据 |
| 18 | `RELAY_IN` | 继电器 `IN` | 灯光扩展 |
| 0 / 47 / 40 / 39 | — | 板载按键 | 会话 / 按键通话 / 音量 |
| 48 | — | 板载 RGB LED | 状态指示 |

屏幕背光 `BLK` 直接接 3.3V，不占用 GPIO（`DISPLAY_BACKLIGHT_PIN = GPIO_NUM_NC`）。

## 4. 系统架构 🏗️

```mermaid
flowchart LR
    USER([用户语音])

    subgraph DEV["ESP32-S3 DevKitC-1"]
        CORE["主控<br/>XiaoZhi 语音框架 + ESP-SR 唤醒"]
        WIFI["Wi-Fi"]
        SPI["SPI 显示"]
        I2C["软件 I²C"]
        I2SIN["I2S RX"]
        I2SOUT["I2S TX"]
        MCP["MCP 工具层"]
    end

    MIC["INMP441<br/>麦克风"] --> I2SIN
    I2SOUT --> AMP["MAX98357A"] --> SPK["4Ω/3W 扬声器"]
    I2C <--> AHT["AHT20<br/>温湿度"]
    SPI --> LCD["ST7789<br/>320×240 横屏"]
    WIFI <--> CLOUD["XiaoZhi 云端<br/>ASR · LLM · TTS"]
    WIFI <--> OM["Open-Meteo<br/>室外天气"]
    MCP --> AHT
    USER --> MIC

    MCP -. "毕业设计扩展" .-> RELAY["GPIO18 → 继电器 → 演示灯"]
```

虚线部分是毕业设计扩展模块，不属于桌面助手的核心链路。

## 5. 项目目录 📂

| 路径 | 说明 | 来源 |
|---|---|---|
| `main/boards/bread-compact-wifi/` | 本项目使用的板型：`config.h`（引脚定义）、板级初始化、AHT20 驱动 | 项目自有 |
| `main/boards/common/lamp_controller.h` | 灯光/继电器 MCP 工具与 GPIO 回读校验 | 毕业设计扩展 |
| `main/display/st7789_home_display.*` | Desk Weather 首页 UI | 项目自有 |
| `main/display/home_weather.*` | Open-Meteo 天气拉取任务 | 项目自有 |
| `main/display/weather_icons.*` | 自绘 40×40 天气图标 | 项目自有 |
| `main/mcp_server.*` | MCP 工具注册与调用框架 | 上游框架 + 本项目扩展 |
| `main/assets/`、其他 `main/boards/*` | 资源与大量官方开发板适配 | XiaoZhi 上游 |
| `hardware/graduation-extension/eda/` | 嘉立创 EDA 专业版最终打样工程（脱敏公开版，99×99 mm / R5.08） | 毕业设计扩展 |
| `hardware/graduation-extension/schematic/` | 原理图 PDF 预览（栅格，非矢量） | 毕业设计扩展 |
| `hardware/graduation-extension/pcb/` | PCB 顶层/底层铜层预览（非制造 Gerber） | 毕业设计扩展 |
| `hardware/graduation-extension/pcb-design-history/kicad-draft-p2/` | 早期 KiCad Draft P2 草稿（100×100 mm、R5、尚未布线）历史归档 | 毕业设计扩展 |
| `docs/` | 上游文档；`UPSTREAM_README.md` 保留 XiaoZhi 原始 README | 上游 + 归档 |
| `partitions/`、`sdkconfig*` | 分区表与编译配置 | 项目配置 |
| `scripts/` | 构建、资源与工具脚本（官方构建入口 `scripts/build.py`） | 上游 + 项目修改 |
| `docker/firmware-builder/` | 上游 CI 固件构建器（对应 workflow 已移除，当前仅作参考） | 上游 |
| `prebuilt/` | bread-compact-wifi 预编译整包固件（尚未被构建流程引用） | 上游 + 项目 |

## 6. 开发环境 🛠️

| 项 | 实际配置 |
|---|---|
| 框架 | **ESP-IDF 5.5.5**（`idf: >=5.5.2`） |
| 目标芯片 | `esp32s3` |
| 板型 | `CONFIG_BOARD_TYPE_BREAD_COMPACT_WIFI=y` |
| UI | LVGL 9.5 + esp_lvgl_port 2.8 |
| 语音 | esp-sr 2.4.7（AFE 唤醒） |
| 音频 | esp_codec_dev 1.5.6，simplex I2S |
| Flash | 16MB，双 4MB OTA + 8MB 资源分区 |
| PSRAM | 8MB octal @ 80MHz |
| 语言 | `CONFIG_LANGUAGE_ZH_CN=y` |

编译与烧录：

```bash
idf.py set-target esp32s3      # 首次 checkout
idf.py build
idf.py -p COMx flash monitor   # Windows，端口按实际修改
# Linux/macOS：idf.py -p /dev/ttyUSB0 flash monitor
```

仓库提交了 `sdkconfig`，用于固定已验证过的板型、分区和外设配置。

## 7. 项目分支 🌿

| 分支 | 定位 |
|---|---|
| `master` | **主项目分支（GitHub 默认分支）**，维护 Eliya's Mind 核心桌面 AI 助手功能：语音、音频、Wi-Fi、AHT20、TFT 显示 |
| `graduation-final` | **毕业设计扩展分支**，在 master 基础上增加继电器/灯光 MCP 控制、演示 LED 负载适配，以及 `hardware/graduation-extension/` 下的载板设计历史与打样资料 |

> 说明：`master` 与 `graduation-final` 已不是同一提交：`graduation-final` 在 `master` 基础上多出 `hardware/graduation-extension/` 下的毕业设计资料（含早期 KiCad 草稿归档）。继电器控制等扩展代码目前仍随主线保留在 master；公开仓库只有以上两个分支。毕业设计《基于 ESP32 的智能家居语音交互控制系统》是 Eliya's Mind 的**一个扩展版本**，不是这个项目本身。

## 8. 项目状态与未来计划 📈

### ✅ 已完成并实际验证

- XiaoZhi 语音对话链路（唤醒、上传、云端应答、语音播放）
- INMP441 采集与 MAX98357A 扬声器输出
- AHT20 温湿度读取与语音查询
- ST7789 320×240 仪表盘：云端授时、Open-Meteo 天气、室内温湿度
- Wi-Fi 配网与联网；仓库无硬编码凭据
- 灯光 MCP 工具的 GPIO18 写入 + 回读校验与继电器实测

### ⚠️ 已实现但未完整验证

- Rev A 载板上的麦克风插座（针距与模块不匹配，面包板阶段语音输入正常）
- 载板的量产一致性与长期稳定性

### 🚧 未来方向

- 完善桌面信息展示（日历、提醒、更多天气细节）
- 增加更多 MCP 工具，让助手能操作更多桌面设备
- 天气数据本地缓存，断电重启后不用等首次联网
- 基于嘉立创 EDA 最终版工程继续修订载板（后续版本）
- 在资源允许时增加触摸交互与多页显示

## 9. 图片与演示 🖼️

> 以下为 Eliya's Mind 的实际硬件照片。桌面 UI 截图及完整运行演示视频将在后续补充。

**实机照片**

![Eliya's Mind 实物照片](docs/assets/eliyas-mind-hardware.jpg)

*图中为 Eliya's Mind 桌面 AI 助手实机：ST7789 屏幕显示时间、城市天气与 AHT20 室内温湿度；下方是 ESP32-S3 DevKitC-1 与载板，右侧可见外接继电器端子。照片由项目作者提供，未裁剪或修图。*

**桌面 UI 截图（待补充）**

<!-- 在这里插入：320×240 首页仪表盘实拍 -->

**硬件设计图**

载板设计迭代与历代设计图见第 10 节「PCB 设计历史」。

## 10. PCB 设计历史 🧭

载板设计经历了从早期 KiCad 草稿到嘉立创 EDA 最终版的迭代：

| 阶段 | 位置 | 板框 | 状态 |
|---|---|---|---|
| 早期 KiCad 草稿（Draft P2） | `hardware/graduation-extension/pcb-design-history/kicad-draft-p2/` | 100×100 mm，四角 R5 | 仅布局与网表推演，**尚未布线**，未投产 |
| 最终打样版 | `hardware/graduation-extension/eda/`（脱敏公开工程） | 99×99 mm，四角 R5.08 | 已完成布线，用于打样 |

早期草稿仅作设计过程记录，**不能作为生产文件**；真正用于打样的是嘉立创 EDA 专业版工程，配套资料：

- 原理图 PDF 预览：`hardware/graduation-extension/schematic/schematic-preview.pdf`
- PCB 铜层预览（非制造 Gerber）：`hardware/graduation-extension/pcb/pcb-top.png`、`hardware/graduation-extension/pcb/pcb-bottom.png`
- 早期 KiCad 草稿说明：`hardware/graduation-extension/pcb-design-history/kicad-draft-p2/HISTORY.md`

早期 KiCad 草稿（Draft P2，100×100 mm，未布线）：

![早期 KiCad 草稿正面布局](hardware/graduation-extension/pcb-design-history/kicad-draft-p2/docs/preview_front_2x.png)

![早期 KiCad 草稿 3D 轴测](hardware/graduation-extension/pcb-design-history/kicad-draft-p2/docs/preview_3d_front_14x.png)

最终嘉立创 EDA 打样版（99×99 mm，顶层/底层铜层预览）：

![最终打样版 PCB 顶层铜层预览](hardware/graduation-extension/pcb/pcb-top.png)

![最终打样版 PCB 底层铜层预览](hardware/graduation-extension/pcb/pcb-bottom.png)

> 以上 PCB 图均为铜层/布局预览，不是完整制造 Gerber；制造文件以工程导出为准。

## 11. 致谢与许可证 📄

- 本项目基于 [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) 构建，保留其 MIT 许可证与原始版权声明，详见 [LICENSE](LICENSE)。上游 README 归档于 [`docs/UPSTREAM_README.md`](docs/UPSTREAM_README.md)。
- 天气数据来自 [Open-Meteo.com](https://open-meteo.com/)，依据 CC BY 4.0 使用；署名保留在文档中。
- 字体来自上游 `78/xiaozhi-fonts`；天气图标为本项目自绘。
- 现有 `LICENSE` 文件保持原样，未替换为新的许可证声明。
