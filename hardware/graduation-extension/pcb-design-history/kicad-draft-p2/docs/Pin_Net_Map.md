# 外围元器件引脚与网络标签对应表

> 数据来源：`ProPrj_毕设_2026-11-22.epro2`（SCH_PAGE 中的网络标签、元件位号与引脚顺序）+ `main/boards/bread-compact-wifi/config.h`（GPIO 定义）。

> 引脚名称为工程文件中的实际网络标签；GPIO 一列为固件中确认的定义。无法确认者标「待确认」。


## 屏幕 ST7789（P1，1×8P 排母）

| 引脚编号 | 引脚名称 / 网络标签 | ESP32 对应 |
|---|---|---|
| 1 | BLK | 待确认（固件 DISPLAY_BACKLIGHT_PIN = NC） |
| 2 | RES / RESET | GPIO14 |
| 3 | DC | GPIO13 |
| 4 | CS | GPIO10 |
| 5 | SDA / MOSI | GPIO11 |
| 6 | SCL | GPIO12 |
| 7 | VCC | 3.3V |
| 8 | GND | GND |

## 麦克风 INMP441（第 1 排）（U2，1×3P 排母）

| 引脚编号 | 引脚名称 / 网络标签 | ESP32 对应 |
|---|---|---|
| 1 | L/R | GND |
| 2 | WS | GPIO5 |
| 3 | SCK | GPIO4 |

## 麦克风 INMP441（第 2 排）（U3，1×3P 排母）

| 引脚编号 | 引脚名称 / 网络标签 | ESP32 对应 |
|---|---|---|
| 1 | GND | GND |
| 2 | VDD | 3.3V |
| 3 | SD | GPIO6 |

## 温湿度 AHT20（U1，1×4P 排母）

| 引脚编号 | 引脚名称 / 网络标签 | ESP32 对应 |
|---|---|---|
| 1 | VIN | 3.3V |
| 2 | GND | GND |
| 3 | SCL | GPIO9 |
| 4 | SDA | GPIO8 |

## 功放 MAX98357A（U4，1×7P 排母）

| 引脚编号 | 引脚名称 / 网络标签 | ESP32 对应 |
|---|---|---|
| 1 | VIN | 3.3V |
| 2 | GND | GND |
| 3 | SD | 3.3V |
| 4 | GAIN | 悬空（不接） |
| 5 | DIN | GPIO17 |
| 6 | BCLK | GPIO15 |
| 7 | LRC | GPIO16 |

## 外置继电器接口（H4，1×3P 排针）

| 引脚编号 | 引脚名称 / 网络标签 | ESP32 对应 |
|---|---|---|
| 1 | IN | GPIO18 |
| 2 | VCC | 3.3V |
| 3 | GND | GND |

## 3.3V 扩展接口（U5，1×4P 排针）

| 引脚编号 | 引脚名称 / 网络标签 | ESP32 对应 |
|---|---|---|
| 1 | 3V3 | 3.3V |
| 2 | GND | GND |
| 3 | 3V3 | 3.3V |
| 4 | GND | GND |

## ESP32-S3 汇总（按 GPIO 排列）

| GPIO | 网络标签 | 外围元器件引脚 |
|---|---|---|
| GPIO4 | MIC_SCK（工程标签：SCK） | 麦克风 U2 → 3 脚 |
| GPIO5 | MIC_WS（工程标签：WS） | 麦克风 U2 → 2 脚 |
| GPIO6 | MIC_SD（工程标签：SD） | 麦克风 U3 → 3 脚 |
| GPIO8 | I2C_SDA（工程标签：SDA） | AHT20 U1 → 4 脚 |
| GPIO9 | I2C_SCL（工程标签：SCL） | AHT20 U1 → 3 脚 |
| GPIO10 | LCD_CS（工程标签：CS） | 屏幕 P1 → 4 脚 |
| GPIO11 | LCD_MOSI（标签：SDA / MOSI） | 屏幕 P1 → 5 脚 |
| GPIO12 | LCD_SCLK（工程标签：SCL） | 屏幕 P1 → 6 脚 |
| GPIO13 | LCD_DC（工程标签：DC） | 屏幕 P1 → 3 脚 |
| GPIO14 | LCD_RST（标签：RES / RESET） | 屏幕 P1 → 2 脚 |
| GPIO15 | SPK_BCLK（工程标签：BCLK） | 功放 U4 → 6 脚 |
| GPIO16 | SPK_LRC（工程标签：LRC） | 功放 U4 → 7 脚 |
| GPIO17 | SPK_DIN（工程标签：DIN） | 功放 U4 → 5 脚 |
| GPIO18 | RELAY_IN（工程标签：IN） | 继电器 H4 → 1 脚 |
| GPIO48 | BUILTIN_LED（开发板板载） | 无需外接 |

