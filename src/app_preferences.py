"""App-level preferences stored as JSON.

These are global UI preferences, not deck data or exercise/session settings.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

try:
    from .i18n import available_languages
    from .editor import (
        DEFAULT_HIDDEN_COLUMNS, EDITOR_COLUMN_LAYOUTS,
        PER_DECK_LAYOUT_LIMIT, normalize_hidden_columns,
    )
except ImportError:  # started as a script from src
    from i18n import available_languages
    from editor import (
        DEFAULT_HIDDEN_COLUMNS, EDITOR_COLUMN_LAYOUTS,
        PER_DECK_LAYOUT_LIMIT, normalize_hidden_columns,
    )

APP_DIR_NAME = "DeskCard"
LEGACY_PREFERENCES_PATH = Path.home() / ".deskcard" / "preferences.json"


def config_directory(platform: str | None = None) -> Path:
    """Return the platform's config directory for DeskCard."""
    system = platform or sys.platform
    if system == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata and Path(appdata).is_absolute():
            return Path(appdata) / APP_DIR_NAME
        return Path.home() / "AppData" / "Roaming" / APP_DIR_NAME
    if system == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg and Path(xdg).is_absolute():
        return Path(xdg) / APP_DIR_NAME
    return Path.home() / ".config" / APP_DIR_NAME


DEFAULT_PREFERENCES_PATH = config_directory() / "preferences.json"
PREFERENCES_PATH = DEFAULT_PREFERENCES_PATH

GRADES = ("impossible", "hard", "medium", "light", "easy")
STATUS_POSITIONS = ("top", "bottom")
IMAGE_DISPLAY_MODES = ("fit", "stretch", "original")
CHOICE_DISTRACTOR_SOURCES = (
    "deck_wide", "score_filter", "current_category", "score_band",
)
KEYBOARD_SHORTCUT_ACTIONS = (
    "reveal", "reveal_alt", "skip", "quit",
    "grade_impossible", "grade_hard", "grade_medium",
    "grade_light", "grade_easy",
    *[f"choice_{index}" for index in range(1, 11)],
    *[f"tab_{index}" for index in range(1, 5)],
    "editor_save", "editor_add_card", "editor_add_category",
    "editor_edit_card", "editor_rename_id", "editor_validate", "editor_find",
)
DEFAULT_KEYBOARD_SHORTCUTS = {
    "reveal": "<Return>",
    "reveal_alt": "<space>",
    "skip": "<Control-Key-s>",
    "quit": "<Escape>",
    "grade_impossible": "<Key-1>",
    "grade_hard": "<Key-2>",
    "grade_medium": "<Key-3>",
    "grade_light": "<Key-4>",
    "grade_easy": "<Key-5>",
    **{f"choice_{index}": f"<Key-{index}>" for index in range(1, 10)},
    "choice_10": "<Key-0>",
    **{f"tab_{index}": f"<Control-Key-{index}>" for index in range(1, 5)},
    "editor_save": "<Control-Key-s>",
    "editor_add_card": "<Control-Key-n>",
    "editor_add_category": "<Control-Shift-Key-n>",
    "editor_edit_card": "<Control-Key-e>",
    "editor_rename_id": "<Control-Key-r>",
    "editor_validate": "<F7>",
    "editor_find": "<Control-Key-f>",
}

DEFAULT_SCORE_DELTAS = {
    "impossible": -5,
    "hard": 0,
    "medium": 2,
    "light": 5,
    "easy": 10,
}

DEFAULT_PREFERENCES: dict[str, Any] = {
    "language": "en",
    "exercise_opacity": 100,
    "show_skip_quit": True,
    "restrict_exercise_close": False,
    "confirm_quit_reset": True,
    "show_time_passed": False,
    "show_cards_in_batch": False,
    "show_session_batches": False,
    "status_position": "top",
    "remember_geometry": False,
    "remember_position": False,
    "exercise_always_on_top": True,
    "auto_load_last_deck": False,
    "auto_load_last_settings": False,
    "last_deck": "",
    "last_settings": "",
    "image_display_mode": "fit",
    "max_image_width": 0,
    "max_image_height": 0,
    "font_scale": 100,
    "enable_debug_log": False,
    "randomize_exercises": True,
    "randomize_prompt_content": True,
    "randomize_answer_content": True,
    "choose_distractor_source": "current_category",
    "count_all_directions": True,
    "count_random_direction": True,
    "default_global_settings": {
        "delay": "1m", "session": "", "batch": "1", "jitter": "0",
    },
    "recent_decks": [],
    "keyboard_shortcuts": dict(DEFAULT_KEYBOARD_SHORTCUTS),
    "score_deltas": dict(DEFAULT_SCORE_DELTAS),
    "windows": {},
    "editor_column_layout": "global",
    "editor_hidden_columns": list(DEFAULT_HIDDEN_COLUMNS),
    "editor_deck_columns": {},
}


