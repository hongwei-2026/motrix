"""G1 SuperMimic inference port to MotrixLab's DirectEnv and native MotrixSim.

Policy/MDP definitions are reused from Uni-SuperMimic; simulation, reset,
queries, action writes and lifecycle use MotrixLab. No reference pose is
written after an episode reset. Quaternions cross the boundary explicitly:
MotrixLab xyzw <-> SuperMimic wxyz / rotation matrices.
"""

from pathlib import Path

import gymnasium as gym
import numpy as np
import torch

from motrix_env_core.config import SimCfg, configclass
from motrix_env_core.config.scene import SceneCfg
from motrix_env_core.direct.env import DirectEnv, DirectEnvCfg
from motrix_env_core.observations import ObservationGroupSpec, ObservationSpec
from motrix_env_core.sim.read import (
    JointPositionQuery,
    JointVelocityQuery,
    LinkPositionQuery,
    LinkQuaternionQuery,
    LinkLinearVelocityQuery,
    LinkAngularVelocityQuery,
)
from motrix_env_core.sim.write import (
    BodyPositionWrite,
    BodyRotationWrite,
    BodyLinearVelocityWrite,
    BodyAngularVelocityWrite,
    JointPositionWrite,
    JointVelocityWrite,
    CtrlTargetsWrite,
)
from unisupermimic.contracts.geometry import mat_to_quat
from unisupermimic_g1.tasks.g1_super_mimic.robot import G1_JOINT_NAMES, action_scale


@configclass
class G1TrackingCfg(DirectEnvCfg):
    ctrl_dt: float = 0.02
    sim: SimCfg = SimCfg(dt=0.005)
    max_episode_seconds: float | None = None


