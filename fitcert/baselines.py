"""The width reserves that localization pipelines use today.

Two things are in wide use. The first is pseudo-localization with a fixed
expansion factor, where English text is padded by a constant percentage and the
UI is inspected for clipping. The second is the published text expansion table,
which keys the allowance on the English character count.
"""

# The commonly published expansion guidance, upper end of each published band.
# Keyed on English character count, value is the multiplier on the English width.
RULE_OF_THUMB = [
    (10, 3.00),    # 1 to 10 characters: allow 200 percent growth
    (20, 2.00),    # 11 to 20: 100 percent
    (30, 1.80),    # 21 to 30: 80 percent
    (50, 1.60),    # 31 to 50: 60 percent
    (70, 1.40),    # 51 to 70: 40 percent
    (10 ** 9, 1.30),  # 71 or more: 30 percent
]

FIXED_FACTOR = 1.30  # the usual pseudo-localization pad


def rule_of_thumb_factor(en_chars):
    for limit, factor in RULE_OF_THUMB:
        if en_chars <= limit:
            return factor
    return RULE_OF_THUMB[-1][1]


class FixedFactor:
    """Reserve a constant multiple of the English width."""

    name = "Fixed pad"

    def __init__(self, factor=FIXED_FACTOR):
        self.factor = factor
        self.scale = 1.0

    def reserve(self, row):
        return self.factor * self.scale * row["en_width_px"]

    def describe(self):
        return "%s (%.0f%% pad)" % (self.name, (self.factor * self.scale - 1) * 100)


class RuleOfThumbTable:
    """Reserve by the published character-count expansion table."""

    name = "Expansion table"

    def __init__(self):
        self.scale = 1.0

    def reserve(self, row):
        return rule_of_thumb_factor(row["en_chars"]) * self.scale * row["en_width_px"]

    def describe(self):
        return "%s (x%.2f)" % (self.name, self.scale)


class PerLanguageFactor:
    """Ablation: one calibrated constant per language, no width dependence.

    This is what an engineer can do once they know their own expansion numbers,
    and it isolates how much of the result comes from conditioning on width
    rather than on the target language alone.
    """

    name = "Per language constant"

    def __init__(self, alpha=0.01):
        self.alpha = alpha
        self.scale = 1.0
        self.per_lang = {}
        self.global_q = 1.0

    def fit(self, rows):
        from collections import defaultdict
        from .model import conformal_quantile
        by_lang = defaultdict(list)
        every = []
        for r in rows:
            ratio = r["loc_width_px"] / r["en_width_px"]
            by_lang[r["lang"]].append(ratio)
            every.append(ratio)
        self.global_q = conformal_quantile(every, self.alpha) or 1.0
        self.per_lang = {l: conformal_quantile(v, self.alpha) for l, v in by_lang.items()}
        return self

    def reserve(self, row):
        q = self.per_lang.get(row["lang"], self.global_q)
        return q * self.scale * row["en_width_px"]

    def describe(self):
        return "%s (alpha=%.3f)" % (self.name, self.alpha)
