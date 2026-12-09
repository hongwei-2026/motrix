"""Teacher-constrained PPO on real native transitions, with a frozen backbone.

The last decoder uses FP32 so its small PPO updates are not rounded away at the
output. The backbone and observation normalization retain the public weights.
Reset curriculum is training-only; evaluation always starts on clip frame zero.
"""

import argparse
import csv
import json
import math
import time
from pathlib import Path
from types import SimpleNamespace

import torch
from torch import nn
import torch.nn.functional as F

from actor_loader import MixedHeadPolicy, load_policy
from contract import make_environment
from motrixlab_g1 import MotrixLabG1
from unisupermimic.inference import ObservationHistory


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--checkpoint", type=Path, required=True)
    p.add_argument("--warm-start", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--iterations", type=int, default=750)
    p.add_argument("--num-envs", type=int, default=512)
    p.add_argument("--rollout", type=int, default=32)
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--minibatch", type=int, default=2048)
    p.add_argument("--critic-warmup", type=int, default=50)
    p.add_argument("--actor-lr", type=float, default=1e-6)
    p.add_argument("--value-lr", type=float, default=3e-4)
    p.add_argument("--action-std", type=float, default=0.04)
    p.add_argument("--teacher-kl", type=float, default=0.02)
    p.add_argument("--target-kl", type=float, default=0.02)
    p.add_argument("--observation-noise", type=float, default=0.1)
    p.add_argument("--focus-fraction", type=float, default=0.5)
    p.add_argument("--focus-start", type=float, default=0.7)
    p.add_argument("--focus-end", type=float, default=0.9)
    p.add_argument("--action-gain", type=float, default=1.0)
    p.add_argument("--anchor-warm-start", action="store_true")
    p.add_argument(
        "--backbone-precision", choices=["checkpoint", "fp32"], default="checkpoint"
    )
    p.add_argument(
        "--focus-window",
        action="append",
        default=[],
        metavar="CLIP:START:END",
        help="Repeat to distribute training-only focus environments across motion windows",
    )
    p.add_argument(
        "--collision-geometry",
        choices=["original", "compound-hulls"],
        default="compound-hulls",
    )
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--save-every", type=int, default=100)
    a = p.parse_args()
    if a.action_std <= 0 or not 0 <= a.focus_fraction < 1:
        p.error("Require positive action std and focus fraction in [0,1)")
    if not 0 <= a.focus_start < a.focus_end <= 1:
        p.error("Require 0 <= focus-start < focus-end <= 1")
    if not 0 < a.action_gain < 2:
        p.error("Require action-gain in (0,2)")
    if a.anchor_warm_start and not a.warm_start:
        p.error("anchor-warm-start requires warm-start")
    torch.set_num_threads(2)
    torch.set_float32_matmul_precision("highest")
    torch.manual_seed(a.seed)
    a.output.mkdir(parents=True, exist_ok=True)
    original = torch.load(a.checkpoint, map_location="cpu", weights_only=True)
    start_checkpoint = (
        torch.load(a.warm_start, map_location="cpu", weights_only=True)
        if a.warm_start
        else original
    )
    template = make_environment(a.checkpoint, "mujoco")
    mdp = template.supermimic_mdp.to("cuda")
    actor = load_policy(
        SimpleNamespace(supermimic_mdp=mdp, device="cuda"),
        start_checkpoint,
        device="cuda",
    )
    actor.__class__ = MixedHeadPolicy
    if a.backbone_precision == "fp32":
        actor.amp_dtype = None
    actor.requires_grad_(False)
    head = actor.dec[-1]
    head.requires_grad_(True)
    reference_actor = load_policy(
        SimpleNamespace(supermimic_mdp=mdp, device="cuda"),
        start_checkpoint if a.anchor_warm_start else original,
        device="cuda",
    )
    teacher_weight = reference_actor.dec[-1].weight.detach().clone()
    teacher_bias = reference_actor.dec[-1].bias.detach().clone()
    del reference_actor
    clip_ids = torch.arange(a.num_envs, device="cuda") % len(mdp.motion.names)
    lower = torch.zeros(a.num_envs, device="cuda")
    upper = torch.ones_like(lower)
    focus = int(a.num_envs * a.focus_fraction)
    if focus:
        windows = a.focus_window or [f"jumps1_subject2:{a.focus_start}:{a.focus_end}"]
        if len(windows) > focus:
            p.error("Each focus-window requires at least one focus environment")
        for index, window in enumerate(windows):
            try:
                name, start, end = window.rsplit(":", 2)
                lo, hi = float(start), float(end)
                clip_id = mdp.motion.names.index(name)
                if not 0 <= lo < hi <= 1:
                    raise ValueError("window bounds must satisfy 0 <= start < end <= 1")
            except ValueError as error:
                p.error(f"Invalid focus-window {window!r}: {error}")
            ids = torch.arange(a.num_envs - focus + index, a.num_envs, len(windows))
            ids = ids.to("cuda")
            clip_ids[ids], lower[ids], upper[ids] = clip_id, lo, hi
    scene = Path(
        "tasks/g1_super_mimic/src/unisupermimic_g1/assets/robots/g1/scene_supermimic.xml"
    ).resolve()
    if a.collision_geometry == "compound-hulls":
        from compound_hulls import prepare_compound_hulls

        scene = prepare_compound_hulls(
            scene, Path.cwd().parent / "runtime_assets/compound_collision_hulls"
        )
    env = MotrixLabG1(
        scene,
        mdp,
        clip_ids,
        action_gain=a.action_gain,
        training=True,
        reset_windows=(lower, upper),
    )
    env.initialize()
    record = env.record()
    history = ObservationHistory(a.num_envs, mdp.history_length, mdp.obs_dim, "cuda")

    @torch.no_grad()
    def observation(rec):
        obs = mdp.observe(
            mdp.codec.unflatten(rec["s"]), rec["a_prev"], rec["xi"], {"f": rec["f"]}
        )
        return (
            obs + (torch.rand_like(obs) * 2 - 1) * mdp.obs_noise * a.observation_noise
        )

    @torch.no_grad()
    def feature(rec, hist):
        aux = {"f": rec["f"]}
        h = actor.features(hist, mdp.goal(mdp.codec.unflatten(rec["s"]), aux))
        clips = mdp.motion.clip_id[rec["f"]]
        phase = (rec["f"] - mdp.motion.clip_start[clips]).float() / (
            mdp.motion.clip_len[clips] - 1
        )
        ref = mdp.motion.ref_state(rec["f"])
        privileged = torch.stack((phase, ref[0][:, 2], ref[1][:, 2, 2]), -1)
        return h, torch.cat((h, privileged), -1)

    current_obs = observation(record)
    history.fill_(current_obs)
    width = head.in_features
    critic = nn.Sequential(
        nn.Linear(width + 3, 256),
        nn.ELU(),
        nn.Linear(256, 128),
        nn.ELU(),
        nn.Linear(128, 1),
    ).cuda()
    if a.warm_start and "ppo_critic" in start_checkpoint:
        critic.load_state_dict(start_checkpoint["ppo_critic"])
    opt_pi = torch.optim.Adam(head.parameters(), lr=a.actor_lr)
    opt_v = torch.optim.Adam(critic.parameters(), lr=a.value_lr)
    shape = (a.rollout, a.num_envs)
    features = torch.empty(*shape, width, device="cuda")
    value_features = torch.empty(*shape, width + 3, device="cuda")
    actions = torch.empty(*shape, 29, device="cuda")
    logprobs = torch.empty(*shape, device="cuda")
    rewards = torch.empty_like(logprobs)
    values = torch.empty_like(logprobs)
    dones = torch.empty(*shape, dtype=torch.bool, device="cuda")
    log_constant = math.log(a.action_std) + 0.5 * math.log(2 * math.pi)

    def logprob(mean, action):
        return (-0.5 * ((action - mean) / a.action_std).square() - log_constant).sum(-1)

    def save(iteration, name):
        policy = {
            key: value.detach().cpu() for key, value in actor.state_dict().items()
        }
        data = {key: original[key] for key in ("wm", "args")}
        data.update(
            pi=policy,
            iteration=iteration,
            inference_head_precision="fp32",
            inference_backbone_precision=(
                "fp32" if actor.amp_dtype is None else "checkpoint"
            ),
            ppo_critic={
                key: value.detach().cpu() for key, value in critic.state_dict().items()
            },
            ppo_config={
                key: str(value) if isinstance(value, Path) else value
                for key, value in vars(a).items()
            },
            adaptation={
                "method": "PPO on native MotrixLab transitions; frozen backbone; teacher KL; FP32 final decoder",
                "collision_geometry": a.collision_geometry,
                "action_gain": a.action_gain,
            },
        )
        torch.save(data, a.output / name)

    save(0, "initial.pt")
    with (a.output / "train.csv").open("w", newline="") as stream:
        fieldnames = [
            "iteration",
            "transitions",
            "elapsed_seconds",
            "sim_reward_norm",
            "hard_terminations",
            "completed_episodes",
            "actor_loss",
            "value_loss",
            "teacher_kl",
            "ppo_kl",
            "head_delta_l2",
        ]
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        started = time.monotonic()
        for iteration in range(1, a.iterations + 1):
            failures, completed, raw_sum = 0, 0, 0.0
            for tick in range(a.rollout):
                with torch.no_grad():
                    history.push_(current_obs)
                    h, vf = feature(record, history.values)
                    mean = F.linear(h, head.weight, head.bias)
                    action = mean + torch.randn_like(mean) * a.action_std
                    if not torch.isfinite(action).all():
                        raise RuntimeError("Nonfinite PPO action; refusing to simulate")
                    features[tick], value_features[tick], actions[tick] = h, vf, action
                    logprobs[tick] = logprob(mean, action)
                    values[tick] = critic(vf).squeeze(-1)
                    env.step(action)
                    transition = env.transition
                    hard, done = transition["term"], transition["done"]
                    rewards[tick] = transition["r"] - hard.float()
                    dones[tick] = done
                    failures += int(hard.sum())
                    completed += int(done.sum())
                    raw_sum += float(transition["r"].mean())
                    record = env.record()
                    current_obs = observation(record)
                    fresh = torch.nonzero(done).flatten()
                    if len(fresh):
                        history.set_rows_(fresh, current_obs[fresh])
            with torch.no_grad():
                peek_history = torch.cat(
                    (history.values[:, 1:], current_obs[:, None]), 1
                )
                _, vf = feature(record, peek_history)
                bootstrap = critic(vf).squeeze(-1)
                advantages = torch.empty_like(values)
                gae = torch.zeros(a.num_envs, device="cuda")
                for tick in reversed(range(a.rollout)):
                    next_value = (
                        bootstrap if tick == a.rollout - 1 else values[tick + 1]
                    )
                    live = (~dones[tick]).float()
                    delta = rewards[tick] + 0.99 * live * next_value - values[tick]
                    gae = delta + 0.99 * 0.95 * live * gae
                    advantages[tick] = gae
                returns = advantages + values
                adv = advantages.flatten()
                adv = (adv - adv.mean()) / adv.std().clamp(min=1e-6)
            x, vx = features.flatten(0, 1), value_features.flatten(0, 1)
            acts, old_lp, target = (
                actions.flatten(0, 1),
                logprobs.flatten(),
                returns.flatten(),
            )
            actor_stopped = iteration <= a.critic_warmup
            stats = {
                "actor_loss": 0.0,
                "value_loss": 0.0,
                "teacher_kl": 0.0,
                "ppo_kl": 0.0,
            }
            for _ in range(a.epochs):
                permutation = torch.randperm(len(x), device="cuda")
                for start in range(0, len(x), a.minibatch):
                    ids = permutation[start : start + a.minibatch]
                    if not actor_stopped:
                        mean = F.linear(x[ids], head.weight, head.bias)
                        lp = logprob(mean, acts[ids])
                        log_ratio = lp - old_lp[ids]
                        ratio = log_ratio.exp()
                        kl = (ratio - 1 - log_ratio).mean()
                        if float(kl.detach()) > 1.5 * a.target_kl:
                            actor_stopped = True
                        else:
                            teacher = F.linear(x[ids], teacher_weight, teacher_bias)
                            anchor = (
                                0.5
                                * ((mean - teacher) / a.action_std)
                                .square()
                                .sum(-1)
                                .mean()
                            )
                            surrogate = torch.minimum(
                                ratio * adv[ids], ratio.clamp(0.9, 1.1) * adv[ids]
                            )
                            loss_pi = -surrogate.mean() + a.teacher_kl * anchor
                            if not torch.isfinite(loss_pi):
                                raise RuntimeError(
                                    "Nonfinite PPO actor loss; refusing to export"
                                )
                            opt_pi.zero_grad(set_to_none=True)
                            loss_pi.backward()
                            nn.utils.clip_grad_norm_(
                                head.parameters(), 0.5, error_if_nonfinite=True
                            )
                            opt_pi.step()
                            stats.update(
                                actor_loss=float(loss_pi.detach()),
                                teacher_kl=float(anchor.detach()),
                                ppo_kl=float(kl.detach()),
                            )
                    prediction = critic(vx[ids]).squeeze(-1)
                    loss_v = 0.5 * (prediction - target[ids]).square().mean()
                    if not torch.isfinite(loss_v):
                        raise RuntimeError(
                            "Nonfinite PPO value loss; refusing to export"
                        )
                    opt_v.zero_grad(set_to_none=True)
                    loss_v.backward()
                    nn.utils.clip_grad_norm_(
                        critic.parameters(), 1.0, error_if_nonfinite=True
                    )
                    opt_v.step()
                    stats["value_loss"] = float(loss_v.detach())
            if iteration % 10 == 0 or iteration == a.iterations:
                row = dict(
                    iteration=iteration,
                    transitions=iteration * a.rollout * a.num_envs,
                    elapsed_seconds=time.monotonic() - started,
                    sim_reward_norm=raw_sum / a.rollout / mdp.max_step_reward,
                    hard_terminations=failures,
                    completed_episodes=completed,
                    head_delta_l2=float((head.weight - teacher_weight).detach().norm()),
                    **stats,
                )
                writer.writerow(row)
                stream.flush()
                print(json.dumps(row), flush=True)
            if iteration % a.save_every == 0:
                save(iteration, f"ckpt_{iteration:06d}.pt")
        save(a.iterations, "final.pt")
    template.close()
    template.backend.close()


if __name__ == "__main__":
    main()
