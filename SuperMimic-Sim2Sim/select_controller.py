"""Select a controller only from complete, passing nominal/stress evidence."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from acceptance import validate


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", nargs="+", type=Path, required=True)
    p.add_argument("--require-noise-seeds", type=int, default=3)
    p.add_argument("--minimum-noise-scale", type=float, default=0.1)
    p.add_argument("--minimum-success-rate", type=float, default=1.0)
    p.add_argument("--physics-hz", type=int, default=200)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if not 0 < a.minimum_success_rate <= 1:
        p.error("minimum-success-rate must be in (0,1]")
    groups = defaultdict(list)
    for folder in a.runs:
        for path in sorted(folder.rglob("metrics.json")):
            result = json.loads(path.read_text())
            if result.get("backend") != "motrixlab" or result.get("clips") != 40:
                continue
            groups[
                (
                    result["checkpoint_sha256"],
                    result["action_gain"],
                    result.get("inference_precision", "checkpoint"),
                    result.get("collision_geometry", "original"),
                    result.get("floor_gain"),
                    result.get("physics_hz", 200),
                    result.get("reference_joint_blend", 0.0),
                    result.get("inference_batch_size", 0),
                )
            ].append((path, result))
    candidates = []
    for (
        checkpoint_hash,
        gain,
        precision,
        geometry,
        floor_gain,
        physics_hz,
        reference_joint_blend,
        inference_batch_size,
    ), trials in groups.items():
        errors = []
        for path, result in trials:
            errors.extend(
                f"{path}: {message}"
                for message in validate(
                    result, minimum_success_rate=a.minimum_success_rate
                )
            )
            if (
                result.get("runtime_friction"),
                result.get("control_hz"),
                result.get("physics_hz"),
            ) != (1.0, 50, a.physics_hz):
                errors.append(f"{path}: physical evaluation contract differs")
        nominal = [(path, r) for path, r in trials if r.get("noise_scale", 0) == 0]
        stress = [
            (path, r)
            for path, r in trials
            if r.get("noise_scale", 0) >= a.minimum_noise_scale
            and r.get("seed") is not None
        ]
        seeds = {r["seed"] for _, r in stress}
        if not nominal:
            errors.append("Missing complete nominal evaluation")
        if len(seeds) < a.require_noise_seeds:
            errors.append("Not enough independent stress seeds")
        candidate = {
            "checkpoint_sha256": checkpoint_hash,
            "checkpoint": trials[0][1]["checkpoint"],
            "action_gain": gain,
            "inference_precision": precision,
            "collision_geometry": geometry,
            "floor_gain": floor_gain,
            "physics_hz": physics_hz,
            "reference_joint_blend": reference_joint_blend,
            "inference_batch_size": inference_batch_size,
            "eligible": not errors,
            "errors": errors,
            "nominal_return": min(
                (r["normalized_return"] for _, r in nominal), default=None
            ),
            "stress_seeds": sorted(seeds),
            "stress_returns": [r["normalized_return"] for _, r in stress],
            "evidence": [str(path) for path, _ in trials],
        }
        candidates.append(candidate)
    eligible = [row for row in candidates if row["eligible"]]
    eligible.sort(
        key=lambda row: (row["nominal_return"], min(row["stress_returns"], default=0)),
        reverse=True,
    )
    report = {
        "selected": eligible[0] if eligible else None,
        "candidates": candidates,
        "rule": "Evaluate all 40 clips in every supplied run with no incomplete episodes and identical physical thresholds; require the configured minimum success rate, nominal plus independent observation-noise seeds; rank passing controllers by nominal normalized return, then worst stress return.",
        "required_stress_seeds": a.require_noise_seeds,
        "minimum_noise_scale": a.minimum_noise_scale,
        "minimum_success_rate": a.minimum_success_rate,
    }
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["selected"], indent=2))
    raise SystemExit(0 if eligible else 1)


if __name__ == "__main__":
    main()
