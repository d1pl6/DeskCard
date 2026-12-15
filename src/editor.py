"""Headless deck editing model.

The editor works on the raw JSON tree so invalid cards stay visible and can be
repaired; ``load_config`` deliberately skips them. Every mutation is in memory
until :meth:`DeckEditor.save`. Saving validates, writes a ``.bak`` copy of the
previous file, then replaces the deck atomically.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    from .config.loader import _GRADES, _strip_comments
    from .config.validation import Problem, ValidationResult, validate_tree
    from .errors import EditorConflict, EditorError
except ImportError:  # started as a script with src/ on sys.path
    from config.loader import _GRADES, _strip_comments
    from config.validation import Problem, ValidationResult, validate_tree
    from errors import EditorConflict, EditorError

__all__ = [
    "COLUMNS", "COLUMN_KEYS", "COLUMN_LABELS", "DEFAULT_HIDDEN_COLUMNS",
    "DEFAULT_VISIBLE_COLUMNS", "CATEGORY_META", "PROGRESS_FIELDS",
    "CardEntry", "Column", "DeckEditor", "create_deck",
    "resolve_hidden_columns", "store_hidden_columns",
]

CATEGORY_META = ("enabled", "$version")
PROGRESS_FIELDS = ("last-reviewed", *_GRADES, "score", "normal", "reverse")
EDITOR_COLUMN_LAYOUTS = ("global", "per_deck")
PER_DECK_LAYOUT_LIMIT = 50


@dataclass(frozen=True)
class Column:
    """One table column: model key, heading, width and default visibility."""

    key: str
    label: str
    width: int = 120
    visible: bool = True


COLUMNS = (
    Column("category", "Category", 140),
    Column("id", "ID", 80),
    Column("front.text", "Front", 220),
    Column("back.text", "Back", 220),
    Column("front.sub", "Front sub", 140, False),
    Column("back.sub", "Back sub", 140, False),
    Column("front.audio", "Front audio", 150, False),
    Column("back.audio", "Back audio", 150, False),
    Column("front.image", "Front image", 150, False),
    Column("back.image", "Back image", 150, False),
    Column("last-reviewed", "Last reviewed", 150, False),
    Column("easy", "Easy", 60, False),
    Column("light", "Light", 60, False),
    Column("medium", "Medium", 70, False),
    Column("hard", "Hard", 60, False),
    Column("impossible", "Impossible", 80, False),
    Column("score", "Score", 60, False),
    Column("normal", "Normal", 70, False),
    Column("reverse", "Reverse", 70, False),
)
COLUMN_KEYS = tuple(column.key for column in COLUMNS)
COLUMN_LABELS = {column.key: column.label for column in COLUMNS}
DEFAULT_VISIBLE_COLUMNS = tuple(
    column.key for column in COLUMNS if column.visible
)
DEFAULT_HIDDEN_COLUMNS = tuple(
    column.key for column in COLUMNS if not column.visible
)


def normalize_hidden_columns(hidden: Any) -> tuple[str, ...]:
    """Keep known column ids in table order; unknown values are dropped."""
    if not isinstance(hidden, (list, tuple)):
        return DEFAULT_HIDDEN_COLUMNS
    chosen = {
        key for key in hidden
        if isinstance(key, str) and key in COLUMN_KEYS
    }
    normalized = tuple(key for key in COLUMN_KEYS if key in chosen)
    if len(normalized) == len(COLUMN_KEYS):
        return DEFAULT_HIDDEN_COLUMNS
    return normalized


def deck_key(path: str | Path) -> str:
    try:
        return str(Path(path).expanduser().resolve())
    except (OSError, RuntimeError, ValueError):
        return os.path.abspath(os.path.expanduser(str(path)))


def resolve_hidden_columns(preferences: dict[str, Any],
                           deck_path: str | Path) -> tuple[str, ...]:
    """Return the hidden columns for a deck under the saved layout mode."""
    mode = preferences.get("editor_column_layout", "global")
    if mode == "per_deck":
        layouts = preferences.get("editor_deck_columns")
        if isinstance(layouts, dict):
            stored = layouts.get(deck_key(deck_path))
            if isinstance(stored, list):
                return normalize_hidden_columns(stored)
    return normalize_hidden_columns(
        preferences.get("editor_hidden_columns", DEFAULT_HIDDEN_COLUMNS)
    )


def store_hidden_columns(preferences: dict[str, Any], deck_path: str | Path,
                         hidden: Any) -> bool:
    """Save the column choice in the active layout; return True if it changed."""
    normalized = list(normalize_hidden_columns(hidden))
    mode = preferences.get("editor_column_layout", "global")
    if mode == "per_deck":
        layouts = preferences.get("editor_deck_columns")
        if not isinstance(layouts, dict):
            layouts = {}
            preferences["editor_deck_columns"] = layouts
        key = deck_key(deck_path)
        before = layouts.get(key)
        if before != normalized:
            layouts.pop(key, None)
            layouts[key] = normalized
            while len(layouts) > PER_DECK_LAYOUT_LIMIT:
                layouts.pop(next(iter(layouts)))
        return before != normalized
    before = preferences.get("editor_hidden_columns")
    if before != normalized:
        preferences["editor_hidden_columns"] = normalized
    return before != normalized


@dataclass
class CardEntry:
    """One card key inside a category, including structurally broken entries."""

    category: str
    key: str
    data: Any

    @property
    def is_object(self) -> bool:
        return isinstance(self.data, dict)

    def face(self, side: str) -> dict[str, Any]:
        if not isinstance(self.data, dict):
            return {}
        face = self.data.get(side)
        return face if isinstance(face, dict) else {}

    def value(self, column: str) -> str:
        """Plain text for a table cell."""
        if column == "category":
            return self.category
        if column == "id":
            return self.key
        if not isinstance(self.data, dict):
            return ""
        if column in PROGRESS_FIELDS:
            value = self.data.get(column)
            return "" if value is None else str(value)
        side, _, field = column.partition(".")
        if not field:
            return ""
        value = self.face(side).get(field)
        if value is None:
            return ""
        return value if isinstance(value, str) else str(value)


def _canonical(tree: Any) -> str:
    try:
        return json.dumps(tree, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return repr(tree)


def _problem_key(problem: Problem) -> tuple[str, str, str, str]:
    """Identity for "was this problem already here?" comparisons.

    The label/category is left out so moving a card or renaming a category
    keeps its existing damage in the baseline instead of treating the moved
    card as newly broken.
    """
    return (problem.card or "", problem.field, problem.message, problem.severity)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _payload(tree: dict[str, Any]) -> str:
    return json.dumps(tree, indent=2, ensure_ascii=False) + "\n"


def _atomic_write(target: Path, payload: str) -> None:
    temp = None
    try:
        # A unique sibling keeps a stale .tmp file, or two editors saving at
        # once, from clobbering each other before the atomic replace.
        with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", newline="", dir=target.parent,
                prefix=f".{target.name}.", suffix=".tmp",
                delete=False) as handle:
            temp = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        if target.exists():
            try:
                shutil.copymode(target, temp)
            except OSError:
                pass
        os.replace(temp, target)
    except (OSError, UnicodeError, ValueError) as exc:
        if temp is not None:
            try:
                temp.unlink()
            except (OSError, ValueError):
                pass
        raise EditorError(f"cannot write {target}: {exc}") from exc


def create_deck(path: str | Path) -> Path:
    """Create an empty deck file and return its resolved path."""
    try:
        target = Path(path).expanduser()
        if target.is_dir():
            raise EditorError(f"{target} is a folder")
        if target.exists():
            raise EditorError(f"{target} already exists")
        if not target.parent.is_dir():
            raise EditorError(f"folder does not exist: {target.parent}")
        _atomic_write(target, _payload({"$version": 1}))
        return target.resolve()
    except (OSError, UnicodeError, ValueError) as exc:
        raise EditorError(f"cannot use {path}: {exc}") from exc


def is_blocking(problem: Problem) -> bool:
    """Whether a problem must be fixed before the deck can be saved.

    Structural damage (a card the loader would skip, duplicate ids, wrong
    object shapes, non-string text) blocks. Missing media files, empty text,
    bad counters and bad timestamps are warnings the author can save past.
    """
    if not problem.is_error:
        return False
    field = problem.field
    if not field:
        return True
    if field in PROGRESS_FIELDS:
        return False
    side, _, name = field.partition("/")
    if not name:
        return True
    if name in ("audio", "image"):
        return "must be a string" in problem.message
    if name in ("text", "sub"):
        return "empty string" not in problem.message
    return True


class DeckEditor:
    """Editable working copy of one deck file."""

    def __init__(self, path: str | Path, *, tree: dict[str, Any] | None = None,
                 is_new: bool = False) -> None:
        try:
            self.path = Path(path).expanduser().resolve()
        except (OSError, ValueError) as exc:
            raise EditorError(f"cannot use {path}: {exc}") from exc
        self.is_new = is_new
        self.comments_removed = False
        self._initial_text: str | None = None
        self._disk_digest: str | None = None

        if tree is None:
            try:
                text = self.path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError, ValueError) as exc:
                raise EditorError(f"cannot read {self.path}: {exc}") from exc
            self._initial_text = text
            self._disk_digest = _digest(text)
            self.comments_removed = _strip_comments(text) != text
            try:
                tree = json.loads(_strip_comments(text))
            except json.JSONDecodeError as exc:
                raise EditorError(f"{self.path}: invalid JSON: {exc}") from exc
        else:
            self._initial_text = None
            if self.path.is_file():
                try:
                    self._initial_text = self.path.read_text(encoding="utf-8-sig")
                    self._disk_digest = _digest(self._initial_text)
                except (OSError, UnicodeError, ValueError):
                    pass
        if not isinstance(tree, dict):
            raise EditorError(
                f"{self.path}: top level must be an object, "
                f"got {type(tree).__name__}"
            )
        self.tree: dict[str, Any] = tree
        self._baseline = _canonical(self.tree)
        # Broken cards that were already in the file do not block saving:
        # the editor is not the place to force unrelated repairs. Counts keep
        # one existing problem from excusing a second copy of the same damage.
        self._baseline_blocking = Counter(
            _problem_key(problem)
            for problem in self.validate()
            if is_blocking(problem)
        )

    # -- state ---------------------------------------------------------------

    @property
    def dirty(self) -> bool:
        return _canonical(self.tree) != self._baseline

    @property
    def has_comments(self) -> bool:
        return self.comments_removed

    def validate(self) -> list[Problem]:
        return validate_tree(self.tree, self.path.parent).problems

    def blocking_problems(self, problems: list[Problem] | None = None) -> list[Problem]:
        return [
            problem for problem in (self.validate() if problems is None else problems)
            if is_blocking(problem)
        ]

    def _split_blocking(
        self, problems: list[Problem] | None = None
    ) -> tuple[list[Problem], list[Problem]]:
        """Divide blocking problems into (already present, newly introduced)."""
        remaining = Counter(self._baseline_blocking)
        existing: list[Problem] = []
        new: list[Problem] = []
        for problem in self.blocking_problems(problems):
            key = _problem_key(problem)
            if remaining[key]:
                remaining[key] -= 1
                existing.append(problem)
            else:
                new.append(problem)
        return existing, new

    def new_blocking_problems(
        self, problems: list[Problem] | None = None
    ) -> list[Problem]:
        """Blocking problems that were not already in the file when it opened."""
        return self._split_blocking(problems)[1]

    def existing_blocking_problems(
        self, problems: list[Problem] | None = None
    ) -> list[Problem]:
        return self._split_blocking(problems)[0]

    def warnings(self, problems: list[Problem] | None = None) -> list[Problem]:
        problems = self.validate() if problems is None else problems
        return [problem for problem in problems if not is_blocking(problem)]

    # -- categories ----------------------------------------------------------

    def categories(self) -> list[str]:
        return [name for name in self.tree if name != "$version"]

    def category_is_object(self, name: str) -> bool:
        return isinstance(self.tree.get(name), dict)

    def category_data(self, name: str) -> dict[str, Any]:
        data = self.tree.get(name)
        if not isinstance(data, dict):
            raise EditorError(f"category {name!r} is not an object")
        return data

    def category_enabled(self, name: str) -> bool:
        data = self.tree.get(name)
        if not isinstance(data, dict):
            return False
        enabled = data.get("enabled", True)
        return enabled if isinstance(enabled, bool) else True

    def set_category_enabled(self, name: str, enabled: bool) -> None:
        self.category_data(name)["enabled"] = bool(enabled)

    def category_card_count(self, name: str) -> int:
        data = self.tree.get(name)
        if not isinstance(data, dict):
            return 0
        return sum(1 for key in data if key not in CATEGORY_META)

    def _check_category_name(self, name: str) -> str:
        name = name.strip()
        if not name:
            raise EditorError("Category name cannot be empty")
        if name == "$version":
            raise EditorError("'$version' is reserved for the deck format")
        if name in self.tree:
            raise EditorError(f"Category {name!r} already exists")
        return name

    def add_category(self, name: str) -> str:
        name = self._check_category_name(name)
        self.tree[name] = {"enabled": True}
        return name

    def rename_category(self, old: str, new: str) -> str:
        if old not in self.tree or old == "$version":
            raise EditorError(f"Category {old!r} does not exist")
        if new.strip() == old:
            return old
        new = self._check_category_name(new)
        items = [
            (new if key == old else key, value)
            for key, value in self.tree.items()
        ]
        self.tree.clear()
        self.tree.update(items)
        return new

    def move_all_cards(self, source: str, destination: str) -> int:
        if source == destination:
            raise EditorError("Choose a different destination category")
        src = self.category_data(source)
        dst = self.category_data(destination)
        cards = [key for key in src if key not in CATEGORY_META]
        collisions = [key for key in cards if key in dst]
        if collisions:
            shown = ", ".join(repr(key) for key in collisions[:5])
            raise EditorError(
                f"Cannot move: card id(s) already exist in {destination!r}: {shown}"
            )
        for key in cards:
            dst[key] = src.pop(key)
        return len(cards)

    def delete_category(self, name: str, move_to: str | None = None) -> int:
        if name not in self.tree or name == "$version":
            raise EditorError(f"Category {name!r} does not exist")
        moved = 0
        if move_to:
            moved = self.move_all_cards(name, move_to)
        del self.tree[name]
        return moved

    # -- cards ---------------------------------------------------------------

    def card_entries(self, category: str | None = None) -> list[CardEntry]:
        names = [category] if category is not None else self.categories()
        entries: list[CardEntry] = []
        for name in names:
            data = self.tree.get(name)
            if not isinstance(data, dict):
                continue
            for key, value in data.items():
                if key not in CATEGORY_META:
                    entries.append(CardEntry(name, key, value))
        return entries

    def all_card_ids(self) -> set[str]:
        return {entry.key for entry in self.card_entries()}

    def find_card(self, card_id: str) -> CardEntry | None:
        for entry in self.card_entries():
            if entry.key == card_id:
                return entry
        return None

    def find_card_in(self, category: str, card_id: str) -> CardEntry | None:
        """Return one card by category and id, so duplicate ids stay apart."""
        data = self.tree.get(category)
        if not isinstance(data, dict) or card_id not in data:
            return None
        return CardEntry(category, card_id, data[card_id])

    def next_card_id(self) -> str:
        used = self.all_card_ids()
        number = 1
        while str(number) in used:
            number += 1
        return str(number)

    def _require_card(self, category: str, key: str) -> dict[str, Any]:
        data = self.category_data(category)
        if key in CATEGORY_META or key not in data:
            raise EditorError(f"Card {category}/{key} does not exist")
        card = data[key]
        if not isinstance(card, dict):
            raise EditorError(f"Card {category}/{key} is not an object")
        return card

    def _check_card_key(self, key: str) -> str:
        key = str(key).strip()
        if not key:
            raise EditorError("Card id cannot be empty")
        if key in CATEGORY_META:
            raise EditorError(f"{key!r} is reserved for the deck format")
        for entry in self.card_entries():
            if entry.key == key:
                raise EditorError(
                    f"Card id {key!r} already exists in {entry.category!r}"
                )
        return key

    def add_card(self, category: str, key: str | None = None,
                 data: dict[str, Any] | None = None) -> str:
        target = self.category_data(category)
        key = self._check_card_key(self.next_card_id() if key is None else key)
        target[key] = data if isinstance(data, dict) else {"front": {}, "back": {}}
        return key

    def delete_card(self, category: str, key: str) -> None:
        data = self.category_data(category)
        if key in CATEGORY_META or key not in data:
            raise EditorError(f"Card {category}/{key} does not exist")
        del data[key]

    def move_card(self, category: str, key: str, destination: str) -> None:
        if category == destination:
            return
        data = self.category_data(category)
        target = self.category_data(destination)
        if key in CATEGORY_META or key not in data:
            raise EditorError(f"Card {category}/{key} does not exist")
        if key in target:
            raise EditorError(
                f"Card id {key!r} already exists in {destination!r}"
            )
        target[key] = data.pop(key)

    def duplicate_card(self, category: str, key: str,
                       new_key: str | None = None) -> str:
        data = self.category_data(category)
        if key in CATEGORY_META or key not in data:
            raise EditorError(f"Card {category}/{key} does not exist")
        source = data[key]
        if not isinstance(source, dict):
            raise EditorError(f"Card {category}/{key} is not an object")
        new_key = self._check_card_key(
            self.next_card_id() if new_key is None else new_key
        )
        copy = json.loads(json.dumps(source))
        for field in PROGRESS_FIELDS:
            copy.pop(field, None)
        items = list(data.items())
        data.clear()
        for item_key, item_value in items:
            data[item_key] = item_value
            if item_key == key:
                data[new_key] = copy
        return new_key

    def rename_card(self, category: str, key: str, new_key: str) -> str:
        data = self.category_data(category)
        if key in CATEGORY_META or key not in data:
            raise EditorError(f"Card {category}/{key} does not exist")
        if str(new_key).strip() == key:
            return key
        new_key = self._check_card_key(new_key)
        items = []
        for item_key, item_value in data.items():
            if item_key == key:
                items.append((new_key, item_value))
            else:
                items.append((item_key, item_value))
        data.clear()
        data.update(items)
        return new_key

    def face_field(self, category: str, key: str, side: str, field: str) -> str:
        card = self._require_card(category, key)
        face = card.get(side)
        if not isinstance(face, dict):
            return ""
        value = face.get(field)
        return value if isinstance(value, str) else ""

    def set_face_field(self, category: str, key: str, side: str,
                       field: str, value: str | None) -> None:
        if side not in ("front", "back"):
            raise EditorError(f"Unknown card side: {side}")
        if field not in ("text", "sub", "audio", "image"):
            raise EditorError(f"Unknown face field: {field}")
        card = self._require_card(category, key)
        face = card.get(side)
        if not isinstance(face, dict):
            face = {}
            card[side] = face
        value = "" if value is None else str(value)
        if value:
            face[field] = value
        else:
            face.pop(field, None)

    def reset_progress(self, category: str, key: str) -> None:
        card = self._require_card(category, key)
        for field in PROGRESS_FIELDS:
            card.pop(field, None)

    # -- saving --------------------------------------------------------------

    def save(self, *, force: bool = False) -> ValidationResult:
        """Validate, back up, and replace the deck atomically."""
        result = validate_tree(self.tree, self.path.parent)
        blocking = self.new_blocking_problems(result.problems)
        if blocking:
            first = blocking[0]
            where = f" ({first.label})" if first.label else ""
            more = f" and {len(blocking) - 1} more" if len(blocking) > 1 else ""
            raise EditorError(
                f"Fix blocking problems before saving{where}: {first.message}{more}"
            )

        if self._disk_digest is not None and self.path.is_file() and not force:
            try:
                current = self.path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError, ValueError):
                current = None
            if current is not None and _digest(current) != self._disk_digest:
                raise EditorConflict(
                    f"{self.path} changed on disk after it was opened"
                )

        try:
            payload = _payload(self.tree)
        except (TypeError, ValueError, UnicodeError) as exc:
            raise EditorError(f"cannot encode {self.path}: {exc}") from exc
        if self.path.is_file():
            backup = self.path.with_name(self.path.name + ".bak")
            try:
                shutil.copy2(self.path, backup)
            except (OSError, UnicodeError) as exc:
                raise EditorError(f"cannot create backup {backup}: {exc}") from exc

        _atomic_write(self.path, payload)
        self._disk_digest = _digest(payload)
        self._baseline = _canonical(self.tree)
        self._baseline_blocking = Counter(
            _problem_key(problem)
            for problem in result.problems
            if is_blocking(problem)
        )
        self.is_new = False
        return result

    def discard_new_file(self) -> bool:
        """Delete the empty deck this session created, if it is still untouched."""
        if not self.is_new or self._initial_text is None:
            return False
        try:
            current = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError, ValueError):
            return False
        if current != self._initial_text:
            return False
        try:
            self.path.unlink()
        except OSError:
            return False
        return True
