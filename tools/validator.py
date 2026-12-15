#!/usr/bin/env python3
"""Standalone validator for DeskCard deck JSON files.

Usage:
    python3 tools/validator.py [all|text|sub|audio|image|other] FILE...

The check word selects which card fields are verified (default: all):

    all     every face field plus the card-level fields
    text    front.text / back.text
    sub     front.sub / back.sub
    audio   the audio fields
    image   the image fields
    other   card-level fields: last-reviewed, easy, light, medium, hard,
            impossible, score, normal, reverse

Structure is verified whichever check is given, because broken structure
makes the app silently drop cards: the top level must be an object of
categories, each category an object of cards (``enabled`` a boolean,
``$version`` an integer) with no card id reused across categories, each
card an object with front and back object faces, each face carrying at
least one of text, audio, image (a present-but-empty string counts as
absent, i.e. ``{}``). Those produce errors.

Field rules: face fields must be strings; a wrong face-field type is an
error. Counters (easy .. impossible, normal, reverse) must be non-negative
integers; score must be an integer within 0-100; last-reviewed must be ISO
8601. Malformed progress values are warnings because the loader repairs them
and they do not block saving. An audio or image string names a media file:
it should resolve to an existing regular file in the deck file's directory
(where its audio/ or image/ subfolder lives); a missing path, directory, or
invalid path is a warning.

Warnings also include missing text while audio or image covers the face (v1
exercises are text-only and would skip the card), a present-but-empty string,
which counts as absent, and text made only of spaces. Disabled categories are
verified too and named in the summary; audio/image paths are checked relative to
the deck's directory. The exit code is 1 once any file has an error, 0 with
warnings alone.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Bare-script bootstrap: pytest puts src/ on sys.path (pythonpath=src in
# pyproject), but `python3 tools/validator.py` does not, so add src/ first.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

# The rules live with the app so the editor and this tool cannot disagree.
from config.validation import (  # noqa: E402
    VALIDATION_SCOPES, ValidationResult, validate_file,
)

# Deck names can contain lone surrogates from JSON escapes; keep reporting
# instead of crashing while printing them.
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError):
        pass

_USAGE = "usage: python3 tools/validator.py [all|text|sub|audio|image|other] FILE..."


def _report_file(result: ValidationResult, prefix: str) -> tuple[int, int]:
    """Print one file's problems and its summary; return errors, warnings."""
    for problem in result.problems:
        if problem.label:
            print(f"{prefix}: {problem.label}: {problem.severity}: {problem.message}")
        else:
            print(f"{prefix}: {problem.severity}: {problem.message}")
    errors = result.errors
    warnings = result.warnings
    summary = f"{errors} error(s), {warnings} warning(s)"
    if result.cards or result.categories:
        summary += f", {result.cards} cards in {result.categories} categories"
    if result.disabled:
        summary += f"; disabled: {', '.join(result.disabled)}"
    print(f"{prefix}: {summary}")
    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv:
        print(_USAGE, file=sys.stderr)
        return 2
    if "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0
    check = "all"
    files = argv
    if argv[0] in VALIDATION_SCOPES:
        check, files = argv[0], argv[1:]
    if not files:
        print(_USAGE, file=sys.stderr)
        return 2
    total_errors = 0
    total_warnings = 0
    for raw in files:
        path = Path(raw)
        result = validate_file(path, check)
        errors, warnings = _report_file(result, str(path))
        total_errors += errors
        total_warnings += warnings
    state = "FAILED" if total_errors else "OK"
    print(
        f"{state}: {total_errors} error(s), {total_warnings} warning(s) in {len(files)} file(s)"
    )
    return 1 if total_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
