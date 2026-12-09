"""Load standard actors and explicitly marked mixed-precision decoder actors."""

import torch
import torch.nn.functional as F

from unisupermimic.models.networks import Policy, run_mlp
from unisupermimic_g1.tasks.g1_super_mimic.evaluate import (
    load_policy as upstream_load_policy,
)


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
