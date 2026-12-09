"""Load standard actors and explicitly marked mixed-precision decoder actors."""

import torch
import torch.nn.functional as F

from unisupermimic.models.networks import Policy, run_mlp
from unisupermimic_g1.tasks.g1_super_mimic.evaluate import (
    load_policy as upstream_load_policy,
)


class FixedBatchPolicy(torch.nn.Module):
    """Use one GEMM batch shape, padding the final inference chunk with copies.

    Normalizers are frozen during evaluation. Padding therefore cannot change
    another row's observation or goal; only the CUDA matrix kernel shape is fixed.
    """

    def __init__(self, actor, batch_size):
        super().__init__()
        if batch_size < 1 or getattr(actor, "uses_aux", False):
            raise ValueError(
                "Fixed inference batches require a positive size and MLP actor"
            )
        self.actor = actor
        self.batch_size = batch_size

    def forward(self, history, goal):
        outputs = []
        for start in range(0, len(history), self.batch_size):
            count = min(self.batch_size, len(history) - start)
            padded_history = history.new_empty((self.batch_size, *history.shape[1:]))
            padded_history[:count].copy_(history[start : start + count])
            padded_history[count:].copy_(history[start + count - 1])
            padded_goal = None
            if goal is not None:
                padded_goal = goal.new_empty((self.batch_size, *goal.shape[1:]))
                padded_goal[:count].copy_(goal[start : start + count])
                padded_goal[count:].copy_(goal[start + count - 1])
            outputs.append(self.actor(padded_history, padded_goal)[:count])
        return torch.cat(outputs)


class MixedHeadPolicy(Policy):
    """Retain the pretrained BF16 backbone; compute its final linear head in FP32."""

    def features(self, history, goal):
        latent = torch.tanh(run_mlp(self.enc, self.goal_norm(goal), self.amp_dtype))
        obs = self.obs_norm(history).flatten(-2)
        return run_mlp(self.dec[:-1], torch.cat((latent, obs), -1), self.amp_dtype)

    def forward(self, history, goal):
        features = self.features(history, goal)
        return F.linear(
            features.float(), self.dec[-1].weight.float(), self.dec[-1].bias.float()
        )


def load_policy(env, checkpoint, device=None):
    actor = upstream_load_policy(env, checkpoint, device=device)
    if checkpoint.get("inference_backbone_precision") == "fp32":
        actor.amp_dtype = None
        torch.set_float32_matmul_precision("highest")
    if checkpoint.get("inference_head_precision") == "fp32":
        if not isinstance(actor, Policy):
            raise ValueError("FP32 decoder metadata requires the original MLP policy")
        actor.__class__ = MixedHeadPolicy
        torch.set_float32_matmul_precision("highest")
    return actor
