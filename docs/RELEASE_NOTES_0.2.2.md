# PDV Studio v0.2.2

## 中文说明

### 主要更新

- **全模式默认采用逐窗去均值 STFT（全面替代普通 STFT）**：CLI、桌面单文件及批量处理统一默认使用 `detrend="constant"` 的逐窗去均值短时傅里叶变换（强制 `detrend_applied=True`），彻底抑制 `0 GHz` 直流泄漏峰及激光偏置导致的基底条带，无需再手动开启额外的去直流步骤。
- **展示曲线默认无断点且全面抑制跳变（`velocity_display.csv`）**：在完整保留 `velocity_raw.csv`（原始工作脊线）与 `velocity_gated.csv`（严格质量门控、仅 `measured` 帧有数且缺口留空 `""`）的前提下，`velocity_display.csv` 优先锁定主有效信号事件起跳点压低起跳前杂波，并在缺口与事件尾段过滤贴底边界峰（`peak_at_band_boundary`）与孤立高频飞点，使默认批量输出可直接导入 Origin / Excel 画出干净、无断点的连续曲线；`run_summary.json["display_processing"]` 完整记录桥接、回填与抑制区间溯源。
- **人工边界交互升级与双通道显示修复**：
  - 已有边界再次点击 `编辑上边界` / `编辑下边界` 时保持原控制点进入**端点微调模式**（支持连续多次拖动端点、点击线段插点、右键或 Shift+左键删点），并将**重绘**分离为独立按钮；修复拖拽搜索频带上下限时触发的标签页跳转问题。
  - 修复双通道文件在部分通道仅有自动结果时 `频谱脊线` 看不到第二通道或停在空白页的问题：所有视图始终保留全部通道，切换至仅有自动结果的通道时自动回退显示 `自动结果`。
- **桌面端批量处理（`批量处理…`）、配置互通与 Dolan (2010) 不确定度**：桌面主工具栏、菜单与 `.bat` 一键脚本均支持文件夹混合格式（`*.csv;*.dat;*.txt`）批处理；支持 `.toml`/`.json` 参数保存与导入；提供可选高通/低通/带通/中值/正弦基线滤波与速度 `±1σ` 不确定度阴影带叠加。
- **极简工业级界面重构**：移除冗余“四视图”与绘图区调试脚注、简化质量摘要行、修复复选框双图标重绘，并统一升级为低干扰中性灰/黑曜石桌面设计风格。

### 回退与升级说明

- **Git 仓库安全锚点**：源码仓库保留 `v0.2.1` 标签与 `backup/v0.2.1` 分支指向旧版基线，需要时可随时回退。
- **从 `v0.2.1` 升级**：通过软件内「帮助 → 检查更新…」或重新运行 `PDV-Studio-Setup-x64.exe` 原位覆盖安装即可，`<安装目录>\userdata\` 中的配置、自定义材料与预设完整保留。

---

## English Release Notes

### Highlights

- **Universal Per-Window Demeaned STFT Across All Modes**: All CLI, batch, and desktop GUI workflows now run `detrend="constant"` STFT unconditionally (`detrend_applied=True`), eliminating DC baseband bleed near `0 GHz` without requiring a manual preprocessing toggle.
- **Gapless & Spike-Suppressed `velocity_display.csv` by Default**: While preserving `velocity_raw.csv` (continuous working ridge) and `velocity_gated.csv` (strictly `SignalState.MEASURED` with blank `""` gaps), `velocity_display.csv` now anchors pre-event zeroing on the primary sustained event, retains only coherent interior working-ridge runs, bridges unreliable gaps cleanly, and suppresses trailing band-boundary / isolated outlier plunges. All fill and suppression provenance is recorded in `run_summary.json["display_processing"]`.
- **Upgraded Manual Boundary Editing & Dual-Channel Source Sync**: Re-entering edit mode on an existing boundary now preserves vertices in persistent adjust mode (unlimited consecutive vertex drags, segment click to insert, right-click / Shift+click to remove) with an explicit `Redraw` control; fixed search-band drag tab-jump glitches and dual-channel `Spectral Ridge` / `Velocity` visibility with automatic fallback to `Automatic Result` when a channel lacks a guided run.
- **Desktop GUI Batch Processing, Config Save/Load, Filters & Dolan (2010) Uncertainty**: Includes mixed-pattern folder batch processing (`*.csv;*.dat;*.txt`), `.toml`/`.json` parameter export/import, opt-in time-domain filters (`highpass`/`lowpass`/`bandpass`/`median`/`remove_sinusoid`), and pointwise `±1σ` velocity uncertainty.
- **Minimalist Industrial UI Redesign**: Removed the redundant Quad View tab, cleared debug footnotes and raw enum dumps from plot canvases, fixed duplicate checkbox indicator icons, and applied a crisp neutral/accent design system.
