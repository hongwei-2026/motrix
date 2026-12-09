The project uses the following upstream work:

- [Motphys/Uni-SuperMimic](https://github.com/Motphys/Uni-SuperMimic), Apache-2.0. The library, G1 task, public pretrained weights, data conversion and comparison renderer remain upstream dependencies. The 99-channel observation in `legacy_contract.py` is adapted from commit `365ba6c86469a30e9fcf48f44a27b530f7eb10fb`; copyright 2026 Motphys. Current task/library code is pinned at `da1f0a57e23d0dc59f52365c46cfbce9c8db2be3`.
- [Motphys/MotrixLab](https://github.com/Motphys/MotrixLab), Apache-2.0, pinned at `b59ac406dff4a9ee02b601ef98f994322fac02ae`. The port uses its DirectEnv lifecycle and native MotrixSim backend.
- [LAFAN1 Retargeting Dataset](https://huggingface.co/datasets/lvhaidong/LAFAN1_Retargeting_Dataset), revision `ce1572906efe6157840e8474d5a0d7aa87481e74`. G1 robot meshes, URDF and retargeted human motion remain externally downloaded assets, under their original terms. `asset_manifest.json` records their identities; this repository does not redistribute the dataset.
- MuJoCo, MotrixSim, PyTorch, imageio and FFmpeg retain their respective licenses. Rendering uses MuJoCo/EGL to display the physically simulated trajectories; the blue ghost is a visualization of the reference, not a second controlled robot.

The pretrained weights are upstream work, not a policy trained from scratch by this project. The fine-tuning experiment initializes its actor from those weights and trains its own world model and critic on MotrixLab transitions.
