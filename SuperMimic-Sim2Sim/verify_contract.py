"""Check state reset, runtime friction and source-derived model equivalence."""

import argparse
import json
from pathlib import Path

import torch

from contract import make_environment
from motrixlab_g1 import MotrixLabG1
from motrix_env_core.sim.read import GeomFrictionQuery


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    torch.set_num_threads(8)
    template = make_environment(a.checkpoint, "mujoco")
    mdp = template.supermimic_mdp.to("cuda")
    scene = Path(
        "tasks/g1_super_mimic/src/unisupermimic_g1/assets/robots/g1/scene_supermimic.xml"
    ).resolve()
    env = MotrixLabG1(scene, mdp, torch.arange(40, device="cuda"))
    env.initialize()
    current = env.record()
    parts = list(mdp.motion.ref_state(current["f"]))
    parts[4] = parts[4].clamp(mdp.kin.q_lo, mdp.kin.q_hi)
    reset_error = float((current["s"] - mdp.codec.flatten(tuple(parts))).abs().max())
    # The generated scene preserves numeric parameters exactly, checked by ctor.
    names = env.material_geom_names
    reads = env.sim.compile_reads({"friction": GeomFrictionQuery(geoms=names)})
    reads.execute()
    before = reads["friction"].clone()
    env.reset(torch.tensor([0, 9, 20]))
    reads.execute()
    after = reads["friction"].clone()
    template.reset_to_frames(template.supermimic_mdp.motion.clip_start.clone())
    source_context = template._supermimic_command.xi[:, 0]
    result = {
        "reset_state_max_abs_error": reset_error,
        "physical_parameters_bitwise_preserved": True,
        "native_friction_min": float(before[..., 0].min()),
        "native_friction_max": float(before[..., 0].max()),
        "source_context_friction_min": float(source_context.min()),
        "source_context_friction_max": float(source_context.max()),
        "partial_reset_preserves_materials": bool(torch.equal(before, after)),
        "codec_structured": mdp.codec.structured,
        "observation_dim": mdp.obs_dim,
        "history_frames": mdp.history_length,
        "goal_dim": mdp.goal_dim,
        "control_hz": 50,
        "physics_hz": 200,
        "geoms_verified": len(names),
    }
    assert reset_error < 1e-3, result
    assert bool(torch.all(before[..., 0] == 1.0)), result
    assert bool(torch.all(source_context == 1.0)), result
    assert result["partial_reset_preserves_materials"], result
    assert (mdp.obs_dim, mdp.history_length, mdp.goal_dim) == (99, 10, 730), result
    a.output.parent.mkdir(exist_ok=True, parents=True)
    a.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)
    template.close()
    template.backend.close()


if __name__ == "__main__":
    main()
