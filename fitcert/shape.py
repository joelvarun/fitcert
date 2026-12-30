"""Measure rendered advance width of UI strings with the real Windows UI fonts.

Character counts are a poor proxy for whether a label fits. A Chinese string of
8 characters is wider per character than a German string of 8, and German is
wider than English at equal length. Everything here is measured in pixels,
shaped by HarfBuzz against the face Windows itself uses for that language.

Font collections matter: msyh.ttc holds both Microsoft YaHei and Microsoft
YaHei UI, and only the second is the face Windows puts in its interface. Taking
the first face in the collection measures Japanese almost 18 percent too wide,
so faces are resolved by name, not by index.
"""
import functools
import os

import uharfbuzz as hb
from fontTools.ttLib import TTCollection, TTFont

FONT_DIR = "C:/Windows/Fonts"
DEFAULT_PX_PER_EM = 12.0  # Segoe UI 9 pt at 96 DPI, the Windows UI default

FALLBACK_FACE = ("segoeui.ttf", "Segoe UI")

# The per-script UI faces Windows ships, keyed by language subtag.
LANG_FACE = {
    "ja": ("YuGothM.ttc", "Yu Gothic UI"),
    "ko": ("malgun.ttf", "Malgun Gothic"),
    "th": ("LeelawUI.ttf", "Leelawadee UI"),
    "lo": ("LeelawUI.ttf", "Leelawadee UI"),
    "am": ("ebrima.ttf", "Ebrima"),
    "ti": ("ebrima.ttf", "Ebrima"),
    "chr": ("gadugi.ttf", "Gadugi"),
    "iu": ("gadugi.ttf", "Gadugi"),
}
for _t in ("hi", "bn", "gu", "kn", "ml", "mr", "or", "pa", "ta", "te", "as", "ne", "si"):
    LANG_FACE[_t] = ("Nirmala.ttc", "Nirmala UI")

REGION_FACE = {
    "zh-cn": ("msyh.ttc", "Microsoft YaHei UI"),
    "zh-sg": ("msyh.ttc", "Microsoft YaHei UI"),
    "zh-tw": ("msjh.ttc", "Microsoft JhengHei UI"),
    "zh-hk": ("msjh.ttc", "Microsoft JhengHei UI"),
    "zh-mo": ("msjh.ttc", "Microsoft JhengHei UI"),
}


@functools.lru_cache(maxsize=None)
def resolve_index(filename, face_name):
    """Index of face_name inside a font file, or 0 when it is not a collection."""
    path = os.path.join(FONT_DIR, filename)
    if not os.path.exists(path):
        return None
    if not filename.lower().endswith(".ttc"):
        return 0
    try:
        collection = TTCollection(path)
    except Exception:
        return 0
    exact = None
    for i, font in enumerate(collection.fonts):
        name = font["name"].getDebugName(1) or ""
        if name == face_name:
            exact = i
            break
    collection.close()
    return 0 if exact is None else exact


@functools.lru_cache(maxsize=None)
def _font_for(filename, face_name):
    """Load a face and return (font, upem), or None when it is not installed."""
    path = os.path.join(FONT_DIR, filename)
    index = resolve_index(filename, face_name)
    if index is None:
        return None
    with open(path, "rb") as fh:
        face = hb.Face(fh.read(), index)
    font = hb.Font(face)
    font.scale = (face.upem, face.upem)
    return font, face.upem


def face_for_language(lang):
    """The (file, face name) Windows uses in its interface for a language tag."""
    lang = lang.lower()
    if lang in REGION_FACE:
        return REGION_FACE[lang]
    return LANG_FACE.get(lang.split("-")[0], FALLBACK_FACE)


@functools.lru_cache(maxsize=1 << 20)
def _has_glyph(face, cp):
    got = _font_for(*face)
    return bool(got[0].get_nominal_glyph(cp)) if got else False


def coverage(text, face):
    """Fraction of the non-space codepoints in text that the face can render."""
    wanted = {ord(c) for c in text if ord(c) > 0x20}
    if not wanted:
        return 1.0
    return sum(_has_glyph(face, cp) for cp in wanted) / len(wanted)


def width_px(text, face, px_per_em=DEFAULT_PX_PER_EM):
    """Shaped advance width of text in pixels, or None if the face is missing."""
    got = _font_for(*face)
    if got is None:
        return None
    font, upem = got
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf)
    return sum(p.x_advance for p in buf.glyph_positions) * px_per_em / upem
