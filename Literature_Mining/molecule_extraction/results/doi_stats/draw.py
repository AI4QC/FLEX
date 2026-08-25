import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import gridspec
from matplotlib.ticker import MaxNLocator


BASE_DIR = Path(__file__).resolve().parent

COLOR_BLUE = "#3B5B92"
COLOR_GREEN = "#2F7F6F"
COLOR_RED = "#B84A4A"
GRID_COLOR = "#D7DCE2"


def normalize_publisher(name: str) -> str:
    if not isinstance(name, str):
        return str(name)
    mapping = {
        "Elsevier BV": "Elsevier",
        "Springer Science+Business Media": "Springer Nature",
        "Springer Nature": "Springer Nature",
        "Springer": "Springer Nature",
        "Nature Portfolio": "Springer Nature",
        "Institute of Electrical and Electronics Engineers (IEEE)": "IEEE",
        "American Chemical Society (ACS)": "ACS",
    }
    return mapping.get(name, name)


def wrap_labels(labels, width=32):
    return ["\n".join(textwrap.wrap(str(label), width)) for label in labels]


def style_axis(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(color=GRID_COLOR, linestyle="-", linewidth=0.6, alpha=0.75)
    ax.set_axisbelow(True)
    ax.tick_params(length=3.5, width=0.8, color="#333333")


def add_panel_label(ax, label: str):
    ax.text(
        -0.055,
        1.04,
        label,
        transform=ax.transAxes,
        fontsize=12,
        fontweight="bold",
        va="bottom",
        ha="right",
    )


def main():
    df_pub_raw = pd.read_csv(BASE_DIR / "doi_dist_publishers.csv")
    df_jou = pd.read_csv(BASE_DIR / "doi_dist_journals.csv")
    df_year = pd.read_csv(BASE_DIR / "doi_dist_years.csv")

    df_pub_raw["publisher_norm"] = df_pub_raw["publisher"].apply(normalize_publisher)
    df_pub = (
        df_pub_raw.groupby("publisher_norm", as_index=False)["count"]
        .sum()
        .rename(columns={"publisher_norm": "publisher"})
        .sort_values("count", ascending=False)
        .head(10)
    )
    df_jou = df_jou.sort_values("count", ascending=False).head(15)
    df_pub.to_csv(BASE_DIR / "doi_dist_publishers_normalized.csv", index=False)

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 9.5,
            "axes.labelsize": 10.5,
            "axes.titlesize": 12.5,
            "xtick.labelsize": 9,
            "ytick.labelsize": 8.8,
            "axes.linewidth": 0.8,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
        }
    )

    fig = plt.figure(figsize=(11.2, 8.2), dpi=300, constrained_layout=True)
    gs = gridspec.GridSpec(2, 2, figure=fig, height_ratios=[0.82, 1.35], wspace=0.08, hspace=0.12)

    ax1 = fig.add_subplot(gs[0, :])
    ax2 = fig.add_subplot(gs[1, 0])
    ax3 = fig.add_subplot(gs[1, 1])

    peak_count = df_year["count"].max()
    bar_colors = [COLOR_RED if count == peak_count else COLOR_BLUE for count in df_year["count"]]
    ax1.bar(df_year["pub_year"], df_year["count"], color=bar_colors, width=0.72, edgecolor="white", linewidth=0.6)
    ax1.set_ylabel("Publications")
    ax1.set_title("Global Publication Trend", loc="left", fontweight="bold", pad=8)
    ax1.set_xlim(df_year["pub_year"].min() - 1, df_year["pub_year"].max() + 1)
    ax1.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax1.grid(axis="y", color=GRID_COLOR, linestyle="-", linewidth=0.6, alpha=0.75)
    ax1.grid(axis="x", visible=False)
    style_axis(ax1)
    add_panel_label(ax1, "a")

    peak_row = df_year.loc[df_year["count"].idxmax()]
    ax1.annotate(
        f"Peak: {int(peak_row['count'])}",
        xy=(peak_row["pub_year"], peak_row["count"]),
        xytext=(peak_row["pub_year"] - 4.2, peak_row["count"] * 0.92),
        arrowprops={"arrowstyle": "->", "color": COLOR_RED, "linewidth": 1.0},
        color=COLOR_RED,
        fontsize=9,
        fontweight="bold",
    )

    df_jou_plot = df_jou.sort_values("count", ascending=True)
    y_jou = range(len(df_jou_plot))
    ax2.barh(y_jou, df_jou_plot["count"], color=COLOR_BLUE, edgecolor="white", linewidth=0.6)
    ax2.set_yticks(y_jou)
    ax2.set_yticklabels(wrap_labels(df_jou_plot["journal"], width=34))
    ax2.set_xlabel("Publications")
    ax2.set_title("Top Journals", loc="left", fontweight="bold", pad=8)
    ax2.xaxis.set_major_locator(MaxNLocator(integer=True))
    style_axis(ax2)
    ax2.grid(axis="x", color=GRID_COLOR, linestyle="-", linewidth=0.6, alpha=0.75)
    ax2.grid(axis="y", visible=False)
    add_panel_label(ax2, "b")

    jou_max = df_jou_plot["count"].max()
    ax2.set_xlim(0, jou_max * 1.18)
    for i, value in enumerate(df_jou_plot["count"]):
        ax2.text(value + jou_max * 0.012, i, str(int(value)), va="center", fontsize=8.2)

    df_pub_plot = df_pub.sort_values("count", ascending=True)
    y_pub = range(len(df_pub_plot))
    ax3.barh(y_pub, df_pub_plot["count"], color=COLOR_GREEN, edgecolor="white", linewidth=0.6)
    ax3.set_yticks(y_pub)
    ax3.set_yticklabels(wrap_labels(df_pub_plot["publisher"], width=28))
    ax3.set_xlabel("Publications")
    ax3.set_title("Top Publishers", loc="left", fontweight="bold", pad=8)
    ax3.xaxis.set_major_locator(MaxNLocator(integer=True))
    style_axis(ax3)
    ax3.grid(axis="x", color=GRID_COLOR, linestyle="-", linewidth=0.6, alpha=0.75)
    ax3.grid(axis="y", visible=False)
    add_panel_label(ax3, "c")

    pub_max = df_pub_plot["count"].max()
    ax3.set_xlim(0, pub_max * 1.18)
    for i, value in enumerate(df_pub_plot["count"]):
        ax3.text(value + pub_max * 0.012, i, str(int(value)), va="center", fontsize=8.2)

    png_path = BASE_DIR / "doi_analysis.png"
    pdf_path = BASE_DIR / "doi_analysis.pdf"
    fig.savefig(png_path, dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(pdf_path, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"Saved {png_path}")
    print(f"Saved {pdf_path}")


if __name__ == "__main__":
    main()
