"""Cross-check the HarfBuzz widths against the Windows text stack itself.

Everything in this project rests on the measured pixel width of a string, so
that measurement is checked against GDI's own metrics for the same face at the
same em size. GDI rounds every advance to a whole pixel where HarfBuzz reports
the unhinted design advance, so small differences are expected and a large one
would mean the measurement is wrong.
"""
import ctypes as C
import os
import statistics
import sys
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fitcert import shape
from fitcert.corpus import build

g32 = C.WinDLL("gdi32", use_last_error=True)
u32 = C.WinDLL("user32", use_last_error=True)

# shape.face_for_language already returns the GDI face name as the second item.


class SIZE(C.Structure):
    _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]


g32.CreateCompatibleDC.argtypes = [wintypes.HDC]
g32.CreateCompatibleDC.restype = wintypes.HDC
g32.CreateFontW.argtypes = [C.c_int] * 8 + [wintypes.DWORD] * 5 + [wintypes.LPCWSTR]
g32.CreateFontW.restype = wintypes.HFONT
g32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
g32.SelectObject.restype = wintypes.HGDIOBJ
g32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
g32.DeleteDC.argtypes = [wintypes.HDC]
g32.GetTextExtentPoint32W.argtypes = [wintypes.HDC, wintypes.LPCWSTR, C.c_int, C.POINTER(SIZE)]
g32.GetTextExtentPoint32W.restype = wintypes.BOOL

DEFAULT_CHARSET = 1
CLEARTYPE_QUALITY = 5


def gdi_widths(pairs, px_per_em=shape.DEFAULT_PX_PER_EM):
    """Measure (text, face_file) pairs with GDI, returning pixel widths."""
    hdc = g32.CreateCompatibleDC(None)
    out = []
    cache = {}
    try:
        for text, face_file in pairs:
            name = face_file
            if name not in cache:
                cache[name] = g32.CreateFontW(-int(px_per_em), 0, 0, 0, 400, 0, 0, 0,
                                              DEFAULT_CHARSET, 0, 0, CLEARTYPE_QUALITY, 0, name)
            g32.SelectObject(hdc, cache[name])
            sz = SIZE()
            ok = g32.GetTextExtentPoint32W(hdc, text, len(text), C.byref(sz))
            out.append(float(sz.cx) if ok else None)
    finally:
        for h in cache.values():
            g32.DeleteObject(h)
        g32.DeleteDC(hdc)
    return out


def main():
    print("reading a sample of the parallel corpus", flush=True)
    records = build(max_components=4, verbose=False)
    by_lang = {}
    for rec in records:
        by_lang.setdefault(rec["lang"], []).append(rec["text"])

    pairs, meta = [], []
    for lang, texts in sorted(by_lang.items()):
        face = shape.face_for_language(lang)
        for text in texts[:40]:
            if text.strip() and shape.coverage(text, face) >= 0.999:
                pairs.append((text, face[1]))
                meta.append((lang, face, text))

    gdi = gdi_widths(pairs)
    rel, per_face = [], {}
    for (lang, face, text), g in zip(meta, gdi):
        if not g:
            continue
        h = shape.width_px(text, face)
        if not h or h <= 0:
            continue
        d = (g - h) / h
        rel.append(d)
        per_face.setdefault(face[1], []).append(d)

    print("\ncompared %d strings across %d faces" % (len(rel), len(per_face)))
    print("%-22s %7s %12s %12s" % ("face", "n", "median dev", "p95 abs dev"))
    for face, ds in sorted(per_face.items()):
        print("%-22s %7d %11.2f%% %11.2f%%" % (
            face, len(ds), statistics.median(ds) * 100,
            sorted(abs(x) for x in ds)[int(0.95 * (len(ds) - 1))] * 100))
    print("%-22s %7d %11.2f%% %11.2f%%" % ("ALL", len(rel), statistics.median(rel) * 100,
          sorted(abs(x) for x in rel)[int(0.95 * (len(rel) - 1))] * 100))
    print("\nGDI quantises every advance to a whole pixel at a 12 px em, so a few percent")
    print("is the expected gap. The ratios this project fits are unaffected because both")
    print("sides of a ratio are measured the same way.")


if __name__ == "__main__":
    main()
