# PDV Studio (DPS Studio)

<p align="center">
  <strong>Photonic Doppler Velocimetry (PDV / DPS) Signal Analysis Suite</strong><br />
  光子多普勒测速（PDV / DPS）桌面端与命令行信号分析软件
</p>

<p align="center">
  <a href="#中文">中文说明</a> ·
  <a href="#english">English</a> ·
  <a href="docs/user_manual/PDV_Studio_极简使用说明书.pdf">极简说明书 (PDF)</a> ·
  <a href="docs/user_manual/PDV_Studio_AI_操作与教学说明书.md">完整操作与 AI 教学手册 (MD)</a> ·
  <a href="docs/RELEASE_NOTES_0.2.2.md">v0.2.2 Release Notes</a>
</p>

---

## 中文

**PDV Studio**（仓库名 `DPS_Studio`）是一款面向冲击波物理与动态加载实验的 **PDV / DPS 光子多普勒测速信号分析软件**，同时提供 **中文/英文双语桌面端（PySide6 + PyQtGraph）** 与 **无头命令行 / 批量处理工具（`pdv` CLI）**。

### 核心特性

- **清晰直观的 4 步桌面分析流程**：`1 数据与时频` → `2 脊线提取` → `3 速度结果` → `4 复核与导出`，零隐藏黑箱。
- **默认普通 STFT + 独立去均值与即时滤波**：默认普通 STFT（`detrend=False`）避免无信号段产生宽带伪脊；「去直流均值」与「STFT 去均值」作为独立开关，可与零相 Butterworth 高通/低通/带通、中值去刺、静态正弦去除自由组合并实时刷新。
- **自动提取 + 人工上下边界微调**：支持连续性辅助自动脊线追踪，以及人工绘制/微调上下边界（再次进入编辑保持原端点，支持连续拖动端点、线段插点、右键/Shift+左键删点与独立重绘）。
- **脊线与速度逐帧严格对齐**：单文件交互视图与单文件导出直接输出窗口与角度修正后的正常 STFT 脊线，不再做默认门控裁剪或跨缺口假插值；**起跳前平台**仅在显式选定起跳点且手动勾选时生效；质量门控平滑补齐仅用于批量处理（`批量处理…` / `pdv batch`）。
- **物理修正、加速度与不确定度**：内置 **LiF 窗口** 与可持久化保存的 **自定义窗口材料公式**、观测角修正、**速度差分 / 局部线性拟合 / Dechirp** 加速度估计，以及 **Dolan (2010) `±1σ` 速度不确定度**。
- **批量处理与一键脚本**：桌面端「批量处理…」与随包拖拽 `.bat` 脚本均支持混合格式（`*.csv;*.dat;*.txt`）目录批处理，并支持 `.toml` / `.json` 参数配置导出与复用。
- **内置自动更新**：Windows 安装版支持在 `帮助 → 检查更新…` 中直接检测 GitHub Releases、校验 SHA-256 并安全原位升级（完整保留用户配置与自定义材料）。

### 快速开始（Windows 桌面版，推荐）

