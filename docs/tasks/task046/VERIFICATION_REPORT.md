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

SHA-256 matched for all 27 files under `data/raw/`, `configs/pdv_studio_defaults.toml`, and the existing user edits in `README.md`, `src/dps_studio/updates.py`, and `tests/unit/test_updates.py`. The Git HEAD and empty index were preserved. The Obsidian vault is outside the writable workspace, so the project note is available as a [local draft](../../../artifacts/task046/obsidian_note.md).
