"""Calibrated width reserves with a distribution-free coverage guarantee.

The reserve is a multiple of the measured English width. Split conformal
prediction turns a calibration sample of observed expansion ratios into a
multiplier that covers a stated fraction of unseen translations, with no
assumption about the ratio distribution. The calibration is Mondrian, that is
run separately per script group, because scripts differ far more than string
lengths do: Chinese is narrower than English at the same point size while Tamil
is wider.
"""
import math
from collections import defaultdict

# English width buckets in pixels at 12 px per em.
WIDTH_EDGES = (20.0, 40.0, 60.0, 90.0, 130.0)
MIN_CELL = 150  # calibration points needed before a cell is trusted on its own


def width_bucket(en_width_px, edges=WIDTH_EDGES):
    for i, edge in enumerate(edges):
        if en_width_px <= edge:
            return i
    return len(edges)


def conformal_quantile(scores, alpha):
    """Split conformal multiplier: the ceil((n+1)(1-alpha))-th smallest score.

    With exchangeable calibration and test points this guarantees marginal
    coverage of at least 1 - alpha. When the rank exceeds n the sample cannot
    certify the level, so the largest observed score is returned instead.
    """
    if not scores:
        return None
    s = sorted(scores)
    n = len(s)
    rank = math.ceil((n + 1) * (1.0 - alpha))
    if rank > n:
        return s[-1]
    return s[rank - 1]


def monotone_envelope(by_bucket, n_buckets):
    """Make the multiplier non-increasing in English width without lowering any value.

    Longer strings expand proportionally less, so the multiplier should fall as
    width grows. Taking the running maximum from the widest bucket down enforces
    that and can only raise a multiplier, so every cell keeps its conformal
    coverage.
    """
    out = {}
    running = 0.0
    for b in range(n_buckets - 1, -1, -1):
        v = by_bucket.get(b)
        if v is not None:
            running = max(running, v)
        if running > 0:
            out[b] = running
    return out


class FitCert:
    """Mondrian split-conformal width reserve, grouped by script and width."""

    def __init__(self, alpha=0.01, edges=WIDTH_EDGES, min_cell=MIN_CELL, group="lang"):
        self.alpha = alpha
        self.edges = edges
        self.min_cell = min_cell
        self.group = group
        self.cell = {}
        self.per_face = {}
        self.global_q = None
        self.scale = 1.0
        self.name = "fitcert (%s)" % ("script" if group == "face" else group)

    def fit(self, rows):
        by_cell = defaultdict(list)
        by_group = defaultdict(list)
        every = []
        for r in rows:
            ratio = r["loc_width_px"] / r["en_width_px"]
            b = width_bucket(r["en_width_px"], self.edges)
            g = r[self.group]
            by_cell[(g, b)].append(ratio)
            by_group[g].append(ratio)
            every.append(ratio)

        self.global_q = conformal_quantile(every, self.alpha)
        self.per_face = {g: conformal_quantile(v, self.alpha) for g, v in by_group.items()}

        n_buckets = len(self.edges) + 1
        for g in by_group:
            raw = {}
            for b in range(n_buckets):
                scores = self._pooled(by_cell, g, b, n_buckets)
                if scores:
                    raw[b] = conformal_quantile(scores, self.alpha)
            for b, q in monotone_envelope(raw, n_buckets).items():
                self.cell[(g, b)] = q
        return self

    def _pooled(self, by_cell, group, bucket, n_buckets):
        """Samples for one cell, widened to neighbouring width buckets if thin.

        The widest buckets hold the fewest strings. Falling back to the whole
        language instead would price a long string with a distribution that
        short strings dominate, which is how a 220 px English label ended up
        reserving 2.7 times its own width. Neighbouring widths are the closest
        available evidence, so the window grows outward until the cell can
        support the requested level.
        """
        # A level of 1 - alpha cannot be certified from fewer than about 1/alpha
        # points, because the conformal rank then exceeds the sample and the
        # quantile collapses onto the largest value observed. Requiring that many
        # makes the window widen on its own as the level tightens.
        floor = max(self.min_cell, math.ceil(1.0 / self.alpha)) if self.alpha > 0 else self.min_cell
        scores = list(by_cell.get((group, bucket), []))
        span = 1
        while len(scores) < floor and span < n_buckets:
            for b in (bucket + span, bucket - span):
                if 0 <= b < n_buckets:
                    scores.extend(by_cell.get((group, b), []))
            span += 1
        return scores if len(scores) >= self.min_cell else []

    def factor(self, group_value, en_width_px):
        b = width_bucket(en_width_px, self.edges)
        q = self.cell.get((group_value, b))
        if q is None:
            q = self.per_face.get(group_value, self.global_q)
        return q * self.scale

    def reserve(self, row):
        return self.factor(row[self.group], row["en_width_px"]) * row["en_width_px"]

    def describe(self):
        return "%s (per %s and width, alpha=%.3f)" % (self.name, self.group, self.alpha)

    def to_dict(self):
        return {
            "alpha": self.alpha,
            "edges": list(self.edges),
            "group": self.group,
            "min_cell": self.min_cell,
            "scale": self.scale,
            "global_q": self.global_q,
            "per_group": self.per_face,
            "cells": {"%s|%d" % (g, b): q for (g, b), q in self.cell.items()},
        }

    @classmethod
    def from_dict(cls, d):
        m = cls(alpha=d["alpha"], edges=tuple(d["edges"]), min_cell=d["min_cell"],
                group=d["group"])
        m.scale = d["scale"]
        m.global_q = d["global_q"]
        m.per_face = d["per_group"]
        for key, q in d["cells"].items():
            g, b = key.rsplit("|", 1)
            m.cell[(g, int(b))] = q
        return m
