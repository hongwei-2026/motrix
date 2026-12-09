"""Warm-start the real G1 actor and train a world model/critic/policy in MotrixLab."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

import torch

from contract import make_environment
from motrixlab_g1 import MotrixLabG1
from unisupermimic import (
    SuperMimicConfig,
    SuperMimicLearner,
    RunConfig,
    SuperMimicLogger,
)
from unisupermimic.contracts import STATE_KEY, TRANSITION_KEY
from unisupermimic_g1.tasks.g1_super_mimic.evaluate import load_policy


class LearnerEnv:
    """Only the structural learner protocol; MotrixLab retains its own lifecycle."""

    def __init__(self, env):
        self.env = env
        self.device = env.device
        self.num_envs = env.num_envs
        self.supermimic_mdp = env.mdp
        self.state = None

    def init_state(self):
        self.env.initialize()
        self.state = SimpleNamespace(info={STATE_KEY: self.env.record()})
        return self.state

    def step(self, action):
        self.env.step(action)
        self.state = SimpleNamespace(
            info={STATE_KEY: self.env.record(), TRANSITION_KEY: self.env.transition}
        )
        return self.state


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--iterations", type=int, default=300)
    p.add_argument("--num-envs", type=int, default=256)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--resume", type=Path)
    a = p.parse_args()
    torch.set_num_threads(8)
    torch.manual_seed(a.seed)
    a.output.mkdir(parents=True, exist_ok=True)
    ckpt = torch.load(a.checkpoint, map_location="cuda", weights_only=True)
    template = make_environment(a.checkpoint, "mujoco")
    mdp = template.supermimic_mdp.to("cuda")
    ids = torch.arange(a.num_envs, device="cuda") % len(mdp.motion.names)
    scene = Path(
        "tasks/g1_super_mimic/src/unisupermimic_g1/assets/robots/g1/scene_supermimic.xml"
    ).resolve()
    native = MotrixLabG1(scene, mdp, ids, training=True)
    actor = load_policy(
        SimpleNamespace(supermimic_mdp=mdp, device="cuda"), ckpt, device="cuda"
    )
    config = SuperMimicConfig(
        buffer_steps=256,
        horizon=16,
        wm_hidden=(1024, 1024, 1024),
        wm_batches=2,
        wm_batch=512,
        pi_batch=512,
        wm_window=8,
        warmup_steps=64,
        wm_only_iterations=100,
        action_noise_std=0.03,
        lr=1e-5,
        lr_schedule="constant",
        pi_ema=0.995,
        critic_epochs=2,
        critic_minibatches=2,
        pi_opt="adam",
        wm_opt="adam",
        compile=False,
        critic_update="eager",
        wm_graph=False,
        policy_graph=False,
        optimizer_graph=False,
        collect_graph=False,
        stats_on_device=False,
    )
    learner = SuperMimicLearner(
        LearnerEnv(native), config, a.output, seed=a.seed, actor=actor
    )
    if a.resume:
        learner.load(a.resume)
    learner.save(a.output / "initial.pt", optimizers=False)
    logger = SuperMimicLogger(
        env_name="MotrixLab-G1",
        num_envs=a.num_envs,
        log_dir=a.output,
        console=True,
        tensorboard=True,
    )
    learner.train(
        run=RunConfig(iterations=a.iterations, log_every=10, checkpoint_every=100),
        sink=logger,
    )
    final = learner.save(a.output / "final.pt")
    (a.output / "experiment.json").write_text(
        json.dumps(
            {
                "initial_actor": str(a.checkpoint),
                "final_checkpoint": str(final),
                "iterations": a.iterations,
                "num_envs": a.num_envs,
                "seed": a.seed,
                "method": "SuperMimic actor warm-start; fresh world model and critic; native MotrixLab simulation",
                "policy_updates_start_after_iteration": 100,
                "promotion_rule": "Evaluate final and initial actors on the same complete clips before selecting a winner.",
            },
            indent=2,
        )
    )
    template.close()
    template.backend.close()


if __name__ == "__main__":
    main()
