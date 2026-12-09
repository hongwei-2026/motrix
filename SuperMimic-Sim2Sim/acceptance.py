"""Fail closed on partial episodes, invalid metrics, or an unvalidated promotion."""

import argparse
import json
import math
from pathlib import Path


def validate(result, expected_clips=40, minimum_success_rate=1.0):
    errors = []
    rows = result.get("per_clip", {})
    if result.get("start_fraction", 0.0) != 0.0:
        errors.append("Full-clip acceptance requires starting at frame zero")
    if len(rows) != expected_clips or result.get("clips") != expected_clips:
        errors.append(f"Expected {expected_clips} distinct clips")
    successful = 0
    if result.get("screening_rejected_early"):
        errors.append("Early screening cannot count as a full evaluation")
    if result.get("incomplete_clips", 0):
        errors.append("Evaluation contains incomplete clips")
    for name, row in rows.items():
        if row["incomplete"] or (
            not row["failed"] and row["steps"] != row["expected_steps"]
        ):
            errors.append(f"{name}: incomplete episode")
        complete = (
            not row["failed"]
            and not row["incomplete"]
            and row["steps"] == row["expected_steps"]
            and row["steps"] > 0
        )
        successful += int(complete)
        if not complete and minimum_success_rate >= 1.0:
            errors.append(f"{name}: episode did not complete successfully")
        for key in ("normalized_return", "joint_rmse_rad", "root_rmse_m"):
            if not math.isfinite(row[key]):
                errors.append(f"{name}: non-finite {key}")
    measured_rate = successful / expected_clips
    if result.get("success_rate") != measured_rate:
        errors.append("Aggregate success rate disagrees with per-clip records")
    if measured_rate < minimum_success_rate:
        errors.append(
            f"Aggregate success rate {measured_rate:.3%} is below required {minimum_success_rate:.3%}"
        )
    return errors


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--metrics", nargs="+", required=True, type=Path)
    p.add_argument("--expected-clips", type=int, default=40)
    p.add_argument("--minimum-success-rate", type=float, default=1.0)
    p.add_argument("--output", type=Path)
    p.add_argument("--require-distinct-noise-seeds", type=int, default=0)
    a = p.parse_args()
    if not 0 < a.minimum_success_rate <= 1:
        p.error("minimum-success-rate must be in (0,1]")
    reports = []
    noise_seeds = set()
    policies = set()
    for path in a.metrics:
        result = json.loads(path.read_text())
        errors = validate(result, a.expected_clips, a.minimum_success_rate)
        if result.get("noise_scale", 0) > 0:
            noise_seeds.add(result["seed"])
        policies.add(
            (
                result["checkpoint_sha256"],
                result.get("action_gain", 1.0),
                result.get("inference_precision", "checkpoint"),
                result.get("collision_geometry", "original"),
                result.get("floor_gain"),
                result.get("physics_hz", 200),
                result.get("reference_joint_blend", 0.0),
                result.get("inference_batch_size", 0),
            )
        )
        reports.append(
            {
                "file": str(path),
                "passed": not errors,
                "errors": errors,
                "checkpoint_sha256": result["checkpoint_sha256"],
                "action_gain": result.get("action_gain", 1.0),
                "seed": result.get("seed", 0),
                "noise_scale": result.get("noise_scale", 0),
                "normalized_return": result["normalized_return"],
            }
        )
    errors = []
    if len(noise_seeds) < a.require_distinct_noise_seeds:
        errors.append("Insufficient distinct seeds with nonzero observation noise")
    if a.require_distinct_noise_seeds and len(policies) != 1:
        errors.append(
            "Noise repetitions must evaluate one identical deployed controller"
        )
    report = {
        "passed": all(row["passed"] for row in reports) and not errors,
        "errors": errors,
        "runs": reports,
        "noise_seeds": sorted(noise_seeds),
        "minimum_success_rate": a.minimum_success_rate,
    }
    if a.output:
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
