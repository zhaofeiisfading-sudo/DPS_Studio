# PDV Studio v0.2.2

## 中文说明

### 主要更新

- **默认普通 STFT + 独立可选去均值与即时生效滤波**：默认使用普通 STFT（`detrend_applied=False`，避免起跳前无信号平台出现宽带噪波）；同时将**STFT 逐窗去均值**（`--stft-detrend` / `STFT 去均值`）与**整段去直流均值**（`--preprocess-demean` / `去直流均值`）从滤波类型下拉框中解耦为独立开关，可与零相 Butterworth 高通/低通/带通滤波、中值去刺或静态正弦去除自由组合；桌面端修改预处理或去均值选项后自动即时应用并刷新显示。
- **脊线与速度曲线严格对齐、起跳前平台严格受控与门控分离**：
  - 单文件桌面端显示、复核预览、单文件导出及 `pdv analyze` 默认直接输出窗口与角度修正后的正常 STFT 脊线（与「频谱脊线」页工作脊线逐帧对齐，不再做默认门控裁剪、平滑或跨缺口假插值）；质量门控平滑补齐曲线仅用于**批量处理**（`批量处理…` / `pdv batch`），同时完整保留 `velocity_raw.csv`、`velocity_gated.csv`、`velocity_display.csv`、`run_summary.json`、`spectrogram_ridge.png` 五文件包。
  - **起跳前平台**仅在用户显式选择起跳点且开启平台时生效；导出页「采用起跳前平台」默认继承第 3 步状态，取消勾选即直接输出正常 STFT 修正速度；修复「起跳归零」在无起跳点置灰后选择候选起跳点仍无法恢复的问题，并修复起跳归零横轴 `mμs` 单位显示问题。
- **框选交互、视野保持与极简中文文案**：
  - 原始信号与频谱图蓝色框选内部锁定不可整体拖动（框内拖动直接平移视图），仅允许拖动上下左右边框；拖动四边框与切换结果来源均保持当前缩放视野，不再跳回完整频谱；第 1 步框选范围自动作为第 2 步初始搜索时间范围。
  - 「完整频谱」同时恢复完整时间与完整频率范围；移除冗余「全部结果」按钮与工具栏重复标签，统一视图适配按钮为「框选范围」，「频带下限/上限」改为「分析下限/上限」，起跳点区域文案全面精简并同步更新双语翻译。
  - 随包提供新版 5 页极简图文《说明书.pdf》及面向 AI 的详尽操作与教学手册《PDV_Studio_AI_操作与教学说明书.md》。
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
- **Direct Ridge-Aligned Velocity, Strict Explicit-Onset Plateau & Batch-Only Gating**: Single-file GUI display, Step 4 preview, single-file export, and `pdv analyze` output the exact window- and angle-corrected STFT ridge directly without default gating removal, smoothing, or gap bridging; gated gapless display is scoped to batch processing (`Batch Processing…` / `pdv batch`) while the 5-file bundle continues to export `velocity_raw.csv`, `velocity_gated.csv`, `velocity_display.csv`, `run_summary.json`, and `spectrogram_ridge.png`. Pre-onset plateau applies strictly when an explicit onset time is selected; Step 4 `Use pre-onset plateau` inherits Step 3's toggle and `Event = 0` immediately unlocks upon selecting any onset.
- **Border-Only Region Dragging, Preserved Zoom & Streamlined Copy**: Locked the interior of raw-signal and spectrogram selection regions so only border edges resize while interior drags pan; dragging borders or switching result sources preserves the current zoomed `(x, y)` viewport; `Full Spectrum` restores both full time and frequency axes; removed redundant toolbar labels and `Full range`, unified fit buttons to `Selected Range`, simplified onset copy, and bundled updated concise human PDF and detailed AI Markdown manuals.
- **Upgraded Manual Boundary Editing & Dual-Channel Source Sync**: Re-entering edit mode on an existing boundary preserves vertices in persistent adjust mode (unlimited consecutive vertex drags, segment click to insert, right-click / Shift+click to remove) with an explicit `Redraw` control; fixed search-band drag tab-jump glitches and dual-channel `Spectral Ridge` / `Velocity` visibility with automatic fallback to `Automatic Result` when a channel lacks a guided run.
- **Desktop GUI Batch Processing, Config Save/Load & Dolan (2010) Uncertainty**: Includes mixed-pattern folder batch processing (`*.csv;*.dat;*.txt`), `.toml`/`.json` parameter export/import (including `stft_detrend` and `preprocess_demean`), and pointwise `±1σ` velocity uncertainty.
- **Tactile Instrument Aesthetic & Streamlined Copy**: Removed the redundant Quad View tab, hid verbose valid-state banners and plot footnotes, tightened sidebars into compact two-column parameter grids, and introduced layered cool-gray/white tactile bevel buttons with deep-navy primary actions.
