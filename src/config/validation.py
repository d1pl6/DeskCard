"""Strict, side-effect-free checks for deck JSON.

The loader deliberately repairs what it can and keeps going; this module
reports the same problems without touching the tree, so the editor can block a
save and the CLI can list what an author should fix. Structure is always
checked; ``check`` selects which face fields are verified.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    from .loader import _GRADES, _parse_timestamp, _strip_comments
except ImportError:  # started as a script with src/ on sys.path
    from config.loader import _GRADES, _parse_timestamp, _strip_comments

VALIDATION_SCOPES = ("all", "text", "sub", "audio", "image", "other")

_MEMOS = ("$version",)
_METAS = ("enabled", "$version")
_FACE_FIELDS = ("text", "sub", "audio", "image")
_OTHER_FIELDS = (*_GRADES, "normal", "reverse")
_MEDIA_FILE_FIELDS = ("audio", "image")
# Ranges: score 0 to 100, counters cannot go below 0.
_SCORE_RANGE = range(0, 101)

_CHECKS = {
    "all": _FACE_FIELDS,
    "text": ("text",),
    "sub": ("sub",),
    "audio": ("audio",),
    "image": ("image",),
    "other": (),
}


@dataclass(frozen=True)
class Problem:
    """One validation finding, located for display and for click-to-jump."""

    severity: str  # "error" or "warning"
    label: str  # "category/card[/face][/field]"
    message: str
    category: str | None = None
    card: str | None = None
    field: str = ""  # "front/text", "score", ...; empty for structural problems

    @property
    def is_error(self) -> bool:
        return self.severity == "error"


@dataclass
class ValidationResult:
    """Problems plus the counts shown in the CLI and editor summaries."""

    problems: list[Problem] = field(default_factory=list)
    cards: int = 0
    categories: int = 0
    disabled: tuple[str, ...] = ()

    @property
    def errors(self) -> int:
        return sum(1 for problem in self.problems if problem.is_error)

    @property
    def warnings(self) -> int:
        return len(self.problems) - self.errors


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _opt_str(value: Any) -> str | None:
    """Same view as the loader: an empty string is absent."""
    return value if isinstance(value, str) and value else None


def _type_name(value: Any) -> str:
    """JSON-ish type names so reports read like the deck, not CPython."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def _missing_media(face: dict[str, Any]) -> bool:
    """True when the face holds no text, audio, image at all."""
    return all(_opt_str(face.get(field)) is None for field in ("text", "audio", "image"))


def _err(label: str, message: str, category: str | None = None,
         card: str | None = None, field: str = "") -> Problem:
    return Problem("error", label, message, category, card, field)


def _warn(label: str, message: str, category: str | None = None,
          card: str | None = None, field: str = "") -> Problem:
    return Problem("warning", label, message, category, card, field)


def validate_tree(
    tree: Any,
    media_base: str | Path,
    check: str = "all",
) -> ValidationResult:
    """Check an in-memory deck tree without modifying it.

    ``media_base`` is the directory media paths are relative to (normally the
    deck file's parent). ``check`` must be one of :data:`VALIDATION_SCOPES`.
    """
    if check not in _CHECKS:
        raise ValueError(f"unknown validation scope: {check}")
    if not isinstance(tree, dict):
        return ValidationResult([
            _err("", f"top level must be an object, got {_type_name(tree)}")
        ])

    base = Path(media_base)
    problems: list[Problem] = []
    cards = 0
    categories = 0
    disabled: list[str] = []
    seen_ids: set[str] = set()

    for name, category in tree.items():
        if name in _MEMOS:
            if not _is_int(category):
                problems.append(_err(
                    name, f"$version must be an integer, got {_type_name(category)}"
                ))
            continue
        if not isinstance(category, dict):
            problems.append(_err(
                name, "category is not an object, the app skips it"
            ))
            continue
        categories += 1
        enabled = category.get("enabled", True)
        if not isinstance(enabled, bool):
            problems.append(_err(
                name, f"enabled must be true/false, got {_type_name(enabled)}",
                category=name,
            ))
        elif not enabled:
            disabled.append(name)
        version = category.get("$version")
        if version is not None and not _is_int(version):
            problems.append(_err(
                name, f"$version must be an integer, got {_type_name(version)}",
                category=name,
            ))
        for card_key, card_data in category.items():
            if card_key in _METAS:
                continue
            label = f"{name}/{card_key}"
            if not isinstance(card_data, dict):
                problems.append(_err(
                    label, "card is not an object, the app would skip it",
                    category=name, card=card_key,
                ))
                continue
            cards += 1
            if card_key in seen_ids:
                problems.append(_err(
                    label, "duplicate card id, the app keeps only the first one",
                    category=name, card=card_key,
                ))
            seen_ids.add(card_key)
            _check_card(label, name, card_key, card_data, check, problems, base)

    return ValidationResult(problems, cards, categories, tuple(disabled))


def validate_text(
    text: str,
    media_base: str | Path,
    check: str = "all",
) -> ValidationResult:
    """Parse deck JSON (with ``#`` comments) and validate the tree."""
    try:
        tree = json.loads(_strip_comments(text))
    except json.JSONDecodeError as exc:
        return ValidationResult([_err("", f"invalid JSON: {exc}")])
    return validate_tree(tree, media_base, check)


