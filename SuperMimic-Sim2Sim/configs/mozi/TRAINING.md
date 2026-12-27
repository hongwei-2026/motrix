# Training configuration and reproduction (MuJoCo side, member 2)

## Environment

- Upstream `ZhibanpandaRobot/mozi_rl` @ `db66e77`, unmodified; installed with its `tools/set_up.sh` and the pinned BAM
  (`Rhoban/bam` @ `62bd8ce1`, better-actuator-models 1.0.1). Versions are in `training_environment.json`:
  torch 2.9.1+cu128, mujoco 3.10.0, mujoco-warp 3.8.1, warp-lang 1.12.0, mjlab 1.3.0, rsl-rl-lib 5.0.1,
  onnxruntime 1.32.0.
- Hardware of this hand-off: RTX 4070 12 GB, WSL2 Ubuntu 22.04, 2048 environments, one run at a time, about
  0.10–0.13 s per iteration (5000 iterations ≈ 13 min, 17000 ≈ 37 min, 25000 ≈ 55 min).
- Contract `mozi-supermimic-v1`, robot `moziv1.1-1128`, 19 action joints, policy dt 0.02 s (each run's `manifest.json`).

## Data

`data/mozi/train_manifest.json` (9 clips) and `data/mozi/unseen_manifest.json` (2 clips, never trained on). The npz
files are regenerated with `data/mozi/reexport_motions.py`; check the SHA256 in the manifests. There is no separate
validation set (reason in `data/mozi/validation_manifest.json`).

## Commands

Single clip (iteration count = that of the frozen checkpoint of the clip):

```bash
python tools/train_supermimic.py --motion <motions_v11>/hiphop_dance/hiphop_dance.npz --seed 42 --iterations 8000 --num-envs 2048
```

All 9 training clips in one policy:

```bash
python tools/train_supermimic.py --motion <manifests>/train_v11_9.json --seed 8 --iterations 17000 --num-envs 2048
```

Every run of this hand-off with its exact command is listed in `training_runs.json`. Hyper-parameters were never
changed (recipe `gencoord-moziv1`); only motion, seed, iteration count and — for some runs — `--save-interval 500`.

## How a final export was selected

1. `python tools/sim2sim.py --policy <run>/policy.json --stress`: 13 scenarios, seed 42, 13/13 required.
2. Stress seeds 7–11 on the final export (`mozi_member2_tools/heldout_stress.py`); called *robust* when 13/13 on all five.
3. Full-clip tracking metrics of the frozen policies (`mozi_member2_tools/tracking_eval.py`).

Only the final export of a run counts; snapshots are reported for information
(`results/mozi/mujoco/snapshot_sweeps.json`). Seeds 7–11 and the unseen clips were never used to choose a checkpoint
or an iteration count.

## 2026-12-27 augmentation experiment

`mozi_member2_tools/augment_motions.py` produces MJCF-validated sagittal mirrors and tempo variants from the nine
training clips only. Legacy claw bodies are removed from both the copied originals and generated variants so the
strict `MotionLibrary` body contract remains active. The selected run used `train_v11_36` (original, mirror, 1.15x,
mirror+1.15x), seed 19, 17,000 iterations and 2,048 environments with PyTorch 2.11.0+cu128. The two unseen clips
were absent from all manifest paths.

Raw results and the frozen ONNX are in `results/mozi_member2_generalization/`. Training clips passed 9/9 and the
stress gate passed 78/78 across seeds 42, 7, 8, 9, 10 and 11. Unseen tracking improved substantially but remained
0/2 under the unchanged strict gate (MAE 0.1269 / 0.1107 rad), so this experiment is not reported as successful
unseen generalization.

## What to expect when re-running

- 50 full runs so far: 27 pass the stress gate (54 %), 21 are robust (42 %). The failed ones are all listed.
- The outcome depends strongly on seed and iteration count: adjacent snapshots of one run can pass and fail the
  harshest scenario `S3d_real_combo_tilt`. Re-running the command of a frozen checkpoint with the same seed does not
  guarantee the same result (GPU non-determinism); try another seed.
- Recipe used throughout: sweep the snapshots of a run, then re-train to the iteration count of a passing snapshot
  with new seeds.
