# 早期 KiCad 载板草稿（Draft P2）· 历史说明

> **历史归档，不是最终生产版本。** 本目录保留早期 KiCad 阶段的载板草稿与审查资料，仅用于记录设计迭代过程。

- 阶段：早期 KiCad 草稿（Draft P2），**100 × 100 mm，四角 R5**，1.6 mm / 2 层 / 1 oz
- PCB 状态：仅完成板框、封装布局与网络定义，**尚未布线**（`Eliya_Carrier.kicad_pcb` 中走线段数为 0），属于可行性推演，**不可直接投产**
- 与最终版的关系：后续改用嘉立创 EDA 专业版重做；**当前最终打样设计为 99 × 99 mm、四角 R5.08、已完成布线**的嘉立创 EDA 工程，位于 `../../eda/`（脱敏公开版）

## 目录内容（原有 60 个文件全部保留，未修改内容）

| 路径 | 内容 |
|---|---|
| `Eliya_Carrier.kicad_pro` / `.kicad_sch` / `.kicad_pcb` | 早期 KiCad 工程、自动生成原理图、未布线 PCB |
| `README.md` | 原 PCB_Design 目录的说明（Draft P2 状态原文；替代早期放在仓库根目录的同名说明） |
| `docs/` | 尺寸统计、网表、BOM、布局方案、审查报告与渲染图 |
| `fp-lib/` | 早期自定义封装（连接器、机械轮廓、0805 无源件） |
| `tools/` | 早期设计/渲染脚本 |

## 预览（早期草稿，非最终生产设计）

![早期 KiCad 草稿正面布局](docs/preview_front_2x.png)

![早期 KiCad 草稿 3D 轴测](docs/preview_3d_front_14x.png)

## 相关链接

- 最终嘉立创 EDA 工程：`../../eda/`
- 原理图 PDF：`../../schematic/schematic-preview.pdf`
- PCB 铜层预览：`../../pcb/pcb-top.png`、`../../pcb/pcb-bottom.png`
- 素材来源说明：`../../ASSET_SOURCES.md`
