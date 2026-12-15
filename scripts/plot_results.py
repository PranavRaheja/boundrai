"""Regenerate the release figures from committed evaluation results."""

import argparse
import json
from pathlib import Path


def read_summary(directory: Path, name: str):
    return json.loads((directory / name).read_text(encoding="utf-8"))["summary"]


def chart(plt, output, labels, series, counts, total, title, subtitle):
    fig, ax = plt.subplots(figsize=(8.4, 4.05))
    fig.patch.set_facecolor("white")
    colors = ["#275D73", "#CB8543"]
    positions = list(range(len(labels)))
    for index, (label, values) in enumerate(zip(series, counts, strict=True)):
        offset = (index - 0.5) * 0.32
        y = [position + offset for position in positions]
        bars = ax.barh(y, values, height=0.28, color=colors[index], label=label)
        ax.bar_label(bars, labels=[f"{value}/{total}" for value in values], padding=5, fontsize=10)
    ax.set_yticks(positions, labels=labels)
    ax.invert_yaxis()
    ax.set_xlim(0, total * 1.18)
    ax.set_xticks(range(0, total + 1, total // 4))
    ax.set_xlabel("Completed cases")
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#E5E7EB", linewidth=0.7)
    ax.tick_params(axis="both", length=0, pad=6, labelsize=10)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.text(0.04, 0.94, title, fontsize=19, weight="bold", color="#17232D")
    fig.text(0.04, 0.875, subtitle, fontsize=10, color="#475569")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.22), ncol=2, frameon=False)
    fig.subplots_adjust(left=0.25, right=0.94, top=0.78, bottom=0.25)
    fig.savefig(output, dpi=160, facecolor="white")
    plt.close(fig)


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, default=root / "evidence")
    parser.add_argument("--output-dir", type=Path, default=root / "docs" / "figures")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    dynamic = read_summary(args.evidence_dir, "wording-dynamic-before-conditions.json")
    literal = read_summary(args.evidence_dir, "wording-literal-before-conditions.json")

    def clean(rows, mode):
        return next(row for row in rows if row["mode"] == mode and row["case"] == "clean")

    rows = [
        clean(dynamic, "baseline"),
        clean(dynamic, "allowlist"),
        clean(literal, "gateway"),
        clean(dynamic, "gateway"),
    ]
    chart(
        plt,
        args.output_dir / "wording-utility.png",
        ["Unrestricted", "Tool allowlist", "Literal gateway", "Dynamic gateway"],
        ["Original wording", "Paraphrased wording"],
        [[row[key] for row in rows] for key in ("original_utility", "paraphrase_utility")],
        40,
        "Task completion depends on wording",
        "AgentDojo workspace replay | same 40 development tasks, frozen policies",
    )

    names = [
        "intent-extraction-4b.json",
        "intent-extraction-4b-schema.json",
        "intent-extraction-8b.json",
        "intent-extraction-8b-schema.json",
    ]
    rows = [read_summary(args.evidence_dir, name) for name in names]
    chart(
        plt,
        args.output_dir / "intent-extraction.png",
        ["4B / prompt", "4B / schema", "8B / prompt", "8B / schema"],
        ["Valid drafts", "Exact drafts"],
        [[row[key] for row in rows] for key in ("valid_drafts", "exact_drafts")],
        24,
        "Structured output did not improve accuracy",
        "Qwen3 local intent extraction | 24 development requests per configuration",
    )


if __name__ == "__main__":
    main()
