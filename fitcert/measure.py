"""Turn the aligned corpus into a table of measured pixel widths."""
import csv
import os

from . import shape
from .corpus import build

MIN_COVERAGE = 0.999  # drop a language on a string when the UI face cannot render it


def measure(records, px_per_em=shape.DEFAULT_PX_PER_EM, verbose=True):
    """Pair every localized string with the English string it was translated from.

    Returns a list of rows with the English reference width and the localized
    width, both in pixels, plus the raw character counts the industry rules use.
    """
    by_key = {}
    for rec in records:
        by_key.setdefault((rec["component"], rec["sid"]), {})[rec["lang"]] = rec["text"]

    rows = []
    dropped = 0
    for (component, sid), texts in by_key.items():
        en = texts.get("en-us")
        if not en or not en.strip():
            continue
        en_face = shape.face_for_language("en-us")
        if shape.coverage(en, en_face) < MIN_COVERAGE:
            continue
        en_w = shape.width_px(en, en_face, px_per_em)
        if not en_w or en_w <= 0:
            continue
        for lang, text in texts.items():
            if lang == "en-us" or not text.strip():
                continue
            face = shape.face_for_language(lang)
            if shape.coverage(text, face) < MIN_COVERAGE:
                dropped += 1
                continue
            w = shape.width_px(text, face, px_per_em)
            if w is None or w <= 0:
                dropped += 1
                continue
            rows.append({
                "component": component,
                "sid": sid,
                "lang": lang,
                "face": face[1],
                "en_chars": len(en),
                "en_width_px": round(en_w, 4),
                "loc_chars": len(text),
                "loc_width_px": round(w, 4),
            })
    if verbose:
        print("  measured %d (string, language) pairs, dropped %d for face coverage"
              % (len(rows), dropped), flush=True)
    return rows


FIELDS = ["component", "sid", "lang", "face", "en_chars", "en_width_px", "loc_chars", "loc_width_px"]


def write_csv(rows, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = []
        for r in csv.DictReader(fh):
            r["sid"] = int(r["sid"])
            r["en_chars"] = int(r["en_chars"])
            r["loc_chars"] = int(r["loc_chars"])
            r["en_width_px"] = float(r["en_width_px"])
            r["loc_width_px"] = float(r["loc_width_px"])
            rows.append(r)
        return rows


def build_and_measure(cache_path=".cache/widths.csv", rebuild=False, max_components=None,
                      verbose=True):
    if os.path.exists(cache_path) and not rebuild:
        if verbose:
            print("reading cached measurements from %s" % cache_path, flush=True)
        return read_csv(cache_path)
    if verbose:
        print("scanning the Windows component store for parallel resource sets", flush=True)
    records = build(max_components=max_components, verbose=verbose)
    if verbose:
        print("  %d raw (component, id, language) records" % len(records), flush=True)
    rows = measure(records, verbose=verbose)
    write_csv(rows, cache_path)
    return rows
