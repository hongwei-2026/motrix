"""Batched native-physics controller selection and independent stress evaluation.

Every cohort uses the same clips and hard termination. Checkpoints and explicit
control/physics settings are compared without reference-state overwrite.
"""

import argparse
import json
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch

from contract import make_environment
from evaluate import sha256
from motrixlab_g1 import MotrixLabG1
from unisupermimic.inference import ActorRunner
from actor_loader import FixedBatchPolicy, load_policy
from unisupermimic_g1.tasks.g1_super_mimic.render import flattened_qpos, reference_qpos


class StressRunner(ActorRunner):
    def __init__(self, *args, noise_scale=0.0, seeds=(0,), trial_width=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.noise_scale = noise_scale
        self.generators = [
            torch.Generator(device=self.device).manual_seed(seed)
            if seed is not None
            else None
            for seed in seeds
        ]
        self.trial_width = trial_width or self.num_envs

    def _observation(self, record):
        obs = super()._observation(record)
        if self.noise_scale:
            noise = torch.cat(
                [
                    torch.rand(
                        (self.trial_width, obs.shape[-1]),
                        device=obs.device,
                        generator=g,
                    )
                    * 2
                    - 1
                    if g is not None
                    else torch.zeros(
                        (self.trial_width, obs.shape[-1]), device=obs.device
                    )
                    for g in self.generators
                ]
            )
            noise = noise.repeat(obs.shape[0] // noise.shape[0], 1)
            obs = obs + noise * self.mdp.obs_noise * self.noise_scale
        return obs


@torch.inference_mode()
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoints", nargs="+", type=Path, required=True)
    p.add_argument("--gains", nargs="+", type=float, default=[1.0])
    p.add_argument("--reference-joint-blends", nargs="+", type=float, default=[0.0])
    p.add_argument(
        "--floor-gain",
        type=float,
        help="Optional smooth reference-height gain schedule: floor <=0.3m, standing >=0.6m",
    )
    p.add_argument("--clips", nargs="*")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--precision", choices=["checkpoint", "fp32"], default="checkpoint")
    p.add_argument(
        "--collision-geometry",
        choices=["original", "convex-hulls", "compound-hulls"],
        default="original",
    )
    p.add_argument("--seeds", nargs="+", type=int)
    p.add_argument(
        "--include-nominal",
        action="store_true",
        help="Also evaluate noiseless episodes; record these for video",
    )
    p.add_argument("--noise-scale", type=float, default=0.0)
    p.add_argument("--start-fraction", type=float, default=0.0)
    p.add_argument("--max-steps", type=int, default=0)
    p.add_argument("--physics-hz", type=int, default=200)
    p.add_argument("--inference-batch-size", type=int, default=0)
    p.add_argument(
        "--reject-on-failure",
        action="store_true",
        help="Stop screening at the first hard failure; unfinished episodes remain incomplete",
    )
    p.add_argument("--record", nargs="*", default=[])
    a = p.parse_args()
    if not 0 <= a.start_fraction < 1 or a.noise_scale < 0:
        p.error("start-fraction must be in [0,1), noise-scale must be nonnegative")
    if any(not 0 < g < 2 for g in a.gains):
        p.error("gains must be in (0,2)")
    if any(not 0 <= b <= 1 for b in a.reference_joint_blends):
        p.error("reference-joint-blends must be in [0,1]")
    if a.physics_hz < 50 or a.physics_hz % 50:
        p.error("physics-hz must be a positive multiple of 50")
    if a.inference_batch_size < 0:
        p.error("inference-batch-size must be nonnegative (0 means adaptive)")
    torch.set_num_threads(8)
    torch.manual_seed(a.seed)
    if a.precision == "fp32":
        torch.set_float32_matmul_precision("highest")
    a.output.mkdir(parents=True, exist_ok=True)
    template = make_environment(a.checkpoints[0], "mujoco")
    mdp = template.supermimic_mdp.to("cuda")
    selected = [
        i for i, n in enumerate(mdp.motion.names) if not a.clips or n in a.clips
    ]
    if not selected or (a.clips and len(selected) != len(a.clips)):
        raise ValueError("Unknown/duplicate clip names or empty selection")
    names = [mdp.motion.names[i] for i in selected]
    width = len(selected)
    seeds = a.seeds or [a.seed]
    if a.include_nominal:
        if not a.noise_scale:
            p.error("--include-nominal requires nonzero --noise-scale")
        seeds = [None, *seeds]
    if len(set(seeds)) != len(seeds):
        p.error("Duplicate repetition seeds")
    cohorts = [
        (path, gain, blend, seed)
        for path in a.checkpoints
        for gain in a.gains
        for blend in a.reference_joint_blends
        for seed in seeds
    ]
    ids = torch.tensor(selected * len(cohorts), device="cuda")
    gains = torch.tensor(
        [g for _, g, _, _ in cohorts], device="cuda"
    ).repeat_interleave(width)
    blends = torch.tensor(
        [b for _, _, b, _ in cohorts], device="cuda"
    ).repeat_interleave(width)
    scene = Path(
        "tasks/g1_super_mimic/src/unisupermimic_g1/assets/robots/g1/scene_supermimic.xml"
    ).resolve()
    if a.collision_geometry == "convex-hulls":
        from collision_hulls import prepare_hulls

        scene = prepare_hulls(
            scene, Path.cwd().parent / "runtime_assets/exact_collision_hulls"
        )
    elif a.collision_geometry == "compound-hulls":
        from compound_hulls import prepare_compound_hulls

        scene = prepare_compound_hulls(
            scene, Path.cwd().parent / "runtime_assets/compound_collision_hulls"
        )
    env = MotrixLabG1(
        scene,
        mdp,
        ids,
        gains[:, None],
        floor_gain=a.floor_gain,
        physics_hz=a.physics_hz,
        reference_joint_blend=blends[:, None],
    )
    offsets = ((mdp.motion.clip_len[ids] - 2) * a.start_fraction).long()
    env.initial_frames += offsets
    env.initialize()
    current = env.record()
    runners = []
    group_width = width * len(a.gains) * len(a.reference_joint_blends) * len(seeds)
    for path in a.checkpoints:
        saved = torch.load(path, map_location="cuda", weights_only=True)
        actor = load_policy(
            SimpleNamespace(supermimic_mdp=mdp, device="cuda"), saved, device="cuda"
        )
        if a.precision == "fp32":
            actor.amp_dtype = None
        if a.inference_batch_size:
            actor = FixedBatchPolicy(actor, a.inference_batch_size)
        runner = StressRunner(
            actor,
            mdp,
            group_width,
            device="cuda",
            noise_scale=a.noise_scale,
            seeds=seeds,
            trial_width=width,
        )
        runners.append(runner)

    def rows(record, k):
        return {
            n: v[k * group_width : (k + 1) * group_width] for n, v in record.items()
        }

    for k, runner in enumerate(runners):
        runner.restart(rows(current, k))
    count = len(ids)
    active = torch.ones(count, device="cuda", dtype=torch.bool)
    failed = torch.zeros_like(active)
    totals = torch.zeros(count, device="cuda")
    steps = torch.zeros(count, device="cuda", dtype=torch.long)
    root_sq = torch.zeros_like(totals)
    joint_sq = torch.zeros_like(totals)
    min_margin_height = torch.full_like(totals, float("inf"))
    min_margin_tilt = torch.full_like(totals, float("inf"))
    recordings = {
        i: {"policy": [], "reference": []}
        for i in range(count)
        if names[i % width] in a.record
        and (not a.include_nominal or cohorts[i // width][3] is None)
    }
    record_ids = torch.tensor(list(recordings), device="cuda", dtype=torch.long)
    terminal = {}
    start = time.monotonic()
    tick = 0
    rejected_early = False
    while bool(active.any()) and (not a.max_steps or tick < a.max_steps):
        if recordings:
            # One readback for all displayed episodes; no per-clip GPU stalls.
            packed = (
                torch.cat(
                    (
                        flattened_qpos(current["s"][record_ids]),
                        reference_qpos(mdp.motion, current["f"][record_ids]),
                        active[record_ids, None].float(),
                    ),
                    -1,
                )
                .cpu()
                .numpy()
            )
            for row, r in zip(packed, recordings.values(), strict=True):
                if row[-1]:
                    r["policy"].append(row[:36].copy())
                    r["reference"].append(row[36:72].copy())
        actions = torch.cat(
            [runner.act(rows(current, k)) for k, runner in enumerate(runners)]
        )
        env.step(actions)
        tr = env.transition
        state = mdp.codec.unflatten(tr["s1"])
        ref = mdp.motion.ref_state(tr["f"])
        height = (state[0][..., 2] - ref[0][..., 2]).abs()
        tilt = (state[1][..., 2, 2] - ref[1][..., 2, 2]).abs()
        min_margin_height = torch.where(
            active,
            torch.minimum(min_margin_height, mdp.cfg.term_height - height),
            min_margin_height,
        )
        min_margin_tilt = torch.where(
            active,
            torch.minimum(min_margin_tilt, mdp.cfg.term_tilt - tilt),
            min_margin_tilt,
        )
        new_fail = tr["term"] & active
        for i in torch.nonzero(new_fail).flatten().tolist():
            terminal[i] = {
                "step": tick + 1,
                "reference_frame": int(tr["f"][i]),
                "height_error_m": float(height[i]),
                "tilt_error": float(tilt[i]),
                "root_xyz": state[0][i].tolist(),
                "finite": bool(torch.isfinite(tr["s1"][i]).all()),
            }
            print(
                "FAIL",
                i // width,
                names[i % width],
                json.dumps(terminal[i]),
                flush=True,
            )
        # Error uses the same current-reference convention as reward/termination.
        root_sq += torch.where(active, (state[0] - ref[0]).square().sum(-1), 0.0)
        joint_sq += torch.where(active, (state[4] - ref[4]).square().mean(-1), 0.0)
        totals += torch.where(active, tr["r"], 0.0)
        steps += active.long()
        failed |= new_fail
        active &= ~tr["done"]
        current = env.record()
        tick += 1
        if a.reject_on_failure and bool(new_fail.any()):
            rejected_early = True
            print(
                "REJECTED_EARLY: hard failure; remaining episodes incomplete",
                flush=True,
            )
            break
        if tick % 1000 == 0:
            print(
                "PROGRESS",
                tick,
                int(active.sum()),
                round(time.monotonic() - start, 1),
                flush=True,
            )
    expected = mdp.motion.clip_len[ids] - 1 - offsets
    normalized = totals / (expected * mdp.max_step_reward)
    summary = []
    for k, (path, gain, blend, seed) in enumerate(cohorts):
        dest = a.output / f"candidate_{k:02d}"
        dest.mkdir(exist_ok=True)
        per_clip = {}
        for j, name in enumerate(names):
            i = k * width + j
            per_clip[name] = {
                "normalized_return": float(normalized[i]),
                "steps": int(steps[i]),
                "expected_steps": int(expected[i]),
                "failed": bool(failed[i]),
                "incomplete": bool(active[i]),
                "root_rmse_m": float((root_sq[i] / steps[i].clamp(min=1)).sqrt()),
                "joint_rmse_rad": float((joint_sq[i] / steps[i].clamp(min=1)).sqrt()),
                "height_margin_m": float(min_margin_height[i]),
                "tilt_margin": float(min_margin_tilt[i]),
                "terminal": terminal.get(i),
            }
            if i in recordings and recordings[i]["policy"]:
                np.savez_compressed(
                    dest / (name + ".npz"),
                    policy=np.stack(recordings[i]["policy"]),
                    reference=np.stack(recordings[i]["reference"]),
                    dt=0.02,
                )
        incomplete = sum(v["incomplete"] for v in per_clip.values())
        failures = sum(v["failed"] for v in per_clip.values())
        result = {
            "backend": "motrixlab",
            "checkpoint_sha256": sha256(path),
            "checkpoint": str(path),
            "action_gain": gain,
            "reference_joint_blend": blend,
            "inference_precision": a.precision,
            "inference_batch_size": a.inference_batch_size,
            "collision_geometry": a.collision_geometry,
            "floor_gain": a.floor_gain,
            "seed": seed,
            "metric_protocol": "v2: errors use current reference, matching reward and termination",
            "runtime_friction": 1.0,
            "noise_scale": 0.0 if seed is None else a.noise_scale,
            "noise_distribution": "uniform +/- scaled training observation half-widths",
            "start_fraction": a.start_fraction,
            "screening_rejected_early": rejected_early,
            "control_hz": 50,
            "physics_hz": a.physics_hz,
            "clips": width,
            "failed_clips": failures,
            "incomplete_clips": incomplete,
            "success_rate": (width - failures - incomplete) / width,
            "normalized_return": sum(v["normalized_return"] for v in per_clip.values())
            / width,
            "per_clip": per_clip,
        }
        (dest / "metrics.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        summary.append(
            {
                "folder": dest.name,
                **{n: v for n, v in result.items() if n != "per_clip"},
            }
        )
    (a.output / "summary.json").write_text(
        json.dumps(
            {
                "candidates": summary,
                "elapsed_seconds": time.monotonic() - start,
                "selection_rule": "Full-clip success first, then mean normalized return; calibration is on the training motion library, not unseen-motion generalization.",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("SUMMARY", json.dumps(summary), flush=True)
    template.close()
    template.backend.close()


if __name__ == "__main__":
    main()
