# Tools of member 2 (MuJoCo side)

Run from the root of mozi_rl@db66e77 inside its training environment. Paths are arguments; nothing here writes
into the upstream repository.

| script | what it does |
|---|---|
| `tracking_eval.py` | full-clip tracking metrics of deployed policies (completed / tracking-collapsed / success, joint RMSE, root RMSE, root orientation error). `--plan cases.json` with a list of `{"tag","onnx","npz","clip","split"}`, or `--from-state <pipeline.state>` for every multi-motion final export that passed the gate |
| `heldout_stress.py` | stress seeds 7–11 of final exports listed in a pipeline state file; writes `heldout_stress_seeds.json` into each run directory |
| `replay_check.py` | kinematic replay check of reference motions against the upstream red lines (sole below −6 mm, ground penetration, joint limits, joint speed 6.5 rad/s, frame rate) |
| `reexport_motions.py` | re-exports the bundled moziv1.0 motions for moziv1.1 (also copied to `data/mozi/`) |
| `augment_motions.py` | mirror / tempo copies of the 9 training clips with a forward-kinematics check; never applied to the unseen clips |

Example:

```bash
python tracking_eval.py --plan cases.json --out metrics.json --csv metrics.csv --md metrics.md
python replay_check.py --motions <motions_v11> --out replay_check.json --md replay_check.md
```

The training itself uses only upstream `tools/train_supermimic.py`; see `configs/mozi/TRAINING.md`.
