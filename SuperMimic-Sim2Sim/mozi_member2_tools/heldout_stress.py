"""Held-out stress seeds for every final export that passed the gate.

Seeds 7-11 were never used to choose checkpoints or iteration counts, so they measure whether a 13/13 result
is robust or a lucky draw. Run from the mozi_rl repository root:
    python heldout_stress.py --state <pipeline.state> [--seeds 7 8 9 10 11] [--only <run_dir>]
Writes <run_dir>/heldout_stress_seeds.json per policy and prints one line per policy. CPU only.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path
import re

from rl.tasks.supermimic.eval_sim2real import run_stress_gate
from rl.tasks.supermimic.release import verified_release


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", type=Path, required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=[7, 8, 9, 10, 11])
    ap.add_argument("--only", type=Path, default=None, help="evaluate only this run directory")
    args = ap.parse_args()

    text = args.state.read_text()
    passed = set(re.findall(r" \| (stress_\S+) \| OK ", text))
    seen = set()
    for tag, run in re.findall(r" \| (train_\S+) \| OK \| run=(\S+)", text):
        if args.only is not None and run != str(args.only):
            continue
        stress_tag = "stress_" + tag[len("train_"):]
        if stress_tag not in passed or run in seen:
            continue
        seen.add(run)
        run_dir = Path(run)
        onnx = run_dir / "policy.onnx"
        if not onnx.is_file():
            continue
        try:
            release = verified_release(run_dir, strict=True)
            verdict = {"strict_release": True, "onnx_sha256": release.onnx_sha256}
        except Exception as exc:  # reported as-is; the gate result itself stays in the stress report
            verdict = {"strict_release": False, "error": str(exc)}
        rows = []
        for seed in args.seeds:
            with contextlib.redirect_stdout(io.StringIO()):
                results, _ = run_stress_gate(onnx, steps=1050, seed=seed, json_out=None)
            rows.append({
                "seed": seed,
                "passed": sum(1 for r in results if r["passed"]),
                "total": len(results),
                "failing": [r["scenario"] for r in results if not r["passed"]],
            })
        full = sum(1 for r in rows if r["passed"] == r["total"])
        (run_dir / "heldout_stress_seeds.json").write_text(json.dumps({
            "note": "Held-out stress seeds; none was used to choose checkpoints or iteration counts.",
            "seeds": args.seeds,
            "verified_release": verdict,
            "full_pass_seeds": full,
            "rows": rows,
        }, indent=2) + "\n")
        print(
            f"{tag}: strict_release={verdict['strict_release']} full 13/13 on {full}/{len(rows)} held-out seeds | "
            + " ".join(f"{r['passed']}/13" for r in rows),
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