1. 前往本仓库右侧 **[Releases](https://github.com/zhaofeiisfading-sudo/DPS_Studio/releases)** 页面下载最新版：
   - **完整压缩包** `PDV_Studio_v0.2.2_Windows.zip`：内含安装程序、5 页极简图文《说明书.pdf》、详尽 AI 手册与两个一键拖拽分析 `.bat` 脚本（推荐首次下载）。
   - **独立安装程序** `PDV-Studio-Setup-x64.exe`：仅安装或原位升级软件本体。
2. 双击 `PDV-Studio-Setup-x64.exe` 完成安装（默认当前用户目录，无需管理员权限）。
3. 启动 **PDV Studio**（界面支持在 `设置 → 语言` 中随时切换简体中文 / English）。
4. 后续升级只需在软件内点击 `帮助 → 检查更新…`。

### 桌面端 4 步分析流程

1. **数据与时频**：打开 `.csv` / `.dat` / `.txt` 波形，确认列映射与时间/电压单位；拖动蓝色**左右边界**框选分析时间段，按需开启预处理并点击 `计算时频图`（或直接点击顶部 `快速分析`）。
2. **脊线提取**：在时频图上拖动**四条边界**微调搜索时间与分析上下限（框内拖动平移视图，不会跳回全谱）；可选择 `自动` 或 `人工范围`（绘制上下边界），点击 `确认区域并继续分析`。
3. **速度结果**：核对激光波长（nm）、窗口材料（如 LiF / 无窗口 / 自定义）与探测角度；按需在 `起跳点判断` 中自动检测或手动输入起跳时间并决定是否开启起跳前平台；可同步查看 `加速度曲线` 与 `±1σ 不确定度`。
4. **复核与导出**：选择结果来源、通道、时间零点（`起跳归零` / `绝对时间`）及是否 `采用起跳前平台`，点击 `导出结果` 输出 Origin/Excel 可直接绘图的 CSV 与元数据 JSON。

### 命令行与批量处理（`pdv` CLI）

安装 Windows 安装版后，安装目录中附带无头命令行程序 `pdv.exe`；源码环境中也可直接使用 `pdv` 或 `python -m dps_studio.cli`：

```powershell
# 1. 探测波形文件列数、分隔符与采样率
pdv inspect path\to\shot.csv

# 2. 单文件分析（需显式指定实验条件：波长、窗口、探测角）
pdv analyze path\to\shot.csv --auto-columns --time-unit s --voltage-units V `
  --wavelength-m 1.55e-6 --angle-deg 0 --window-material LiF --out out_dir

# 3. 文件夹批量分析（混合格式 *.csv;*.dat;*.txt）
pdv batch path\to\shots_dir --config params.json --pattern "*.csv;*.dat;*.txt" --out batch_out
```

每次 CLI 分析都会生成统一的 **5 文件结果包**：

| 文件 | 说明 |
| --- | --- |
| `velocity_raw.csv` | 未经门控删减的连续修正速度（与 STFT 脊线逐帧对应） |
| `velocity_gated.csv` | 经频谱质量门控筛选后的正式速度（不可靠帧保留 `NaN`） |
| `velocity_display.csv` | 面向绘图的最终显示速度（单文件默认直出 STFT 脊线；批量模式含门控平滑补齐） |
| `run_summary.json` | 完整运行元数据、物理修正参数、质量统计与来源校验 SHA-256 |
| `spectrogram_ridge.png` | 时频图与脊线叠加快速预览图 |

### 说明书与文档

- **给人类看的极简说明书（5 页图文 PDF）**：[docs/user_manual/PDV_Studio_极简使用说明书.pdf](docs/user_manual/PDV_Studio_极简使用说明书.pdf)
- **给 AI / 进阶用户看的详尽手册（Markdown）**：[docs/user_manual/PDV_Studio_AI_操作与教学说明书.md](docs/user_manual/PDV_Studio_AI_操作与教学说明书.md)
- **AI Agent 调用速查**：[docs/README_for_agent.md](docs/README_for_agent.md)
- **版本更新说明**：[docs/RELEASE_NOTES_0.2.2.md](docs/RELEASE_NOTES_0.2.2.md)
- **Windows 新手源码配置指南**：[docs/deployment/WINDOWS_BEGINNER_INSTALL_GUIDE.md](docs/deployment/WINDOWS_BEGINNER_INSTALL_GUIDE.md)

### 源码运行与开发

环境要求：**Python 3.12 – 3.13**。

```powershell
# 创建并安装开发依赖
conda env create -f environment.yml
conda activate dps-studio
pip install -e ".[dev]"

# 启动桌面端
python -m dps_studio.gui

# 运行测试、静态检查与仓库卫生检查
pytest
ruff check src tests
mypy src
python -B scripts/maintenance/check_repo_hygiene.py
```

Windows 安装包构建入口位于 [scripts/build/build_windows_installer.py](scripts/build/build_windows_installer.py)（需本机已安装 Inno Setup `ISCC.exe`）。

### 物理处理链路与数据原则

```text
原始时间-电压波形 -> 列映射与 SI 单位换算 -> 可选预处理 -> STFT 与候选峰 -> 脊线追踪与亚像素细化
-> 频谱质量诊断 -> 表观速度 -> 探测角与窗口修正 -> 显示与导出
```

- 严格只读原始数据，绝不修改或删除 `data/raw/`。
- 表观速度与修正速度严格分离；激光波长、探测角与窗口材料必须由实验人员明确确认，软件绝不静默猜测实验物理条件。

---

## English

**PDV Studio** (`DPS_Studio`) is a desktop and command-line analysis suite for **Photonic Doppler Velocimetry (PDV / DPS)** waveforms in shock-physics and dynamic-loading experiments. It provides a **bilingual (Simplified Chinese / English) desktop GUI** built on PySide6 + PyQtGraph alongside a **headless CLI (`pdv`)** for scripting and batch processing.

### Key Features

- **Streamlined 4-Step Desktop Workflow**: `1 Data & STFT` → `2 Ridge Extraction` → `3 Velocity Results` → `4 Review & Export`, keeping every physical step transparent.
- **Plain STFT Default + Independent Demean & Live Filtering**: Uses plain STFT (`detrend=False`) by default to prevent broadband ridge noise on quiet pre-onset baselines. Whole-waveform DC removal (`Remove DC mean`) and per-window `STFT detrend` are independent switches that combine freely with zero-phase Butterworth highpass/lowpass/bandpass, median despiking, and static sinusoid removal, updating live in the UI.
- **Automatic Tracking + Persistent Manual Boundary Adjustment**: Supports continuity-assisted automatic ridge extraction as well as interactive upper/lower boundary editing (re-entering edit mode preserves vertices for continuous dragging, segment click to insert, right-click / Shift+click to remove, and a separate `Redraw` control).
- **Direct Ridge-Aligned Velocity & Strict Explicit-Onset Plateau**: Single-file GUI views, Step 4 preview/export, and `pdv analyze` output the exact window- and angle-corrected STFT ridge frame-for-frame without default gating removal, smoothing, or gap interpolation. The pre-onset plateau applies **only** when an explicit onset time is selected and enabled. Quality-gated gapless display is scoped strictly to batch processing (`Batch Processing…` / `pdv batch`).
- **Optical Corrections, Acceleration & Uncertainty**: Built-in **LiF** window correction plus persistent **custom window parameter presets**, probe-angle correction, **Velocity Difference / Local Linear Fit / Dechirp** acceleration estimators, and **Dolan (2010) pointwise `±1σ` velocity uncertainty**.
- **Batch Processing & Parameter Portability**: Built-in GUI `Batch Processing…`, drag-and-drop Windows `.bat` launchers (`*.csv;*.dat;*.txt`), and `.toml` / `.json` configuration save/load.
- **Built-in Auto-Updater**: Installed Windows builds check GitHub Releases via `Help → Check for Updates…`, verify the installer SHA-256 checksum, and perform an in-place upgrade while preserving `userdata/` configs and custom material presets.

### Quick Start (Windows Installer — Recommended)

1. Download the latest release from **[GitHub Releases](https://github.com/zhaofeiisfading-sudo/DPS_Studio/releases)**:
   - **Full Bundle (`PDV_Studio_v0.2.2_Windows.zip`)**: Includes the x64 installer, the concise 5-page illustrated PDF manual, the detailed AI/reference Markdown manual, and two drag-and-drop `.bat` launchers (recommended for first-time users).
   - **Standalone Installer (`PDV-Studio-Setup-x64.exe`)**: Direct installer / in-place updater.
2. Run `PDV-Studio-Setup-x64.exe` (installs per-user by default; no administrator privileges required).
3. Launch **PDV Studio** (switch between Chinese and English anytime under `Settings → Language`).
4. For future updates, use `Help → Check for Updates…`.

### 4-Step Desktop Workflow

1. **Data & STFT**: Load `.csv` / `.dat` / `.txt` waveforms, verify column mapping and units, drag the left/right blue region borders to set the analysis interval, optionally enable preprocessing, and click `Compute STFT` (or `Quick Analysis`).
2. **Ridge Extraction**: Drag the four search-region borders on the spectrogram to adjust time and frequency limits (dragging inside pans the view without resetting zoom); choose `Auto` or `Manual Range` and click `Confirm Region & Continue`.
3. **Velocity Results**: Confirm laser wavelength (nm), window material (`LiF` / `None` / custom), and probe angle; optionally detect or enter an onset time under `Onset Detection` and toggle the pre-onset plateau; inspect `Acceleration` and `±1σ Uncertainty`.
4. **Review & Export**: Select result source, channel, time origin (`Event = 0` / `Absolute time`), and `Use pre-onset plateau`, then click `Export Results` for Origin/Excel-ready CSVs and metadata JSON.

### CLI & Batch Processing (`pdv`)

Both the installed Windows runtime (`pdv.exe`) and source environment (`pdv` / `python -m dps_studio.cli`) support headless execution:

```powershell
# 1. Inspect columns, delimiter, and sample rate
pdv inspect path\to\shot.csv

# 2. Single-file analysis with explicit experimental conditions
pdv analyze path\to\shot.csv --auto-columns --time-unit s --voltage-units V `
  --wavelength-m 1.55e-6 --angle-deg 0 --window-material LiF --out out_dir

# 3. Folder batch analysis (*.csv;*.dat;*.txt)
pdv batch path\to\shots_dir --config params.json --pattern "*.csv;*.dat;*.txt" --out batch_out
```

Each CLI run outputs a unified **5-file result bundle**:

| File | Description |
| --- | --- |
| `velocity_raw.csv` | Continuous corrected velocity directly matching the STFT ridge |
| `velocity_gated.csv` | Quality-gated formal velocity (unreliable frames remain `NaN`) |
| `velocity_display.csv` | Display velocity (direct STFT ridge in single-file mode; gated/gapless in batch mode) |
| `run_summary.json` | Complete run metadata, optical parameters, quality diagnostics, and input SHA-256 |
| `spectrogram_ridge.png` | Quick-look spectrogram with overlaid ridge |

### Manuals & Documentation

- **Concise Human Guide (5-page PDF, Chinese)**: [docs/user_manual/PDV_Studio_极简使用说明书.pdf](docs/user_manual/PDV_Studio_极简使用说明书.pdf)
- **Comprehensive Reference & AI Teaching Manual (Markdown, Chinese)**: [docs/user_manual/PDV_Studio_AI_操作与教学说明书.md](docs/user_manual/PDV_Studio_AI_操作与教学说明书.md)
- **Agent Quick Reference**: [docs/README_for_agent.md](docs/README_for_agent.md)
- **Release Notes**: [docs/RELEASE_NOTES_0.2.2.md](docs/RELEASE_NOTES_0.2.2.md)
- **Windows Source Setup Guide**: [docs/deployment/WINDOWS_BEGINNER_INSTALL_GUIDE.md](docs/deployment/WINDOWS_BEGINNER_INSTALL_GUIDE.md)

### Running from Source & Development

Requires **Python 3.12 – 3.13**.

```powershell
conda env create -f environment.yml
conda activate dps-studio
pip install -e ".[dev]"

# Launch desktop GUI
python -m dps_studio.gui

# Run tests, lint, strict type checks, and repository hygiene checks
pytest
ruff check src tests
mypy src
python -B scripts/maintenance/check_repo_hygiene.py
```

The Windows installer build entry point is [scripts/build/build_windows_installer.py](scripts/build/build_windows_installer.py) (requires Inno Setup `ISCC.exe`).

### Physical Pipeline & Scientific Guardrails

```text
raw time-voltage -> column mapping & SI scaling -> optional preprocessing -> STFT & peaks
-> ridge tracking & sub-bin refinement -> spectral quality -> apparent speed
-> angle & window correction -> display & export
```

- Raw data under `data/raw/` is strictly read-only and never modified or relocated.
- Apparent and corrected velocities remain strictly separated; wavelength, probe angle, and window material must be explicitly confirmed by the researcher and are never silently inferred.
