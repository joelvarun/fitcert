"""Command line interface: calibrate a reserve, then check strings against it."""
import argparse
import json
import os
import sys

from . import shape
from .evaluate import dedupe, required_scale
from .measure import build_and_measure
from .model import FitCert, width_bucket

DEFAULT_MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "calibration.json")


def cmd_fit(args):
    rows = dedupe(build_and_measure(rebuild=args.rebuild))
    model = FitCert(alpha=1.0 - args.target, group="lang").fit(rows)
    required_scale(model, rows, args.target)
    payload = {
        "model": model.to_dict(),
        "target": args.target,
        "pairs": len(rows),
        "languages": sorted({r["lang"] for r in rows}),
        "px_per_em": shape.DEFAULT_PX_PER_EM,
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    print("calibrated on %d pairs across %d languages at target %.3f"
          % (len(rows), len(payload["languages"]), args.target))
    print("wrote %s" % args.out)


def _load(path):
    if not os.path.exists(path):
        sys.exit("no calibration at %s, run: python -m fitcert fit" % path)
    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)
    return FitCert.from_dict(payload["model"]), payload


def cmd_check(args):
    model, payload = _load(args.model)
    face = shape.face_for_language("en-us")
    en_w = shape.width_px(args.text, face, payload["px_per_em"])
    langs = args.languages or payload["languages"]

    needed = []
    for lang in langs:
        factor = model.factor(lang, en_w)
        needed.append((factor * en_w, lang, factor))
    needed.sort(reverse=True)

    print('english: "%s"' % args.text)
    print("measured width: %.1f px at %.0f px per em (%s)"
          % (en_w, payload["px_per_em"], face[1]))
    print("width bucket: %d, calibration target: %.1f%% per language"
          % (width_bucket(en_w, model.edges), payload["target"] * 100))
    print()
    reserve, worst_lang, worst_factor = needed[0]
    print("reserve %.1f px to hold every one of the %d calibrated languages"
          % (reserve, len(langs)))
    print("  binding language: %s (x%.3f)" % (worst_lang, worst_factor))
    print("\nwidest five:")
    for px, lang, factor in needed[:5]:
        print("  %-8s x%.3f  %7.1f px" % (lang, factor, px))
    print("narrowest five:")
    for px, lang, factor in needed[-5:]:
        print("  %-8s x%.3f  %7.1f px" % (lang, factor, px))

    if args.width is not None:
        over = [(lang, px) for px, lang, _ in needed if px > args.width]
        print()
        if over:
            print("%d of %d languages overflow a %.0f px control:"
                  % (len(over), len(langs), args.width))
            print("  " + ", ".join("%s (%.0f px)" % (l, p) for l, p in over[:12]))
            if len(over) > 12:
                print("  and %d more" % (len(over) - 12))
            sys.exit(1)
        print("fits: all %d languages are within %.0f px" % (len(langs), args.width))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="fitcert", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fit", help="calibrate from the Windows component store")
    f.add_argument("--target", type=float, default=0.99,
                   help="per language coverage to certify (default 0.99)")
    f.add_argument("--out", default=DEFAULT_MODEL)
    f.add_argument("--rebuild", action="store_true")
    f.set_defaults(func=cmd_fit)

    c = sub.add_parser("check", help="check one English UI string")
    c.add_argument("text")
    c.add_argument("--width", type=float, default=None,
                   help="available control width in pixels")
    c.add_argument("--languages", nargs="*", default=None)
    c.add_argument("--model", default=DEFAULT_MODEL)
    c.set_defaults(func=cmd_check)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
