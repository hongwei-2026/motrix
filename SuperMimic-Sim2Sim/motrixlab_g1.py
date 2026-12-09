"""G1 SuperMimic inference port to MotrixLab's DirectEnv and native MotrixSim.

Policy/MDP definitions are reused from Uni-SuperMimic; simulation, reset,
queries, action writes and lifecycle use MotrixLab. No reference pose is
written after an episode reset. Quaternions cross the boundary explicitly:
MotrixLab xyzw <-> SuperMimic wxyz / rotation matrices.
"""

from pathlib import Path
import hashlib
import os
import xml.etree.ElementTree as ET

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
    GeomFrictionWrite,
)
from unisupermimic.contracts.geometry import mat_to_quat
from unisupermimic_g1.tasks.g1_super_mimic.robot import G1_JOINT_NAMES, action_scale

_POOL_INITIALIZED = False


@configclass
class G1TrackingCfg(DirectEnvCfg):
    ctrl_dt: float = 0.02
    sim: SimCfg = SimCfg(dt=0.005)
    max_episode_seconds: float | None = None


def named_scene_copy(scene: Path, runtime: Path) -> Path:
    """Add names and absolute resource paths, retaining numeric strings exactly."""
    root = ET.parse(scene).getroot()
    prefix = hashlib.sha256(str(scene.resolve()).encode()).hexdigest()[:10]
    compiler = root.find("compiler")
    if compiler is not None:
        for key in ("meshdir", "texturedir"):
            if key in compiler.attrib:
                compiler.set(key, str((scene.parent / compiler.get(key)).resolve()))
    world = root.find("worldbody")
    if world is not None:
        for i, node in enumerate(world.iter("geom")):
            if "name" not in node.attrib:
                node.set("name", f"sm_{prefix}_geom_{i:04d}")
    for include in root.iter("include"):
        target = named_scene_copy(
            (scene.parent / include.attrib["file"]).resolve(), runtime
        )
        include.set("file", str(target))
    content = ET.tostring(root, encoding="utf-8")
    target = runtime / ("g1_" + hashlib.sha256(content).hexdigest()[:16] + ".xml")
    if not target.exists():
        temp = target.with_suffix(f".{os.getpid()}.tmp")
        temp.write_bytes(content)
        temp.replace(target)
    return target


class MotrixLabG1(DirectEnv):
    def __init__(
        self,
        scene: Path,
        mdp,
        clip_ids: torch.Tensor,
        action_gain=1.0,
        training=False,
        friction=1.0,
        floor_gain=None,
        reset_windows=None,
        physics_hz=200,
        reference_joint_blend=0.0,
    ):
        import mujoco
        import motrixsim

        global _POOL_INITIALIZED
        if not _POOL_INITIALIZED:
            motrixsim.init_thread_pool(
                num_threads=int(os.environ.get("SM_SIM_THREADS", "4"))
            )
            _POOL_INITIALIZED = True

        # Do not export compiled MJCF: that rounds physical parameters. Only
        # name anonymous geoms, so runtime friction writes can address them.
        source_model = mujoco.MjModel.from_xml_path(str(scene))
        runtime = Path.cwd().parent / "runtime_assets"
        runtime.mkdir(exist_ok=True)
        scene = named_scene_copy(scene, runtime)
        model = mujoco.MjModel.from_xml_path(str(scene))
        for key in (
            "body_mass",
            "body_inertia",
            "body_pos",
            "body_quat",
            "jnt_pos",
            "jnt_axis",
            "dof_armature",
            "dof_damping",
            "geom_pos",
            "geom_quat",
            "geom_size",
            "geom_friction",
            "actuator_gainprm",
            "actuator_biasprm",
            "actuator_forcerange",
            "actuator_ctrlrange",
        ):
            if not np.array_equal(getattr(model, key), getattr(source_model, key)):
                raise ValueError(f"Naming copy changed physical field {key}")
        self.mdp = mdp
        self.device = mdp.default_q.device
        self.clip_ids = clip_ids.to(self.device)
        count = clip_ids.numel()
        self.frames = mdp.motion.clip_start[self.clip_ids].clone()
        self.initial_frames = self.frames.clone()
        self.previous = torch.zeros(count, 29, device=self.device)
        self.action_gain = action_gain
        self.reference_joint_blend = torch.as_tensor(
            reference_joint_blend, device=self.device, dtype=torch.float32
        )
        if not bool(
            (
                (self.reference_joint_blend >= 0) & (self.reference_joint_blend <= 1)
            ).all()
        ):
            raise ValueError("reference_joint_blend must be in [0,1]")
        self.use_reference_feedforward = bool((self.reference_joint_blend != 0).any())
        self.floor_gain = floor_gain
        self.reset_windows = reset_windows
        self.training = training
        self.context = torch.zeros(count, 33, device=self.device)
        self.context[:, 0] = friction
        self.friction = friction
        self.alpha = torch.tensor(
            [action_scale(n) for n in G1_JOINT_NAMES], device=self.device
        )
        self.current_action = self.previous.clone()
        if physics_hz < 50 or physics_hz % 50:
            raise ValueError(
                "physics_hz must be a positive multiple of control Hz (50)"
            )
        self.physics_hz = physics_hz
        cfg = G1TrackingCfg(
            scene=SceneCfg(file=str(scene)), sim=SimCfg(dt=1.0 / physics_hz)
        )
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
        model = mujoco.MjModel.from_xml_path(str(scene))
        # The source environment overwrites sliding friction to 1.0 for both
        # robot and floor at startup/reset. Raw MJCF has a 0.3 floor and is NOT
        # the evaluated physical configuration. Mirror those runtime overrides.
        geom_names = tuple(model.geom(i).name for i in range(model.ngeom))
        self.material_geom_names = geom_names
        if any(not name for name in geom_names):
            raise ValueError("All geoms must be named for friction contract recovery")
        self.materials = self.sim.compile_writes(
            {"friction": GeomFrictionWrite(geom_names)}
        )
        material_values = torch.as_tensor(
            model.geom_friction.copy(), dtype=torch.float32
        )
        material_values[:, 0] = friction
        self.materials.buffer("friction").copy_(
            material_values[None].expand(count, -1, -1)
        )
        self.materials.execute()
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
            fraction = torch.rand(len(ids), device=self.device)
            if self.reset_windows is not None:
                lo, hi = self.reset_windows
                fraction = lo[ids] + fraction * (hi[ids] - lo[ids])
            self.frames[ids] += (fraction * lengths.clamp(min=1)).long()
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
        self.materials.execute(env_ids)
        self.previous[ids] = 0
        self.reads.execute(env_ids)
        self._physical_state = None

    def apply_action(self, actions, state):
        self.before = self.record()
        self.current_action.copy_(actions.to(self.device))
        gain = self.action_gain
        if self.floor_gain is not None:
            height = self.mdp.motion.ref_state(self.frames)[0][:, 2, None]
            blend = ((height - 0.3) / 0.3).clamp(0, 1)
            blend = blend.square() * (3 - 2 * blend)
            gain = self.floor_gain + (self.action_gain - self.floor_gain) * blend
        target = self.mdp.default_q + self.alpha * self.current_action * gain
        if self.use_reference_feedforward:
            # This changes actuator position targets, never the physical state.
            # A single fixed blend applies to every frame of every motion.
            reference_q = self.mdp.motion.ref_state(self.frames)[4].clamp(
                self.mdp.kin.q_lo, self.mdp.kin.q_hi
            )
            target = torch.lerp(target, reference_q, self.reference_joint_blend)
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
