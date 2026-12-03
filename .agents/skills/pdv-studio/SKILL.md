---
name: pdv-studio
description: Use PDV Studio Production to inspect delimited PDV waveforms, run headless single-file or batch analyses with researcher-confirmed conditions, and interpret the unified 5-file outputs and signal-quality diagnostics.
---

# PDV Studio (v0.2.2)

Run `Get-Command pdv.exe` in PowerShell to locate the CLI on `PATH`. In a standard installation, `<install_dir>\pdv.exe`, `<install_dir>\PDV Studio.exe`, `<install_dir>\launchers\*.bat`, and `<install_dir>\skills\pdv-studio\SKILL.md` are installed together. In a Python environment, `pdv`, `dps-studio`, and `python -m dps_studio` invoke the same CLI. Use `pdv <command> --help` for options.

## 1. Inspect the input

Run `pdv inspect <file>` for a read-only structural preview and SHA-256. Review `column_count`, `delimiter`, `encoding`, `has_header`, and `sample_rows`. Column indices start at zero. Comma, tab, semicolon, and whitespace-delimited `.csv` / `.dat` / `.txt` text files are supported. If the source is an Excel workbook, export it to delimited text while retaining the original.

## 2. Confirm the experiment

Before analysis, confirm `time_unit`, `voltage_units`, `vacuum_wavelength_m`, `measurement_angle_deg`, and `window_material` with the researcher (plus `time_column` and `voltage_columns` unless using `--auto-columns` on a 2–4 column file where col `0` is time and cols `1..N` are `pdv_channel_1..3`). Enter `none` only when the researcher confirms no window correction. Replace every placeholder below with confirmed values before saving `experiment.json` (or `.toml`):

```toml
# Optional TOML example (--auto-columns works directly on mixed .csv/.dat folders)
auto_columns = true
time_unit = "s"
voltage_units = "V"
vacuum_wavelength_m = 1.55e-6
measurement_angle_deg = 0.0
window_material = "LiF"
# Optional STFT demeaning & preprocessing (defaults: false / "none")
stft_detrend = false
preprocess_demean = false
preprocess_filter = "none" # "highpass" | "lowpass" | "bandpass" | "remove_sinusoid" ("demean" also accepted)
```

Use `measurement_angle_rad` as the config alternative to degrees. A saved window preset or a complete set of `lif_b1`, `lif_b2`, and `lif_reference_wavelength_m` uses the existing Rigg formula.

## 3. Run the analysis

Note: Never include literal `<` `>` or `[` `]` syntax brackets when typing PowerShell commands — use real paths.

```powershell
# Single file with automatic delimiter, header & 1-3 voltage column mapping (col 0 = time)
pdv analyze "waveforms\shot01.dat" --auto-columns --time-unit s --voltage-units V `
  --wavelength-m 1.55e-6 --angle-deg 0 --window-material LiF --out "results\shot01"

# Single file or multi-format directory batch (.csv + .dat + .txt together)
pdv analyze "waveforms\shot01.csv" --config "experiment.toml" --out "results\shot01"
pdv batch "waveforms" --config "experiment.toml" --out "results\batch" --pattern "*.csv;*.dat"
```

Useful optional flags:
- `--stft-detrend` / `--no-stft-detrend` (opt-in per-window STFT demeaning; default is plain STFT `detrend_applied=false`), `--preprocess-demean` / `--no-preprocess-demean` (orthogonal whole-record DC removal, combinable with any filter), `--preprocess-filter {none,demean,highpass,lowpass,bandpass,remove_sinusoid}`, `--preprocess-order <1..12>`, `--preprocess-low-freq-hz <Hz>`, `--preprocess-high-freq-hz <Hz>`, `--preprocess-median-samples <odd>`
- `--time-origin {absolute,event}` and `--event-reference-time-s <seconds>`
- `--no-pre-event-display` (disable pre-event 0 platform in `velocity_display.csv`)
- `--no-auto-band-retry` (disable automatic stepped lower-bound retry `[0.20, 0.35, 0.50]` GHz when default search yields `< 5%` measured due to `peak_at_band_boundary`)
- `--acceleration` (opt-in `acceleration.csv`; acceleration is OFF by default)
- `--full-diagnostics` (opt-in legacy `<tok>_detail.csv` including `velocity_uncertainty_m_s`; omitted by default)

If overriding storage with `PDV_STUDIO_USERDATA_DIR`, point it at a separate writable folder — **never** inside the `--out` result directory. Use a fresh non-existing/empty `--out` directory for each run.

## 4. Read the 5 default outputs

Both `pdv analyze` and the desktop GUI export the same 5 files into the result directory (channels are combined column-wise on the full uniform STFT time grid):

- `velocity_raw.csv`: Unfiltered working corrected velocity (`<tok>_raw_velocity_m_s`). Never smoothed or quality-gated.
- `velocity_gated.csv`: Formal quality-gated corrected velocity (`signal_state == measured` and finite). Non-passing frames are written as **empty cells `""`** (never `"nan"`) so OriginPro/Excel import numeric columns cleanly with breaks across gaps.
- `velocity_display.csv`: **Gapless** OriginPro curve anchored on measured frames and primary event onset, keeping coherent non-boundary working-ridge runs while smoothly bridging/holding gaps and suppressing `peak_at_band_boundary` / trailing outlier plunges (zero blanks across in-window frames).
- `run_summary.json`: Consolidated provenance (including `stft_detrend` / per-channel `detrend_applied`, `preprocessing.demean_applied`), source SHA-256, inferred sample rate, `quality` stats (including `dolan_2010_uncertainty`), `auto_band_retry` trace, `display_processing` provenance (`bridged_intervals`, `backfilled_intervals`, `held_intervals`, `suppressed_working_intervals`, `dc_leakage_intervals`, `pre_event_source`), `preprocessing`, warnings, and `outputs`.
- `spectrogram_ridge.png`: Spectrogram(s) clamped to resolved `[f_min, f_max]` GHz overlaid with dashed `Working ridge` and solid red `Formal gated ridge`, plus measured pass-rate header.

## 5. Review signal quality & warnings

Inspect `run_summary.json` (`quality`, `auto_band_retry`, `warnings`) alongside stdout JSON and `spectrogram_ridge.png` — never assume exit code `0` implies high pass fraction (`stderr` warns if `0` measured frames remain or if inferred sample rate lies outside `[1e8, 1e12]` Hz).

**Iron rules**

- Use PDV Studio's Production CLI/GUI analysis. Never write custom STFT or velocity scripts to replace it.
- Never modify `data/raw/` or use it as an output directory.
- Never upload raw data to an external service.
