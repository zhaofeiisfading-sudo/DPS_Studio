# PDV Studio CLI / Agent 快速参考（Windows v0.2.2）

> 面向 Codex、Antigravity、Claude Code 等自动化 Agent 及终端用户，提供无界面 5 文件标准导出与批量调用指南。（普通研究人员图文指南请查看同目录下的 `说明书.pdf`。）

---

## 1. CLI 安装状态与 PATH 配置

> **核心说明**
> - **CLI 已随软件安装，无需额外单独安装**。运行 `PDV-Studio-Setup-x64.exe` 时，`<安装目录>\pdv.exe`、`launchers\*.bat`（桌面一键拖放脚本，现支持**直接拖入整个文件夹做多后缀批量处理**）与 `skills\pdv-studio\SKILL.md` 会默认随主程序一并安装。
> - 安装向导仅将 **Add command-line tool (pdv) to current user PATH** 设为可选项（默认未勾选）。安装时勾选并重开终端，即可直接输入 `pdv`。

### 校验当前是否可用

```powershell
pdv --version
Get-Command pdv
```

正常应返回 `pdv 0.2.2` 及 `pdv.exe` 所在路径。若未勾选 PATH，可在安装目录重新运行安装程序勾选 `Add command-line tool (pdv) to current user PATH`，或用 `& "D:\Programs\PDV Studio\pdv.exe" --version`（实际目录以安装路径为准）直接调用。

---

## 2. 最小可用命令（PowerShell 注意事项）

> [!CAUTION]
> **PowerShell 常见写法误区提醒**：帮助文档中的 `<...>` 与 `[...]` 仅表示占位符，**实际输入命令时切勿带 `<`、`>` 或 `[`、`]` 符号**！在 PowerShell 中直接写 `<D:\...>` 会触发 `< 运算符保留供将来使用` 报错。

### ① 检查数据结构（只读，不修改原文件）

```powershell
pdv inspect "D:\test\raw\shot01.dat"
```

输出含 SHA-256、分隔符（逗号 / Tab / 空格 / 分号）、编码、表头推测与样例行（**列索引从 0 开始**）。

### ② 单文件最快命令（推荐 `--auto-columns`）

适用于最常见的 **2–4 列文件**（第 0 列时间，第 1–3 列信号；自动识别 `.csv`/`.dat` 分隔符与表头）：

```powershell
pdv analyze "D:\test\raw\shot01.dat" --auto-columns `
  --time-unit s --voltage-units V `
  --wavelength-m 1.55e-6 --angle-deg 0 --window-material LiF `
  --out "D:\test\out\shot01"
