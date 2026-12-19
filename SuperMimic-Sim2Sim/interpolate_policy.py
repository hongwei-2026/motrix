"""Backtracking line search on a trained decoder update, never on observations."""

import argparse
import copy
import hashlib
import json
from pathlib import Path

import torch


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--original", type=Path, required=True)
    p.add_argument("--adapted", type=Path, required=True)
    p.add_argument("--alphas", nargs="+", type=float, default=[0.025, 0.05, 0.1, 0.25])
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    original = torch.load(a.original, map_location="cpu", weights_only=True)
    adapted = torch.load(a.adapted, map_location="cpu", weights_only=True)
    base = original["pi"] if "pi" in original else original["models"]["policy"]
    trained = adapted["models"]["policy"]
    output_index = max(
        int(k.split(".")[1])
        for k in base
        if k.startswith("dec.") and k.endswith(".weight")
    )
    allowed = {f"dec.{output_index}.weight", f"dec.{output_index}.bias"}
    changed = [key for key in base if not torch.equal(base[key], trained[key])]
    if set(changed) - allowed or not changed:
        raise ValueError(
            f"Expected a genuine final-decoder-only update; changed {changed}"
        )
    if any(not 0 < alpha <= 1 for alpha in a.alphas):
        p.error("alphas must be in (0,1]")
    a.output.mkdir(exist_ok=True, parents=True)
    manifest = []
    for alpha in a.alphas:
        state = {
            k: v
            for k, v in adapted.items()
            if k not in {"optimizers", "replay", "rng_state", "models"}
        }
        state["models"] = {
            k: v for k, v in adapted["models"].items() if k != "policy_live"
        }
        policy = copy.deepcopy(base)
        for key in allowed:
            policy[key] = torch.lerp(base[key], trained[key], alpha)
        state["models"]["policy"] = policy
        state["adaptation"] = {
            "method": "Backtracking interpolation of the trained final decoder; all other actor weights and normalization fixed",
            "alpha": alpha,
            "original_checkpoint_sha256": hashlib.sha256(
                a.original.read_bytes()
            ).hexdigest(),
            "trained_checkpoint_sha256": hashlib.sha256(
                a.adapted.read_bytes()
            ).hexdigest(),
        }
        file = a.output / ("actor_alpha_" + str(alpha).replace(".", "p") + ".pt")
        torch.save(state, file)
        manifest.append(
            {
                "file": file.name,
                "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                "alpha": alpha,
                "changed_actor_keys": changed,
            }
        )
    (a.output / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
