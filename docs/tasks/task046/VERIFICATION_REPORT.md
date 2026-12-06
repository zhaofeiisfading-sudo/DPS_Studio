# TASK-046 Batch Processing and Display Verification

Production `main` at `248a42e4247394d5aa94b752a8840a94ca4b5b5e`.

## Behavior

- GUI batch and config exports omit profile fields without overrides. CLI overrides are evaluated after normalization against the profile, so older configs containing its defaults still permit automatic retry. Each non-default bound locks independently.
- Lower-band retry scores formal frames after excluding sustained windowed-DC leakage. Upper-band retry uses the existing STFT, checks for signal near the ceiling or above it, and requires quality-gated gains with adequate headroom. The above-ceiling screen uses 10 dB contrast against the median above the ceiling in at least eight frames. If the lower retry cannot recover a DC-dominated channel, the upper retry can also probe with a 0.35 GHz floor.
- Gapless display fills short gaps with anchor-connected working samples at 5 dB prominence or higher. It records long unsupported tails set to the display baseline and holds short right-edge gaps. Formal velocity CSV cells remain blank where the quality gate rejects measurement.
- Batch summaries report resolved bounds, measured and total frames, adjustments, and warnings. The GUI displays zero-frame warnings or adjusted bands in the notes column and displays the output folder in its own column.

## Real waveform replay

The balanced profile used plain STFT, seconds, volts, 1550 nm and a 0° angle. The CLI replay used LiF for the CSV cases and no window correction for the DAT cases, following the repository's verification conditions. The GUI comparison used its current LiF setting for both the batch and single-file runs. Counts below exclude sidelobes identified by the shared DC detector.

| Waveform | Resolved band (GHz) | Clean frames | Observed result |
|---|---:|---:|---|
| `20201210m.dat` | 0.35–6 | 222/307 | At 0.20 GHz, 208 clean frames and 71 DC-leakage frames. At 0.35 GHz, zero DC-leakage frames. |
| `20201211m.dat` | 0.20–6 | 199/307 | Zero DC-leakage frames. Upper retry did not trigger. |
| `20201214m.dat` | 0.35–8 | 182/307 | At 0.20 GHz, 44 clean frames and 160 DC-leakage frames. At 0.35–6 GHz, 54 clean frames. The approximately 6.39 GHz plateau is visible in the expanded spectrogram. |
| `20260607.csv` | 0.05–6 | 390/620 and 379/620 | Both channels retained the profile band. |
| `20260630-2.csv`, channel 2 | 0.05–6 | 428/620 | The two final unsupported frames held the preceding display value. |
| `20221017a.dat` | 0.05–6 | 355/620 | The last 104 display frames were zero. Their formal CSV cells were blank. |

The ten inputs outside the three December 2020 DAT cases retained 0.05–6 GHz, including `ch3.csv`. Across six representative waveforms, the raw and gated CSVs matched byte for byte between direct-STFT display and gapless display. The real GUI batch row rendered `完成 · 自动调频 0.35–8 GHz` in the notes column, and the single-file and batch formal arrays agreed point for point, including their missing frames. [Replay log](../../../artifacts/task046/real_acceptance.log) · [Per-channel evidence](../../../artifacts/task046/real_acceptance_sezjhv6e/acceptance.json) · [Batch dialog](../../../artifacts/task046/gui_acceptance_mqpfi0s2/batch_result.png) · [Single-file spectrogram](../../../artifacts/task046/gui_acceptance_mqpfi0s2/spectrogram.png) · [Exported spectrogram and formal ridge](../../../artifacts/task046/real_acceptance_sezjhv6e/20201214m/spectrogram_ridge.png)

## Checks

All Python commands used the project Python 3.12 environment with `-B`. Pytest, Ruff, and mypy used the requested cache paths under `artifacts/task046/`.

| Check | Result |
|---|---|
| Affected pytest suites | 94 passed in 53.70 s. [Log](../../../artifacts/task046/pytest_targeted.log) |
| Full pytest suite | 1,103 passed in 271.59 s. [Log](../../../artifacts/task046/pytest_full.log) |
| Ruff, `src tests` | All checks passed. [Log](../../../artifacts/task046/ruff.log) |
| Strict mypy, all production sources and modified tests | No issues in 112 files. [Log](../../../artifacts/task046/mypy.log) |
| Repository hygiene | Exit 0 before and after the task. Zero unexpected root entries, tracked generated files, and raw copies in artifacts. [Final log](../../../artifacts/task046/hygiene_after.log) |

