"""Export a scientific figure from the recorded evaluation JSON and training CSV."""

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    root = Path(__file__).resolve().parent
    configs = [
        ("MuJoCo\npretrained", "mujoco_baseline.json"),
        ("MotrixLab\npretrained", "motrixlab_baseline.json"),
        ("MotrixLab\n300 updates", "motrixlab_finetuned.json"),
    ]
    results = [json.loads((root / "results" / file).read_text()) for _, file in configs]
    with (root / "results/train_log.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 11,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, axes = plt.subplots(1, 3, figsize=(15, 5), layout="constrained")
    colors = ["#3977ac", "#259b87", "#c95057"]
    counts = [r["clips"] - r["failed_clips"] - r["incomplete_clips"] for r in results]
    axes[0].bar(
        range(3),
        [100 * c / r["clips"] for c, r in zip(counts, results)],
        color=colors,
        width=0.6,
    )
    for i, (count, r) in enumerate(zip(counts, results)):
        axes[0].text(
            i,
            100 * count / r["clips"] + 3,
            f"{count}/{r['clips']}",
            ha="center",
            weight="bold",
        )
    axes[0].set(
        xticks=range(3),
        xticklabels=[label for label, _ in configs],
        ylim=(0, 118),
        ylabel="Complete-clip success (%)",
        title="Same 40 LAFAN1 clips",
    )
    xs = [int(r["iteration"]) for r in rows]
    axes[1].plot(
        xs,
        [float(r["wm_loss"]) for r in rows],
        color="#3977ac",
        label="World-model loss",
    )
    axes[1].axvline(100, color="#777777", linestyle="--", label="Policy updates begin")
    axes[1].set(
        xlabel="Training iteration",
        ylabel="Loss",
        title="Fresh world model: 300 updates",
    )
    axes[1].legend(fontsize=9)
    axes[2].plot(
        xs,
        [float(r["sim_rew"]) for r in rows],
        color="#c95057",
        label="Real simulation reward",
    )
    axes[2].plot(
        xs,
        [float(r["imag_rew"]) for r in rows],
        color="#259b87",
        label="Imagined reward",
    )
    axes[2].axvline(100, color="#777777", linestyle="--")
    axes[2].set(
        xlabel="Training iteration",
        ylabel="Normalized step reward",
        title="Fine-tuning regressed; keep pretrained",
    )
    axes[2].legend(fontsize=9)
    for ax in axes:
        ax.grid(axis="y", alpha=0.2)
        ax.set_axisbelow(True)
    fig.suptitle(
        "G1 SuperMimic: physical Sim2Sim evaluation and a rejected fine-tuning run",
        fontsize=15,
        weight="bold",
    )
    (root / "media").mkdir(exist_ok=True)
    fig.savefig(root / "media/experiment_summary.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
