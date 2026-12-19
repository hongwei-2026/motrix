# MOZI SuperMimic checkpoints — MuJoCo side (member 2)

Frozen set: **21 final exports** that pass the 13-scenario MuJoCo stress gate (`tools/sim2sim.py --stress`) and are
13/13 on all five held-out stress seeds (7–11). Table with hashes: [FROZEN_SET.md](FROZEN_SET.md); raw hashes:
[SHA256SUMS](SHA256SUMS); command and fields of every run:
[`configs/mozi/frozen_checkpoints.json`](../../configs/mozi/frozen_checkpoints.json).

| purpose | checkpoints |
|---|---|
| single-motion policy, one per training clip (9 clips) | one row per clip in `FROZEN_SET.md`; hiphop has three robust rows, waacking / gouxiong / yaotou / jazz / popping / shanshenbu two, freestyle and langzi one |
| 9-clip multi-motion policy for the Sim2Sim baseline | `train_v11_9/20261218_112013` (seed 8, 17000 iterations) and `train_v11_9/20261215_204811` (seed 3, 17000 iterations): both complete all 11 clips in MuJoCo without falling |
| 9-clip multi-motion policy, for comparison | `train_v11_9/20261215_220956` and `20261215_212716`: fall on the unseen clip tiktok (steps 457 and 650) |

## Files of one run

`policy.onnx` and `policy.json` as exported by `tools/train_supermimic.py`, plus `manifest.json` and `motor.json`,
which `tools/sim2sim.py --stress` copies next to the policy. Contract `mozi-supermimic-v1`, robot `moziv1.1-1128`.

## How to get the files

The weights are not in git. All 21 runs are attached as `mozi_mujoco_checkpoints_r1.zip` (118 MB) to the GitHub
Release `mozi-mujoco-r1` on member 2's fork: https://github.com/lmj0209/motrix/releases/tag/mozi-mujoco-r1
(replay videos: `mozi_mujoco_videos_r1.zip` in the same release). Verify the archives with the `SHA256SUMS.txt` of
that release, and every file against `SHA256SUMS` here. The tag points at the first commit of the pull request.

## Licence

Research and demonstration only: the reference motions carry mozi_rl's “research & demo only” notice and are not
covered by GPLv3 (see `data/mozi/motion_sources.md`).

## How to run one in MuJoCo (from the root of mozi_rl@db66e77)

```bash
python tools/sim2sim.py --policy <run>/policy.json --stress                                         # 13 scenarios, seed 42
python tools/sim2sim.py --policy <run>/policy.json --motion <motions_v11>/<clip>/<clip>.npz --headless   # external reference
```