class MotrixLabG1(DirectEnv):
    def __init__(
        self, scene: Path, mdp, clip_ids: torch.Tensor, action_gain=1.0, training=False
    ):
        self.mdp = mdp
        self.device = mdp.default_q.device
        self.clip_ids = clip_ids.to(self.device)
        count = clip_ids.numel()
        self.frames = mdp.motion.clip_start[self.clip_ids].clone()
        self.initial_frames = self.frames.clone()
        self.previous = torch.zeros(count, 29, device=self.device)
        self.action_gain = action_gain
        self.training = training
        self.context = torch.zeros(count, 33, device=self.device)
        self.alpha = torch.tensor(
            [action_scale(n) for n in G1_JOINT_NAMES], device=self.device
        )
        self.current_action = self.previous.clone()
        cfg = G1TrackingCfg(scene=SceneCfg(file=str(scene)))
        super().__init__(cfg, count, backend="motrixsim", headless=True)
        names = tuple(G1_JOINT_NAMES)
        self.reads = self.sim.compile_reads(
            {
                "p": LinkPositionQuery(link="pelvis"),
                "quat": LinkQuaternionQuery(link="pelvis"),
                "v": LinkLinearVelocityQuery(link="pelvis"),
                "w": LinkAngularVelocityQuery(link="pelvis"),
                "q": JointPositionQuery(joints=names),
                "qd": JointVelocityQuery(joints=names),
            }
        )
        self.resets = self.sim.compile_writes(
            {
                "p": BodyPositionWrite(("pelvis",)),
                "quat": BodyRotationWrite(("pelvis",)),
                "v": BodyLinearVelocityWrite(("pelvis",)),
                "w": BodyAngularVelocityWrite(("pelvis",)),
                "q": JointPositionWrite(names),
                "qd": JointVelocityWrite(names),
            },
            reset=True,
        )
        # Actuator names are read from the exact training MJCF, not guessed.
        import mujoco

        model = mujoco.MjModel.from_xml_path(str(scene))
        actuator_by_joint = {
            model.joint(int(model.actuator_trnid[i, 0])).name: model.actuator(i).name
            for i in range(model.nu)
        }
        self.controls = self.sim.compile_writes(
            {"target": CtrlTargetsWrite(tuple(actuator_by_joint[n] for n in names))}
        )
        self._action_space = gym.spaces.Box(-np.inf, np.inf, (29,), dtype=np.float32)
        self._observation_spec = ObservationSpec(
            {
                "policy": ObservationGroupSpec(
                    gym.spaces.Box(-np.inf, np.inf, (mdp.obs_dim,), dtype=np.float32)
                )
            }
        )
        self.pre_reset = None
        self.transition = None
        self._physical_state = None

    @property
    def observation_spec(self):
        return self._observation_spec

    @property
    def action_space(self):
        return self._action_space

    def read_state(self):
        if self._physical_state is None:
            # Pack once on the host, then make one transfer. Six independent
            # transfers on every observation cause repeated CUDA synchronization.
            # Cache only until the next simulator read refresh.
            packed = torch.cat(
                (
                    self.reads["p"],
                    self.reads["quat"][:, [3, 0, 1, 2]],
                    self.reads["v"],
                    self.reads["w"],
                    self.reads["q"],
                    self.reads["qd"],
                ),
                -1,
            )
            self._physical_state = self.mdp.codec.unflatten(packed.to(self.device))
        return self._physical_state

    def record(self):
        return {
            "s": self.mdp.codec.flatten(self.read_state()),
            "f": self.frames.clone(),
            "a_prev": self.previous.clone(),
            "xi": self.context,
            "ep_step": self._episode_steps.to(self.device).clone(),
        }

    def reset(self, env_ids):
        ids = env_ids.to(self.device)
        self.frames[ids] = self.initial_frames[ids]
        if self.training:
            lengths = self.mdp.motion.clip_len[self.clip_ids[ids]] - 12
            self.frames[ids] += (
                torch.rand(len(ids), device=self.device) * lengths.clamp(min=1)
            ).long()
        parts = self.mdp.motion.ref_state(self.frames[ids])
        p, R, v, w, q, qd = [x.cpu() for x in parts]
        quat = mat_to_quat(R)[:, [1, 2, 3, 0]]
        values = {
            "p": p[:, None],
            "quat": quat[:, None],
            "v": v[:, None],
            "w": w[:, None],
            "q": q.clamp(self.mdp.kin.q_lo.cpu(), self.mdp.kin.q_hi.cpu()),
            "qd": qd,
        }
        for key, value in values.items():
            self.resets.buffer(key)[env_ids] = value
        self.resets.execute(env_ids)
        self.previous[ids] = 0
        self.reads.execute(env_ids)
        self._physical_state = None

    def apply_action(self, actions, state):
        self.before = self.record()
        self.current_action.copy_(actions.to(self.device))
        target = (
            self.mdp.default_q + self.alpha * self.current_action * self.action_gain
        )
        self.controls.buffer("target").copy_(target.cpu())
        self.controls.execute()

    def compute_transition(self, state):
        self.reads.execute()
        self._physical_state = None
        parts = self.read_state()
        # UniLab computes transition reward/termination against current reference,
        # then advances the command frame before publishing next-state info.
        reward = self.mdp.reward(
            parts, {"f": self.frames}, self.current_action, self.previous
        )
        hard = self.mdp.termination(parts, {"f": self.frames})
        finite = torch.isfinite(self.mdp.codec.flatten(parts)).all(-1)
        hard |= ~finite
        last = self.mdp.motion.clip_end[self.clip_ids]
        done = hard | (self.frames + 1 >= last)
        state.reward.copy_(reward.cpu())
        state.terminated.copy_(hard.cpu())
        state.truncated.copy_((done & ~hard).cpu())
        self.pre_reset = self.mdp.codec.flatten(parts).clone()
        self.transition = {
            "s": self.before["s"],
            "s1": self.pre_reset,
            "f": self.frames.clone(),
            "a": self.current_action.clone(),
            "a_prev": self.previous.clone(),
            "r": reward.clone(),
            "done": done.clone(),
            "term": hard.clone(),
            "xi": self.context,
            "ep_step": self.before["ep_step"],
        }
        self.frames.copy_(torch.minimum(self.frames + 1, last))
        self.previous.copy_(self.current_action)

    def compute_observation(self, state):
        rec = self.record()
        obs = self.mdp.observe(
            self.mdp.codec.unflatten(rec["s"]),
            rec["a_prev"],
            rec["xi"],
            {"f": rec["f"]},
        )
        state.obs.policy.copy_(obs.cpu())
