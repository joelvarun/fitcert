"""Render the before and after figure from the measured benchmark results."""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

SURFACE = "#fcfcfb"
TEXT_PRIMARY = "#0b0b0b"
TEXT_SECONDARY = "#52514e"
TEXT_MUTED = "#8a8880"
GRID = "#e4e3de"
ACCENT = "#2a78d6"      # categorical slot 1
WARM = "#eb6834"        # categorical slot 2
AQUA = "#1baf7a"        # categorical slot 3
NEUTRAL = "#b5b3ab"

RESULT = "fitcert (lang)"
FRONTIER_SERIES = [
    ("Fixed pad", AQUA),
    ("Expansion table", WARM),
    (RESULT, ACCENT),
]
LABEL = {
    "Fixed pad": "Fixed pad,\npseudo-localization",
    "Expansion table": "Expansion table,\npublished guidance",
    RESULT: "fitcert,\nthis project",
    "fitcert (script)": "fitcert, per script only",
    "Per language constant": "Per language constant",
}
BAR_LABEL = {
    "Fixed pad": "Fixed pad (pseudo-loc)",
    "Expansion table": "Expansion table (published)",
    RESULT: "fitcert (this project)",
    "fitcert (script)": "fitcert, per script only",
    "Per language constant": "Per language constant",
}
# Where each curve's direct label sits: (dx, dy) in points plus alignment.
LABEL_POS = {
    "Fixed pad": (-10, 9, "right", "bottom"),
    "Expansion table": (9, -12, "left", "top"),
    RESULT: (-9, -12, "right", "top"),
}


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def panel_width(ax, data):
    matched = data["matched_overflow"]
    items = sorted(data["headline"].items(), key=lambda kv: kv[1]["width_at_matched_overflow"])
    names = [n for n, _ in items]
    widths = [h["width_at_matched_overflow"] for _, h in items]
    colors = [ACCENT if n == RESULT else NEUTRAL for n in names]
    ypos = range(len(names))

    ax.barh(list(ypos), widths, height=0.62, color=colors, zorder=3)
    ax.set_yticks(list(ypos))
    ax.set_yticklabels([BAR_LABEL.get(n, n) for n in names],
                       fontsize=9.5, color=TEXT_SECONDARY)
    base = next(h["width_at_matched_overflow"] for n, h in items if n == RESULT)
    for y, (name, w) in enumerate(zip(names, widths)):
        tag = "%.0f px" % w if name == RESULT else "%.0f px   %.2fx" % (w, w / base)
        ax.text(w + max(widths) * 0.015, y, tag, va="center", fontsize=9.5,
                color=TEXT_PRIMARY if name == RESULT else TEXT_SECONDARY,
                fontweight="semibold" if name == RESULT else "normal")

    ax.set_xlim(0, max(widths) * 1.26)
    ax.set_xlabel("mean width reserved per label (pixels)", fontsize=9.5, color=TEXT_SECONDARY)
    ax.set_title("Width needed to hold overflow at %.2f%% in every language"
                 % (matched * 100), fontsize=11.5, color=TEXT_PRIMARY, pad=12, loc="left")
    ax.xaxis.grid(True, color=GRID, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="x", colors=TEXT_MUTED, labelsize=9, length=0)
    ax.tick_params(axis="y", length=0)


def panel_frontier(ax, data):
    matched = data["matched_overflow"]
    for name, color in FRONTIER_SERIES:
        pts = sorted(data["frontier"][name], key=lambda p: p["mean_reserve_px"])
        xs = [p["mean_reserve_px"] for p in pts]
        ys = [p["worst_language_overflow"] * 100 for p in pts]
        ax.plot(xs, ys, color=color, linewidth=2.0, marker="o", markersize=4.0,
                markeredgecolor=SURFACE, markeredgewidth=0.8, zorder=3,
                solid_capstyle="round")
        hx = data["headline"][name]["width_at_matched_overflow"]
        ax.plot([hx], [matched * 100], marker="o", markersize=8.5, color=color,
                markeredgecolor=SURFACE, markeredgewidth=1.6, zorder=4,
                label=name)
        dx, dy, ha, va = LABEL_POS[name]
        ax.annotate(LABEL.get(name, name), xy=(xs[-1], ys[-1]), xytext=(dx, dy),
                    textcoords="offset points", fontsize=9, color=color,
                    va=va, ha=ha, linespacing=1.25, zorder=5)

    ax.set_xlim(right=ax.get_xlim()[1] * 1.04)
    ax.axhline(matched * 100, color=TEXT_MUTED, linewidth=1.0, linestyle=(0, (4, 3)), zorder=2)
    ax.text(ax.get_xlim()[1], matched * 100 * 1.12,
            "%.2f%% overflow in every language " % (matched * 100),
            fontsize=8.5, color=TEXT_MUTED, va="bottom", ha="right")

    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%g%%" % v))
    ax.set_xlabel("mean width reserved per label (pixels)", fontsize=9.5, color=TEXT_SECONDARY)
    ax.set_ylabel("overflow rate in the worst language", fontsize=9.5, color=TEXT_SECONDARY)
    ax.set_title("What each rule buys for the width it spends", fontsize=11.5,
                 color=TEXT_PRIMARY, pad=12, loc="left")
    ax.grid(True, which="major", color=GRID, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_MUTED, labelsize=9, length=0)


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "docs/results.json"
    out = sys.argv[2] if len(sys.argv) > 2 else "docs/before_after.png"
    data = load(src)

    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.0), dpi=165,
                             gridspec_kw={"width_ratios": [1.05, 1.0], "wspace": 0.28})
    fig.patch.set_facecolor(SURFACE)
    for ax in axes:
        ax.set_facecolor(SURFACE)
    panel_width(axes[0], data)
    panel_frontier(axes[1], data)

    c = data["corpus"]
    fig.text(0.008, 0.015,
             "%s aligned (string, language) pairs from %d Windows UI components in %d languages. "
             "Every rule is calibrated on eight components and scored on the ninth, "
             "widths shaped by HarfBuzz at %g px per em."
             % ("{:,}".format(c["pairs"]), c["components"], c["languages"], c["px_per_em"]),
             fontsize=8.2, color=TEXT_MUTED, ha="left", va="bottom")
    fig.suptitle("Reserving width for translated UI labels", fontsize=13.5,
                 color=TEXT_PRIMARY, x=0.008, ha="left", y=0.985)

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    fig.subplots_adjust(left=0.205, right=0.985, top=0.86, bottom=0.145)
    fig.savefig(out, facecolor=SURFACE)
    print("wrote %s" % out)


if __name__ == "__main__":
    main()
