"""Headless tests for keyboard-shortcut normalization."""

import unittest

from src.app_preferences import DEFAULT_KEYBOARD_SHORTCUTS, load_preferences
from src.ui.helpers.shortcuts import (
    normalize_shortcut, normalize_shortcut_map, shortcut_sequences,
)


class ShortcutTests(unittest.TestCase):
    def test_normalize_common_keys(self):
        cases = {
            "Return": "<Return>",
            "<Escape>": "<Escape>",
            "space": "<space>",
            "1": "<Key-1>",
            "0": "<Key-0>",
            "s": "<Key-s>",
            "Ctrl+1": "<Control-Key-1>",
            "control+alt+t": "<Control-Alt-Key-t>",
            "": "",
            None: "",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(normalize_shortcut(value), expected)

    def test_keypad_companions(self):
        self.assertEqual(
            shortcut_sequences("<Return>"), ("<Return>", "<KP_Enter>"))
        self.assertEqual(
            shortcut_sequences("<Key-3>"), ("<Key-3>", "<KP_3>"))
        self.assertEqual(shortcut_sequences("<Escape>"), ("<Escape>",))
        self.assertEqual(shortcut_sequences(""), ())

    def test_preferences_merge_and_clear(self):
        shortcuts = normalize_shortcut_map({
            "quit": "esc",
            "reveal": "",
            "unknown": "x",
        })
        self.assertEqual(shortcuts["quit"], "<Escape>")
        self.assertEqual(shortcuts["reveal"], "")
        self.assertEqual(
            shortcuts["grade_easy"], DEFAULT_KEYBOARD_SHORTCUTS["grade_easy"])
        self.assertNotIn("unknown", shortcuts)

    def test_preferences_file_round_trip(self):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prefs.json"
            path.write_text(json.dumps({
                "keyboard_shortcuts": {"quit": "Escape", "reveal": "Return"},
            }), encoding="utf-8")
            prefs = load_preferences(path)
            self.assertEqual(prefs["keyboard_shortcuts"]["quit"], "Escape")
            self.assertEqual(prefs["keyboard_shortcuts"]["reveal"], "Return")
            self.assertEqual(
                prefs["keyboard_shortcuts"]["skip"],
                DEFAULT_KEYBOARD_SHORTCUTS["skip"],
            )


if __name__ == "__main__":
    unittest.main()
