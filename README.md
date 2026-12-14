# Eliya's Mind

**An ESP32-S3 AI voice desktop terminal — custom carrier board, desk-weather dashboard, and voice-controlled home automation.**

<p>
<img alt="target" src="https://img.shields.io/badge/target-ESP32--S3-000000">
<img alt="idf" src="https://img.shields.io/badge/ESP--IDF-5.5.5-9b2d20">
<img alt="lvgl" src="https://img.shields.io/badge/LVGL-9.5-1f6feb">
<img alt="license" src="https://img.shields.io/badge/license-MIT-2ea44f">
</p>

Eliya's Mind is a graduation project that turns an ESP32-S3 dev board into a small always-on desk
terminal. It listens for a wake word, talks through the XiaoZhi cloud assistant, renders a
weather-and-climate dashboard on a 2.4" SPI TFT, and controls a mains lamp through a relay that is
driven by an MCP tool — so the language model can switch the light on by voice and read the real
GPIO state back.

Everything here was built against real hardware: the firmware was flashed to an ESP32-S3-DevKitC-1,
the carrier PCB was designed, fabricated and assembled, and every function listed under
[Functional Verification](#11-functional-verification) was confirmed on the device, not simulated.

> **Status:** firmware and dashboard complete; carrier board Rev A fabricated and brought up.
> Rev A revealed three mechanical issues that are already corrected in the current schematic —
> see [PCB Design](#6-pcb-design). No credentials, keys or personal data are stored in this repository.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Features](#2-features)
3. [Hardware Architecture](#3-hardware-architecture)
4. [Hardware Components](#4-hardware-components)
5. [GPIO Pin Mapping](#5-gpio-pin-mapping)
6. [PCB Design](#6-pcb-design)
7. [Wiring and Connections](#7-wiring-and-connections)
8. [Firmware Environment](#8-firmware-environment)
9. [Build and Flash Instructions](#9-build-and-flash-instructions)
10. [Configuration Instructions](#10-configuration-instructions)
11. [Functional Verification](#11-functional-verification)
12. [Project Structure](#12-project-structure)
13. [Future Improvements](#13-future-improvements)
14. [License and Attribution](#14-license-and-attribution)

---

## 1. Project Overview

Most hobby voice assistants stop at "it answers when you talk to it". This project tries to close the
loop: **voice → intent → physical action → verified state → spoken confirmation**, with the state
shown on a display that is readable across a desk.

The design has three layers.

| Layer | What it does | Where it lives |
|---|---|---|
| **Voice & cloud** | Wake word, audio streaming, ASR/LLM/TTS through the XiaoZhi service, MCP tool calling | XiaoZhi firmware base + this repo's board configuration |
| **Local UI** | 320×240 desk dashboard: clock, outdoor weather, indoor AHT20 climate, lamp light-bar | `main/display/st7789_home_display.*`, `main/display/home_weather.*` |
| **Actuation** | GPIO18 → relay → lamp, exposed as MCP tools with write-then-readback verification | `main/boards/common/lamp_controller.h` |

Two engineering decisions shaped the rest of the project:

- **The display is a dashboard, not a chat log.** An early build printed every utterance on screen;
  it was removed because a desk device that shows a transcript is noise. The UI shows only what is
  true right now, and a single warm light-bar conveys lamp state without a word of text.
- **A command is not a state.** Writing `1` to a GPIO proves nothing, so every lamp command is
  followed by a read-back of the same pin, and the software state is only committed if the pin
  actually reads back. This caught a real bug: with `GPIO_MODE_OUTPUT` the input path is disabled and
  `gpio_get_level()` always returns 0, so the very first version reported "failed" while the lamp was
  physically on. Fixing it required `GPIO_MODE_INPUT_OUTPUT` plus a short retry window (see
  `lamp_controller.h`).

## 2. Features

**Voice interaction**
- Offline wake word (ESP-SR AFE), then full-duplex conversation through the XiaoZhi assistant.
- Push-to-talk on the touch button; BOOT button starts/stops a session and doubles as the
  provisioning trigger.
- Seven MCP tools exposed to the model, including lamp control and indoor climate readings.

**Desk dashboard (LVGL 9.5, 320×240 landscape)**
- 48 px clock from the cloud time sync, with the date and weekday underneath. If the clock has never
  been synchronised the field shows `--:--` and "time not synced" — the firmware never draws a fake time.
- Outdoor conditions from Open-Meteo: city label, 40×40 weather glyph, temperature, and the age of
  the reading.
- Indoor temperature and humidity from the on-board AHT20, isolated in its own card and labelled with
  its source so it can never be confused with the outdoor value.
- Bottom light-bar: a thin rounded strip that is matte grey when the lamp is off and a warm,
  glow-spilling gradient when it is on. No text, no status bar, no chat transcript.

**Actuation**
- `self.lamp.turn_on` / `self.lamp.turn_off` / `self.lamp.get_state` with write-then-read-back
  verification and an explicit error when the pin does not match.
- The model chooses its own wording for the confirmation instead of reciting a fixed sentence, so
  repeated commands do not sound robotic.

**Engineering hygiene**
- No secrets in the tree or in Git history: Wi-Fi credentials are provisioned at runtime and stored
  in NVS, and `config.h` contains only pin numbers and a weather location.
- Weather fetch runs in its own task and never blocks the LVGL render loop; failed fetches keep the
  last good snapshot and mark it stale instead of inventing data.
- Custom 2-layer carrier board with a documented pin-by-pin schematic audit.

## 3. Hardware Architecture

```mermaid
flowchart LR
    subgraph BOARD["ESP32-S3-DevKitC-1 (16 MB flash / 8 MB PSRAM)"]
        CPU["Dual-core LX7 @240 MHz<br/>Wi-Fi 2.4 GHz"]
    end

    MIC["INMP441<br/>I2S MEMS microphone"] -->|"I2S RX<br/>BCLK 4 · WS 5 · SD 6"| CPU
    CPU -->|"I2S TX<br/>BCLK 15 · LRC 16 · DIN 17"| AMP["MAX98357A<br/>Class-D amplifier"]
    AMP -->|"OUT+ / OUT−"| SPK["4 Ω 3 W speaker"]

    CPU <-->|"SPI<br/>SCLK 12 · MOSI 11 · CS 10 · DC 13 · RST 14"| LCD["ST7789<br/>2.4\" 320×240 TFT"]

    CPU <-->|"I²C (bit-banged)<br/>SDA 8 · SCL 9"| AHT["AHT20<br/>temperature / humidity"]

    CPU -->|"GPIO18"| RELAY["Relay module<br/>IN · VCC · GND"]
    RELAY -->|"dry contact"| LAMP["Mains lamp"]

    CPU <-->|"HTTPS"| OM["Open-Meteo API"]
    CPU <-->|"MQTT / WebSocket"| XZ["XiaoZhi cloud<br/>ASR · LLM · TTS"]
```

Audio is **simplex I2S**: the microphone and the amplifier each own a peripheral, which avoids the
clock-sharing constraints of a duplex setup on this pin budget.

## 4. Hardware Components

| Component | Part / module | Interface | Role |
|---|---|---|---|
| MCU board | **ESP32-S3-DevKitC-1**, 16 MB flash, 8 MB octal PSRAM @80 MHz | — | Runs the firmware, Wi-Fi, LVGL |
| Display | **ST7789** 2.4" TFT, 240×320 panel used in 320×240 landscape, 8-pin header, **no touch** | SPI | Dashboard |
| Microphone | **INMP441** I2S MEMS, L/R tied to GND (left channel) | I2S RX | Voice capture |
| Amplifier | **MAX98357A** I2S Class-D, GAIN left floating | I2S TX | Speaker drive |
| Speaker | 4 Ω / 3 W, wired directly to the amplifier's `OUT+` / `OUT−` terminals | — | Audio output |
| Climate sensor | **AHT20** temperature/humidity | I²C (bit-banged) | Indoor readings |
| Relay | Single-channel 3.3 V-logic relay module, active-high input | GPIO | Lamp switching |
| Buttons | BOOT (GPIO0), touch (GPIO47), volume up/down (GPIO40/39) | GPIO | Session control, volume |
| Carrier PCB | Custom 2-layer, 100 × 100 mm, R5 corners, 4 × M3 | — | Replaces the breadboard |

Interaction is **buttons + voice only** — the panel has no touch controller, and the UI is designed
as a single non-scrolling page so no navigation gesture is required.

## 5. GPIO Pin Mapping

Straight from `main/boards/bread-compact-wifi/config.h`, and cross-checked against the schematic and
the PCB netlist (pin-by-pin audit in `PCB_Design/docs/Schematic_Audit_2026-11-23.md`).

| GPIO | Net name | Function | Peripheral pin |
|---:|---|---|---|
| 4 | `MIC_SCK` | I²S mic bit clock | INMP441 `SCK` |
| 5 | `MIC_WS` | I²S mic word select | INMP441 `WS` |
| 6 | `MIC_SD` | I²S mic data | INMP441 `SD` |
| 8 | `AHT_SDA` | I²C data | AHT20 `SDA` |
| 9 | `AHT_SCL` | I²C clock | AHT20 `SCL` |
| 10 | `LCD_CS` | SPI chip select | ST7789 `CS` |
| 11 | `LCD_MOSI` | SPI data | ST7789 `SDA` |
| 12 | `LCD_SCLK` | SPI clock | ST7789 `SCL` |
| 13 | `LCD_DC` | Data/command | ST7789 `DC` |
| 14 | `LCD_RES` | Panel reset | ST7789 `RES` |
| 15 | `SPK_BCLK` | I²S amp bit clock | MAX98357A `BCLK` |
| 16 | `SPK_LRC` | I²S amp word select | MAX98357A `LRC` |
| 17 | `SPK_DIN` | I²S amp data | MAX98357A `DIN` |
| 18 | `RELAY_IN` | Relay control (active high) | Relay `IN` |
| 0 | — | BOOT button: start/stop session, provisioning | on-board |
| 39 / 40 | — | Volume down / up | on-board |
| 47 | — | Touch button: push-to-talk | on-board |
| 48 | — | On-board RGB LED | on-board |

Not GPIO-driven:

- **Display backlight (`BLK`)** is tied to 3.3 V, so the panel is always lit and no pin is spent on it
  (`DISPLAY_BACKLIGHT_PIN = GPIO_NUM_NC`).
- **Relay coil supply** comes from 3.3 V; GPIO18 only drives the module's input, never the coil.

## 6. PCB Design

The breadboard was replaced by a **custom carrier board** that the dev board plugs into through two
1×22 female headers, so the module itself stays removable.

| Parameter | Value |
|---|---|
| Outline | **100 × 100 mm**, 2 layers, FR-4, 1.6 mm, 1 oz copper |
| Corners | **R5 mm**, drawn as real arcs in the board outline |
| Mounting | 4 × Ø3.2 mm non-plated holes, 5 mm from each edge (concentric with the R5 corners) |
| Standoff | 15 mm, leaving 3 mm clearance under the tallest back-side module |
| Display | ST7789 socketed on the front, 8-pin header on the left short edge |
| Back side | AHT20 and MAX98357A, both socketed; AHT20 placed away from the amplifier's heat |
| Antenna | keep-out zone over the dev board's antenna, no copper, no components |
| Actuation | Relay connector on the edge; speaker wires go straight to the amplifier terminals |

**What lives in this repository.** `PCB_Design/` holds a complete KiCad reference implementation —
schematic, board, custom footprints, netlist, BOM, dimension tables, layout/3D renders and the
audit reports:

| File | Content |
|---|---|
| `PCB_Design/Eliya_Carrier.kicad_sch` / `.kicad_pcb` | Schematic and board |
| `PCB_Design/docs/Schematic_Audit_2026-11-23.md` | Pin-by-pin schematic ↔ PCB ↔ firmware audit |
| `PCB_Design/docs/Pin_Net_Map.md` / `.xlsx` | Connector pin → net → GPIO mapping |
| `PCB_Design/docs/SelfCheck.md` | Geometry self-check (clearance, keep-outs, hole spacing) |
| `PCB_Design/docs/preview_*.png` | Layout and 3D renders |

> These renders are **CAD output, not photographs** — they show the designed geometry, not the
> assembled board.

**Revision history (honest errata).** Rev A was fabricated and assembled; bringing it up found three
mechanical/interface defects that are *not* present in the current schematic:

1. The display header footprint used the common `VCC, GND, CS, RES, DC, SDA, SCL, BLK` order, while
   the actual module is silkscreened `GND, 3V3, SCL, SDA, RES, DC, CS, BLK` — the socket was mirrored.
2. The microphone was laid out as two separate 1×3 headers whose pitch did not match the module, so
   the module could not be seated.
3. The first outline had no corner radius and no mounting holes.

Rev B (the schematic in this repository) corrects all three, and the production files were finished
in LCEDA Professional. The upstream KiCad reference design is kept here because it documents the
layout reasoning and the clearance calculations.

## 7. Wiring and Connections

### Display — ST7789, 8-pin header (module silkscreen order)

| Pin | Module label | Connect to | Net |
|---:|---|---|---|
| 1 | `GND` | GND | `GND` |
| 2 | `3V3` | 3.3 V | `VCC` |
| 3 | `SCL` | GPIO12 | `LCD_SCLK` |
| 4 | `SDA` | GPIO11 | `LCD_MOSI` |
| 5 | `RES` | GPIO14 | `LCD_RES` |
| 6 | `DC` | GPIO13 | `LCD_DC` |
| 7 | `CS` | GPIO10 | `LCD_CS` |
| 8 | `BLK` | 3.3 V (always on) | `VCC` |

> The pin order above is the module's **actual** silkscreen order. Many 2.4" ST7789 modules start
> with `VCC` instead — wiring those as if they were this one reverses power and ground.

### Microphone — INMP441

| Module pin | Connect to |
|---|---|
| `VDD` | 3.3 V |
| `GND` | GND |
| `SCK` | GPIO4 |
| `WS` | GPIO5 |
| `SD` | GPIO6 |
| `L/R` | **GND** (selects left channel) |

### Amplifier — MAX98357A

| Module pin | Connect to |
|---|---|
| `VIN` | 3.3 V |
| `GND` | GND |
| `SD` | 3.3 V (always enabled) |
| `GAIN` | **floating** (fixed gain) |
| `DIN` | GPIO17 |
| `BCLK` | GPIO15 |
| `LRC` | GPIO16 |

The speaker connects **directly to the module's `OUT+` / `OUT−` terminals**. That output is a
bridge-tied load: **neither terminal may be tied to ground**, and the carrier board deliberately has
no speaker connector of its own.

### Climate sensor — AHT20

| Module pin | Connect to |
|---|---|
| `VCC` | 3.3 V |
| `GND` | GND |
| `SDA` | GPIO8 |
| `SCL` | GPIO9 |

### Relay

| Module pin | Connect to |
|---|---|
| `VCC` | 3.3 V |
| `GND` | GND |
| `IN` | GPIO18 |

The relay's `COM` / `NO` / `NC` screw terminals stay on the relay board and switch the lamp circuit;
they are not routed on the carrier PCB.

## 8. Firmware Environment

| Item | Version / value |
|---|---|
| Framework | **ESP-IDF 5.5.5** (`idf: >=5.5.2`) |
| Target | `esp32s3` |
| Board profile | `CONFIG_BOARD_TYPE_BREAD_COMPACT_WIFI=y` |
| UI | **LVGL 9.5** + `esp_lvgl_port` 2.8 |
| Audio | `esp_codec_dev` 1.5.6, simplex I2S |
| Wake word | `esp-sr` 2.4.7 (AFE) |
| Flash | 16 MB, custom table `partitions/v2/16m.csv` (dual 4 MB OTA + 8 MB asset partition) |
| PSRAM | 8 MB octal, 80 MHz |
| Language | `CONFIG_LANGUAGE_ZH_CN=y` |
| Base project | [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) (MIT), pinned at `66bf9f7` |

`sdkconfig` is committed on purpose: it pins the board type, partition table, font sizes and PSRAM
mode so a fresh clone reproduces the tested binary instead of silently building a different one.

## 9. Build and Flash Instructions

**Prerequisites**

- ESP-IDF **5.5.x** installed and exported (`idf.py` on `PATH`).
  On Windows: run `export.bat` from the IDF directory, or use the IDF PowerShell shortcut.
- A USB-C data cable connected to either port of the DevKitC-1.

**Build**

```bash
git clone https://github.com/Mrsong503/Eliyas-Mind-ESP32-S3.git
cd Eliyas-Mind-ESP32-S3

idf.py set-target esp32s3     # first checkout only; sdkconfig is already provided
idf.py build
```

The first build pulls the component manager dependencies (LVGL, ESP-SR, codec, fonts) and takes a
few minutes; later builds are incremental.

**Flash and monitor**

```bash
idf.py -p COM5 flash monitor   # Windows
idf.py -p /dev/ttyUSB0 flash monitor   # Linux/macOS
```

If flashing fails with a connect error, hold **BOOT**, tap **RST**, release **BOOT**, then retry.

> Note for paths containing non-ASCII characters: ESP-IDF's CMake/Kconfig step can fail on such
> paths on Windows. `scripts/build_aht20.py` documents a workaround (build from an ASCII path) and
> is kept for reference.

## 10. Configuration Instructions

**Wi-Fi — nothing to configure in the repository.**
Credentials are provisioned at runtime (BluFi / XiaoZhi app) and stored in NVS on the device. The
firmware never contains an SSID or password, and this repository contains none either.

**Weather location.** Edit `main/boards/bread-compact-wifi/config.h`:

```c
#define WEATHER_CITY_NAME  "Chengdu"
#define WEATHER_LATITUDE   30.8106
#define WEATHER_LONGITUDE  103.8878
```

Leave them empty/zero and the UI shows "city not configured" and performs no network request. There
is no IP-based geolocation and no default city.

**Pins.** All pin assignments live in the same `config.h`. Changing a pin requires a matching change
in the carrier board, so treat that file as the single source of truth.

**Refresh rates.** Outdoor weather is fetched every 15 minutes (the upstream model only updates every
15 minutes, so polling faster just burns the free quota). Indoor AHT20 is read every 10 seconds —
it is a local sensor and costs nothing.

**Data attribution.** Weather data comes from [Open-Meteo](https://open-meteo.com/) under CC BY 4.0.
The attribution is intentionally kept off the small screen and belongs in the project documentation
(and in any slide or paper that reproduces the dashboard).

## 11. Functional Verification

Verified on the assembled device over serial (`idf.py monitor`) and by direct observation.

| Function | Evidence |
|---|---|
| Boot safe state | `LampController: boot safe state: GPIO18=LOW (power=false)` on every reset |
| Relay actuation by voice | `MCP: tools/call received: self.lamp.turn_on` → `LampController: execute: GPIO18 -> 1 (power=true, changed=true, readback=1)`; audible relay click, lamp lights |
| Lamp off by voice | `execute: GPIO18 -> 0 (power=false, changed=true, readback=0)`; relay releases |
| State query | `self.lamp.get_state` returns the pin-synchronised state, no re-sync needed |
| Spoken confirmation | Model replies in its own words (e.g. "灯已开。"), no fixed template, no hardware disclaimer |
| MCP registration | `tools/list(ai=1): 7 tool(s)` with the lamp and sensor tools present |
| Indoor climate | AHT20 readings rendered on the dashboard; `self.sensor.get_temperature_humidity` returns live values |
| Outdoor weather | `HomeWeather: weather updated: 16.6°C code=3 is_day=1`; glyph and temperature update on screen |
| Time sync | Cloud time applied at boot; before sync the UI shows `--:--` / "time not synced" |
| Audio output | Speech playback through MAX98357A and the 4 Ω speaker |
| Wi-Fi stability | `Setting WiFi power save level: PERFORMANCE (NONE)`; power save is overridden because the device is mains-powered and TLS handshakes were timing out in low-power mode |

Not verified / not claimed: microphone capture on the **Rev A carrier board** (header pitch defect —
worked on the breadboard), and any long-term reliability or thermal data.

## 12. Project Structure

```
.
├── main/
│   ├── boards/
│   │   ├── bread-compact-wifi/          # board profile used by this build
│   │   │   ├── config.h                 # pins, panel geometry, weather location
│   │   │   ├── compact_wifi_board.cc    # board init, AHT20 accessor, MCP sensor tool
│   │   │   └── aht20_sensor.{h,cc}      # bit-banged I²C driver
│   │   └── common/
│   │       └── lamp_controller.h        # GPIO18 relay + read-back verification + MCP tools
│   ├── display/
│   │   ├── st7789_home_display.{h,cc}   # desk dashboard (LVGL, absolute layout)
│   │   ├── home_weather.{h,cc}          # Open-Meteo fetch task + snapshot
│   │   ├── weather_icons.{h,c}          # 8 × 40×40 ARGB8888 glyphs, 4× supersampled
│   │   └── lvgl_display/                # shared LVGL plumbing from upstream
│   ├── mcp_server.{h,cc}                # MCP tool registry / JSON-RPC
│   └── ...
├── PCB_Design/                          # KiCad reference design + audits + renders
│   ├── Eliya_Carrier.kicad_sch/.kicad_pcb
│   └── docs/                            # netlist, BOM, pin map, layout, 3D, audit reports
├── partitions/v2/16m.csv                # 16 MB flash layout (dual OTA + asset partition)
├── scripts/                             # helper scripts (asset generation, build wrapper)
├── sdkconfig                            # committed, pins the tested configuration
└── docs/                                # upstream documentation (see UPSTREAM_README.md)
```

## 13. Future Improvements

**Hardware**
- Rev B carrier: corrected display header order, single 2×3 microphone socket, R5 corners and mounting
  holes — all already in the current schematic, pending the next fabrication run.
- Add reverse-polarity and ESD protection on the 3.3 V rail feeding the amplifier.
- Widen the 3.3 V trunk: the current 0.254 mm signal-class trace is thin for the amplifier's peak current.

**Firmware**
- Cache weather to NVS so a reboot does not blank the outdoor panel until the first fetch completes.
- Add a second dashboard page (forecast) on long-press, now that the layout has room.
- Move the AHT20 to hardware I²C once a free peripheral is available, removing the bit-bang timing.
- Expose the light-bar brightness as a persisted setting so "night mode" does not need a re-flash.

**Tooling**
- Replace the Python geometry scripts with `kicad-cli` DRC in CI so the board is checked on every commit.
- Add a hardware-in-the-loop smoke test that flashes, boots, and asserts on the `readback=` log line.

## 14. License and Attribution

This project is released under the **MIT License** — see [LICENSE](LICENSE). The original copyright
notice of the upstream project is retained.

- Built on **[xiaozhi-esp32](https://github.com/78/xiaozhi-esp32)** (MIT, © Shenzhen Xinzhi Future
  Technology Co., Ltd. and contributors). Upstream documentation is archived at
  [`docs/UPSTREAM_README.md`](docs/UPSTREAM_README.md).
- Weather data by **[Open-Meteo.com](https://open-meteo.com/)** (CC BY 4.0).
- Fonts: upstream `78/xiaozhi-fonts` (LVGL Montserrat + a 6845-glyph CJK subset). Weather glyphs in
  this repository were generated from scratch and are covered by the project license.

If you reuse the hardware design, note that it switches mains voltage through a relay — that part of
the circuit is not isolated on the low-voltage side and should not be treated as a finished product.