### ESP32 排母 J1（工程 x=520 列）

| 脚号 | 工程中的网络标签 | 实际 GPIO |
|---|---|---|
| 1 | （无网络标签） | 待确认 |
| 2 | 3.3V | 3.3V |
| 3 | RST | RST |
| 4 | 4 | GPIO4 |
| 5 | 5 | GPIO5 |
| 6 | 6 | GPIO6 |
| 7 | 7 | GPIO7 |
| 8 | 15 | GPIO15 |
| 9 | 16 | GPIO16 |
| 10 | 17 | GPIO17 |
| 11 | 18 | GPIO18 |
| 12 | 8 | GPIO8 |
| 13 | 3 | GPIO3 |
| 14 | 46 | GPIO46 |
| 15 | 9 | GPIO9 |
| 16 | 10 | GPIO10 |
| 17 | 11 | GPIO11 |
| 18 | 12 | GPIO12 |
| 19 | 13 | GPIO13 |
| 20 | 14 | GPIO14 |
| 21 | 5Vin | 5V（未使用） |
| 22 | GND | GND |

### ESP32 排母 J9（工程 x=680 列）

| 脚号 | 工程中的网络标签 | 实际 GPIO |
|---|---|---|
| 1 | GND | GND |
| 2 | Tx | GPIO43/U0TXD |
| 3 | Rx | GPIO44/U0RXD |
| 4 | 1 | GPIO1 |
| 5 | 2 | GPIO2 |
| 6 | 42 | GPIO42 |
| 7 | 41 | GPIO41 |
| 8 | 40 | GPIO40 |
| 9 | 39 | GPIO39 |
| 10 | 38 | GPIO38 |
| 11 | 37 | GPIO37 |
| 12 | 36 | GPIO36 |
| 13 | 35 | GPIO35 |
| 14 | 0 | GPIO0 |
| 15 | 45 | GPIO45 |
| 16 | 48 | GPIO48 |
| 17 | 47 | GPIO47 |
| 18 | 21 | GPIO21 |
| 19 | 20 | GPIO20 |
| 20 | 19 | GPIO19 |
| 21 | GND | GND |
| 22 | GND | GND |

## 未确认项目清单

| 项目 | 工程文件中的现状 | 结论 |
|---|---|---|
| 屏幕 BLK 背光 | 工程中有网络标签 BLK，但 PCB 上该网络 0 个焊盘；固件 DISPLAY_BACKLIGHT_PIN = GPIO_NUM_NC | 待确认最终接法（建议硬接 3.3V） |
| 屏幕 8 针顺序 | 工程符号顺序为 BLK→GND；实物丝印为 GND→BLK，两者相反，且 RES 与 CS 位置互换 | 待确认，需按实物重排符号引脚 |
| J1 第 1 脚 | 工程中该脚没有任何网络标签 | 待确认是否有意悬空 |
| 麦克风针距 | 工程中用两个 1×3P 排母；模块实际针距未在文件中记录 | 待确认（需卡尺实测） |
| AHT20 功能 | 工程连接完整，但实物未验证 | 待验证 |
| 继电器功能 | 工程连接完整（IN→GPIO18），但实物未验证 | 待验证 |
| 命名一致性 | 工程中同时存在数字（10/11/12）与信号名（CS/DC/SCL）两套标签，两端靠导线而非同名标签连接 | 建议统一命名 |
