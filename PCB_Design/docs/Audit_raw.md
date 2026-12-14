# 设计审查报告（v3 → 布线前）
> 生成方式：`tools/audit.py` 直接解析 `Eliya_Carrier.kicad_pcb` 与固件 `config.h`，不依赖人工结论。板框 100×100 mm。
## A. 板框与圆角（解析 Edge.Cuts）
- Edge.Cuts 图元：**4 段直线 + 4 段圆弧**
- 端点闭合检查：**闭合**（每个端点恰好被 2 个图元共享）
- 四段圆弧半径/圆心：[(5.0, 5.0, 5.0), (5.0, 5.0, 95.0), (5.0, 95.0, 95.0), (5.0, 95.0, 5.0)]
- 结论：**四角均为 R5.0，与设计值 5.0 一致**
## B. 安装孔 / 支柱包络
- 安装孔封装：4 个 → ['H1', 'H2', 'H3', 'H4']
  - H1: 中心 (5.0, 5.0)，孔径 Ø3.2
  - H2: 中心 (95.0, 5.0)，孔径 Ø3.2
  - H3: 中心 (5.0, 95.0)，孔径 Ø3.2
  - H4: 中心 (95.0, 95.0)，孔径 Ø3.2
- 螺头 Ø5.8 外缘 ↔ 最近焊盘：**3.32 mm**（J8.1）
- 支柱 Ø6 外缘 ↔ 器件本体（平面投影）：**4.00 mm**（H2 ↔ MOD_DEVKITC1）
- 注：器件均为 8.5 mm 排母抬高，Z 向净空 ≥8.5 mm，平面投影重叠也不接触
## C. 封装实际坐标（解析文件，与 Placement.csv 对比）
- 18 个位号坐标/角度与数据表：**全部一致**
## D. 网络完整性（从文件反算）
- 网络总数：16；焊盘无网络（未连接）：25 个

| 网络 | 焊盘数 | 连接点 |
|---|---|---|
| I2C_SCL | 2 | J1.15 J3M.4 |
| I2C_SDA | 2 | J1.12 J3M.3 |
| LCD_CS | 2 | J2.5 J1.16 |
| LCD_DC | 2 | J2.6 J1.19 |
| LCD_MOSI | 2 | J2.4 J1.17 |
| LCD_RST | 2 | J2.7 J1.20 |
| LCD_SCLK | 2 | J2.3 J1.18 |
| MIC_SCK | 2 | J1.4 J4.4 |
| MIC_SD | 2 | J1.6 J4.3 |
| MIC_WS | 2 | J1.5 J4.5 |
| SPK_BCLK | 2 | J1.8 J5.6 |
| SPK_DIN | 2 | J1.10 J5.5 |
| SPK_LRC | 2 | J1.9 J5.7 |
| LAMP_IN | 3 | J1.11 J7.1 R1.1 |
| 3V3 | 15 | J2.2 J2.8 J1.1 J1.2 J4.1 J8.1 J8.3 J7.2 J3M.1 J5.1 J5.3 C1.1 C2.1 C3.1 C4.1 |
| GND | 17 | J2.1 J1.22 J9.1 J9.21 J9.22 J4.2 J4.6 J8.2 J8.4 J7.3 J3M.2 J5.2 R1.2 C1.2 C2.2 C3.2 C4.2 |

- 无悬空网络

## D2. 铜箔连通性（连线是否真的连到焊盘）
- 文件中的布线线段：**0 段**

- 本轮**未做任何布线**：全部网络只存在于原理图/网表，PCB 上无铜箔连接。
- 说明：扬声器改为直接接 MAX98357A 模块的 OUT+/OUT− 端子，不再经过载板，因此 J6 / JP1 / SPK_P / SPK_N 均已移除。