def _copy_defaults() -> dict[str, Any]:
    return json.loads(json.dumps(DEFAULT_PREFERENCES))


def debug_log_path() -> Path:
    """Return the log file beside the active preferences file."""
    return PREFERENCES_PATH.parent / "debug.log"


def migrate_legacy_preferences() -> None:
    """Copy an existing home-directory preferences file into the config dir."""
    if PREFERENCES_PATH != DEFAULT_PREFERENCES_PATH:
        return
    if PREFERENCES_PATH.exists() or not LEGACY_PREFERENCES_PATH.is_file():
        return
    try:
        PREFERENCES_PATH.parent.mkdir(parents=True, exist_ok=True)
        PREFERENCES_PATH.write_bytes(LEGACY_PREFERENCES_PATH.read_bytes())
    except OSError:
        return


def load_preferences(path: str | Path | None = None) -> dict[str, Any]:
    """Read preferences, falling back to defaults for missing or bad values."""
    if path is None:
        migrate_legacy_preferences()
    target = Path(path) if path is not None else PREFERENCES_PATH
    result = _copy_defaults()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return result
    if not isinstance(data, dict):
        return result

    opacity = data.get("exercise_opacity", result["exercise_opacity"])
    try:
        result["exercise_opacity"] = min(100, max(10, int(opacity)))
    except (TypeError, ValueError):
        pass
    for key in (
        "show_skip_quit", "restrict_exercise_close", "confirm_quit_reset",
        "show_time_passed", "show_cards_in_batch", "show_session_batches",
        "remember_geometry", "remember_position",
        "exercise_always_on_top", "auto_load_last_deck",
        "auto_load_last_settings", "enable_debug_log",
        "randomize_exercises", "randomize_prompt_content",
        "randomize_answer_content", "count_all_directions",
        "count_random_direction",
    ):
        value = data.get(key)
        if isinstance(value, bool):
            result[key] = value

    if data.get("status_position") in STATUS_POSITIONS:
        result["status_position"] = data["status_position"]
    language = data.get("language")
    if isinstance(language, str) and language.strip().lower() in available_languages():
        result["language"] = language.strip().lower()
    if data.get("choose_distractor_source") in CHOICE_DISTRACTOR_SOURCES:
        result["choose_distractor_source"] = data["choose_distractor_source"]
    shortcuts = data.get("keyboard_shortcuts")
    if isinstance(shortcuts, dict):
        for action in KEYBOARD_SHORTCUT_ACTIONS:
            value = shortcuts.get(action)
            if isinstance(value, str):
                result["keyboard_shortcuts"][action] = value

    for key in ("last_deck", "last_settings"):
        value = data.get(key)
        if isinstance(value, str):
            result[key] = value

    if data.get("image_display_mode") in IMAGE_DISPLAY_MODES:
        result["image_display_mode"] = data["image_display_mode"]

    for key in ("max_image_width", "max_image_height"):
        try:
            result[key] = max(0, min(4096, int(data.get(key, 0))))
        except (TypeError, ValueError):
            pass

    try:
        result["font_scale"] = max(50, min(200, int(data.get("font_scale", 100))))
    except (TypeError, ValueError):
        pass

    defaults = data.get("default_global_settings")
    if isinstance(defaults, dict):
        for key in result["default_global_settings"]:
            value = defaults.get(key)
            if isinstance(value, str):
                result["default_global_settings"][key] = value[:120]

    value = data.get("recent_decks")
    if isinstance(value, list):
        paths = []
        for item in value:
            if isinstance(item, str) and item not in paths:
                paths.append(item)
        result["recent_decks"] = paths[:10]

    deltas = data.get("score_deltas")
    if isinstance(deltas, dict):
        for grade in GRADES:
            if grade in deltas:
                try:
                    result["score_deltas"][grade] = max(
                        -100, min(100, int(deltas[grade]))
                    )
                except (TypeError, ValueError):
                    pass

    if data.get("editor_column_layout") in EDITOR_COLUMN_LAYOUTS:
        result["editor_column_layout"] = data["editor_column_layout"]
    hidden = data.get("editor_hidden_columns")
    if isinstance(hidden, list):
        result["editor_hidden_columns"] = list(normalize_hidden_columns(hidden))
    layouts = data.get("editor_deck_columns")
    if isinstance(layouts, dict):
        # Keep the most recently stored layouts when an old file has more
        # entries than the limit; the dict is written oldest first.
        cleaned = [
            (deck_path, list(normalize_hidden_columns(columns)))
            for deck_path, columns in layouts.items()
            if isinstance(deck_path, str)
            and len(deck_path) <= 4096
            and isinstance(columns, list)
        ]
        result["editor_deck_columns"] = dict(cleaned[-PER_DECK_LAYOUT_LIMIT:])

    windows = data.get("windows")
    if isinstance(windows, dict):
        result["windows"] = {
            name: values for name, values in windows.items()
            if isinstance(values, dict)
        }
    return result


