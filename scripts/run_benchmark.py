"""Measure every width reserve rule on held out Windows UI components.

Reserves are only comparable when they deliver the same reliability, so each
rule is swept across target levels to trace its own frontier of reserved width
against worst language overflow. The two headline comparisons are read off
those frontiers: overflow at a matched width budget, and width at a matched
overflow rate.
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fitcert.baselines import FixedFactor, PerLanguageFactor, RuleOfThumbTable
from fitcert.evaluate import dedupe, leave_one_component_out
from fitcert.measure import build_and_measure
from fitcert.model import FitCert

TARGETS = [0.90, 0.93, 0.95, 0.96, 0.97, 0.975, 0.98, 0.985, 0.99, 0.9925, 0.995, 0.9965, 0.998]
# Candidate operating points, tightest first. The reported one is the tightest
# level every rule actually reaches on held out components, so no number comes
# from extrapolating past the end of a frontier.
CANDIDATE_OVERFLOWS = [0.0025, 0.005, 0.0075, 0.01, 0.0125, 0.015, 0.02, 0.025, 0.03]


def make_methods(target):
    alpha = 1.0 - target
    return [
        FixedFactor(),
        RuleOfThumbTable(),
        PerLanguageFactor(alpha=alpha),
        FitCert(alpha=alpha, group="face"),
        FitCert(alpha=alpha, group="lang"),
    ]


def _interp(xs, ys, x):
    """Linear interpolation inside a frontier, or None outside its measured range.

    Returning None rather than clamping matters: a rule whose frontier stops at
    1.1 percent overflow has not been shown to reach 1.0 percent, and quoting
    its endpoint there would invent a result it never produced.
    """
    pts = sorted(zip(xs, ys))
    if x < pts[0][0] - 1e-12 or x > pts[-1][0] + 1e-12:
        return None
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x0 <= x <= x1:
            if x1 == x0:
                return min(y0, y1)
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pts[-1][1]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rebuild", action="store_true", help="re-read WinSxS instead of the cache")
    ap.add_argument("--out", default="docs/results.json")
    args = ap.parse_args()

    t0 = time.time()
    rows = dedupe(build_and_measure(rebuild=args.rebuild))
    langs = sorted({r["lang"] for r in rows})
    comps = sorted({r["component"].split("@")[0] for r in rows})
    print("corpus: %d aligned (string, language) pairs, %d languages, %d components"
          % (len(rows), len(langs), len(comps)), flush=True)

    frontier = {}
    for target in TARGETS:
        summary = leave_one_component_out(rows, lambda: make_methods(target), target, verbose=False)
        for name, s in summary.items():
            frontier.setdefault(name, []).append({
                "target": target,
                "mean_reserve_px": s["mean_reserve_px"],
                "worst_language_overflow": 1.0 - s["worst_language_coverage"],
                "worst_language": s["worst_language"],
                "overall_overflow": 1.0 - s["coverage"],
                "waste_ratio": s["waste_ratio"],
                "languages_below_target": s["languages_below_target"],
            })
        print("  swept target %.4f" % target, flush=True)

    reach = {name: min(p["worst_language_overflow"] for p in pts)
             for name, pts in frontier.items()}
    matched = next((c for c in CANDIDATE_OVERFLOWS if all(c >= r - 1e-12 for r in reach.values())),
                   CANDIDATE_OVERFLOWS[-1])

    headline = {}
    for name, pts in frontier.items():
        width = [p["mean_reserve_px"] for p in pts]
        overflow = [p["worst_language_overflow"] for p in pts]
        headline[name] = {
            "width_at_matched_overflow": _interp(overflow, width, matched),
            "best_overflow_reached": reach[name],
            "reserve_at_best_overflow": min(p["mean_reserve_px"] for p in pts
                                            if p["worst_language_overflow"] <= reach[name] + 1e-12),
        }

    best = "fitcert (lang)"
    out = {
        "corpus": {
            "pairs": len(rows),
            "languages": len(langs),
            "components": len(comps),
            "component_names": comps,
            "language_tags": langs,
            "px_per_em": 12.0,
            "font_note": "Segoe UI 9 pt at 96 DPI, per script Windows UI faces for other writing systems",
        },
        "matched_overflow": matched,
        "matched_overflow_note": "tightest worst language overflow every rule reaches on held out data",
        "frontier": frontier,
        "headline": headline,
        "best": best,
        "elapsed_s": round(time.time() - t0, 1),
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2)

    print("\nmean reserved width to hold worst language overflow at %.2f%%:" % (matched * 100))
    print("%-24s %15s %13s" % ("method", "mean reserve", "vs fitcert"))
    base = headline[best]["width_at_matched_overflow"]
    for name, h in sorted(headline.items(), key=lambda kv: kv[1]["width_at_matched_overflow"]):
        w = h["width_at_matched_overflow"]
        print("%-24s %12.1f px %12s" % (name, w, "%.2fx" % (w / base) if base else "n/a"))
    print("\ntightest worst language overflow each rule reaches at all:")
    for name, h in sorted(headline.items(), key=lambda kv: kv[1]["best_overflow_reached"]):
        print("%-24s %11.3f%% at %7.1f px" % (name, h["best_overflow_reached"] * 100,
                                              h["reserve_at_best_overflow"]))
    print("\nwrote %s in %.1fs" % (args.out, time.time() - t0))


if __name__ == "__main__":
    main()
