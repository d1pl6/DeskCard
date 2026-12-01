#!/usr/bin/env python3
"""i18n catalog maintenance: export the template and diff translations.

Run from the repo root with the interpreter directly::

    python tools/i18n_report.py export
    python tools/i18n_report.py diff de
    python tools/i18n_report.py diff de fr --list
    python tools/i18n_report.py diff de --write-missing=missing_de.ini
    python tools/i18n_report.py diff all --strict

``export`` regenerates the template from the code defaults. ``diff`` compares
that template with ``src/config/i18n/<lang>.ini``, the only catalog location the
app reads, and reports rows that are missing or still equal to the English
default.

Rows listed in ``IDENTITY_ROWS`` are counted as translated even when they match
English, because product names and universal labels have no useful translation.
That list is report metadata only.
"""

from __future__ import annotations

import argparse
import io
import sys
from configparser import ConfigParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import i18n  # noqa: E402  (path bootstrap above)

SECTION = i18n.STRING_SECTION
TEMPLATE_NAME = "example.ini"
IDENTITY_ROWS = {
    "app.title",   # product name
    "common.ok",   # universal label
}


def _template_path() -> Path:
    return i18n.I18N_DIR / TEMPLATE_NAME


def _read_rows(path: Path) -> dict[str, str]:
    cfg = i18n._read_config(path)
    return dict(cfg.items(SECTION)) if cfg.has_section(SECTION) else {}


def _config_from_rows(rows: dict[str, str] | list[tuple[str, str]]) -> ConfigParser:
    cfg = i18n._new_parser()
    cfg.add_section(SECTION)
    items = rows.items() if isinstance(rows, dict) else rows
    for key, value in items:
        cfg.set(SECTION, key, value)
    return cfg


def _render(cfg: ConfigParser, header: str = "") -> str:
    buffer = io.StringIO()
    buffer.write(header)
    cfg.write(buffer)
    return buffer.getvalue()


def export() -> Path | None:
    """Regenerate the template from DEFAULT_STRINGS, only when it changed.

    Returns the template path when it was written, ``None`` when it already
    matches.
    """
    header = (
        "; Translation template. Copy it to <lang>.ini in the catalog "
        "directory and translate the values.\n;\n"
        "; Regenerate from the code defaults with the export command.\n;\n"
        "; Values are stored as written; percent signs need no escaping.\n"
    )
    cfg = _config_from_rows(sorted(i18n.DEFAULT_STRINGS.items()))
    path = _template_path()
    if path.is_file() and path.read_text(encoding="utf-8") == _render(cfg, header):
        return None
    i18n._write_config(path, cfg, header)
    return path


def diff(lang: str) -> tuple[int, int, list[str], list[str], list[str]]:
    """Compare the template with one language catalog.

    Returns ``(total, translated, missing, untranslated, identity)``.
    """
    ref = _read_rows(_template_path())
    if not ref:
        sys.exit(f"error: {_template_path()} missing or empty - run 'export' first")
    target = _read_rows(i18n.catalog_file(lang))

    missing: list[str] = []
    untranslated: list[str] = []
    identity: list[str] = []
    translated = 0
    for key in sorted(ref):
        if key not in target:
            missing.append(key)
        elif key in IDENTITY_ROWS:
            identity.append(key)
            translated += 1
        elif target[key] == ref[key]:
            untranslated.append(key)
        else:
            translated += 1
    return len(ref), translated, missing, untranslated, identity


def _print_report(lang: str, total: int, translated: int, missing: list[str],
                  untranslated: list[str], identity: list[str], *,
                  show_list: bool, write_missing: str | None) -> int:
    still = len(missing) + len(untranslated)
    print(f"{lang}: {total} rows, {translated} translated "
          f"({len(identity)} identity), {still} still English "
          f"(missing {len(missing)}, untranslated {len(untranslated)})")
    if show_list:
        for key in sorted(missing + untranslated):
            print(f"  {key}")
    if write_missing:
        rows = {key: _template_rows().get(key, "")
                for key in sorted(missing + untranslated)}
        header = (f"; Missing or untranslated rows for '{lang}'. Paste them "
                  f"into the {lang}.ini catalog\n"
                  f"; in the catalog directory and translate the values.\n")
        i18n._write_config(Path(write_missing), _config_from_rows(rows), header)
        print(f"  skeleton written to {write_missing}")
    return 1 if still else 0


def _template_rows() -> dict[str, str]:
    return _read_rows(_template_path())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def run_export(args: argparse.Namespace) -> int:
        if export():
            print(f"wrote {_template_path()}")
        else:
            print(f"{_template_path()} up to date")
        return 0

    ex = sub.add_parser("export", help="regenerate the translation template")
    ex.set_defaults(func=run_export)

    df = sub.add_parser("diff", help="report missing or untranslated rows")
    df.add_argument("langs", nargs="+", metavar="LANG",
                    help="language code(s), e.g. de ; 'all' checks every catalog")
    df.add_argument("--list", action="store_true", help="print every gap key")
    df.add_argument("--write-missing", metavar="FILE",
                    help="write a paste-ready [strings] skeleton of gap keys")
    df.add_argument("--strict", action="store_true",
                    help="exit 1 while any language has gaps (CI-friendly)")

    def run_diff(args: argparse.Namespace) -> int:
        langs = args.langs
        if "all" in langs:
            langs = [l for l in i18n.available_languages() if l != i18n.DEFAULT_LANGUAGE]
        codes: dict[str, int] = {}
        for raw in sorted(set(langs)):
            lang = i18n._validate_lang(raw)
            if lang == i18n.DEFAULT_LANGUAGE and raw.lower() != lang:
                sys.exit(f"error: invalid language code '{raw}'")
            codes[lang] = _print_report(
                lang, *diff(lang),
                show_list=args.list, write_missing=args.write_missing,
            )
        return 1 if args.strict and any(codes.values()) else 0

    df.set_defaults(func=run_diff)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
