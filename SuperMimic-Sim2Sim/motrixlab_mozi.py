"""Closed-loop Mozi SuperMimic replay on MotrixLab's native MotrixSim backend.

The ONNX contract and reference motion are read from the frozen policy bundle.
Only the reset writes a reference state. Every later pose is produced by the
policy, an HD1910M motor approximation, and MotrixSim physics. Recorded video
therefore contains simulator state rather than reference animation.
"""

from __future__ import annotations

import argparse
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import sys
import time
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
)

DT = 0.004
POLICY_DT = 0.02
PHYSICS_HZ = 250
NUM_GOAL_FRAMES = 10
GOAL_FRAME_STRIDE = 5
_POOL_INITIALIZED = False


@configclass
class MoziTrackingCfg(DirectEnvCfg):
    ctrl_dt: float = POLICY_DT
    sim: SimCfg = SimCfg(dt=DT)
    max_episode_seconds: float | None = None


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def quat_wxyz_to_mat(q: np.ndarray) -> np.ndarray:
    q = np.asarray(q, dtype=np.float64)
    q = q / np.clip(np.linalg.norm(q), 1e-12, None)
    w, x, y, z = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ])


def yaw_from_quat(q: np.ndarray) -> float:
    w, x, y, z = [float(v) for v in q]
    return float(np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))


def wrap_to_pi(a: float) -> float:
    return float((a + np.pi) % (2 * np.pi) - np.pi)


def relative_ori_rot6d(
    root_mat: np.ndarray, target_quats: np.ndarray, yaw_shifts: np.ndarray, yaw_align: str
) -> np.ndarray:
    mats = np.stack([quat_wxyz_to_mat(q) for q in target_quats])
    shifts = np.asarray(yaw_shifts, dtype=np.float64).copy()
    if yaw_align == "current":
        current = float(np.arctan2(root_mat[1, 0], root_mat[0, 0]))
        target = yaw_from_quat(target_quats[0]) + float(shifts[0])
        shifts += current - target
    elif yaw_align != "none":
        raise ValueError(f"Unsupported anchor_ori_yaw_align={yaw_align!r}")
    c, s = np.cos(shifts), np.sin(shifts)
    rz = np.zeros((len(shifts), 3, 3), dtype=np.float64)
    rz[:, 0, 0], rz[:, 0, 1] = c, -s
    rz[:, 1, 0], rz[:, 1, 1], rz[:, 2, 2] = s, c, 1.0
    mats = np.einsum("nij,njk->nik", rz, mats)
    rel = np.einsum("ij,njk->nik", root_mat.T, mats)
    return rel[:, :, :2].reshape(-1).astype(np.float32)