```

- 常用可选参数：
  - **STFT 与信号预处理**（默认普通 STFT `detrend_applied=false`，无附加滤波；去均值与滤波可独立同时启用）：`--stft-detrend` / `--no-stft-detrend`（STFT 逐窗去均值）、`--preprocess-demean` / `--no-preprocess-demean`（整段去直流均值）、`--preprocess-filter {none,demean,highpass,lowpass,bandpass,remove_sinusoid}`、`--preprocess-order 4`、`--preprocess-low-freq-hz 5e7`、`--preprocess-high-freq-hz 5e9`、`--preprocess-median-samples 3`
  - `--min-freq-hz` / `--max-freq-hz`（未手动指定 `--min-freq-hz` 时，若因低频边界峰导致通过率 `< 5%`，会自动按 `[0.20, 0.35, 0.50]` GHz 阶梯重试并在 `--out` 只输出 1 份最终结果；传 `--no-auto-band-retry` 关闭）
  - `--time-origin event --event-reference-time-s 1.2e-7`（以起跳时刻为时间零点）
  - `--no-pre-event-display`（关闭 `velocity_display.csv` 的事件前零平台）
  - `--acceleration`（默认**关闭**加速度，传此参数才额外生成 `acceleration.csv`）
  - `--full-diagnostics`（仅排障需要时额外导出包含 Dolan 2010 `velocity_uncertainty_m_s` 的 `<tok>_detail.csv`）

### ③ 配置文件（`.toml` 或 `.json`，可直接由桌面 GUI「保存配置…」导出）与多格式目录批量处理

```toml
# config.toml（支持混合 .csv / .dat 目录 --auto-columns 批量自动识别）
auto_columns = true
time_unit = "s"
voltage_units = "V"
vacuum_wavelength_m = 1.55e-6
measurement_angle_deg = 0.0
window_material = "LiF"
# 可选去均值与预处理（默认均为关闭 / none）：
stft_detrend = false
preprocess_demean = false
preprocess_filter = "none"
```

```powershell
# 同时批量处理同一文件夹内的 .csv、.dat 和 .txt 文件：
pdv batch "D:\test\raw" --config "D:\test\config.toml" --out "D:\test\out" --pattern "*.csv;*.dat;*.txt"
```

（若各文件列号或单位完全一致，也可在 `config.json` / `config.toml` 中改用显式 `"time_column": 0` 与 `"voltage_columns": {"pdv_channel_1": 1}`；`time_unit` 支持 `s|ms|us|ns|ps`；`voltage_units` 支持 `V|mV`；`window_material` 支持 `LiF`、`none` 或已保存自定义预设。）

---

## 3. 输出目录结构与 3 条速度 CSV 语义

```text
results\shot01\
├── velocity_raw.csv        # 全时间网格原始工作速度（未门控、未平滑，列名 <tok>_raw_velocity_m_s）
├── velocity_gated.csv      # 全时间网格严格门控速度（仅 measured 帧有数；未通过帧为空白单元格 ""）
├── velocity_display.csv    # 【绘图推荐 · 全程不断线】主事件起跳归零 + measured 平滑桥接 + 相干工作脊线回填（已抑制贴底/尾端飞点）
├── run_summary.json        # 实验条件、质量与 Dolan 2010 不确定度、display_processing 溯源与告警
└── spectrogram_ridge.png   # 时频图 + 灰虚线工作脊线 + 红实线正式门控脊线总览（多通道纵向堆叠）
```

> - **`velocity_display.csv` 自 v0.2.2 起默认无断点且内置飞点抑制**：优先以主有效事件作为起跳归零锚点，在缺口与事件尾段过滤 `PEAK_AT_BAND_BOUNDARY` / 非相干跳变，仅保留相干工作脊线并用端点插值/保持维持曲线连续，可直接在 OriginPro / Excel 中出图；所有回填、保持与抑制区间完整记录于 `run_summary.json["display_processing"]` 中。
> - **严格科研定标对比请用 `velocity_gated.csv`**：不会填充未通过门控的区间，保持科研诚信与空白 `""` 单元格。

### 安装目录关键文件

```text
<安装目录>\PDV Studio\
├── PDV Studio.exe             # 桌面 GUI 主程序（含 批量处理…、微调边界模式、信号预处理…、±1σ 不确定度）
├── pdv.exe                    # 命令行入口（禁止脱离 _internal\ 单独复制）
├── launchers\                 # 桌面一键拖放脚本（支持拖入单个/多个文件或整个波形文件夹批量跑）
├── _internal\                 # 共享运行时（含 configs\pdv_studio_defaults.toml）
├── skills\pdv-studio\SKILL.md # Agent 专用工作流规范
└── userdata\                  # 设置、窗口预设、缓存与日志
```

---

## 4. Agent 必守规则

- **向研究人员确认实验条件**：通道单位、波长、角度与窗口材料必须真实确认，禁止猜数。
- **禁止自写替代算法**：统一调用 `pdv inspect` / `pdv analyze` / `pdv batch`。
- **路径隔离与只读保护**：绝不修改 `data/raw/` 原始波形，禁止将 `--out` 或 `PDV_STUDIO_USERDATA_DIR` 指入 `data/raw/` 或互相嵌套。
- **读取摘要**：分析后务必检查 `run_summary.json` 中的 `quality`（通过率及 `dolan_2010_uncertainty`）、`display_processing`（桥接与回填区间）和 `warnings`。