def validate_file(path: str | Path, check: str = "all") -> ValidationResult:
    """Read one deck file and validate it; media paths are deck-relative."""
    try:
        file_path = Path(path)
        text = file_path.read_text(encoding="utf-8-sig")
        media_base = file_path.resolve().parent
    except (OSError, UnicodeError, ValueError) as exc:
        return ValidationResult([_err("", f"cannot read: {exc}")])
    return validate_text(text, media_base, check)


def _check_path(
    label: str,
    value: str,
    media_base: Path,
    problems: list[Problem],
    category: str,
    card: str,
    field: str,
) -> None:
    """Media strings must name an existing regular file (not a folder)."""
    target = media_base / value  # absolute values replace the base as usual
    try:
        exists = target.exists()
        is_file = target.is_file() if exists else False
    except (OSError, UnicodeError, ValueError):
        problems.append(_warn(
            label, f"invalid path: {value}", category=category, card=card,
            field=field,
        ))
        return
    if not exists:
        problems.append(_warn(
            label, f"no such file: {value}", category=category, card=card,
            field=field,
        ))
    elif not is_file:
        problems.append(_warn(
            label, f"not a file: {value}", category=category, card=card,
            field=field,
        ))


def _check_card(
    label: str,
    category: str,
    card: str,
    data: dict[str, Any],
    check: str,
    problems: list[Problem],
    media_base: Path,
) -> None:
    """Faces plus, for ``all``/``other``, the card-level fields."""
    face_fields = _CHECKS[check]
    for side in ("front", "back"):
        face = data.get(side)
        prefix = f"{label}/{side}"
        if not isinstance(face, dict):
            if face is None:
                problems.append(_err(
                    label,
                    f"missing {side} block, the app would skip the card",
                    category=category, card=card,
                ))
            else:
                problems.append(_err(
                    label,
                    f"{side} is not an object, the app would skip the card",
                    category=category, card=card,
                ))
            continue
        face_broken = _missing_media(face)
        if face_broken:
            problems.append(_err(
                prefix,
                "has neither text, audio nor image, the app would skip the card",
                category=category, card=card,
            ))
        warned_empty_text = False
        for face_field in face_fields:
            if face_field not in face:
                continue
            value = face[face_field]
            if not isinstance(value, str):
                problems.append(_err(
                    f"{prefix}/{face_field}",
                    f"must be a string, got {_type_name(value)}",
                    category=category, card=card, field=f"{side}/{face_field}",
                ))
            elif value == "":
                if face_field == "text":
                    warned_empty_text = True
                problems.append(_warn(
                    f"{prefix}/{face_field}", "empty string counts as absent",
                    category=category, card=card, field=f"{side}/{face_field}",
                ))
            elif face_field in _MEDIA_FILE_FIELDS:
                _check_path(
                    f"{prefix}/{face_field}", value, media_base, problems,
                    category, card, f"{side}/{face_field}",
                )
            elif face_field == "text" and value.replace("\u00a0", "x").strip() == "":
                problems.append(_warn(
                    f"{prefix}/text",
                    "only spaces; use a no-break space if this blank is intentional",
                    category=category, card=card, field=f"{side}/text",
                ))
        if (
            not face_broken
            and "text" in face_fields
            and _opt_str(face.get("text")) is None
            and not warned_empty_text
        ):
            if side == "back":
                problems.append(_warn(
                    prefix,
                    "no text; the answer cannot be shown in v1 exercises",
                    category=category, card=card, field=f"{side}/text",
                ))
            else:
                problems.append(_warn(
                    prefix,
                    "no text; card cannot be used by the text-only exercises",
                    category=category, card=card, field=f"{side}/text",
                ))
    if check in ("all", "other"):
        _check_other(label, category, card, data, problems)


def _check_other(
    label: str,
    category: str,
    card: str,
    data: dict[str, Any],
    problems: list[Problem],
) -> None:
    """last-reviewed, the grade counters, score, and the direction counters."""
    if "last-reviewed" in data:
        raw = data["last-reviewed"]
        if not isinstance(raw, str):
            problems.append(_warn(
                f"{label}/last-reviewed",
                f"must be an ISO 8601 string, got {_type_name(raw)}",
                category=category, card=card, field="last-reviewed",
            ))
        elif _parse_timestamp(raw) is None:
            problems.append(_warn(
                f"{label}/last-reviewed", "not ISO 8601",
                category=category, card=card, field="last-reviewed",
            ))
    for counter in _OTHER_FIELDS:
        if counter not in data:
            continue
        value = data[counter]
        if not _is_int(value):
            problems.append(_warn(
                f"{label}/{counter}",
                f"must be an integer, got {_type_name(value)}",
                category=category, card=card, field=counter,
            ))
        elif value < 0:
            problems.append(_warn(
                f"{label}/{counter}", f"must be >= 0, got {value}",
                category=category, card=card, field=counter,
            ))
    if "score" in data:
        value = data["score"]
        if not _is_int(value):
            problems.append(_warn(
                f"{label}/score",
                f"must be an integer, got {_type_name(value)}",
                category=category, card=card, field="score",
            ))
        elif value not in _SCORE_RANGE:
            problems.append(_warn(
                f"{label}/score", f"must be within 0-100, got {value}",
                category=category, card=card, field="score",
            ))