def prepare_scene(repo: Path, bundle, output: Path) -> Path:
    """Build the same Mozi scene as MuJoCo Sim2Sim and serialize it for MotrixSim."""
    import mujoco
    bam_path = repo / "bam/hd1910M.json"
    params = json.loads(bam_path.read_text())
    source = repo / "model/mjcf/robot_moziv1.1.xml"
    spec = mujoco.MjSpec.from_file(str(source))
    spec.option.timestep = DT
    spec.option.iterations = 20
    spec.option.ls_iterations = 10
    spec.option.integrator = mujoco.mjtIntegrator.mjINT_IMPLICITFAST
    spec.worldbody.add_geom(
        name="floor", type=mujoco.mjtGeom.mjGEOM_PLANE, size=[0.0, 0.0, 0.05],
        condim=4, friction=[0.8, 0.01, 0.0001], rgba=[0.82, 0.84, 0.87, 1.0],
    )
    spec.worldbody.add_light(pos=[0.0, -1.2, 2.2], dir=[0.0, 0.4, -1.0])
    for body in spec.bodies:
        for geom in body.geoms:
            if geom.contype or geom.conaffinity:
                geom.friction = [0.8, 0.01, 0.0001]
                geom.condim = 4
                if body.name in ("foot", "foot_2"):
                    geom.name = ("right" if body.name == "foot" else "left") + "_sole_collision"
                    geom.solref = [0.01, 0.7]
                    geom.priority = 1
    existing = {tuple(sorted((x.bodyname1, x.bodyname2))) for x in spec.excludes}
    bodies = {b.name: b for b in spec.bodies}
    for body in spec.bodies:
        if body.name == "world":
            continue
        parent = body.parent
        for _ in range(2):
            if parent is None or parent.name not in bodies or parent.name == "world":
                break
            pair = tuple(sorted((body.name, parent.name)))
            if pair not in existing:
                spec.add_exclude(bodyname1=pair[0], bodyname2=pair[1])
                existing.add(pair)
            parent = parent.parent
    force_limit = 8.0 * float(params["kt"]) / float(params["R"])
    names = set(bundle.tree_joint_names)
    for actuator in spec.actuators:
        target = actuator.target
        target_name = target.name if hasattr(target, "name") else str(target)
        if target_name in names:
            actuator.set_to_motor()
            actuator.forcelimited = True
            actuator.forcerange = (-force_limit, force_limit)
            actuator.gear = [1.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    for joint in spec.joints:
        if joint.name in names:
            joint.armature = float(params["armature"])
            joint.damping = np.full((3, 1), float(params["friction_viscous"]))
            joint.frictionloss = float(params["friction_base"])
            joint.solref_friction = [-50000.0, -200.0]
            joint.solimp_friction = [0.99, 0.9999, 0.001, 0.5, 2.0]
    # Keep the generated file beside the source so ../meshes remains valid.
    output = source.with_name("mozi_motrixsim.xml")
    root = ET.fromstring(spec.to_xml())
    for node in root.iter("joint"):
        if node.get("name") in names:
            node.set("damping", str(float(params["friction_viscous"])))
            node.set("frictionloss", str(float(params["friction_base"])))
            node.set("armature", str(float(params["armature"])))
    output.write_bytes(ET.tostring(root, encoding="utf-8"))
    model = mujoco.MjModel.from_xml_path(str(output))
    # MotrixSim does not expose runtime joint-friction writes. Preserve the
    # identified zero-load BAM friction and viscous term in the serialized MJCF.
    actual = tuple(model.joint(i).name for i in range(1, model.njnt))
    if actual != tuple(bundle.tree_joint_names):
        raise ValueError(f"MotrixSim MJCF joint order mismatch: {actual}")
    return output


class MotrixLabMozi(DirectEnv):
    """One genuine MotrixSim Mozi environment driven by a frozen ONNX actor."""

    def __init__(self, scene: Path, bundle, bam_params: dict, delay_ms: float | None = None):
        import motrixsim

        global _POOL_INITIALIZED
        if not _POOL_INITIALIZED:
            motrixsim.init_thread_pool(num_threads=int(os.environ.get("MOZI_SIM_THREADS", "4")))
            _POOL_INITIALIZED = True
        self.bundle = bundle
        self.names = tuple(bundle.tree_joint_names)
        self.policy_idx = np.asarray(bundle.policy_in_tree_idx, dtype=np.int64)
        self.params = bam_params
        self.delay_ms = bundle.default_delay_ms if delay_ms is None else float(delay_ms)
        # Control writes occur at 50 Hz; choose the closest causal whole control tick.
        self.delay_ticks = max(0, int(round(self.delay_ms / (POLICY_DT * 1000.0))))
        self.delay_queue: deque[np.ndarray] = deque(maxlen=self.delay_ticks + 1)
        self.proprio_hist: deque[np.ndarray] = deque(maxlen=bundle.history_length)
        self.last_action = np.zeros(bundle.action_dim, dtype=np.float64)
        self.prev_q_policy: np.ndarray | None = None
        self.q_target_smooth = np.zeros(len(self.names), dtype=np.float64)
        self.prev_motor_torque = np.zeros(len(self.names), dtype=np.float64)
        self.time_step = 0
        self.loop_yaw_offset = 0.0
        self.clip_yaw_delta = wrap_to_pi(
            yaw_from_quat(bundle.ref_anchor_quat_w[-1])
            - yaw_from_quat(bundle.ref_anchor_quat_w[0])
        )
        cfg = MoziTrackingCfg(scene=SceneCfg(file=str(scene)), sim=SimCfg(dt=DT))
        super().__init__(cfg, 1, backend="motrixsim", headless=True)
        self.reads = self.sim.compile_reads({
            "p": LinkPositionQuery(link=bundle.anchor_body_name),
            "quat": LinkQuaternionQuery(link=bundle.anchor_body_name),
            "v": LinkLinearVelocityQuery(link=bundle.anchor_body_name),
            "w": LinkAngularVelocityQuery(link=bundle.anchor_body_name),
            "q": JointPositionQuery(joints=self.names),
            "qd": JointVelocityQuery(joints=self.names),
        })
        self.resets = self.sim.compile_writes({
            "p": BodyPositionWrite((bundle.anchor_body_name,)),
            "quat": BodyRotationWrite((bundle.anchor_body_name,)),
            "v": BodyLinearVelocityWrite((bundle.anchor_body_name,)),
            "w": BodyAngularVelocityWrite((bundle.anchor_body_name,)),
            "q": JointPositionWrite(self.names),
            "qd": JointVelocityWrite(self.names),
        }, reset=True)
        self.controls = self.sim.compile_writes({"target": CtrlTargetsWrite(self.names)})
        self._action_space = gym.spaces.Box(-np.inf, np.inf, (bundle.action_dim,), dtype=np.float32)
        self._observation_spec = ObservationSpec({
            "policy": ObservationGroupSpec(
                gym.spaces.Box(-np.inf, np.inf, (bundle.input_dim,), dtype=np.float32)
            )
        })
        self.metrics: dict[str, float | bool | int] = {}

    @property
    def observation_spec(self):
        return self._observation_spec

    @property
    def action_space(self):
        return self._action_space

    def _np_state(self):
        p = self.reads["p"][0].cpu().numpy().astype(np.float64)
        quat_xyzw = self.reads["quat"][0].cpu().numpy().astype(np.float64)
        quat = quat_xyzw[[3, 0, 1, 2]]
        v = self.reads["v"][0].cpu().numpy().astype(np.float64)
        w = self.reads["w"][0].cpu().numpy().astype(np.float64)
        q = self.reads["q"][0].cpu().numpy().astype(np.float64)
        qd = self.reads["qd"][0].cpu().numpy().astype(np.float64)
        return p, quat, v, w, q, qd

    def reset(self, env_ids):
        idx = 0
        m = self.bundle.motion
        anchor = self.bundle.anchor_body_idx
        quat_wxyz = np.asarray(m["body_quat_w"][idx, anchor], dtype=np.float32)
        quat_xyzw = quat_wxyz[[1, 2, 3, 0]]
        R = quat_wxyz_to_mat(quat_wxyz)
        values = {
            "p": torch.as_tensor(m["body_pos_w"][idx, anchor])[None, None],
            "quat": torch.as_tensor(quat_xyzw)[None, None],
            "v": torch.as_tensor(m["body_lin_vel_w"][idx, anchor])[None, None],
            "w": torch.as_tensor(R.T @ m["body_ang_vel_w"][idx, anchor])[None, None],
            "q": torch.as_tensor(m["joint_pos"][idx])[None],
            "qd": torch.as_tensor(m["joint_vel"][idx])[None],
        }
        for key, value in values.items():
            self.resets.buffer(key)[env_ids] = value.to(self.resets.buffer(key).dtype)
        self.resets.execute(env_ids)
        self.reads.execute(env_ids)
        self.time_step = idx
        self.loop_yaw_offset = 0.0
        self.last_action.fill(0.0)
        self.prev_q_policy = None
        q0 = np.asarray(m["joint_pos"][idx], dtype=np.float64)
        self.q_target_smooth[:] = q0
        self.prev_motor_torque.fill(0.0)
        self.delay_queue.clear()
        for _ in range(self.delay_ticks + 1):
            self.delay_queue.append(q0.copy())
        self.proprio_hist.clear()
        s0 = self._current_proprio()
        for _ in range(self.bundle.history_length):
            self.proprio_hist.append(s0.copy())

    def _current_proprio(self) -> np.ndarray:
        _, quat, _, w_world, q, qd = self._np_state()
        R = quat_wxyz_to_mat(quat)
        gravity = R.T @ np.array([0.0, 0.0, -1.0])
        ang_vel = R.T @ w_world
        q_policy = q[self.policy_idx]
        q_rel = q_policy - self.bundle.default_q_action
        dq = qd[self.policy_idx]
        if self.bundle.joint_vel_source == "encoder_fd":
            if self.prev_q_policy is not None:
                dq = (q_policy - self.prev_q_policy) / POLICY_DT
            self.prev_q_policy = q_policy.copy()
        return np.concatenate([gravity, ang_vel, q_rel, dq, self.last_action]).astype(np.float32)

    def policy_observation(self) -> np.ndarray:
        frames = np.stack(list(self.proprio_hist))
        chunks, off = [], 0
        for width in self.bundle.term_widths:
            chunks.append(frames[:, off:off + width].reshape(-1))
            off += width
        hist = np.concatenate(chunks)
        offsets = np.arange(NUM_GOAL_FRAMES, dtype=np.int64) * GOAL_FRAME_STRIDE
        raw = self.time_step + offsets
        wraps, idx = raw // self.bundle.num_frames, raw % self.bundle.num_frames
        yaw = self.loop_yaw_offset + wraps.astype(np.float64) * self.clip_yaw_delta
        command = np.concatenate([
            self.bundle.ref_joint_pos_A[idx], self.bundle.ref_joint_vel_A[idx]
        ], axis=-1).reshape(-1)
        _, quat, _, _, _, _ = self._np_state()
        ori = relative_ori_rot6d(
            quat_wxyz_to_mat(quat), self.bundle.ref_anchor_quat_w[idx], yaw,
            self.bundle.anchor_ori_yaw_align,
        )
        obs = np.concatenate([hist, command, ori]).astype(np.float32)
        if obs.shape != (self.bundle.input_dim,):
            raise RuntimeError(f"Observation contract mismatch: {obs.shape} != {(self.bundle.input_dim,)}")
        if not np.isfinite(obs).all():
            raise RuntimeError("Non-finite policy observation")
        return obs

    def _motor_torque(self, target: np.ndarray, q: np.ndarray, qd: np.ndarray) -> np.ndarray:
        p = self.params
        max_step = float(p.get("max_velocity", 100.0)) * POLICY_DT
        self.q_target_smooth = np.clip(
            target, self.q_target_smooth - max_step, self.q_target_smooth + max_step
        )
        load = float(np.sum(np.abs(self.prev_motor_torque)))
        vin = max(7.0, 7.7 - 0.12 * load)
        kp = self.bundle.kp_fw_tree
        duty = np.clip((self.q_target_smooth - q) * kp * 0.166, -0.97, 0.97)
        torque = (float(p["kt"]) * vin * duty - float(p["kt"]) ** 2 * qd) / float(p["R"])
        self.prev_motor_torque = torque.copy()
        return torque

    def apply_action(self, actions, state):
        action = actions[0].detach().cpu().numpy().astype(np.float64)
        if self.bundle.action_clip is not None:
            action = np.clip(action, -self.bundle.action_clip, self.bundle.action_clip)
        q_target_A = np.clip(
            self.bundle.default_q_action + self.bundle.action_scale * action,
            self.bundle.action_lo, self.bundle.action_hi,
        )
        target = np.zeros(len(self.names), dtype=np.float64)
        target[self.policy_idx] = q_target_A
        self.delay_queue.append(target)
        _, _, _, _, q, qd = self._np_state()
        torque = self._motor_torque(self.delay_queue[0], q, qd)
        self.controls.buffer("target")[0] = torch.as_tensor(
            torque, dtype=self.controls.buffer("target").dtype
        )
        self.controls.execute()
        self.last_action = action

    def compute_transition(self, state):
        self.reads.execute()
        self.proprio_hist.append(self._current_proprio())
        p, quat, _, _, q, _ = self._np_state()
        ref = self.bundle.motion["joint_pos"][self.time_step]
        R = quat_wxyz_to_mat(quat)
        grav_z = float((R.T @ np.array([0.0, 0.0, -1.0]))[2])
        fallen = bool(float(p[2]) < 0.09 or grav_z > -0.35)
        mae = float(np.mean(np.abs(q - ref)))
        self.metrics = {
            "frame": int(self.time_step), "root_z": float(p[2]),
            "grav_z": grav_z, "joint_mae_rad": mae, "fallen": fallen,
        }
        state.reward.fill_(float(np.exp(-mae / 0.11)))
        state.terminated.fill_(fallen)
        state.truncated.fill_(False)
        self.time_step += 1
        if self.time_step >= self.bundle.num_frames:
            self.time_step = 0
            self.loop_yaw_offset += self.clip_yaw_delta

    def compute_observation(self, state):
        state.obs.policy[0] = torch.as_tensor(
            self.policy_observation(), dtype=state.obs.policy.dtype
        )

    def qpos(self) -> np.ndarray:
        p, quat, _, _, q, _ = self._np_state()
        return np.concatenate([p, quat, q])


def render_video(scene: Path, trajectory: list[np.ndarray], output: Path, fps: int = 50):
    import imageio.v3 as iio
    import mujoco
    from mujoco.rendering.classic.renderer import Renderer

    model = mujoco.MjModel.from_xml_path(str(scene))
    data = mujoco.MjData(model)
    renderer = Renderer(model, height=480, width=640)
    camera = mujoco.MjvCamera()
    camera.type = mujoco.mjtCamera.mjCAMERA_FREE
    camera.distance = 0.85
    camera.azimuth = 135.0
    camera.elevation = -15.0
    frames = []
    for qpos in trajectory:
        data.qpos[:] = qpos
        mujoco.mj_forward(model, data)
        camera.lookat[:] = qpos[:3]
        renderer.update_scene(data, camera=camera)
        frames.append(renderer.render().copy())
    output.parent.mkdir(parents=True, exist_ok=True)
    iio.imwrite(output, np.stack(frames), fps=fps)
    for label, idx in (("start", 0), ("middle", len(frames) // 2), ("end", -1)):
        iio.imwrite(output.with_name(output.stem + f"_{label}.png"), frames[idx])
    renderer.close()


def parse_args():
    p = argparse.ArgumentParser(description="Mozi ONNX closed-loop replay in MotrixSim")
    p.add_argument("--policy", type=Path, required=True, help="policy.json or policy.onnx")
    p.add_argument("--mozi-repo", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--steps", type=int, default=1050)
    p.add_argument("--delay-ms", type=float)
    p.add_argument("--record", action="store_true")
    return p.parse_args()


def main():
    args = parse_args()
    repo = args.mozi_repo.resolve()
    sys.path.insert(0, str(repo))
    from tools.sim2sim import SuperMimicOnnxBundle

    policy = args.policy.resolve()
    onnx = policy.parent / "policy.onnx" if policy.suffix == ".json" else policy
    bundle = SuperMimicOnnxBundle(onnx)
    if bundle.contract_version != "mozi-supermimic-v1":
        raise ValueError(f"Unsupported policy contract: {bundle.contract_version!r}")
    if bundle.action_dim != 19 or len(bundle.tree_joint_names) != 19:
        raise ValueError("Mozi contract must expose exactly 19 actions and 19 joints")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    scene = prepare_scene(repo, bundle, args.output_dir / "mozi_motrixsim.xml")
    bam = json.loads((repo / "bam/hd1910M.json").read_text())
    env = MotrixLabMozi(scene, bundle, bam, args.delay_ms)
    env.initialize()
    obs = env.policy_observation()
    if obs.shape[0] != bundle.input_dim:
        raise ValueError("Initial observation does not satisfy ONNX input contract")
    trajectory, rows = [env.qpos()], []
    start = time.monotonic()
    falls = 0
    for step in range(args.steps):
        action = bundle.act(obs, env.time_step)
        if not np.isfinite(action).all() or action.shape != (19,):
            raise RuntimeError(f"Invalid ONNX action at step {step}: {action.shape}")
        env.step(torch.as_tensor(action, dtype=torch.float32)[None])
        obs = env.policy_observation()
        row = dict(env.metrics)
        row["step"] = step
        rows.append(row)
        falls += int(bool(row["fallen"]))
        trajectory.append(env.qpos())
    elapsed = time.monotonic() - start
    maes = np.array([float(r["joint_mae_rad"]) for r in rows])
    report = {
        "backend": "motrixsim",
        "physics_engine": "MotrixSim via MotrixLab DirectEnv",
        "contract_version": bundle.contract_version,
        "policy_sha256": sha256(onnx),
        "model_id": bundle.meta.get("model_id", "moziv1.1-1128"),
        "joint_names": list(bundle.tree_joint_names),
        "joint_order_exact": True,
        "action_dim": bundle.action_dim,
        "observation_dim": bundle.input_dim,
        "policy_dt": bundle.policy_dt,
        "physics_dt": DT,
        "steps": args.steps,
        "falls": falls,
        "first_fall": next((int(r["step"]) for r in rows if r["fallen"]), None),
        "joint_mae_rad": float(maes.mean()),
        "joint_mae_p95_rad": float(np.quantile(maes, 0.95)),
        "min_root_z_m": float(min(float(r["root_z"]) for r in rows)),
        "elapsed_seconds": elapsed,
        "real_time_factor": args.steps * POLICY_DT / elapsed,
        "known_approximation": (
            "BAM load-dependent friction and sub-control-tick delay are represented by "
            "identified static friction and the closest causal 50 Hz delay tick because the "
            "current MotrixSim backend exposes actuator control but not runtime DOF friction writes."
        ),
    }
    (args.output_dir / "motrixsim_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )
    np.savez_compressed(args.output_dir / "motrixsim_trajectory.npz", qpos=np.stack(trajectory))
    if args.record:
        render_video(scene, trajectory, args.output_dir / "mozi_motrixsim.mp4")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
