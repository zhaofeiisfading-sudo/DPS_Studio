# PDV Studio v0.2.2

## 中文说明

### 主要更新

- **展示曲线默认无断点（`velocity_display.csv`）**：在完整保留 `velocity_raw.csv`（原始工作脊线）与 `velocity_gated.csv`（严格质量门控、仅 `measured` 帧有数且缺口留空 `""`）的前提下，`velocity_display.csv` 对窗内所有未被短缺口桥接（`<= 5` 帧）覆盖的区间及 `0` 有效帧文件统一由连续工作脊线回填并做段内保端点 `[1, 2, 1]/4` 平滑，即使默认批量参数也可直接导入 Origin / Excel 画出完整不断线曲线，同时在 `run_summary.json["display_processing"]` 中完整审计 `backfilled_frame_count` 与 `backfilled_intervals`。
- **桌面端批量处理（`批量处理…`）与混合后缀 CLI 批处理**：桌面主工具栏、菜单与一键拖放 `.bat` 均已接入文件夹批处理；GUI 弹窗支持直接使用当前界面参数（`--auto-columns`）或外部 `.toml`/`.json` 配置，实时进度表、取消与一键打开输出目录；`pdv batch` 支持分号/逗号分隔多后缀通配（如 `--pattern "*.csv;*.dat"`），一次性扫完同一目录下混合的 `.dat` 与 `.csv`。
- **时域信号预处理滤波（桌面端 & CLI）**：新增可选默认关闭的波形预处理，包括 `去直流均值 (demean)`、零相 Butterworth `高通 / 低通 / 带通滤波`（`sosfiltfilt`）、`中值去刺` 以及源自 Sandia SIRHEN 2.0 思想的 `去除静态正弦基线 (remove_sinusoid)`，并记录于 `run_summary.json` 中；桌面端支持“恢复原始波形”无损退回。
- **单页四视图总览（`四视图`）与一键参数配置保存/导入**：新增 `原始/预处理波形`、`分析区截取信号`、`时频谱图与脊线`、`连续速度曲线` 2×2 同步总览页；支持 `.toml` 与 `.json` 参数配置文件一键保存与导入，CLI 与 GUI 完全互通；参数变更后先前结果自动显示琥珀色“已失效请重算”提示条。
- **Dolan (2010) 动态速度不确定度评估**：新增逐点 ±1σ 动态速度不确定度（按 STFT 窗型与谱信噪比估算并经观测角与 Rigg 2014 LiF 公式传播），写入 `run_summary.json["quality"][channel]["dolan_2010_uncertainty"]`，并在桌面端 `速度曲线` 中提供可选 `±1σ 不确定度` 阴影带叠加显示。

### 回退与升级说明

- **Git 仓库安全锚点**：源码仓库已建立 `v0.2.1` 标签与 `backup/v0.2.1` 分支指向旧版基线，需要时可随时回退。
- **从 `v0.2.1` 升级**：通过软件内「帮助 → 检查更新…」或重新运行 `PDV-Studio-Setup-x64.exe` 原位覆盖安装即可，`<安装目录>\userdata\` 中的配置、自定义材料与预设完整保留。

---

## English Release Notes

### Highlights

- **Gapless `velocity_display.csv` by default**: While keeping `velocity_raw.csv` (raw continuous working ridge) and `velocity_gated.csv` (strictly `SignalState.MEASURED` with blank `""` gaps) intact, `velocity_display.csv` now backfills remaining in-window gaps (`> 5` frames, unmeasured tails, and 0-measured runs) from `continuous_corrected_velocity_m_s` with endpoint-preserving `[1, 2, 1]/4` smoothing and records `backfilled_frame_count` / `backfilled_intervals` in `run_summary.json["display_processing"]`.
- **Desktop GUI Batch Processing & Multi-Pattern CLI Globbing**: Added `Batch Process…` (`BatchAnalysisDialog`) to the toolbar and menus with live progress, cancellation, current GUI parameters (`--auto-columns`), or `.toml`/`.json` config import. `pdv batch --pattern "*.csv;*.dat"` (and the drag-and-drop `.bat` launchers when given a folder) now processes mixed `.csv`/`.dat`/`.txt` directories in one pass.
- **Opt-in Signal Preprocessing (`core/preprocessing`)**: Added `demean`, zero-phase Butterworth `highpass`/`lowpass`/`bandpass`, odd median spike filter, and SIRHEN-style `remove_sinusoid` static carrier removal across CLI flags, config files, and a collapsible GUI card with lossless raw restoration.
- **Single-Page 2×2 Quad Overview & Config Save/Load**: Added the synchronized 4-panel `Overview` tab (`OverviewQuadView`), `.toml`/`.json` config export/import compatible with `pdv`, and a stale-result warning banner when parameters change after a run.
- **Dolan (2010) Pointwise Velocity Uncertainty**: Reports window- and SNR-scaled ±1σ uncertainty (propagated through angle & LiF Rigg 2014 derivative) in `run_summary.json` and adds an opt-in `±1σ Uncertainty` shaded band toggle on `VelocityView`.
