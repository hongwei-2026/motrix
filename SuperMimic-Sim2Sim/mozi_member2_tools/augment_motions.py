"""Data augmentation for the TRAINING clips only (never for the hold-out clips): sagittal mirror and tempo scaling.

Writes <out>/<name>/<name>.npz with the same keys and dtypes as the moziv1.1 export and validates every generated
clip with forward kinematics (FK) in MuJoCo:
  mirror   left/right joint signs are derived from the MJCF at the default pose; FK of the mirrored joints must
           reproduce the reflected FK of the original clip (max error over all bodies and frames is reported)
  tempo    resampled on a new time grid at the same 50 Hz; joint_vel is recomputed by finite differences; FK of
           the resampled joints must reproduce the resampled body positions
Usage (from the mozi_rl repository root):
  python augment_motions.py --src /root/mozi_data/motions_v11 --out /root/mozi_data/motions_v11_aug \
      --manifests /root/mozi_data/manifests --tempos 1.15 --report <json>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import mujoco
import numpy as np

from rl.tasks.supermimic import robot

MIRROR = np.array([1.0, -1.0, 1.0])      # reflection across the sagittal (x-z) plane
QUAT = np.array([1.0, -1.0, 1.0, -1.0])  # wxyz under that reflection
TRAIN = ["freestyle_dance", "gouxiong_duosuomao", "hiphop_dance", "jazz_dance", "langzi_tiqiu", "popping_dance",
         "shanshenbu", "waacking_dance", "yaotouhuangnao"]
RESAMPLED = ["joint_pos", "root_pos_w", "root_quat_w", "body_pos_w", "body_quat_w", "foot_pos_w"]


def swap(name: str) -> str:
    if name in ("foot", "foot_2"):
        return "foot_2" if name == "foot" else "foot"
    if name.startswith("right_"):
        return "left_" + name[len("right_"):]
    if name.startswith("left_"):
        return "right_" + name[len("left_"):]
    return name


def mirror_rule(model, data, joint_names):
    """For every destination joint: source joint column and sign, from the MJCF axes at the default pose."""
    mujoco.mj_forward(model, data)
    world_axis = lambda j: data.xmat[model.jnt_bodyid[j]].reshape(3, 3) @ model.jnt_axis[j]
    src, sign, rules = [], [], {}
    for d, nd in enumerate(joint_names):
        ns = swap(nd)
        axis_dot = float(world_axis(model.joint(ns).id) @ (MIRROR * world_axis(model.joint(nd).id)))
        sg = -1.0 if (ns != nd and axis_dot > 0) or (ns == nd and nd == "head" and axis_dot > 0) else 1.0
        if ns == nd and nd != "head":
            sg = 1.0
        src.append(joint_names.index(ns))
        sign.append(sg)
        if ns != nd or nd == "head":
            rules[nd] = {"source": ns, "sign": sg}
    return np.array(src), np.array(sign), rules


def mirror(d, src, sign, bmap):
    out = {"joint_pos": d["joint_pos"][:, src] * sign, "joint_vel": d["joint_vel"][:, src] * sign}
    for k in ("root_pos_w", "root_lin_vel_w", "root_ang_vel_w", "body_pos_w", "body_lin_vel_w", "body_ang_vel_w", "foot_pos_w"):
        out[k] = (d[k][:, bmap] if k.startswith("body_") else d[k][:, ::-1] if k == "foot_pos_w" else d[k]) * MIRROR
    for k in ("root_quat_w", "body_quat_w"):
        out[k] = (d[k][:, bmap] if k == "body_quat_w" else d[k]) * QUAT
    out["contact"] = d["contact"][:, ::-1]
    return out


def resample(a, pos):
    i0 = np.floor(pos).astype(int)
    i1 = np.minimum(i0 + 1, a.shape[0] - 1)
    w = (pos - i0).reshape((-1,) + (1,) * (a.ndim - 1))
    return a[i0] * (1.0 - w) + a[i1] * w


def unit_quats(q):
    q = q / np.linalg.norm(q, axis=-1, keepdims=True)
    flat = q.reshape(q.shape[0], -1, 4)
    for i in range(1, flat.shape[0]):
        flip = np.sum(flat[i] * flat[i - 1], axis=-1) < 0
        flat[i, flip] *= -1.0
    return flat.reshape(q.shape)


def tempo(d, speed, fps):
    t = d["joint_pos"].shape[0]
    pos = np.minimum(np.arange(int(round(t / speed))) * speed, t - 1e-6)
    out = {k: resample(np.asarray(d[k], np.float64), pos) for k in RESAMPLED}
    out["joint_vel"] = np.gradient(out["joint_pos"], 1.0 / fps, axis=0)
    for k in ("root_lin_vel_w", "root_ang_vel_w", "body_lin_vel_w", "body_ang_vel_w"):
        out[k] = resample(np.asarray(d[k], np.float64), pos) * speed
    for k in ("root_quat_w", "body_quat_w"):
        out[k] = unit_quats(out[k])
    out["contact"] = d["contact"][np.minimum(np.rint(pos).astype(int), t - 1)]
    return out


def fk(model, data, qadr, root_pos, root_quat, joints, body_ids):
    """World positions of the given bodies for every frame."""
    out = np.empty((joints.shape[0], len(body_ids), 3))
    for t in range(joints.shape[0]):
        data.qpos[0:3] = root_pos[t]
        data.qpos[3:7] = root_quat[t]
        data.qpos[qadr] = joints[t]
        mujoco.mj_forward(model, data)
        out[t] = data.xpos[body_ids]
    return out


def metadata_of(d, name, speed, note):
    meta = json.loads(str(d["metadata"]))
    meta["clip_name"] = name
    meta["num_frames"] = int(round(d["joint_pos"].shape[0] / speed))
    meta["duration_s"] = meta["num_frames"] / float(meta["fps"])
    if speed != 1.0:
        meta["provenance"] = dict(meta.get("provenance", {}))
        meta["provenance"]["playback_speed"] = meta["provenance"].get("playback_speed", 1.0) * speed
    meta["augmentation"] = note
    return json.dumps(meta, ensure_ascii=False)


def current_body_view(d, body_idx):
    """Drop legacy bodies that are absent from the pinned Mozi MJCF."""
    out = dict(d)
    out["body_names"] = d["body_names"][body_idx]
    for key in ("body_pos_w", "body_quat_w", "body_lin_vel_w", "body_ang_vel_w"):
        out[key] = d[key][:, body_idx]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--manifests", type=Path, required=True)
    ap.add_argument("--tempos", type=float, nargs="*", default=[1.15])
    ap.add_argument("--report", type=Path, required=True)
    args = ap.parse_args()
    args.src = args.src.expanduser().resolve()
    args.out = args.out.expanduser().resolve()
    args.manifests = args.manifests.expanduser().resolve()
    args.report = args.report.expanduser().resolve()
    model = mujoco.MjModel.from_xml_path(str(robot.XML))
    data = mujoco.MjData(model)
    with np.load(args.src / TRAIN[0] / f"{TRAIN[0]}.npz", allow_pickle=True) as z:
        joint_names = [str(x) for x in z["joint_names"].tolist()]
        body_names = [str(x) for x in z["body_names"].tolist()]
    src, sign, rules = mirror_rule(model, data, joint_names)
    bmap = np.array([body_names.index(swap(n)) for n in body_names])
    # Some source exports retain legacy claw bodies that are no longer part of
    # the active Mozi MJCF. Validate and export only bodies in the pinned model;
    # MotionLibrary intentionally rejects extra names to catch asset drift.
    model_body_names = {model.body(i).name for i in range(model.nbody)}
    fk_body_idx = np.array(
        [i for i, n in enumerate(body_names) if n in model_body_names and swap(n) in model_body_names]
    )
    body_ids = np.array([model.body(body_names[i]).id for i in fk_body_idx])
    swapped_ids = np.array([model.body(swap(body_names[i])).id for i in fk_body_idx])
    qadr = np.array([model.jnt_qposadr[model.joint(n).id] for n in joint_names])
    report = {"mirror_rule": rules, "tempos": args.tempos, "clips": {}}
    made, orig = {}, []
    for clip in TRAIN:
        with np.load(args.src / clip / f"{clip}.npz", allow_pickle=True) as z:
            d = {k: z[k] for k in z.files}
        fps = float(np.asarray(d["fps"]).ravel()[0])
        assert [str(x) for x in d["joint_names"].tolist()] == joint_names, clip
        base_fk = fk(model, data, qadr, d["root_pos_w"], d["root_quat_w"], d["joint_pos"].astype(np.float64), body_ids)
        report["clips"][clip] = {"frames": int(d["joint_pos"].shape[0]),
                                 "fk_validated_bodies": [body_names[i] for i in fk_body_idx],
                                 "source_fk_vs_body_pos_mm": float(
                                     np.abs(base_fk - d["body_pos_w"][:, fk_body_idx]).max() * 1000
                                 )}
        clean = current_body_view(d, fk_body_idx)
        clean_path = args.out / clip / f"{clip}.npz"
        clean_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(clean_path, **clean)
        orig.append(str(clean_path))
        variants = {"mirror": (mirror(d, src, sign, bmap), 1.0)}
        for s in args.tempos:
            tag = f"t{int(round(s * 100))}"
            variants[tag] = (tempo(d, s, fps), s)
            variants[f"mirror_{tag}"] = (mirror(tempo(d, s, fps), src, sign, bmap), s)
        for label, (v, speed) in variants.items():
            name = f"{clip}_{label}"
            v_fk = fk(model, data, qadr, v["root_pos_w"], v["root_quat_w"], v["joint_pos"].astype(np.float64), body_ids)
            row = {
                "frames": int(v["joint_pos"].shape[0]),
                "fk_vs_body_pos_mm": float(
                    np.abs(v_fk - v["body_pos_w"][:, fk_body_idx]).max() * 1000
                ),
                "max_joint_speed_rad_s": float(np.abs(v["joint_vel"]).max()),
            }
            if label.startswith("mirror"):
                ref = tempo(d, speed, fps) if speed != 1.0 else d
                ref_fk = fk(model, data, qadr, ref["root_pos_w"], ref["root_quat_w"], ref["joint_pos"].astype(np.float64), swapped_ids)
                row["fk_vs_reflected_original_mm"] = float(
                    np.abs(v_fk - ref_fk * MIRROR).max() * 1000
                )
            report["clips"][clip][label] = row
            out = {k: (d[k] if k in ("joint_names", "body_names", "fps", "metadata") else v[k].astype(d[k].dtype)) for k in d}
            out["metadata"] = np.array(metadata_of(
                d, name, speed, {"type": label, "source_clip": f"{clip}.npz", "speed": speed,
                                 "text": f"{label} copy of the training clip {clip}; hold-out clips are never augmented"}
            ))
            out = current_body_view(out, fk_body_idx)
            path = args.out / name / f"{name}.npz"
            path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(path, **out)
            made[(clip, label)] = str(path)
            print(f"{name:34s} frames={row['frames']:5d} fk_vs_body={row['fk_vs_body_pos_mm']:.3f} mm "
                  f"fk_vs_original={row.get('fk_vs_reflected_original_mm', float('nan')):.3f} mm "
                  f"speed={row['max_joint_speed_rad_s']:.2f} rad/s", flush=True)
    base = orig + [made[(c, "mirror")] for c in TRAIN]
    expanded = list(base)
    for speed in args.tempos:
        tag = f"t{int(round(speed * 100))}"
        expanded += [made[(c, tag)] for c in TRAIN]
        expanded += [made[(c, f"mirror_{tag}")] for c in TRAIN]
    sets = {"train_v11_18": base, f"train_v11_{len(expanded)}": expanded}
    report["manifests"] = {}
    for name, paths in sets.items():
        tempos = ", ".join(f"x{x:g}" for x in args.tempos)
        body = {"description": f"MOZI SuperMimic training clips (moziv1.1), set {name}: the 9 original training clips plus "
                               f"augmented copies of the same clips (sagittal mirror, tempo {tempos}); "
                               f"hold-out tiktok/tieshankao are excluded",
                "clips": [{"path": p} for p in paths]}
        (args.manifests / f"{name}.json").write_text(json.dumps(body, indent=1) + "\n", encoding="utf-8")
        report["manifests"][name] = [Path(p).parent.name for p in paths]
        print(f"manifest {name}: {len(paths)} clips", flush=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
