# SPDX-License-Identifier: Apache-2.0
# Observation layout adapted from Motphys/Uni-SuperMimic, Apache-2.0,
# commit 365ba6c86469a30e9fcf48f44a27b530f7eb10fb:
# src/unisupermimic/tasks/motion_tracking/g1/supermimic/mdp.py, MDP.obs.
"""Preserve the actual 99-channel contract of checkpoints-v1.

Current upstream uses a reordered 93-channel observation. Appending six
zeros is incorrect: the checkpoint expects its original channel order and
the six-dimensional rotation error relative to the reference motion.
"""

import torch
from unisupermimic.contracts.geometry import mat_to_6d, matmul, matvec
from unisupermimic_g1.tasks.g1_super_mimic.mdp import MDP


class Legacy99MDP(MDP):
    obs_dim = 99

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.obs_noise = torch.cat(
            (
                torch.full((29,), 0.01),
                torch.full((29,), 0.5),
                torch.full((3,), 0.2),
                torch.full((3,), 0.05),
                torch.zeros(29),
                torch.full((6,), 0.05),
            )
        ).to(self.default_q.device)

    def observe(self, state, previous_action, context, aux):
        _, rotation, _, angular_velocity, joint_pos, joint_vel = state
        rt = rotation.transpose(-1, -2)
        relative_rotation = mat_to_6d(matmul(rt, self.motion.ref_state(aux["f"])[1]))
        return torch.cat(
            (
                joint_pos - self.default_q - context[..., 1:30],
                joint_vel,
                matvec(rt, angular_velocity),
                -rotation[..., 2, :],
                previous_action,
                relative_rotation,
            ),
            -1,
        )
