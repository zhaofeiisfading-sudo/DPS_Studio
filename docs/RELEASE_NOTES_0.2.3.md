# PDV Studio v0.2.3

## 中文说明

### 主要更新

- **批量处理自动频带恢复（下边界防直流假峰 + 上边界自动防切顶）**：
  - 修复桌面端在已打开文件后点「批量处理（使用当前界面参数）」或使用界面导出配置时，因默认 `minimum_frequency_hz` / `maximum_frequency_hz` 被写成显式字段而意外锁死自动频带重试、导致强直流偏置波形输出全 0 的问题；CLI 参数归一化改为按是否真正覆盖预设默认值逐边锁定，历史导出配置也可正常受益。
  - 下边界自动抬升（`0.20 → 0.35 → 0.50 GHz`）接入共享直流窗函数旁瓣识别，按扣除直流假峰后的净有效帧评分，不再被 `0.23 GHz` 等直流余震骗停在过低台阶，同时保护低速波形不被误抬。
  - 新增上边界自动扩展（`8 → 10 → 12 → 16 → 20 GHz` 并受限于奈奎斯特频率）：当脊线撞顶或主平台完全高于默认 `6 GHz` 时自动扩展分析频带并保留顶部视觉余量，同步联动批处理 `spectrogram_ridge.png` 与单文件桌面端频谱图纵轴，不再切掉高速脊线。
- **批量展示曲线（`velocity_display.csv`）细节升级（不改变正式科学测量 `velocity_gated.csv`）**：
  - `≤5` 帧小断点取消直接跳过的限制，在满足“非边界/非直流 + `peak_to_background_db ≥ 5 dB` + 左右锚点包络与连贯性约束”时优先回填真实弱信号，回填不到再线性插值，更好保留起跳与卸载拐角细节。
  - 末尾无信号段（持续超过 `5` 帧）在展示曲线中统一归零（`0.0 m/s`）并在 `run_summary.json` 单独记录 `trailing_zeroed_intervals`，避免信号消失后拉出百帧假平台；末尾 `1~5` 帧极短边缘缺口保持末尾值防止右端掉崖；正式结果 `velocity_gated.csv` 始终保持原样留空（NaN）。
- **批处理结果可观测性增强与更新检查优化**：
  - `batch_summary.json` 与桌面端批量处理结果表新增各通道有效帧数、最终生效频带、自动调频提示（`完成 · 自动调频 … GHz`）以及 `0 有效帧` 醒目告警，并同步补全英文界面翻译。
  - 更新检查网络超时调整为 `20 s`，提升弱网环境下的版本检查稳定性；同步更新项目 `README.md`。

### 升级说明

- 通过软件内「帮助 → 检查更新…」或直接运行 `PDV-Studio-Setup-x64.exe` 原位覆盖安装即可，`<安装目录>\userdata\` 中的配置、自定义材料与预设完整保留。

---

## English Release Notes

### Highlights

- **Batch Auto-Band Recovery (DC-Aware Low-Band Lift & Automatic Upper-Band Expansion)**:
  - Fixed a regression where running desktop batch analysis (or using GUI-exported configs) after loading a file serialized unmodified default frequency bounds and disabled `auto_band_retry`, causing strong-DC waveforms to output all zeros. CLI override detection now evaluates normalized per-bound overrides independently, restoring automatic recovery even for legacy exported configs.
  - Lower-band retry (`0.20 → 0.35 → 0.50 GHz`) now scores frames after excluding sustained windowed-DC sidelobe leakage via a shared core detector, avoiding false early stops on DC leakage while preserving low-velocity waveforms.
  - Added automatic upper-band expansion (`8 → 10 → 12 → 16 → 20 GHz`, clamped to Nyquist) when ridges clip or lie above the default `6 GHz` ceiling, keeping comfortable top headroom and updating both batch `spectrogram_ridge.png` and single-file GUI spectrogram axes.
- **Refined Batch Display Curve (`velocity_display.csv`, Keeping Formal `velocity_gated.csv` Untouched)**:
  - Short gaps (`≤5` frames) now check anchor-connected weak working-ridge samples (`peak_to_background_db ≥ 5 dB`, in-envelope, non-boundary, non-DC) before falling back to linear bridging.
  - Unsupported post-signal trailing tails longer than `5` frames drop cleanly to `0.0 m/s` in `velocity_display.csv` and are audited separately under `trailing_zeroed_intervals` in `run_summary.json`, while short `1–5` frame right-edge dips retain the trailing value to prevent edge cliffs. Formal `velocity_gated.csv` remains NaN/blank wherever not `MEASURED`.
- **Batch Diagnostics, i18n & Update Check Reliability**:
  - `batch_summary.json` and the desktop batch results table now surface per-channel measured counts, resolved frequency bands, auto-adjustment notes (`Done · Auto band … GHz`), and explicit `Warning: 0 measured frames` alerts, with complete English translations.
  - Increased update-check network timeout to `20 s` and updated `README.md`.
