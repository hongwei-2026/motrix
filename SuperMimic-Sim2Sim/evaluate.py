"""Evaluate every LAFAN1 clip from frame zero; export genuine dynamic trajectories."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

from unisupermimic.inference import ActorRunner
from actor_loader import load_policy
from unisupermimic_g1.tasks.g1_super_mimic.render import flattened_qpos, reference_qpos
from unisupermimic.contracts import STATE_KEY, TRANSITION_KEY
from contract import make_environment


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


@torch.inference_mode()
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument(
        "--backend", choices=["mjwarp", "mujoco", "motrixlab"], required=True
    )
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--clips", nargs="*")
    p.add_argument("--max-steps", type=int, default=0)
    p.add_argument("--action-gain", type=float, default=1.0)
    p.add_argument(
        "--record",
        nargs="*",
        default=["dance1_subject1", "jumps1_subject1", "walk1_subject1"],
    )
    a = p.parse_args()
    if a.backend != "motrixlab" and a.action_gain != 1.0:
        p.error("--action-gain calibrates only the native MotrixLab controller")
    torch.set_num_threads(8)
    torch.manual_seed(0)
    a.output.mkdir(parents=True, exist_ok=True)
    ckpt = torch.load(a.checkpoint, map_location="cuda", weights_only=True)
    # Use the upstream task constructor as the authoritative contract/asset loader.
    template = make_environment(
        a.checkpoint, backend="mujoco" if a.backend == "motrixlab" else a.backend
    )
    mdp = template.supermimic_mdp
    if a.backend == "motrixlab":
        mdp = mdp.to("cuda")
    ids = torch.tensor(
        [i for i, n in enumerate(mdp.motion.names) if not a.clips or n in a.clips],
        device=mdp.default_q.device,
    )
    if a.clips and len(ids) != len(a.clips):
        raise ValueError("Unknown or duplicate clip name")
    selected_ids = ids.clone()
    if a.backend == "motrixlab":
        from motrixlab_g1 import MotrixLabG1

        scene = Path(
            "tasks/g1_super_mimic/src/unisupermimic_g1/assets/robots/g1/scene_supermimic.xml"
        ).resolve()
        env = MotrixLabG1(scene, mdp, ids, a.action_gain)
        env.initialize()
        current = env.record()
        reference = list(mdp.motion.ref_state(current["f"]))
        reference[4] = reference[4].clamp(mdp.kin.q_lo, mdp.kin.q_hi)
        expected = mdp.codec.flatten(tuple(reference))
        reset_error = float((current["s"] - expected).abs().max())
        print("RESET_STATE_MAX_ABS_ERROR", reset_error, flush=True)
        if reset_error > 1e-3:
            raise ValueError("Reset state does not match source contract")
        policy = load_policy(
            SimpleNamespace(supermimic_mdp=mdp, device=mdp.default_q.device),
            ckpt,
            device="cuda",
        )
        num = len(ids)
    else:
        env = template
        num = env.num_envs
        ids = torch.arange(num, device=mdp.default_q.device)
        _, info = env.reset_to_frames(mdp.motion.clip_start.clone())
        current = info[STATE_KEY]
        policy = load_policy(env, ckpt, device="cuda")
    runner = ActorRunner(policy, mdp, num, device="cuda")
    runner.restart(current)
    dev = mdp.default_q.device
    active = torch.ones(num, dtype=torch.bool, device=dev)
    if a.backend != "motrixlab" and a.clips:
        active.zero_()
        active[selected_ids] = True
    selection = active.clone()
    totals = torch.zeros(num, device=dev)
    steps = torch.zeros(num, dtype=torch.long, device=dev)
    failed = torch.zeros(num, dtype=torch.bool, device=dev)
    root_sq = torch.zeros(num, device=dev)
    joint_sq = torch.zeros_like(root_sq)
    names = [mdp.motion.names[i] for i in ids.tolist()]
    recordings = {
        i: {"policy": [], "reference": []}
        for i, n in enumerate(names)
        if n in a.record and selection[i]
    }
    start = time.monotonic()
    tick = 0
    while bool(active.any()) and (not a.max_steps or tick < a.max_steps):
        # Retain only the first episode. Automatic resets never count as survival.
        for i, r in recordings.items():
            if active[i]:
                r["policy"].append(flattened_qpos(current["s"][i]).cpu().numpy())
                r["reference"].append(
                    reference_qpos(mdp.motion, current["f"][i]).cpu().numpy()
                )
        action = runner.act(current)
        out = env.step(action)
        if a.backend == "motrixlab":
            tr = env.transition
            nxt = env.record()
        else:
            tr = out.info[TRANSITION_KEY]
            nxt = out.info[STATE_KEY]
        ps = mdp.codec.unflatten(tr["s1"])
        ref = mdp.motion.ref_state(tr["f"])
        root_sq += torch.where(active, ((ps[0] - ref[0]) ** 2).sum(-1), 0.0)
        joint_sq += torch.where(active, ((ps[4] - ref[4]) ** 2).mean(-1), 0.0)
        totals += torch.where(active, tr["r"], 0.0)
        steps += active.long()
        failed |= tr["term"] & active
        active &= ~tr["done"]
        current = nxt
        tick += 1
        if tick % 500 == 0:
            print(
                json.dumps(
                    {
                        "step": tick,
                        "active": int(active.sum()),
                        "elapsed": round(time.monotonic() - start, 1),
                    }
                ),
                flush=True,
            )
    length = mdp.motion.clip_len[ids] - 1
    normalized = totals / (length * mdp.max_step_reward)
    rows = {
        n: {
            "normalized_return": float(normalized[i]),
            "steps": int(steps[i]),
            "expected_steps": int(length[i]),
            "failed": bool(failed[i]),
            "incomplete": bool(active[i]),
            "root_rmse_m": float((root_sq[i] / steps[i].clamp(min=1)).sqrt()),
            "joint_rmse_rad": float((joint_sq[i] / steps[i].clamp(min=1)).sqrt()),
        }
        for i, n in enumerate(names)
        if selection[i]
    }
    result = {
        "backend": a.backend,
        "checkpoint_sha256": sha256(a.checkpoint),
        "source_run_snapshot_available": (
            a.checkpoint.parent / "run_config.json"
        ).is_file(),
        "action_gain": a.action_gain,
        "control_hz": 50,
        "physics_hz": 200,
        "observation_frame_dim": mdp.obs_dim,
        "history_frames": mdp.history_length,
        "goal_dim": mdp.goal_dim,
        "action_dim": 29,
        "metric_protocol": "v2: errors use current reference, matching reward and termination",
        "runtime_friction": 1.0,
        "clips": len(rows),
        "failed_clips": int(failed.sum()),
        "incomplete_clips": int(active.sum()),
        "success_rate": float((~failed & ~active).float().mean()),
        "normalized_return": float(normalized[selection].mean()),
        "elapsed_seconds": time.monotonic() - start,
        "per_clip": rows,
    }
    if a.backend == "motrixlab":
        result["reset_state_max_abs_error"] = reset_error
    (a.output / "metrics.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    for i, r in recordings.items():
        if r["policy"]:
            np.savez_compressed(
                a.output / (names[i] + ".npz"),
                policy=np.stack(r["policy"]),
                reference=np.stack(r["reference"]),
                dt=0.02,
            )
    print(
        json.dumps({k: v for k, v in result.items() if k != "per_clip"}, indent=2),
        flush=True,
    )
    if a.backend != "motrixlab":
        env.close()
        env.backend.close()
    else:
        template.close()
        template.backend.close()


if __name__ == "__main__":
    main()
