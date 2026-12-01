"""Keyboard-shortcut normalization and Tk binding helpers."""

from __future__ import annotations

import re

try:  # imported as ui.helpers.shortcuts
    from ...app_preferences import DEFAULT_KEYBOARD_SHORTCUTS
except ImportError:  # started as a script from src/ui
    from app_preferences import DEFAULT_KEYBOARD_SHORTCUTS


MODIFIERS = {
    "ctrl": "Control", "control": "Control",
    "alt": "Alt", "shift": "Shift",
}
SPECIAL_KEYS = {
    "enter": "Return", "return": "Return", "esc": "Escape",
    "escape": "Escape", "space": "space", "spacebar": "space",
    "tab": "Tab", "backspace": "BackSpace", "delete": "Delete",
    "up": "Up", "down": "Down", "left": "Left", "right": "Right",
}
_NUMPAD_NUMBER = re.compile(r"<Key-([0-9])>")


def normalize_shortcut(value):
    """Return a Tk event sequence for ``value``, or "" when cleared."""
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    if text.startswith("<") and text.endswith(">"):
        text = text[1:-1].strip()
    if not text:
        return ""
    if "+" not in text and "-" in text and text[0].isupper():
        return f"<{text}>"

    parts = [part for part in text.split("+") if part.strip()]
    if not parts:
        return ""
    key = parts[-1].strip()
    modifiers = []
    for part in parts[:-1]:
        name = MODIFIERS.get(part.strip().lower())
        if name and name not in modifiers:
            modifiers.append(name)

    lowered = key.lower()
    if lowered in SPECIAL_KEYS:
        key = SPECIAL_KEYS[lowered]
    elif len(key) == 1:
        key = f"Key-{key.lower()}"
    elif "-" not in key and "_" not in key:
        key = key.title()
    return "<" + "-".join([*modifiers, key]) + ">"


def normalize_shortcut_map(value=None):
    """Return a complete shortcut map with unknown actions ignored."""
    result = dict(DEFAULT_KEYBOARD_SHORTCUTS)
    if not isinstance(value, dict):
        return result
    for action, sequence in value.items():
        if action in result and isinstance(sequence, str):
            result[action] = normalize_shortcut(sequence)
    return result


def shortcut_sequences(sequence):
    """Expand a sequence to include a numpad/keypad companion when useful."""
    if not sequence:
        return ()
    sequences = [sequence]
    if sequence == "<Return>":
        sequences.append("<KP_Enter>")
    else:
        match = _NUMPAD_NUMBER.fullmatch(sequence)
        if match:
            sequences.append(f"<KP_{match.group(1)}>")
    return tuple(dict.fromkeys(sequences))


def bind_shortcut(widget, sequence, command):
    """Bind ``command`` to a shortcut, returning the sequences installed."""
    installed = []
    for item in shortcut_sequences(sequence):
        widget.bind(item, lambda _event, callback=command: callback(), add="+")
        installed.append(item)
    return installed