SHA-256 matched for all 27 files under `data/raw/`, `configs/pdv_studio_defaults.toml`, and the existing user edits in `README.md`, `src/dps_studio/updates.py`, and `tests/unit/test_updates.py`.

## Windows `v0.2.3` Packaging & Closeout Verification (Authorized)

- **Clean source commit**: `5d210ac1` (`feat(task046): fix batch auto-band recovery, display gap/tail logic, and bump v0.2.3`), including preserved user edits in `README.md`, `src/dps_studio/updates.py`, and `tests/unit/test_updates.py`, updated bilingual `.ts/.qm` (`1013 finished, 0 unfinished`), and `docs/RELEASE_NOTES_0.2.3.md`.
- **Pre-build targeted re-verification**: `150 passed in 45.74 s` (`test_updates.py`, `test_cli.py`, `test_export_bundle.py`, `test_task046_batch_fixes.py`, `test_task046_batch_dialog.py`, `test_task041_v022_features.py`, `test_task044_ux_fixes.py`, `test_task045_fixes.py`); `ruff check src tests` passed; `mypy --strict src tests/unit/test_task046_batch_fixes.py tests/unit/gui/test_task046_batch_dialog.py` passed (`0 issues in 110 files`).
- **Build command**: `D:\miniconda3\envs\dps-studio\python.exe -B scripts/build/build_windows_installer.py --output-root build/task046_windows_installer --release-root release/_task046_staging --analysis-smoke-input data/raw/20260607.csv` (clean Git tree `5d210ac1`).
- **Frozen `onedir` verification** (`build/task046_windows_installer/onedir_verification/report.json`):
  - Startup & real-data analysis smoke (`data/raw/20260607.csv`, input unchanged): `PASS`, `version: 0.2.3`, `exit_code: 0`.
  - Frozen `pdv.exe 0.2.3 batch` replay on all 10 user waveforms (`D:\Code\Python_Projects\test\raw`, read-only -> `build/task046_windows_installer/frozen_batch_smoke/out`): `10/10` succeeded (`0` failed); `20201210m.dat` (`0.35–6 GHz`, `222/307`), `20201211m.dat` (`0.2–6 GHz`, `199/307`), `20201214m.dat` (`0.35–8 GHz`, `182/307`), remaining 7 datasets retained `0.05–6 GHz`.
- **Inno Setup installer compile**: succeeded (`build/task046_windows_installer/iscc.log`); PE VersionInfo verified (`ProductName=PDV Studio`, `ProductVersion=0.2.3`, `FileVersion=0.2.3.0`). `verify_installer` halted cleanly at the expected HKCU live-install safety guard without modifying the live user installation.
- **Published `release/` assets (gitignored, not committed)**:
  - `release/PDV-Studio-Setup-x64.exe` (replaced existing) — `74,305,625` bytes, SHA-256 `19919b2c0e2b45c0f449b5e70385474caec42aef9919540b70182c671408ac25`
  - `release/PDV-Studio-Setup-x64.exe.sha256` (replaced existing) — `91` bytes, SHA-256 `12fe8ab8c5c21dd32fa61e77b58dec8fe0ad1981970ceeab01e2c4e2afceefd7`
  - `release/PDV_Studio_v0.2.3_Windows.zip` (new) — `75,374,517` bytes (`zipfile.testzip() == None`), SHA-256 `de0761e2d6c17d1da61c015d143a60523b51dae95d42768317235213d3bc39c6`, containing 6 files under `PDV_Studio_v0.2.3/`:
    - `PDV-Studio-Setup-x64.exe` (`74,305,625` B, `19919b2c0e2b45c0f449b5e70385474caec42aef9919540b70182c671408ac25`)
    - `说明书.pdf` (`2,077,680` B, `e321d56b03b4526708570395299450155521a1d4bf21c41e9eeb7c41635b7ecd`)
    - `PDV_Studio_AI_操作与教学说明书.md` (`58,672` B, `8fc13f916a35824c1c306e6abab48cc603b4b5b2b5a3be3724bfae9b01f7698e`)
    - `README_for_agent.md` (`7,031` B, `17abd6ff21710227ed5e0be2b324d2426a14cb958ee328b7205f4b8d4d49b48e`)
    - `一键分析_1550nm_LiF_0度.bat` (`4,111` B, `44b157b9abd2633bfeffecd4916bf866ad7168e59d02310b93bdd87a0b08aeae`)
    - `一键分析_1550nm_无窗口_0度.bat` (`4,118` B, `d74e8ba44a85d4135cfbd9c4ba26b386d70343db604f0b33b9c6ad25516a8d91`)
