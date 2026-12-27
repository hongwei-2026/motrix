"""Warm-start the real G1 actor and train a world model/critic/policy in MotrixLab."""

import argparse
import copy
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
from actor_loader import load_policy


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


class AnchoredLearner(SuperMimicLearner):
    """Keep the pretrained mapping as a supervised trust region on real states.

    The model-based objective is unchanged. A separate gradient penalizes actor
    drift on the same sampled real histories; only the final decoder is trained.
    """

    def __init__(self, *args, actor_lr=1e-7, anchor_weight=1.0, **kwargs):
        super().__init__(*args, **kwargs)
        self.teacher = copy.deepcopy(self.actor_module).requires_grad_(False)
        self.actor_lr = actor_lr
        self.anchor_weight = anchor_weight
        # Observation normalization belongs to the recovered checkpoint contract.
        self._update_actor_normalizers = None

    def _set_learning_rates(self, learning_rate):
        super()._set_learning_rates(learning_rate)
        for group in self.opt_pi.param_groups:
            group["lr"] = self.actor_lr

    def _pi_loss_grads(self, start, history, *args, **kwargs):
        result = super()._pi_loss_grads(start, history, *args, **kwargs)
        aux = {key: start[key] for key in self._aux_names}
        with torch.no_grad():
            obs = self.mdp.observe(
                self.codec.unflatten(history["s"]),
                history.get("a_prev"),
                history.get("xi"),
                {key: history[key] for key in self._aux_names},
            )
            goal = self.mdp.goal(self.codec.unflatten(start["s"]), aux)
            target = self.teacher(obs, goal)
        anchor = (self.actor_module(obs, goal) - target).square().mean()
        penalty = anchor * self.anchor_weight
        penalty.backward()
        return (result[0] + penalty.detach(), *result[1:])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--iterations", type=int, default=1000)
    p.add_argument("--num-envs", type=int, default=256)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--resume", type=Path)
    p.add_argument(
        "--warm-start",
        type=Path,
        help="Restore model weights with explicitly fresh optimizers",
    )
    p.add_argument("--method", choices=["anchored", "legacy"], default="anchored")
    p.add_argument("--wm-only-iterations", type=int, default=300)
    p.add_argument("--actor-lr", type=float, default=1e-7)
    p.add_argument("--anchor-weight", type=float, default=1.0)
    p.add_argument("--checkpoint-every", type=int, default=250)
    p.add_argument("--wm-batches", type=int, default=2)
    p.add_argument("--wm-batch", type=int, default=512)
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
    stable = a.method == "anchored"
    if stable:
        if "wm" not in ckpt:
            raise ValueError(
                "Anchored initialization requires the original public world model"
            )
        actor.requires_grad_(False)
        actor.dec[-1].requires_grad_(True)
    config = SuperMimicConfig(
        buffer_steps=256,
        horizon=16,
        wm_hidden=(2048, 2048, 2048) if stable else (1024, 1024, 1024),
        wm_batches=a.wm_batches,
        wm_batch=a.wm_batch,
        pi_batch=512,
        wm_window=8,
        warmup_steps=64,
        wm_only_iterations=a.wm_only_iterations if stable else 100,
        action_noise_std=0.03,
        lr=3e-5 if stable else 1e-5,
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
        no_critic=stable,
    )
    learner_cls = AnchoredLearner if stable else SuperMimicLearner
    extra = {"actor_lr": a.actor_lr, "anchor_weight": a.anchor_weight} if stable else {}
    learner = learner_cls(
        LearnerEnv(native), config, a.output, seed=a.seed, actor=actor, **extra
    )
    if stable:
        restored = learner.wm.load_state_dict(ckpt["wm"], strict=False)
        if restored.unexpected_keys or set(restored.missing_keys) != {
            "inc_norm.mean",
            "inc_norm.var",
            "inc_norm.count",
        }:
            raise ValueError(f"World model contract mismatch: {restored}")
        if learner.codec.structured:
            raise ValueError("Legacy world model predicts plain increments")
        learner.wm.inc_norm.load_state_dict(learner.wm.out_norm.state_dict())
        print(
            "RESTORED_PRETRAINED_WORLD_MODEL; final decoder only; frozen actor normalizers; no fresh critic bootstrap",
            flush=True,
        )
    if a.resume:
        learner.load(a.resume)
    if a.warm_start:
        if a.resume:
            raise ValueError("Choose either full resume or model-only warm start")
        warmed = torch.load(a.warm_start, map_location="cuda", weights_only=True)
        if warmed["task"]["structured"] != learner.codec.structured:
            raise ValueError("Warm-start world model uses another codec target")
        learner.wm.load_state_dict(warmed["models"]["world_model"])
        learner.actor_module.load_state_dict(
            warmed["models"].get("policy_live", warmed["models"]["policy"])
        )
        if learner.pi_avg is not None:
            learner.pi_avg.module.load_state_dict(warmed["models"]["policy"])
    learner.save(a.output / "initial.pt", optimizers=False)
    logger = SuperMimicLogger(
        env_name="MotrixLab-G1",
        num_envs=a.num_envs,
        log_dir=a.output,
        console=True,
        tensorboard=True,
    )
    learner.train(
        run=RunConfig(
            iterations=a.iterations, log_every=10, checkpoint_every=a.checkpoint_every
        ),
        sink=logger,
    )
    final = learner.save(a.output / "final.pt")
    (a.output / "experiment.json").write_text(
        json.dumps(
            {
                "initial_actor": str(a.checkpoint),
                "model_only_warm_start": str(a.warm_start) if a.warm_start else None,
                "optimizer_resume": str(a.resume) if a.resume else None,
                "final_checkpoint": str(final),
                "iterations": a.iterations,
                "num_envs": a.num_envs,
                "seed": a.seed,
                "method": "Pretrained world model + anchored final-decoder adaptation, frozen observation normalization, no critic bootstrap"
                if stable
                else "SuperMimic actor warm-start; fresh world model and critic; native MotrixLab simulation",
                "actor_lr": a.actor_lr if stable else config.lr,
                "anchor_weight": a.anchor_weight if stable else 0,
                "wm_batches": config.wm_batches,
                "wm_batch": config.wm_batch,
                "policy_updates_start_after_iteration": config.wm_only_iterations,
                "promotion_rule": "Evaluate final and initial actors on the same complete clips before selecting a winner.",
            },
            indent=2,
        )
    )
    template.close()
    template.backend.close()


if __name__ == "__main__":
    main()
