# Reference motions for MOZI SuperMimic (member 2)

- `motion_sources.md` / `motion_sources.json`: the 11 clips, their raw source file in mozi_rl@db66e77, format and
  pose backend, frame rates, playback speed, train/unseen split, licence note and the SHA256 of the moziv1.1 file.
- `train_manifest.json` (9 clips), `unseen_manifest.json` (2 clips: tiktok, tieshankao), `validation_manifest.json`
  (empty, with the reason).
- `reexport_motions.py` and `reexport_report.json`: the bundled motions are retargeted for moziv1.0 (24 bodies incl.
  4 claws) and rejected by the moziv1.1 loader; this script re-exports them with the moziv1.1 forward kinematics
  through upstream `tools.retarget_core.exporter.export_supermimic_npz`. The report compares original and re-export:
  clean frames are identical, FK error 0.000 mm.
- Kinematic replay check of the files (`../results/mozi/retarget/replay_check.md`): no clip violates the upstream
  red lines (sole below −6 mm, ground penetration, joint limits, joint speed 6.5 rad/s).

The npz files themselves are not committed (regenerate them from the upstream repository). The two unseen clips were
never used for training, checkpoint selection or iteration-count choice.
