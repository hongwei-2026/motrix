# MuJoCo results (member 2)

All numbers come from MuJoCo 3.10.0 with the BAM actuator model, nominal replay unless stated otherwise. Raw
records: see the table; summary of what is still open: `../../docs/mozi-team/member-2-progress-2026-12-19.md`.

| file | content |
|---|---|
| `train/TRAINING_RUNS.md`, `../../configs/mozi/training_runs.json` | every full training run: seed, iterations, stress-gate result, failing scenarios, nominal joint MAE, held-out seeds, SHA256 |
| `train/TRAINING_SUMMARY.json`, `train/pipeline_log.txt` | summary as produced on the training machine; chronological log (local paths replaced by `<cache>` and `<user>`) |
| `train/training_curves/*_metrics_every20.jsonl` | training log of each frozen run, every 20th iteration |
| `mujoco/stress_reports.json` | full stress-gate report and provenance of every evaluated run |
| `mujoco/heldout_stress_seeds.json` | stress seeds 7–11 of every final export that passed the gate |
| `mujoco/snapshot_sweeps.json` | stress gate (seed 42) of every saved snapshot of each run, reduced to pass counts |
| `mujoco/tracking_metrics_frozen_set.*` | full-clip tracking metrics: 3 multi-motion and 9 single-motion frozen policies plus 2 typical failures (case list in `tracking_metrics_frozen_set_cases.json`) |
| `mujoco/tracking_metrics_all_multi_motion.*` | full-clip tracking metrics: every multi-motion final export that passed the gate (4) on all 11 clips |
| `retarget/replay_check.*`, `retarget/replay_check_aug.*` | kinematic replay check of the 11 reference motions and of 27 augmented copies of the training clips |
| `retarget/augmentation_report.json` | mirror / tempo augmentation report (training clips only; not used by the checkpoints of this hand-off) |
| `external_motion_replay/*/summary.json` | earlier external-reference replays of four multi-motion policies |

## Definitions

- **completed**: the policy ran from frame 0 to the last frame without a fall or NaN. Fall = trunk height < 0.12 m or
  trunk tilt indicator > −0.50, as in the upstream stress gate.
- **success**: completed, and none of the upstream collapse rules for nominal scenarios fires: mean joint MAE
  > 0.110 rad, worst joint time-averaged MAE > 22°, target high-frequency share > 4 %, target acceleration
  P95 > 0.08 rad.
- joint RMSE: root of the mean squared error over all steps and the 19 joints, simulated joint against reference,
  with the same frame pairing as the upstream MAE.
- root RMSE: distance between simulated and reference trunk position (same world frame; both start at reference
  frame 0).
- root orientation error: geodesic angle between simulated and reference trunk orientation.
- Not computed: the official task return.

## Headline numbers

| policies | motions | completed | success | joint RMSE (rad) | root RMSE (m) | root ori. err (deg) |
|---|---|---|---|---|---|---|
| 9 single-motion frozen policies, own clip | 9 | 9 | 9 | 0.042–0.084 | 0.008–0.040 | 3.7–7.3 |
| multi-motion `20261218_112013`, training clips | 9 | 9 | 9 | 0.061 | 0.021 | 4.9 |
| multi-motion `20261218_112013`, unseen clips | 2 | 2 | 0 | 0.196 | 0.046 | 10.1 |
| multi-motion `20261215_204811`, training clips | 9 | 9 | 9 | 0.059 | 0.017 | 5.0 |
| multi-motion `20261215_204811`, unseen clips | 2 | 2 | 0 | 0.219 | 0.037 | 11.5 |
| multi-motion `20261215_220956`, training / unseen clips | 9 / 2 | 9 / 1 | 9 / 0 | 0.058 / 0.222 | 0.019 / 0.033 | 7.7 / 6.9 |
| multi-motion `20261215_212716`, training / unseen clips | 9 / 2 | 9 / 1 | 8 / 0 | 0.126 / 0.245 | 0.020 / 0.020 | 6.1 / 7.2 |

Reference-motion check (`retarget/replay_check.md`): 11 clips at 50 Hz, 399–1654 frames; lowest sole point −1.2 mm,
no frame below −6 mm, no other body below 11.8 mm, joint-limit violation 0°, joint speed at most 3.31 rad/s.

## Typical failures (kept on purpose)

- Unseen clip `tiktok`: falls at step 457 (`train_v11_9/20261215_220956`) and step 650 (`train_v11_9/20261215_212716`).
- Unseen clips, all four multi-motion policies that passed the gate: none meets the tracking rules. Mean joint MAE
  0.129–0.157 rad (limit 0.110) on at least one unseen clip; `left_shoulder_pitch` 26–33° (limit 22°) on `tieshankao`
  for three of them.
- `train_v11_9/20261215_212716` on the training clip `jazz_dance`: right shoulder pitch 35.1° (limit 22°).
- Single-motion run `freestyle_dance/20261215_135703` (seed 42, 9000 iterations): does not fall but tracks with mean
  joint MAE 0.190 rad (left shoulder 54.6°); 0/13 in the stress gate.
- Stress gate in general: `S3d_real_combo_tilt` is the scenario failed by almost every run that is not clean; the
  full list is in `train/TRAINING_RUNS.md`.