## E. GPIO 与固件一致性
| 宏 | GPIO | design.py 网络 | 一致 |
|---|---|---|---|
| DISPLAY_MOSI_PIN | 11 | LCD_MOSI（GPIO11） | ✓ |
| DISPLAY_CLK_PIN | 12 | LCD_SCLK（GPIO12） | ✓ |
| DISPLAY_CS_PIN | 10 | LCD_CS（GPIO10） | ✓ |
| DISPLAY_DC_PIN | 13 | LCD_DC（GPIO13） | ✓ |
| DISPLAY_RST_PIN | 14 | LCD_RST（GPIO14） | ✓ |
| AUDIO_I2S_MIC_GPIO_SCK | 4 | MIC_SCK（GPIO4） | ✓ |
| AUDIO_I2S_MIC_GPIO_WS | 5 | MIC_WS（GPIO5） | ✓ |
| AUDIO_I2S_MIC_GPIO_DIN | 6 | MIC_SD（GPIO6） | ✓ |
| AUDIO_I2S_SPK_GPIO_BCLK | 15 | SPK_BCLK（GPIO15） | ✓ |
| AUDIO_I2S_SPK_GPIO_LRCK | 16 | SPK_LRC（GPIO16） | ✓ |
| AUDIO_I2S_SPK_GPIO_DOUT | 17 | SPK_DIN（GPIO17） | ✓ |
| AHT20_SDA_PIN | 8 | I2C_SDA（GPIO8） | ✓ |
| AHT20_SCL_PIN | 9 | I2C_SCL（GPIO9） | ✓ |
| LAMP_GPIO | 18 | LAMP_IN（GPIO18） | ✓ |

- design.py 中未被固件使用的 GPIO 映射：无
- 结论：**固件 14 条 GPIO 与 design.py 完全一致**
## F. 每个信号落在开发板哪一脚（由官方 J1/J3 表 + 文件反算）
| 网络 | 开发板焊盘 | J1 序号对应 GPIO | 另一端 |
|---|---|---|---|
| 3V3 | J1.1 | GPIO3V3 | J2.2 J2.8 J1.2 J4.1 J8.1 J8.3 J7.2 J3M.1 J5.1 J5.3 C1.1 C2.1 C3.1 C4.1 |
| 3V3 | J1.2 | GPIO3V3 | J2.2 J2.8 J1.1 J4.1 J8.1 J8.3 J7.2 J3M.1 J5.1 J5.3 C1.1 C2.1 C3.1 C4.1 |
| GND | J1.22 | GPIOGND | J2.1 J9.1 J9.21 J9.22 J4.2 J4.6 J8.2 J8.4 J7.3 J3M.2 J5.2 R1.2 C1.2 C2.2 C3.2 C4.2 |
| GND | J9.1 | GPIOGND | J2.1 J1.22 J9.21 J9.22 J4.2 J4.6 J8.2 J8.4 J7.3 J3M.2 J5.2 R1.2 C1.2 C2.2 C3.2 C4.2 |
| GND | J9.21 | GPIOGND | J2.1 J1.22 J9.1 J9.22 J4.2 J4.6 J8.2 J8.4 J7.3 J3M.2 J5.2 R1.2 C1.2 C2.2 C3.2 C4.2 |
| GND | J9.22 | GPIOGND | J2.1 J1.22 J9.1 J9.21 J4.2 J4.6 J8.2 J8.4 J7.3 J3M.2 J5.2 R1.2 C1.2 C2.2 C3.2 C4.2 |
| I2C_SCL | J1.15 | GPIO9 | J3M.4 |
| I2C_SDA | J1.12 | GPIO8 | J3M.3 |
| LAMP_IN | J1.11 | GPIO18 | J7.1 R1.1 |
| LCD_CS | J1.16 | GPIO10 | J2.5 |
| LCD_DC | J1.19 | GPIO13 | J2.6 |
| LCD_MOSI | J1.17 | GPIO11 | J2.4 |
| LCD_RST | J1.20 | GPIO14 | J2.7 |
| LCD_SCLK | J1.18 | GPIO12 | J2.3 |
| MIC_SCK | J1.4 | GPIO4 | J4.4 |
| MIC_SD | J1.6 | GPIO6 | J4.3 |
| MIC_WS | J1.5 | GPIO5 | J4.5 |
| SPK_BCLK | J1.8 | GPIO15 | J5.6 |
| SPK_DIN | J1.10 | GPIO17 | J5.5 |
| SPK_LRC | J1.9 | GPIO16 | J5.7 |

