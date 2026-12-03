# PDV Studio v0.2.2

## 中文说明

### 主要更新

- **默认普通 STFT + 独立可选去均值与即时生效滤波**：默认使用普通 STFT（`detrend_applied=False`，避免起跳前无信号平台出现宽带噪波）；同时将**STFT 逐窗去均值**（`--stft-detrend` / `STFT 去均值`）与**整段去直流均值**（`--preprocess-demean` / `去直流均值`）从滤波类型下拉框中解耦为独立开关，可与零相 Butterworth 高通/低通/带通滤波、中值去刺或静态正弦去除自由组合；桌面端修改预处理或去均值选项后自动即时应用并刷新显示。
- **展示曲线默认无断点且全面抑制直流泄漏与飞点（`velocity_display.csv`）**：在完整保留 `velocity_raw.csv`（原始工作脊线）与 `velocity_gated.csv`（严格质量门控、仅 `measured` 帧有数且缺口留空 `""`）的前提下，`velocity_display.csv` 结合主有效信号事件起跳点与 0 Hz 直流旁瓣泄漏识别，压低起跳前杂波并在缺口与尾段过滤贴底边界峰与孤立飞点，使默认批量输出可直接导入 Origin / Excel 画出干净无断点曲线；`run_summary.json["display_processing"]` 完整记录桥接、回填、保持与抑制区间溯源。
- **人工边界交互升级与双通道显示修复**：
  - 已有边界再次点击 `编辑上边界` / `编辑下边界` 时保持原控制点进入**端点微调模式**（支持连续多次拖动端点、点击线段插点、右键或 Shift+左键删点），并将**重绘**分离为独立按钮；修复拖拽搜索频带上下限时触发的标签页跳转问题。
  - 修复双通道文件在部分通道仅有自动结果时 `频谱脊线` 看不到第二通道或停在空白页的问题：所有视图始终保留全部通道，切换至仅有自动结果的通道时自动回退显示 `自动结果`。
- **桌面端批量处理（`批量处理…`）、配置互通与 Dolan (2010) 不确定度**：桌面主工具栏、菜单与 `.bat` 一键脚本均支持文件夹混合格式（`*.csv;*.dat;*.txt`）批处理；支持 `.toml`/`.json` 参数保存与导入（含 `stft_detrend` 与 `preprocess_demean`）；支持速度 `±1σ` 不确定度阴影带叠加。
- **仪器级实体按键质感与极简文案改版**：移除冗余“四视图”、隐藏正常状态下的冗长提示横幅与调试脚注、改用紧凑双列参数网格与极简标签；采用灰白层级底色、立体微渐变实体按键与深蓝主操作按钮/步骤条。

### 回退与升级说明

- **Git 仓库安全锚点**：源码仓库保留 `v0.2.1` 标签与 `backup/v0.2.1` 分支指向旧版基线，需要时可随时回退。
- **从 `v0.2.1` 升级**：通过软件内「帮助 → 检查更新…」或重新运行 `PDV-Studio-Setup-x64.exe` 原位覆盖安装即可，`<安装目录>\userdata\` 中的配置、自定义材料与预设完整保留。

---

## English Release Notes

### Highlights

- **Plain STFT Default with Independent Demean Toggles & Live Preprocessing**: Plain STFT (`detrend_applied=False`) is the default across CLI, batch, and GUI workflows to keep quiet pre-event baselines free of broadband ridge noise. Per-window STFT demeaning (`--stft-detrend` / `STFT 去均值`) and whole-waveform DC removal (`--preprocess-demean` / `去直流均值`) are decoupled as independent checkboxes that combine freely with Butterworth highpass/lowpass/bandpass, median, and sinusoid filters, with immediate live application in the desktop UI.
- **Gapless, DC-Leakage-Aware & Spike-Suppressed `velocity_display.csv` by Default**: While preserving `velocity_raw.csv` (continuous working ridge) and `velocity_gated.csv` (strictly `SignalState.MEASURED` with blank `""` gaps), `velocity_display.csv` anchors pre-event zeroing on the primary sustained event, excludes sustained 0 Hz DC-sidelobe leakage plateaus, retains coherent interior working-ridge runs, bridges unreliable gaps cleanly, and suppresses trailing plunges. All fill and suppression provenance is recorded in `run_summary.json["display_processing"]`.
- **Upgraded Manual Boundary Editing & Dual-Channel Source Sync**: Re-entering edit mode on an existing boundary preserves vertices in persistent adjust mode (unlimited consecutive vertex drags, segment click to insert, right-click / Shift+click to remove) with an explicit `Redraw` control; fixed search-band drag tab-jump glitches and dual-channel `Spectral Ridge` / `Velocity` visibility with automatic fallback to `Automatic Result` when a channel lacks a guided run.
- **Desktop GUI Batch Processing, Config Save/Load & Dolan (2010) Uncertainty**: Includes mixed-pattern folder batch processing (`*.csv;*.dat;*.txt`), `.toml`/`.json` parameter export/import (including `stft_detrend` and `preprocess_demean`), and pointwise `±1σ` velocity uncertainty.
- **Tactile Instrument Aesthetic & Streamlined Copy**: Removed the redundant Quad View tab, hid verbose valid-state banners and plot footnotes, tightened sidebars into compact two-column parameter grids, and introduced layered cool-gray/white tactile bevel buttons with deep-navy primary actions.
