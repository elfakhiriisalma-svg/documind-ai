"""Create research figures only from recorded, frozen evaluation results."""

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import ConfusionMatrixDisplay

from backend.app.core.config import PROJECT_ROOT
from ml.dataset import LABELS


def main():
    folder = PROJECT_ROOT / "docs/generalization"
    report = json.loads((folder / "results.json").read_text())
    selected = report["selected_before_test"]
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    for kind in ("raw", "policy"):
        figure, axes = plt.subplots(1, 2, figsize=(13, 5.6), layout="constrained")
        for ax, name in zip(axes, ("published", selected), strict=True):
            metric = report["models"][name]
            labels = list(LABELS) + (["unknown"] if kind == "policy" else [])
            matrix = np.array(
                metric["raw_confusion_matrix" if kind == "raw" else "policy_confusion_matrix"]
            )
            ConfusionMatrixDisplay(matrix, display_labels=labels).plot(
                ax=ax, cmap="Blues", colorbar=False, values_format="d", xticks_rotation=35
            )
            ax.set_ylabel("Source-purpose label")
            ax.set_title(
                ("Production baseline" if name == "published" else f"Research candidate: {name}")
                + "\n"
                + ("Raw labels" if kind == "raw" else "Abstention-aware outputs")
            )
        figure.suptitle(
            (
                f"Frozen real-source test: {report['test_n']} documents\n"
                "Only contract/form have true support; empty rows do not establish performance"
            ),
            fontsize=13,
        )
        figure.savefig(folder / f"confusion-{kind}.png", dpi=170)
        figure.savefig(folder / f"confusion-{kind}.svg")
        plt.close(figure)
    figure, ax = plt.subplots(figsize=(6.8, 5), layout="constrained")
    ax.plot([0, 1], [0, 1], color="#94a3b8", linestyle="--", label="Perfect agreement (reference)")
    for name, color in [("published", "#64748b"), (selected, "#0f766e")]:
        bins = report["models"][name]["probability"]["reliability_bins"]
        ax.plot(
            [b["confidence"] for b in bins],
            [b["accuracy"] for b in bins],
            marker="o",
            color=color,
            label=name,
        )
    ax.set(
        xlim=(0, 1),
        ylim=(0, 1.03),
        xlabel="Mean leading probability in occupied bin",
        ylabel="Observed raw accuracy in bin",
        title=(
            "Reliability diagnostic on 106 source-derived labels\n"
            "Two classes; small bins are unstable"
        ),
    )
    ax.legend(loc="lower right")
    figure.savefig(folder / "reliability.png", dpi=170)
    plt.close(figure)
    print("Created confusion matrices and reliability diagnostic from recorded observations")


if __name__ == "__main__":
    main()