def save_preferences(preferences: dict[str, Any],
                     path: str | Path | None = None) -> None:
    """Write preferences atomically, creating the parent directory if needed."""
    target = Path(path) if path is not None else PREFERENCES_PATH
    payload = json.dumps(preferences, indent=2, ensure_ascii=False) + "\n"
    try:
        if target.is_file() and target.read_text(encoding="utf-8") == payload:
            return
    except OSError:
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(payload, encoding="utf-8")
    os.replace(temp, target)


def clear_remembered_files(preferences: dict[str, Any]) -> None:
    """Forget remembered decks/settings without touching other preferences."""
    preferences["last_deck"] = ""
    preferences["last_settings"] = ""
    preferences["recent_decks"] = []


def remember_recent_deck(preferences: dict[str, Any], path: str | Path) -> bool:
    """Put a successfully loaded deck first in the recent list (max 10).

    Returns ``True`` when the recent list changed.
    """
    value = str(path)
    paths = [item for item in preferences.get("recent_decks", [])
             if isinstance(item, str) and item != value]
    recent = [value, *paths][:10]
    if preferences.get("recent_decks") == recent:
        return False
    preferences["recent_decks"] = recent
    return True


def window_geometry(window) -> dict[str, int]:
    """Read size and position from a Tk window."""
    window.update_idletasks()
    return {
        "width": max(1, window.winfo_width()),
        "height": max(1, window.winfo_height()),
        "x": window.winfo_rootx(),
        "y": window.winfo_rooty(),
    }


def apply_window_preferences(window, preferences: dict[str, Any], key: str) -> None:
    """Apply remembered size/position to a Tk window, when enabled."""
    saved = preferences.get("windows", {}).get(key)
    if not saved:
        return
    current = window_geometry(window)
    width = _positive_int(saved.get("width"))
    height = _positive_int(saved.get("height"))
    x = _integer(saved.get("x"))
    y = _integer(saved.get("y"))

    if preferences.get("remember_geometry") and width and height:
        screen_w = window.winfo_screenwidth()
        screen_h = window.winfo_screenheight()
        width = min(width, screen_w)
        height = min(height, screen_h)
        window.geometry(f"{width}x{height}+{current['x']}+{current['y']}")
    if preferences.get("remember_position") and x is not None and y is not None:
        window.geometry(f"+{x}+{y}")


def remember_window_preferences(window, preferences: dict[str, Any], key: str) -> bool:
    """Update ``preferences`` with the current window state.

    Returns ``True`` when stored window data changed.
    """
    geometry = window_geometry(window)
    windows = preferences.setdefault("windows", {})
    saved = dict(windows.get(key, {}))
    changed = False
    if preferences.get("remember_geometry"):
        for field in ("width", "height"):
            if saved.get(field) != geometry[field]:
                saved[field] = geometry[field]
                changed = True
    if preferences.get("remember_position"):
        for field in ("x", "y"):
            if saved.get(field) != geometry[field]:
                saved[field] = geometry[field]
                changed = True
    if saved:
        windows[key] = saved
    return changed


def _positive_int(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _integer(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
