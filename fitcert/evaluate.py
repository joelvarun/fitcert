"""Scoring: every reserve is judged on components it was never calibrated on."""
import math
from collections import defaultdict


def asm_name(component):
    return component.split("@", 1)[0]


def dedupe(rows):
    """Keep one copy of each (component, string id, language).

    The component store holds several versions of the same resource DLL, whose
    string tables are near identical. Without this, the same string would appear
    in both the calibration and the evaluation half of a split.
    """
    seen = set()
    out = []
    for r in rows:
        key = (asm_name(r["component"]), r["sid"], r["lang"])
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def coverage_and_cost(method, rows):
    """Fraction of translations that fit, and the total width reserved."""
    fits = 0
    reserved = 0.0
    actual = 0.0
    worst = 0.0
    for r in rows:
        res = method.reserve(r)
        reserved += res
        actual += r["loc_width_px"]
        if r["loc_width_px"] <= res + 1e-9:
            fits += 1
        else:
            worst = max(worst, r["loc_width_px"] / res)
    n = len(rows)
    return {
        "n": n,
        "coverage": fits / n if n else 0.0,
        "overflow_rate": 1.0 - (fits / n if n else 0.0),
        "reserved_px": reserved,
        "actual_px": actual,
        "mean_reserve_px": reserved / n if n else 0.0,
        "waste_ratio": reserved / actual if actual else 0.0,
        "worst_overflow": worst,
    }


def tune_scale(method, rows, target_coverage, lo=0.2, hi=6.0, iters=60):
    """Scale a reserve rule so it hits a target coverage on calibration data.

    Comparing width at unequal coverage is meaningless, so every rule is first
    put on the same footing: the smallest uniform multiplier that reaches the
    target. The shape of the rule is untouched.
    """
    method.scale = 1.0
    for _ in range(iters):
        mid = (lo + hi) / 2
        method.scale = mid
        if coverage_and_cost(method, rows)["coverage"] >= target_coverage:
            hi = mid
        else:
            lo = mid
    method.scale = hi
    return hi


def leave_one_component_out(rows, make_methods, target_coverage, verbose=True):
    """Calibrate on every component but one, score on the held out one.

    Returns per method totals aggregated over the folds, so no reported number
    comes from a component the rule was calibrated on.
    """
    by_asm = defaultdict(list)
    for r in rows:
        by_asm[asm_name(r["component"])].append(r)
    names = sorted(by_asm)

    totals = defaultdict(lambda: {"n": 0, "fits": 0, "reserved_px": 0.0, "actual_px": 0.0,
                                  "worst_overflow": 0.0})
    per_fold = defaultdict(dict)

    for held in names:
        test = by_asm[held]
        train = [r for name in names if name != held for r in by_asm[name]]
        for method in make_methods():
            if hasattr(method, "fit"):
                method.fit(train)
            tune_scale(method, train, target_coverage)
            stats = coverage_and_cost(method, test)
            t = totals[method.name]
            t["n"] += stats["n"]
            t["fits"] += round(stats["coverage"] * stats["n"])
            t["reserved_px"] += stats["reserved_px"]
            t["actual_px"] += stats["actual_px"]
            t["worst_overflow"] = max(t["worst_overflow"], stats["worst_overflow"])
            per_fold[method.name][held] = stats
        if verbose:
            print("  held out %-34s %6d pairs" % (held, len(test)), flush=True)

    summary = {}
    for name, t in totals.items():
        summary[name] = {
            "n": t["n"],
            "coverage": t["fits"] / t["n"],
            "overflow_rate": 1.0 - t["fits"] / t["n"],
            "reserved_px": t["reserved_px"],
            "actual_px": t["actual_px"],
            "mean_reserve_px": t["reserved_px"] / t["n"],
            "waste_ratio": t["reserved_px"] / t["actual_px"],
            "worst_overflow": t["worst_overflow"],
        }
    return summary, dict(per_fold)


def per_language_coverage(method, rows):
    """Coverage computed separately for every target language."""
    tot = defaultdict(int)
    fit = defaultdict(int)
    for r in rows:
        tot[r["lang"]] += 1
        if r["loc_width_px"] <= method.reserve(r) + 1e-9:
            fit[r["lang"]] += 1
    return {lang: fit[lang] / n for lang, n in tot.items()}


def required_scale(method, rows, target_coverage):
    """Smallest uniform multiplier that reaches the target in every language.

    Every rule here reserves scale times a base width, so a row fits exactly
    when scale is at least loc_width / base. The smallest scale that covers a
    target fraction of one language is therefore an order statistic of those
    ratios, and the binding scale is the largest such value over languages.
    No search is involved and the result is exact.

    A rule tuned to average coverage instead is free to abandon whole locales:
    the languages that expand most absorb nearly all the overflow. Shipping a UI
    means every language has to hold.
    """
    method.scale = 1.0
    need = defaultdict(list)
    for r in rows:
        base = method.reserve(r)
        if base > 0:
            need[r["lang"]].append(r["loc_width_px"] / base)
    scale = 0.0
    for values in need.values():
        values.sort()
        k = max(1, math.ceil(target_coverage * len(values)))
        scale = max(scale, values[min(k, len(values)) - 1])
    method.scale = scale
    return scale


def leave_one_component_out(rows, make_methods, target_coverage, verbose=True):
    """Calibrate on every component but one, then score on the held out one.

    No reported number comes from a component the rule was calibrated on, and
    the calibration never sees the held out strings in any language.
    """
    by_asm = defaultdict(list)
    for r in rows:
        by_asm[asm_name(r["component"])].append(r)
    names = sorted(by_asm)

    agg = defaultdict(lambda: {"n": 0, "fits": 0, "reserved_px": 0.0, "actual_px": 0.0,
                               "lang_tot": defaultdict(int), "lang_fit": defaultdict(int),
                               "scales": [], "describe": ""})
    for held in names:
        test = by_asm[held]
        train = [r for name in names if name != held for r in by_asm[name]]
        for method in make_methods():
            if hasattr(method, "fit"):
                method.fit(train)
            a = agg[method.name]
            a["scales"].append(required_scale(method, train, target_coverage))
            a["describe"] = method.describe()
            for r in test:
                res = method.reserve(r)
                a["n"] += 1
                a["reserved_px"] += res
                a["actual_px"] += r["loc_width_px"]
                a["lang_tot"][r["lang"]] += 1
                if r["loc_width_px"] <= res + 1e-9:
                    a["fits"] += 1
                    a["lang_fit"][r["lang"]] += 1
        if verbose:
            print("  held out %-34s %6d pairs" % (held, len(test)), flush=True)

    summary = {}
    for name, a in agg.items():
        cov = {l: a["lang_fit"][l] / n for l, n in a["lang_tot"].items()}
        summary[name] = {
            "describe": a["describe"],
            "n": a["n"],
            "coverage": a["fits"] / a["n"],
            "mean_reserve_px": a["reserved_px"] / a["n"],
            "reserved_px": a["reserved_px"],
            "actual_px": a["actual_px"],
            "waste_ratio": a["reserved_px"] / a["actual_px"],
            "worst_language_coverage": min(cov.values()),
            "worst_language": min(cov, key=cov.get),
            "languages_below_target": sum(1 for c in cov.values() if c < target_coverage),
            "n_languages": len(cov),
            "mean_scale": sum(a["scales"]) / len(a["scales"]),
            "per_language_coverage": cov,
        }
    return summary
