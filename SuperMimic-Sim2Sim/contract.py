"""Explicitly reconstruct the public legacy checkpoint's evaluation task.

The official checkpoints-v1 release has weights and args, but no run_config.json.
Do not invent a training snapshot. Use public task assets and saved actor layout,
record the limitation, and check loaded network dimensions. Format-2 checkpoints
with run snapshots use upstream's strict loader unchanged.
"""

from pathlib import Path


def make_environment(checkpoint: Path, backend: str):
    import faulthandler

    faulthandler.dump_traceback_later(60, repeat=True)
    from unisupermimic_g1.tasks.g1_super_mimic.evaluate import make_eval_env

    if (checkpoint.parent / "run_config.json").is_file():
        return make_eval_env(checkpoint.parent, backend=backend)
    import torch
    from hydra import compose, initialize_config_dir
    from unilab.base.config_adapter import create_env
    from unilab.base.process_device import configure_backend_process_device
    from unilab.training import ensure_registries
    from unilab.utils.device import get_default_device
    import unisupermimic_g1

    # Source-only checkouts have no installed task entry point.
    import unisupermimic_g1.tasks.g1_super_mimic.registry
    from unisupermimic_g1.scripts.train_supermimic import (
        _motion_count,
        build_env_override,
    )

    saved = torch.load(checkpoint, map_location="cpu", weights_only=True)
    args = saved.get("args", saved.get("config", {}))
    config_dir = Path(unisupermimic_g1.__file__).resolve().parent / "conf/supermimic"
    overrides = [
        f"task=g1_super_mimic/{backend}",
        f"env.commands.motion.goal_frames={args.get('goal_frames', 10)}",
        f"env.commands.motion.history_length={args.get('hist', 10)}",
    ]
    if "wm" in saved:
        # The released model predicts plain local increments. Current task
        # defaults use semi-implicit residual targets, which have the same
        # tensor sizes but different meanings and cannot reuse these weights.
        overrides.append("env.commands.motion.wm_structured=false")
    elif "task" in saved:
        structured = saved["task"].get("structured", True)
        overrides.append(f"env.commands.motion.wm_structured={str(structured).lower()}")
    with initialize_config_dir(version_base="1.3", config_dir=str(config_dir)):
        cfg = compose(config_name="config", overrides=overrides)
    # UniLab 1.6.4's generic asset resolver matches any path containing
    # robots/g1 and downloads an unrelated asset bundle even for complete
    # external task assets. An alias outside that namespace preserves every
    # byte of the task MJCF/meshes and avoids that unintended network access.
    original = Path(cfg.env.commands.motion.mjcf_path).resolve().parent
    alias = Path.cwd().parent / "runtime_assets" / "g1_tracking"
    alias.parent.mkdir(parents=True, exist_ok=True)
    if not alias.exists():
        alias.symlink_to(original, target_is_directory=True)
    cfg.env.scene.model_file = str(alias / "scene_supermimic.xml")
    cfg.env.commands.motion.mjcf_path = str(alias / "supermimic.xml")
    ensure_registries()
    device = get_default_device()
    bound = configure_backend_process_device(str(cfg.training.sim_backend), device)
    if bound is not None:
        device = bound
    print(
        "SOURCE_CONTRACT: public checkpoints-v1 has no training run snapshot; "
        "using public G1 assets and saved goal/history dimensions, with strict weight loading.",
        flush=True,
    )
    from unisupermimic_g1.tasks.g1_super_mimic import manager_terms
    from legacy_contract import Legacy99MDP

    policy_state = saved.get("pi", saved.get("models", {}).get("policy", {}))
    obs_width = policy_state["obs_norm.mean"].numel()
    original_mdp = manager_terms.MDP
    if obs_width == 99:
        manager_terms.MDP = Legacy99MDP
        print(
            "Restoring checkpoints-v1 OBS99: q_rel, qd, angular velocity, gravity, previous action, relative rotation 6D.",
            flush=True,
        )
    elif obs_width != 93:
        raise ValueError(f"Unsupported observation contract: {obs_width}")
    try:
        env = create_env(
            cfg,
            num_envs=_motion_count(cfg),
            env_cfg_override=build_env_override(
                cfg, eval_mode=True, learner_device=device
            ),
        )
    finally:
        manager_terms.MDP = original_mdp
    faulthandler.cancel_dump_traceback_later()
    return env
