"""Build an aligned multilingual UI string corpus from the Windows component store.

Windows ships every localized resource DLL for a component side by side under
WinSxS. The copies share one resource id space, so reading the RT_STRING table
out of each language gives a parallel corpus of real shipped UI strings keyed by
(component, string id).
"""
import glob
import os
import re
from collections import defaultdict

from .rsrc import read_strings

WINSXS = "C:/Windows/WinSxS"
DIR_RE = re.compile(
    r"^(?P<arch>[a-z0-9]+)_(?P<asm>.+?\.resources)_(?P<key>[0-9a-f]{16})_"
    r"(?P<ver>[0-9]+(?:\.[0-9]+)+)_(?P<lang>[a-z]{2}(?:-[a-z]{2,8})+)_",
    re.IGNORECASE)


def discover_groups(winsxs=WINSXS, min_languages=70, arch="amd64"):
    """Group WinSxS resource directories by (component, version).

    Only groups that ship in at least min_languages languages are returned, so
    every retained component has a wide parallel corpus.
    """
    groups = defaultdict(dict)
    for path in glob.glob(os.path.join(winsxs, "*.resources_*")):
        m = DIR_RE.match(os.path.basename(path))
        if not m or m.group("arch").lower() != arch:
            continue
        groups[(m.group("asm"), m.group("ver"))][m.group("lang").lower()] = path
    return {k: v for k, v in sorted(groups.items()) if len(v) >= min_languages}


def _mui_path(directory):
    files = glob.glob(os.path.join(directory, "*.mui"))
    return files[0] if files else None


def load_group(langs_to_dirs):
    """Read one component group and keep only ids present in every language.

    Returns {string_id: {lang: text}}. Alignment matters: a comparison between
    languages is only meaningful when both sides render the same resource.
    """
    per_lang = {}
    for lang, directory in langs_to_dirs.items():
        path = _mui_path(directory)
        if path is None:
            continue
        try:
            table = read_strings(path)
        except OSError:
            continue
        if table:
            per_lang[lang] = table
    if "en-us" not in per_lang:
        return {}
    shared = set(per_lang["en-us"])
    for table in per_lang.values():
        shared &= set(table)
    return {sid: {lang: table[sid] for lang, table in per_lang.items()} for sid in sorted(shared)}


def build(winsxs=WINSXS, min_languages=70, max_components=None, verbose=True):
    """Return a list of records, one per (component, string id, language)."""
    groups = discover_groups(winsxs, min_languages)
    if max_components is not None:
        groups = dict(list(groups.items())[:max_components])
    records = []
    for (asm, ver), langs in groups.items():
        aligned = load_group(langs)
        if not aligned:
            continue
        component = "%s@%s" % (asm, ver)
        for sid, texts in aligned.items():
            for lang, text in texts.items():
                records.append({"component": component, "sid": sid, "lang": lang, "text": text})
        if verbose:
            print("  %-56s %3d langs  %4d aligned ids" % (asm[:56], len(langs), len(aligned)),
                  flush=True)
    return records
