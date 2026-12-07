"""Create a static summary figure from the completed accessibility output."""

import matplotlib.pyplot as plt
import pandas as pd

from . import config


QUINTILES = ["Q1 lowest", "Q2", "Q3", "Q4", "Q5 highest"]
COLORS = ["#3b82a0", "#cf7d36", "#5b8c5a"]


def main() -> None:
    summary = pd.read_csv(config.OUTPUTS / "no_vehicle_quintiles.csv")
    summary = summary.loc[summary["departure_window"].str.startswith(config.DEPARTURE_DATE)]
    summary["no_vehicle_quintile"] = pd.Categorical(
        summary["no_vehicle_quintile"], categories=QUINTILES, ordered=True
    )
    summary = summary.sort_values("no_vehicle_quintile")
    tract_counts = summary["tract_count"].astype(int).tolist()
    xlabels = ["Q1", "Q2", "Q3", "Q4", "Q5"]
    window_end = pd.Timestamp(f"{config.DEPARTURE_DATE} {config.DEPARTURE_TIME}") + pd.Timedelta(
        minutes=config.DEPARTURE_WINDOW_MINUTES
    )
    departure_window = (
        f"{config.DEPARTURE_DATE} {config.DEPARTURE_TIME}–{window_end:%H:%M}"
    )

    fig, axes = plt.subplots(1, 3, figsize=(12, 4.8), sharey=False)
    for axis, cutoff, color in zip(axes, config.ACCESS_CUTOFFS, COLORS):
        column = f"jobs_all_within_{cutoff}min"
        values = summary[column].tolist()
        axis.plot(range(len(QUINTILES)), values, marker="o", linewidth=2.6, markersize=6, color=color)
        axis.fill_between(range(len(QUINTILES)), values, alpha=0.12, color=color)
        axis.set_title(f"Within {cutoff} minutes", fontsize=12, fontweight="bold", pad=10)
        axis.set_xticks(range(len(QUINTILES)), xlabels)
        axis.set_ylabel("Median jobs reachable" if axis is axes[0] else "")
        axis.grid(axis="y", color="#d9dee5", linewidth=0.8)
        axis.set_axisbelow(True)
        axis.spines[["top", "right", "left"]].set_visible(False)
        axis.spines["bottom"].set_color("#b7c0ca")
        axis.tick_params(axis="y", length=0)
        axis.tick_params(axis="x", length=0, pad=8)
        for x, y in enumerate(values):
            label = f"{y:,.0f}"
            axis.annotate(label, (x, y), xytext=(0, 8), textcoords="offset points", ha="center", fontsize=8.5)

    fig.suptitle(
        "BART job access is higher in tracts with more households without a vehicle",
        x=0.04,
        y=0.98,
        ha="left",
        fontsize=15,
        fontweight="bold",
    )
    fig.text(
        0.04,
        0.92,
        "Median jobs reachable by scheduled BART plus walking, grouped by ACS no-vehicle-household share",
        ha="left",
        fontsize=10.5,
        color="#465365",
    )
    fig.text(
        0.04,
        0.015,
        f"617 Alameda + Contra Costa tracts • quintile n={','.join(map(str, tract_counts))} • 2024 LODES jobs • {departure_window} • BART only; bus service is not included.\n"
        "Descriptive tract-level association, not an individual commute measure or a causal effect. Each panel has its own y scale.",
        ha="left",
        fontsize=8.5,
        color="#586575",
    )
    fig.subplots_adjust(left=0.07, right=0.99, top=0.82, bottom=0.19, wspace=0.22)
    output = config.OUTPUTS / "jobs_access_by_vehicle_quintile.png"
    fig.savefig(output, dpi=190, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {output}")


if __name__ == "__main__":
    main()
