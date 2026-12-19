"""Full-clip tracking metrics of deployed SuperMimic policies in native MuJoCo (nominal replay, one pass from frame 0).

Same construction as `tools/sim2sim.py` without --stress: default BAM delay, Kp and action clip, seamless goal
window. For every policy step of the first pass the simulated root pose, joint angles and joint targets are stored
next to the reference ones. Each (policy, clip) case reports:
  completed           reached the last frame without a fall or NaN (fall = upstream stress-gate rule: trunk height
                      < 0.12 m or trunk tilt > 60 deg)
  tracking_collapsed  the upstream stress-gate collapse rules for nominal scenarios (rl/tasks/supermimic/
                      eval_sim2real.py: mean joint MAE > 0.110 rad, worst joint time-averaged MAE > 22 deg,
                      target high-frequency share > 4 %, target acceleration P95 > 0.08 rad)
  success             completed and not tracking_collapsed
  joint_rmse_rad      sqrt of the mean squared error over all steps and the 19 tree joints (also legs / arms / head)
  root_rmse_m         RMS distance between simulated and reference root (trunk) position, plus xy and z parts
  root_ori_err_deg    geodesic angle between simulated and reference root orientation (mean and max)
  failure             first fall step, NaN, or the collapse reasons
The official task return is not computed by this script.

Run from the mozi_rl repository root (CPU only):
  python tracking_eval.py --plan cases.json --out metrics.json [--csv metrics.csv --md metrics.md]
cases.json is a list of {"tag", "onnx", "npz", "clip", "split"} (npz = reference motion file to feed).
Tables only, from an existing metrics.json (no simulation, no mozi_rl import):
  python tracking_eval.py --tables-from metrics.json --out ignored [--csv metrics.csv --md metrics.md]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

LEGS = ("hip_", "knee", "ankle_")
ARMS = ("shoulder", "elbow")
FALL_HEIGHT_M, FALL_GRAV_Z = 0.12, -0.50  # stress-gate fall rule (nominal scenario)
NUMERIC = {
    "joint_rmse_rad": 4, "legs_rmse_rad": 4, "arms_rmse_rad": 4, "head_rmse_rad": 4, "joint_mae_rad": 4,
    "root_rmse_m": 3, "root_xy_rmse_m": 3, "root_z_rmse_m": 3, "root_final_offset_m": 3,
    "worst_joint_mae_deg": 1, "joint_peak_err_deg": 1, "root_ori_err_mean_deg": 1, "root_ori_err_max_deg": 1,
    "cmd_hf4_ratio": 4, "cmd_ddq_p95_rad": 4,
}
COLUMNS = [
    ("tag", "policy"), ("clip", "motion"), ("split", "split"), ("steps", "steps (done/expected)"),
    ("completed", "completed"), ("tracking_collapsed", "tracking collapsed"), ("success", "success"),
    ("joint_rmse_rad", "joint RMSE (rad)"), ("legs_rmse_rad", "legs RMSE"), ("arms_rmse_rad", "arms RMSE"),
    ("joint_mae_rad", "joint MAE (rad)"), ("worst_joint", "worst joint"),
    ("worst_joint_mae_deg", "worst joint MAE (deg)"), ("joint_peak_err_deg", "joint peak error (deg)"),
    ("root_rmse_m", "root RMSE (m)"), ("root_xy_rmse_m", "root xy RMSE (m)"), ("root_z_rmse_m", "root z RMSE (m)"),
    ("root_final_offset_m", "root final offset (m)"),
    ("root_ori_err_mean_deg", "root ori err mean (deg)"), ("root_ori_err_max_deg", "root ori err max (deg)"),
    ("failure_reason", "failure"),
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def quat_angle_deg(qa: np.ndarray, qb: np.ndarray) -> float:
    dot = min(1.0, max(-1.0, abs(float(np.dot(qa, qb)))))
    return math.degrees(2.0 * math.acos(dot))


def target_chatter(cmd: np.ndarray, dt: float) -> tuple[float, float]:
    """High-frequency share of the joint-target power spectrum (>4 Hz over >0.2 Hz) and acceleration P95, as the gate."""
    if len(cmd) < 16:
        return 0.0, 0.0
    ddq = np.diff(cmd, n=2, axis=0)
    freqs = np.fft.rfftfreq(len(cmd), d=float(dt))
    psd = np.abs(np.fft.rfft(cmd - cmd.mean(axis=0, keepdims=True), axis=0)) ** 2
    total = float(psd[freqs > 0.2].sum())
    return (float(psd[freqs > 4.0].sum() / total) if total > 1e-9 else 0.0, float(np.percentile(np.abs(ddq), 95)))


def evaluate(onnx: Path, npz: Path | None) -> dict:
    import mujoco
    import tools.sim2sim as s2s
    from rl.tasks.supermimic import eval_sim2real as gate
    from rl.tasks.supermimic import robot

    bundle = s2s.SuperMimicOnnxBundle(onnx, npz)
    sim = s2s.MoziSuperMimicSim2Sim(
        bundle, robot.XML, robot.BAM_JSON,
        delay_ms=None, gyro_frame="auto", loop_mode="seamless", action_clip=None, kp_legs=None, kp_others=None,
    )
    motion, anchor = bundle.motion, int(bundle.anchor_body_idx)
    expected = int(bundle.num_frames)
    sim_q, sim_p, sim_r, ref_q, ref_p, ref_r, targets = [], [], [], [], [], [], []
    first_fall, nan = None, False
    while True:
        out = sim.step()
        frame = int(out["frame"])
        q = sim.data.qpos[sim.tree_qids].astype(np.float64)
        p = sim.data.qpos[0:3].astype(np.float64)
        r = sim.data.qpos[3:7].astype(np.float64)
        if not (np.all(np.isfinite(q)) and np.all(np.isfinite(p)) and np.all(np.isfinite(r))):
            nan = True
            break
        sim_q.append(q); sim_p.append(p); sim_r.append(r)
        ref_q.append(motion["joint_pos"][frame].astype(np.float64))
        ref_p.append(motion["body_pos_w"][frame, anchor].astype(np.float64))
        ref_r.append(motion["body_quat_w"][frame, anchor].astype(np.float64))
        targets.append(np.clip(
            bundle.default_q_action + bundle.action_scale * sim.last_action, bundle.action_lo, bundle.action_hi
        ).astype(np.float64))
        trunk_r = sim.data.xmat[sim.trunk_id].reshape(3, 3)
        grav_z = float((trunk_r.T @ np.array([0.0, 0.0, -1.0]))[2])
        if first_fall is None and (float(sim.data.xpos[sim.trunk_id, 2]) < FALL_HEIGHT_M or grav_z > FALL_GRAV_Z):
            first_fall = frame
            break
        if out["clip_done"]:
            break

    sim_q, sim_p, sim_r = np.asarray(sim_q), np.asarray(sim_p), np.asarray(sim_r)
    ref_q, ref_p, ref_r, targets = np.asarray(ref_q), np.asarray(ref_p), np.asarray(ref_r), np.asarray(targets)
    names = list(bundle.tree_joint_names)
    err = sim_q - ref_q
    group = lambda tokens: [i for i, n in enumerate(names) if any(t in n for t in tokens)]
    leg_idx, arm_idx, head_idx = group(LEGS), group(ARMS), [names.index("head")]
    dpos = np.linalg.norm(sim_p - ref_p, axis=1)
    dz = sim_p[:, 2] - ref_p[:, 2]
    dxy = np.linalg.norm(sim_p[:, :2] - ref_p[:, :2], axis=1)
    ori = np.asarray([quat_angle_deg(a, b) for a, b in zip(sim_r, ref_r)])
    rmse = lambda e: float(np.sqrt(np.mean(np.asarray(e) ** 2)))
    per_joint_mae = np.abs(err).mean(axis=0)
    per_joint_rmse = np.sqrt(np.mean(err ** 2, axis=0))
    mean_mae = float(np.abs(err).mean())
    worst_idx = int(np.argmax(per_joint_mae))
    worst_mae_deg = math.degrees(float(per_joint_mae[worst_idx]))
    hf4, ddq95 = target_chatter(targets, bundle.policy_dt)
    reasons = []
    if mean_mae > gate.MAX_MAE_RAD:
        reasons.append(f"MAE {mean_mae:.3f}>{gate.MAX_MAE_RAD:.3f}rad")
    if worst_mae_deg > gate.MAX_JOINT_MAE_DEG:
        reasons.append(f"{names[worst_idx]} {worst_mae_deg:.1f}>{gate.MAX_JOINT_MAE_DEG:.1f}deg")
    if hf4 > gate.MAX_CMD_HF4_RATIO:
        reasons.append(f"HF4 {hf4 * 100:.1f}%>{gate.MAX_CMD_HF4_RATIO * 100:.1f}%")
    if ddq95 > gate.MAX_CMD_DDQ_P95_RAD:
        reasons.append(f"ddq95 {ddq95:.3f}>{gate.MAX_CMD_DDQ_P95_RAD:.3f}rad")
    completed = not nan and first_fall is None and len(sim_q) >= expected
    collapsed = completed and bool(reasons)
    failure = None
    if nan:
        failure = {"step": len(sim_q), "reason": "NaN"}
    elif first_fall is not None:
        failure = {"step": first_fall, "reason": "fall"}
    elif len(sim_q) < expected:
        failure = {"step": len(sim_q), "reason": "clip not completed"}
    elif reasons:
        failure = {"step": None, "reason": "tracking collapse: " + "; ".join(reasons)}
    return {
        "expected_steps": expected,
        "completed_steps": int(len(sim_q)),
        "completed": completed,
        "tracking_collapsed": collapsed,
        "success": completed and not collapsed,
        "failure": failure,
        "joint_rmse_rad": rmse(err),
        "joint_mae_rad": mean_mae,
        "worst_joint": names[worst_idx],
        "worst_joint_mae_deg": worst_mae_deg,
        "joint_peak_err_deg": math.degrees(float(np.abs(err).max())),
        "legs_rmse_rad": rmse(err[:, leg_idx]),
        "arms_rmse_rad": rmse(err[:, arm_idx]),
        "head_rmse_rad": rmse(err[:, head_idx]),
        "per_joint_rmse_rad": {n: float(v) for n, v in zip(names, per_joint_rmse)},
        "root_rmse_m": rmse(dpos),
        "root_xy_rmse_m": rmse(dxy),
        "root_z_rmse_m": rmse(dz),
        "root_final_offset_m": float(dpos[-1]),
        "root_ori_err_mean_deg": float(np.mean(ori)),
        "root_ori_err_max_deg": float(np.max(ori)),
        "cmd_hf4_ratio": hf4,
        "cmd_ddq_p95_rad": ddq95,
        "delay_ms": float(bundle.default_delay_ms),
        "engine": f"mujoco {mujoco.__version__}",
        "criteria": {
            "fall": f"trunk height < {FALL_HEIGHT_M} m or trunk tilt indicator > {FALL_GRAV_Z}",
            "collapse_nominal": f"mean joint MAE > {gate.MAX_MAE_RAD} rad; worst joint time-averaged MAE > "
                                f"{gate.MAX_JOINT_MAE_DEG} deg; target HF share > {gate.MAX_CMD_HF4_RATIO}; "
                                f"target acceleration P95 > {gate.MAX_CMD_DDQ_P95_RAD} rad",
        },
    }


def cell(record: dict, key: str) -> str:
    if key == "steps":
        return f"{record.get('completed_steps', '-')}/{record.get('expected_steps', '-')}"
    value = record.get(key)
    if value is None:
        return "-"
    if key in ("completed", "tracking_collapsed", "success"):
        return "yes" if value else "no"
    return f"{value:.{NUMERIC[key]}f}" if key in NUMERIC else str(value)


def average(records: list[dict], key: str) -> float:
    values = [r[key] for r in records if isinstance(r.get(key), (int, float))]
    return float(np.mean(values)) if values else float("nan")


def write_tables(records: list[dict], csv_path: Path | None, md_path: Path | None) -> None:
    if csv_path:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow([h for _, h in COLUMNS] + ["policy.onnx SHA256"])
            writer.writerows([[cell(r, k) for k, _ in COLUMNS] + [r["onnx_sha256"]] for r in records])
    if not md_path:
        return
    shown = COLUMNS[:19] + COLUMNS[20:]
    lines = ["| " + " | ".join(h for _, h in shown) + " |", "|" + "---|" * len(shown)]
    lines += ["| " + " | ".join(cell(r, k) for k, _ in shown) + " |" for r in records]
    lines += ["", "## 按策略汇总（在其评测的全部动作上平均）", "",
              "| policy | motions | completed | success | joint RMSE mean (rad) | root RMSE mean (m) | root ori err mean (deg) |",
              "|---|---|---|---|---|---|---|"]
    for tag in dict.fromkeys(r["tag"] for r in records):
        for split in ("all", "train", "unseen"):
            rows = [r for r in records if r["tag"] == tag and (split == "all" or r["split"] == split)]
            if rows:
                count = lambda key: sum(bool(r.get(key)) for r in rows)
                lines.append(
                    f"| {tag} ({split}) | {len(rows)} | {count('completed')}/{len(rows)} | {count('success')}/{len(rows)} | "
                    f"{average(rows, 'joint_rmse_rad'):.4f} | {average(rows, 'root_rmse_m'):.3f} | "
                    f"{average(rows, 'root_ori_err_mean_deg'):.1f} |"
                )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def plan_from_state(state: Path) -> list[dict]:
    """Every multi-motion final export (run folder train_v11*) whose stress gate passed, on all 11 clips."""
    import re
    text = state.read_text(encoding="utf-8")
    passed = set(re.findall(r" \| (stress_\S+) \| OK ", text))
    runs, seen = [], set()
    for tag, run in re.findall(r" \| (train_\S+) \| OK \| run=(\S+)", text):
        if "stress_" + tag[len("train_"):] in passed and run not in seen and Path(run).parent.name.startswith("train_v11"):
            seen.add(run)
            runs.append((f"{Path(run).parent.name}_{Path(run).name}", Path(run) / "policy.onnx"))
    train = ["freestyle_dance", "gouxiong_duosuomao", "hiphop_dance", "jazz_dance", "langzi_tiqiu", "popping_dance",
             "shanshenbu", "waacking_dance", "yaotouhuangnao"]
    unseen = ["tiktok", "tieshankao"]
    motions = Path("/root/mozi_data/motions_v11")
    return [dict(tag=tag, onnx=str(onnx), npz=str(motions / c / f"{c}.npz"), clip=c, split=split)
            for tag, onnx in runs for split, clips in (("train", train), ("unseen", unseen)) for c in clips]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", type=Path, default=None, help="explicit list of cases")
    ap.add_argument("--from-state", type=Path, default=None, help="pipeline.state: all clean multi-motion finals x 11 clips")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--csv", type=Path, default=None)
    ap.add_argument("--md", type=Path, default=None)
    ap.add_argument("--tables-from", type=Path, default=None,
                    help="only re-write csv/md from this existing metrics json (--out is ignored)")
    args = ap.parse_args()
    if args.tables_from:
        write_tables(json.loads(args.tables_from.read_text(encoding="utf-8")), args.csv, args.md)
        return 0
    if (args.plan is None) == (args.from_state is None):
        ap.error("give exactly one of --plan / --from-state")
    cases = plan_from_state(args.from_state) if args.from_state else json.loads(args.plan.read_text(encoding="utf-8"))
    records = []
    for i, case in enumerate(cases, 1):
        onnx, npz = Path(case["onnx"]), Path(case["npz"])
        record = {
            "tag": case["tag"], "run": str(onnx.parent), "clip": case["clip"], "split": case["split"],
            "onnx_sha256": sha256(onnx), "npz_sha256": sha256(npz),
        }
        try:
            record.update(evaluate(onnx, npz))
        except Exception as exc:  # a failed case is recorded, never dropped
            record.update({"success": False, "failure": {"step": None, "reason": f"error: {type(exc).__name__}: {exc}"}})
        failure = record["failure"]
        record["failure_reason"] = None if failure is None else (
            failure["reason"] + (f" at step {failure['step']}" if failure.get("step") is not None else "")
        )
        records.append(record)
        print(
            f"[{i}/{len(cases)}] {record['tag']} x {record['clip']}: completed={record.get('completed')} "
            f"success={record.get('success')} steps={record.get('completed_steps')}/{record.get('expected_steps')} "
            f"jointRMSE={record.get('joint_rmse_rad', float('nan')):.4f} worst={record.get('worst_joint_mae_deg', float('nan')):.1f}deg "
            f"rootRMSE={record.get('root_rmse_m', float('nan')):.3f} {record['failure_reason'] or ''}",
            flush=True,
        )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        write_tables(records, args.csv, args.md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
