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
    a.output.mkdir(parents=True, exist_ok=True)
    model = load_comparison_model(a.scene)
    for geom_id in range(model.ngeom):
        body_name = model.body(int(model.geom_bodyid[geom_id])).name
        if body_name.startswith("ref_"):
            model.geom_rgba[geom_id] = (0.25, 0.65, 1.0, 0.18)
    width, height = (640, 720) if a.baseline else (1280, 720)
    model.vis.global_.offwidth = 1280
    model.vis.global_.offheight = 720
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
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
    small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
    metrics = json.loads((a.results / "metrics.json").read_text())
    baseline_label = None
    if a.baseline:
        baseline_backend = json.loads((a.baseline / "metrics.json").read_text())[
            "backend"
        ]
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
            sources = [(target, a.right_label or "MotrixLab / MotrixSim")]
            if a.baseline:
                sources.insert(
                    0, (np.load(a.baseline / (clip + ".npz")), baseline_label)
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
                    for track, label in sources:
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
                        d.rectangle((0, 0, width, 84), fill=(16, 24, 39))
                        d.text((16, 10), label, font=font, fill=(255, 255, 255))
                        d.text(
                            (16, 43),
                            f"{clip}   t={index / 50:.2f}s",
                            font=font,
                            fill=(190, 216, 245),
                        )
                        if index >= len(track["policy"]):
                            d.rectangle((10, 94, width - 10, 147), fill=(135, 25, 35))
                            d.text(
                                (18, 100),
                                "ROLLOUT ENDED - last frame held",
                                font=small,
                                fill="white",
                            )
                            d.text(
                                (18, 122),
                                f"Last recorded t={j / 50:.2f}s; no further simulation",
                                font=small,
                                fill="white",
                            )
                        d.rectangle((0, height - 74, width, height), fill=(16, 24, 39))
                        d.text(
                            (16, height - 65),
                            "Solid: policy + physics | Blue: reference ghost",
                            font=small,
                            fill=(230, 240, 250),
                        )
                        d.text(
                            (16, height - 38),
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
                "clips": all_meta,
                "reference_ghost": "XY aligned for display only; never applied to physical simulation",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
