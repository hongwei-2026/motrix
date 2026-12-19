"""Render measured physical rollouts with a labelled, nonphysical reference ghost."""

import argparse
import json
from pathlib import Path

import imageio.v2 as imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from unisupermimic_g1.tasks.g1_super_mimic.render import load_comparison_model


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results", type=Path, required=True)
    p.add_argument("--baseline", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument(
        "--clips",
        nargs="+",
        default=["dance1_subject1", "jumps1_subject1", "walk1_subject1"],
    )
    p.add_argument("--seconds", type=float, default=10)
    p.add_argument("--start", type=float, default=0)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--ghost-alpha", type=float, default=0.18)
    p.add_argument(
        "--note", help="Optional explanatory caption; does not alter simulation"
    )
    p.add_argument("--left-label")
    p.add_argument("--right-label")
    p.add_argument(
        "--hold-last",
        action="store_true",
        help="Hold ended rollouts with an explicit termination banner",
    )
    p.add_argument(
        "--scene",
        type=Path,
        default=Path(
            "tasks/g1_super_mimic/src/unisupermimic_g1/assets/robots/g1/scene_supermimic.xml"
        ),
    )
    a = p.parse_args()
    if not 0 <= a.ghost_alpha <= 1:
        p.error("ghost-alpha must be in [0,1]")
    if a.width < 640 or a.width % 2 or a.height < 360 or a.seconds <= 0 or a.start < 0:
        p.error(
            "Use even width >=640, height >=360, positive duration and nonnegative start"
        )
    a.output.mkdir(parents=True, exist_ok=True)
    model = load_comparison_model(a.scene)
    for geom_id in range(model.ngeom):
        body_name = model.body(int(model.geom_bodyid[geom_id])).name
        if body_name.startswith("ref_"):
            model.geom_rgba[geom_id] = (0.25, 0.65, 1.0, a.ghost_alpha)
    width, height = (a.width // 2, a.height) if a.baseline else (a.width, a.height)
    model.vis.global_.offwidth = a.width
    model.vis.global_.offheight = a.height
    model.vis.headlight.ambient[:] = 0.5
    model.vis.headlight.diffuse[:] = 0.65
    renderer = mujoco.Renderer(model, height=height, width=width)
    from OpenGL.GL import glGetString, GL_RENDERER, GL_VENDOR

    graphics = {
        "renderer": str(glGetString(GL_RENDERER)),
        "vendor": str(glGetString(GL_VENDOR)),
    }
    print(graphics, flush=True)
    data = mujoco.MjData(model)
    camera = mujoco.MjvCamera()
    camera.distance = 3.2
    camera.azimuth = 135
    camera.elevation = -12
    scale = height / 720
    font = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", round(20 * scale)
    )
    small = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", round(16 * scale)
    )

    def box(coords):
        return tuple(round(v * scale) for v in coords)

    metrics = json.loads((a.results / "metrics.json").read_text())
    baseline_label = None
    baseline_metrics = None
    if a.baseline:
        baseline_metrics = json.loads((a.baseline / "metrics.json").read_text())
        baseline_backend = baseline_metrics["backend"]
        baseline_label = {
            "mujoco": "UniLab / MuJoCo",
            "mjwarp": "UniLab / MuJoCo-Warp",
            "motrixlab": "MotrixLab / MotrixSim",
        }[baseline_backend]
        baseline_label = a.left_label or baseline_label
    all_meta = []
    master = imageio.get_writer(
        a.output / "supermimic_sim2sim_demo.mp4",
        fps=25,
        codec="libx264",
        quality=8,
        macro_block_size=None,
        ffmpeg_params=["-pix_fmt", "yuv420p"],
    )
    try:
        for clip in a.clips:
            target = np.load(a.results / (clip + ".npz"))
            sources = [
                (
                    target,
                    a.right_label or "MotrixLab / MotrixSim",
                    metrics["per_clip"][clip],
                )
            ]
            if a.baseline:
                sources.insert(
                    0,
                    (
                        np.load(a.baseline / (clip + ".npz")),
                        baseline_label,
                        baseline_metrics["per_clip"][clip],
                    ),
                )
            first = round(a.start * 50)
            last = min(len(target["policy"]), round((a.start + a.seconds) * 50))
            if a.hold_last:
                last = round((a.start + a.seconds) * 50)
            if last <= first:
                continue
            peak = first + int(np.argmax(target["policy"][first:last, 2]))
            shots = {
                first: "start",
                first + ((last - first) // 4) * 2: "mid",
                first + ((peak - first) // 2) * 2: "peak",
            }
            frames = 0
            writer = imageio.get_writer(
                a.output / (clip + ".mp4"),
                fps=25,
                codec="libx264",
                quality=8,
                macro_block_size=None,
                ffmpeg_params=["-pix_fmt", "yuv420p"],
            )
            try:
                for index in range(first, last, 2):
                    panels = []
                    for track, label, clip_metrics in sources:
                        j = min(index, len(track["policy"]) - 1)
                        pol = track["policy"][j]
                        ref = track["reference"][j]
                        data.qpos[:36] = pol
                        data.qpos[36:] = ref
                        # Heading/root XY aligned ghost: tracking of joint motion is easier to see.
                        data.qpos[36:38] = pol[:2]
                        mujoco.mj_kinematics(model, data)
                        camera.lookat[:] = [pol[0], pol[1], 0.75]
                        renderer.update_scene(data, camera=camera)
                        im = Image.fromarray(renderer.render())
                        d = ImageDraw.Draw(im)
                        d.rectangle(
                            (0, 0, width, round((112 if a.note else 84) * scale)),
                            fill=(16, 24, 39),
                        )
                        d.text(box((16, 10)), label, font=font, fill=(255, 255, 255))
                        d.text(
                            box((16, 43)),
                            f"{clip}   t={index / 50:.2f}s",
                            font=font,
                            fill=(190, 216, 245),
                        )
                        if a.note:
                            d.text(
                                box((16, 77)), a.note, font=small, fill=(190, 216, 245)
                            )
                        if clip_metrics["incomplete"]:
                            badge, color = "PARTIAL", (133, 93, 15)
                        elif clip_metrics["failed"]:
                            badge, color = "FULL: FAIL", (135, 25, 35)
                        else:
                            badge, color = "FULL: PASS", (20, 104, 73)
                        d.rectangle(
                            (
                                width - round(132 * scale),
                                round(8 * scale),
                                width - round(8 * scale),
                                round(34 * scale),
                            ),
                            fill=color,
                        )
                        d.text(
                            (width - round(126 * scale), round(10 * scale)),
                            badge,
                            font=small,
                            fill="white",
                        )
                        if index >= len(track["policy"]):
                            d.rectangle(
                                (
                                    round(10 * scale),
                                    round(94 * scale),
                                    width - round(10 * scale),
                                    round(147 * scale),
                                ),
                                fill=(135, 25, 35),
                            )
                            d.text(
                                box((18, 100)),
                                "ROLLOUT ENDED - last frame held",
                                font=small,
                                fill="white",
                            )
                            d.text(
                                box((18, 122)),
                                f"Last recorded t={j / 50:.2f}s; no further simulation",
                                font=small,
                                fill="white",
                            )
                        d.rectangle(
                            (0, height - round(74 * scale), width, height),
                            fill=(16, 24, 39),
                        )
                        d.text(
                            (round(16 * scale), height - round(65 * scale)),
                            "Solid: policy + physics | Blue: reference ghost"
                            if a.ghost_alpha
                            else "Recorded policy-driven physical rollout",
                            font=small,
                            fill=(230, 240, 250),
                        )
                        d.text(
                            (round(16 * scale), height - round(38 * scale)),
                            "50 Hz policy / 200 Hz physics | no external support",
                            font=small,
                            fill=(190, 216, 245),
                        )
                        panels.append(np.asarray(im))
                    frame = np.concatenate(panels, axis=1)
                    writer.append_data(frame)
                    master.append_data(frame)
                    frames += 1
                    if frames == 1 or frames == min(126, max(1, (last - first) // 4)):
                        Image.fromarray(frame).save(
                            a.output / (clip + f"_{frames:04d}.png")
                        )
                    if index in shots:
                        Image.fromarray(frame).save(
                            a.output / f"{clip}_{shots[index]}.png"
                        )
            finally:
                writer.close()
            all_meta.append(
                {
                    "clip": clip,
                    "frames": frames,
                    "fps": 25,
                    "metrics": metrics["per_clip"][clip],
                }
            )
            print("RENDERED", clip, frames, flush=True)
    finally:
        master.close()
        renderer.close()
    (a.output / "video_manifest.json").write_text(
        json.dumps(
            {
                "graphics": graphics,
                "resolution": [a.width, a.height],
                "fps": 25,
                "reference_ghost_alpha": a.ghost_alpha,
                "note": a.note,
                "clips": all_meta,
                "reference_ghost": "XY aligned for display only; never applied to physical simulation",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
