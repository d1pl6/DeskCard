"""Headless tests for deck validation, the editor model and column layouts."""

import json
import tempfile
import unittest
from pathlib import Path

from src.config.validation import validate_file, validate_tree
from src.editor import (
    COLUMN_KEYS, DEFAULT_HIDDEN_COLUMNS, PER_DECK_LAYOUT_LIMIT,
    DeckEditor, create_deck, is_blocking, normalize_hidden_columns,
    resolve_hidden_columns, store_hidden_columns,
)
from src.errors import EditorConflict, EditorError

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = REPO_ROOT / "example.json"


def make_deck(directory, tree, name="deck.json"):
    path = Path(directory) / name
    path.write_text(json.dumps(tree), encoding="utf-8")
    return path


def valid_card(front="front", back="back"):
    return {"front": {"text": front}, "back": {"text": back}}


class ValidationTests(unittest.TestCase):
    def test_example_deck_flags_the_broken_card(self):
        result = validate_file(EXAMPLE)
        broken = [
            problem for problem in result.problems
            if problem.label.startswith("new category/category")
        ]
        self.assertEqual(len(broken), 2)
        self.assertTrue(all(is_blocking(problem) for problem in broken))
        self.assertEqual(result.cards, 3)

    def test_valid_deck_has_no_problems(self):
        with tempfile.TemporaryDirectory() as directory:
            tree = {"c": {"enabled": True, "1": valid_card()}}
            result = validate_tree(tree, directory)
            self.assertEqual(result.problems, [])
            self.assertEqual((result.cards, result.categories), (1, 1))

    def test_find_card_in_missing_category_returns_none(self):
        with tempfile.TemporaryDirectory() as directory:
            editor = DeckEditor(make_deck(directory, {
                "one": {"1": valid_card()},
            }))
            self.assertIsNone(editor.find_card_in("missing", "1"))
            editor.delete_category("one")
            self.assertIsNone(editor.find_card_in("one", "1"))

    def test_duplicate_card_ids_across_categories(self):
        tree = {
            "c1": {"1": valid_card()},
            "c2": {"1": valid_card()},
        }
        with tempfile.TemporaryDirectory() as directory:
            result = validate_tree(tree, directory)
        duplicates = [
            problem for problem in result.problems
            if "duplicate" in problem.message
        ]
        self.assertEqual(len(duplicates), 1)
        self.assertEqual((duplicates[0].category, duplicates[0].card),
                         ("c2", "1"))

    def test_invalid_utf8_file_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "deck.json"
            path.write_bytes(b"\xff\xfe")
            result = validate_file(path)
        self.assertEqual(result.errors, 1)
        self.assertIn("cannot read", result.problems[0].message)

    def test_file_path_with_null_byte_is_reported(self):
        result = validate_file("deck\x00.json")
        self.assertEqual(result.errors, 1)
        self.assertIn("cannot read", result.problems[0].message)

    def test_media_path_with_null_byte_is_reported(self):
        tree = {"c": {"1": {
            "front": {"audio": "clip\x00.wav"},
            "back": {"text": "b"},
        }}}
        with tempfile.TemporaryDirectory() as directory:
            result = validate_tree(tree, directory)
        messages = " ".join(problem.message for problem in result.problems)
        self.assertIn("clip", messages)

    def test_media_paths_must_be_regular_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "audio").mkdir()
            tree = {"c": {"1": {
                "front": {"audio": "audio"},
                "back": {"text": "b"},
            }}}
            result = validate_tree(tree, root)
        messages = " ".join(problem.message for problem in result.problems)
        self.assertIn("not a file: audio", messages)
        self.assertTrue(any(problem.severity == "warning"
                            and not is_blocking(problem)
                            for problem in result.problems))

    def test_bad_counters_and_timestamp(self):
        tree = {"c": {"1": {
            "front": {"text": "a"}, "back": {"text": "b"},
            "easy": -1, "score": 101, "last-reviewed": "yesterday",
        }}}
        with tempfile.TemporaryDirectory() as directory:
            result = validate_tree(tree, directory)
        labels = {problem.field for problem in result.problems}
        self.assertEqual(labels, {"easy", "score", "last-reviewed"})
        self.assertTrue(all(not is_blocking(problem)
                            for problem in result.problems))

    def test_whitespace_only_text_has_a_clean_label(self):
        tree = {"c": {"1": {
            "front": {"text": "   "}, "back": {"text": "b"},
        }}}
        with tempfile.TemporaryDirectory() as directory:
            result = validate_tree(tree, directory)
        labels = {problem.label for problem in result.problems}
        self.assertIn("c/1/front/text", labels)
        self.assertFalse(any("function" in label for label in labels))

    def test_structure_errors(self):
        tree = {"c": "not an object"}
        with tempfile.TemporaryDirectory() as directory:
            result = validate_tree(tree, directory)
        self.assertEqual(result.errors, 1)
        self.assertTrue(is_blocking(result.problems[0]))
        self.assertEqual(validate_tree([], directory).errors, 1)


class DeckEditorTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def editor(self, tree=None, name="deck.json"):
        path = make_deck(self.root, tree or {
            "one": {"enabled": True, "1": valid_card(),
                    "2": valid_card()},
            "two": {"enabled": False},
        }, name)
        return DeckEditor(path)

    def test_dirty_tracks_changes(self):
        editor = self.editor()
        self.assertFalse(editor.dirty)
        editor.set_category_enabled("two", True)
        self.assertTrue(editor.dirty)
        editor.set_category_enabled("two", False)
        self.assertFalse(editor.dirty)

    def test_category_crud_preserves_order(self):
        editor = self.editor()
        self.assertEqual(editor.categories(), ["one", "two"])
        editor.rename_category("two", "renamed")
        self.assertEqual(editor.categories(), ["one", "renamed"])
        self.assertIn("2", editor.category_data("one"))
        editor.add_category("three")
        self.assertEqual(editor.categories(), ["one", "renamed", "three"])

    def test_category_names_must_be_unique_and_reserved(self):
        editor = self.editor()
        with self.assertRaises(EditorError):
            editor.add_category("one")
        with self.assertRaises(EditorError):
            editor.add_category("  ")
        with self.assertRaises(EditorError):
            editor.add_category("$version")
        with self.assertRaises(EditorError):
            editor.rename_category("one", "two")

    def test_move_all_cards_rejects_collisions(self):
        editor = self.editor({
            "one": {"1": valid_card()},
            "two": {"1": valid_card()},
        })
        with self.assertRaises(EditorError):
            editor.move_all_cards("one", "two")

    def test_delete_category_can_move_cards(self):
        editor = self.editor()
        moved = editor.delete_category("one", "two")
        self.assertEqual(moved, 2)
        self.assertEqual(editor.categories(), ["two"])
        self.assertEqual(editor.all_card_ids(), {"1", "2"})

    def test_next_card_id_and_add(self):
        editor = self.editor({"one": {"1": valid_card()}})
        self.assertEqual(editor.next_card_id(), "2")
        key = editor.add_card("one")
        self.assertEqual(key, "2")
        self.assertEqual(editor.next_card_id(), "3")
        with self.assertRaises(EditorError):
            editor.add_card("one", "1")

    def test_duplicate_strips_progress_and_keeps_unknown_fields(self):
        card = valid_card()
        card.update({"score": 80, "easy": 3, "last-reviewed": "2026-01-01T00:00:00Z",
                     "custom": {"keep": True}})
        editor = self.editor({"one": {"1": card}})
        key = editor.duplicate_card("one", "1")
        copy = editor.category_data("one")[key]
        self.assertEqual(key, "2")
        self.assertNotIn("score", copy)
        self.assertNotIn("easy", copy)
        self.assertNotIn("last-reviewed", copy)
        self.assertEqual(copy["custom"], {"keep": True})
        self.assertEqual(editor.category_data("one")["1"]["score"], 80)

    def test_duplicate_places_copy_after_source(self):
        editor = self.editor({"one": {"1": valid_card(), "2": valid_card()}})
        editor.duplicate_card("one", "1")
        # The copy gets the next free id and sits right after its source.
        self.assertEqual(
            [key for key in editor.category_data("one") if key != "enabled"],
            ["1", "3", "2"],
        )

    def test_rename_card_preserves_order_and_data(self):
        editor = self.editor({"one": {"1": valid_card("a", "b"), "2": valid_card("c", "d")}})
        renamed = editor.rename_card("one", "1", "10")
        self.assertEqual(renamed, "10")
        self.assertEqual(
            [key for key in editor.category_data("one") if key != "enabled"],
            ["10", "2"],
        )
        self.assertEqual(editor.category_data("one")["10"]["front"]["text"], "a")

    def test_rename_card_rejects_collisions_and_reserved(self):
        editor = self.editor({"one": {"1": valid_card(), "2": valid_card()}})
        with self.assertRaises(EditorError):
            editor.rename_card("one", "1", "2")
        with self.assertRaises(EditorError):
            editor.rename_card("one", "1", "enabled")
        with self.assertRaises(EditorError):
            editor.rename_card("one", "1", "")

    def test_move_card_checks_destination(self):
        editor = self.editor({
            "one": {"1": valid_card()},
            "two": {"1": valid_card()},
        })
        with self.assertRaises(EditorError):
            editor.move_card("one", "1", "two")

    def test_face_fields_remove_empty_values(self):
        editor = self.editor()
        editor.set_face_field("one", "1", "front", "sub", "hint")
        self.assertEqual(editor.face_field("one", "1", "front", "sub"), "hint")
        editor.set_face_field("one", "1", "front", "sub", "")
        self.assertNotIn("sub", editor.category_data("one")["1"]["front"])

    def test_reset_progress(self):
        card = valid_card()
        card.update({"score": 10, "normal": 2, "reverse": 1})
        editor = self.editor({"one": {"1": card}})
        editor.reset_progress("one", "1")
        self.assertEqual(
            [field for field in ("score", "normal", "reverse")
             if field in editor.category_data("one")["1"]],
            [],
        )

    def test_save_writes_backup_and_clears_dirty(self):
        editor = self.editor()
        editor.set_category_enabled("two", True)
        result = editor.save()
        self.assertFalse(editor.dirty)
        self.assertTrue((self.root / "deck.json.bak").is_file())
        saved = json.loads(editor.path.read_text(encoding="utf-8"))
        self.assertTrue(saved["two"]["enabled"])
        self.assertEqual(result.errors, 0)

    def test_unencodable_text_is_an_editor_error(self):
        editor = self.editor()
        editor.set_face_field("one", "1", "front", "text", "\ud800")
        with self.assertRaises(EditorError):
            editor.save()

    def test_existing_broken_cards_do_not_block_saving(self):
        path = make_deck(self.root, {
            "one": {"1": {"back": {"text": "b"}}},
        })
        editor = DeckEditor(path)
        self.assertTrue(editor.existing_blocking_problems())
        self.assertEqual(editor.new_blocking_problems(), [])
        editor.set_category_enabled("one", False)
        editor.save()

    def test_moving_or_renaming_a_broken_card_keeps_it_in_the_baseline(self):
        path = make_deck(self.root, {
            "one": {"1": {"back": {"text": "b"}}},
            "two": {"enabled": True},
        })
        editor = DeckEditor(path)
        editor.move_card("one", "1", "two")
        self.assertEqual(editor.new_blocking_problems(), [])
        editor.rename_category("two", "renamed")
        self.assertEqual(editor.new_blocking_problems(), [])
        editor.save()

    def test_copying_an_existing_broken_card_still_blocks_saving(self):
        path = make_deck(self.root, {
            "one": {"1": {"back": {"text": "b"}}},
        })
        editor = DeckEditor(path)
        self.assertEqual(editor.new_blocking_problems(), [])
        editor.duplicate_card("one", "1")
        self.assertTrue(editor.new_blocking_problems())

    def test_new_broken_cards_block_saving(self):
        editor = self.editor()
        editor.add_card("one", "9", {"front": {}, "back": {"text": "b"}})
        self.assertTrue(editor.new_blocking_problems())
        with self.assertRaises(EditorError):
            editor.save()

    def test_external_change_requires_force(self):
        editor = self.editor()
        editor.set_category_enabled("two", True)
        editor.path.write_text(editor.path.read_text() + "\n", encoding="utf-8")
        with self.assertRaises(EditorConflict):
            editor.save()
        editor.save(force=True)
        self.assertFalse(editor.dirty)

    def test_comments_are_detected(self):
        path = self.root / "commented.json"
        path.write_text(
            '# a note\n{"one": {"1": '
            '{"front": {"text": "a"}, "back": {"text": "b"}}}}',
            encoding="utf-8",
        )
        self.assertTrue(DeckEditor(path).has_comments)
        self.assertFalse(self.editor().has_comments)

    def test_create_deck_and_discard_untouched_file(self):
        path = create_deck(self.root / "new.json")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")),
                         {"$version": 1})
        editor = DeckEditor(path, is_new=True)
        self.assertTrue(editor.discard_new_file())
        self.assertFalse(path.exists())
        create_deck(path)
        with self.assertRaises(EditorError):
            create_deck(path)

    def test_new_file_discard_only_removes_untouched_file(self):
        path = create_deck(self.root / "new.json")
        editor = DeckEditor(path, is_new=True)
        editor.add_category("one")
        # Edits live in memory, so the file on disk is still the empty deck.
        self.assertTrue(editor.discard_new_file())
        self.assertFalse(path.exists())

    def test_saved_new_file_is_kept(self):
        path = create_deck(self.root / "new.json")
        editor = DeckEditor(path, is_new=True)
        editor.add_category("one")
        editor.add_card("one", "1", valid_card())
        editor.save()
        self.assertFalse(editor.discard_new_file())
        self.assertTrue(path.exists())

    def test_missing_file_is_an_editor_error(self):
        with self.assertRaises(EditorError):
            DeckEditor(self.root / "absent.json")


class ColumnLayoutTests(unittest.TestCase):
    def test_normalize_keeps_table_order_and_drops_unknown(self):
        self.assertEqual(
            normalize_hidden_columns(["score", "bogus", "category"]),
            ("category", "score"),
        )
        self.assertEqual(normalize_hidden_columns("score"),
                         DEFAULT_HIDDEN_COLUMNS)
        self.assertEqual(normalize_hidden_columns(list(COLUMN_KEYS)),
                         DEFAULT_HIDDEN_COLUMNS)
        self.assertEqual(
            normalize_hidden_columns([["score"], {"id": True}, 3, "id"]),
            ("id",),
        )

    def test_defaults_hide_progress_and_media_columns(self):
        hidden = set(DEFAULT_HIDDEN_COLUMNS)
        for key in ("score", "last-reviewed", "easy", "normal", "reverse",
                    "front.audio", "back.image", "front.sub"):
            self.assertIn(key, hidden)
        for key in ("category", "id", "front.text", "back.text"):
            self.assertNotIn(key, hidden)
        self.assertEqual(set(COLUMN_KEYS), hidden | set(COLUMN_KEYS))

    def test_global_layout(self):
        preferences = {"editor_column_layout": "global"}
        self.assertEqual(resolve_hidden_columns(preferences, "deck.json"),
                         DEFAULT_HIDDEN_COLUMNS)
        changed = store_hidden_columns(preferences, "deck.json", ["score"])
        self.assertTrue(changed)
        self.assertEqual(preferences["editor_hidden_columns"], ["score"])
        self.assertEqual(resolve_hidden_columns(preferences, "other.json"),
                         ("score",))
        self.assertFalse(
            store_hidden_columns(preferences, "deck.json", ["score"]))

    def test_per_deck_layout_starts_from_global_and_caps_entries(self):
        preferences = {
            "editor_column_layout": "per_deck",
            "editor_hidden_columns": ["score"],
        }
        self.assertEqual(resolve_hidden_columns(preferences, "a.json"),
                         ("score",))
        store_hidden_columns(preferences, "a.json", ["id"])
        self.assertEqual(resolve_hidden_columns(preferences, "a.json"), ("id",))
        self.assertEqual(resolve_hidden_columns(preferences, "b.json"),
                         ("score",))
        for index in range(PER_DECK_LAYOUT_LIMIT + 5):
            store_hidden_columns(preferences, f"{index}.json", ["id"])
        self.assertEqual(
            len(preferences["editor_deck_columns"]), PER_DECK_LAYOUT_LIMIT)


@unittest.skipUnless(__import__("os").environ.get("DISPLAY"),
                     "needs a Tk display")
class EditorWindowTests(unittest.TestCase):
    def setUp(self):
        import tkinter as tk

        from src.ui.editor import DeckEditorWindow

        self._temp = tempfile.TemporaryDirectory()
        self.root_path = Path(self._temp.name)
        path = make_deck(self.root_path, {
            "one": {"enabled": True,
                    "1": valid_card("first", "answer"),
                    "2": valid_card("second", "other")},
        })
        self.root = tk.Tk()
        self.root.withdraw()
        self.preferences = {
            "editor_column_layout": "global",
            "editor_hidden_columns": list(DEFAULT_HIDDEN_COLUMNS),
        }
        self.window = DeckEditorWindow(
            self.root, DeckEditor(path), self.preferences, persist=False)
        self.root.update()

    def tearDown(self):
        self.window._closed = True
        self.window.window.destroy()
        self.root.destroy()
        self._temp.cleanup()

    def test_selecting_a_row_loads_and_commits_the_detail_pane(self):
        self.assertTrue(self.window._select_card("one", "1"))
        self.root.update()
        widget = self.window._face_widgets[("front", "text")][0]
        widget.delete("1.0", "end")
        widget.insert("1.0", "edited")
        self.window._apply_details()
        self.root.update()
        self.assertEqual(
            self.window.editor.face_field("one", "1", "front", "text"),
            "edited")
        self.assertEqual(self.window.table.item("0", "values")[2], "edited")
        self.assertEqual(self.window._current, ("one", "1"))

    def test_reverting_an_applied_edit_is_committed(self):
        self.window._select_card("one", "1")
        widget = self.window._face_widgets[("front", "text")][0]
        widget.delete("1.0", "end")
        widget.insert("1.0", "edited")
        self.window._apply_details()
        self.assertEqual(
            self.window.editor.face_field("one", "1", "front", "text"),
            "edited")
        widget.delete("1.0", "end")
        widget.insert("1.0", "first")
        self.window._apply_details()
        self.assertEqual(
            self.window.editor.face_field("one", "1", "front", "text"),
            "first")

    def test_column_choices_use_the_supplied_preferences_path(self):
        from src.ui.editor import DeckEditorWindow

        path = self.root_path / "prefs.json"
        window = DeckEditorWindow(
            self.root, DeckEditor(
                make_deck(self.root_path, {"one": {"1": valid_card()}})),
            self.preferences, preferences_path=path)
        try:
            window._column_vars["id"].set(0)
            window._toggle_column("id")
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn("id", stored["editor_hidden_columns"])
        finally:
            window._closed = True
            window.window.destroy()

    def test_duplicate_ids_edit_the_selected_category(self):
        from src.ui.editor import DeckEditorWindow

        path = make_deck(self.root_path, {
            "c1": {"1": valid_card("first")},
            "c2": {"1": valid_card("second")},
        }, "duplicate.json")
        window = DeckEditorWindow(
            self.root, DeckEditor(path), self.preferences, persist=False)
        try:
            window._select_card("c2", "1")
            widget = window._face_widgets[("front", "text")][0]
            widget.delete("1.0", "end")
            widget.insert("1.0", "changed")
            window._apply_details()
            self.assertEqual(
                window.editor.face_field("c1", "1", "front", "text"),
                "first")
            self.assertEqual(
                window.editor.face_field("c2", "1", "front", "text"),
                "changed")
        finally:
            window._closed = True
            window.window.destroy()

    def test_pending_details_survive_table_actions(self):
        self.window._select_card("one", "1")
        widget = self.window._face_widgets[("front", "text")][0]
        widget.delete("1.0", "end")
        widget.insert("1.0", "edited")
        self.window._duplicate_card()
        self.root.update()
        self.assertIn("*", self.window.window.title())
        self.assertIn("unsaved changes",
                      self.window.status_label.cget("text"))
        self.assertEqual(
            self.window.editor.face_field("one", "1", "front", "text"),
            "edited")
        self.assertEqual(
            self.window.editor.face_field("one", "3", "front", "text"),
            "edited")

    def test_refresh_keeps_the_category_filter(self):
        self.window._set_filter(None)
        self.window._select_card("one", "1")
        widget = self.window._face_widgets[("front", "text")][0]
        widget.delete("1.0", "end")
        widget.insert("1.0", "edited")
        self.window._commit_details()
        self.root.update()
        self.assertEqual(self.window.filter_var.get(), "All categories")

    def test_pending_details_survive_search(self):
        self.window._select_card("one", "1")
        widget = self.window._face_widgets[("front", "text")][0]
        widget.delete("1.0", "end")
        widget.insert("1.0", "edited")
        self.window.search_var.set("edited")
        self.root.update()
        self.assertEqual(
            self.window.editor.face_field("one", "1", "front", "text"),
            "edited")

    def test_details_refresh_does_not_clear_other_fields(self):
        from src.ui.editor import DeckEditorWindow

        path = make_deck(self.root_path, {
            "one": {"1": {
                "front": {"text": "first", "sub": "hint"},
                "back": {"text": "answer", "sub": "note"},
            }},
        }, "refresh.json")
        window = DeckEditorWindow(
            self.root, DeckEditor(path), self.preferences, persist=False)
        try:
            window.search_var.set("first")
            window._refresh_table()
            window._select_card("one", "1")
            widget = window._face_widgets[("front", "text")][0]
            widget.delete("1.0", "end")
            widget.insert("1.0", "changed")
            window._apply_details()
            self.assertEqual(
                window.editor.face_field("one", "1", "front", "sub"), "hint")
            self.assertEqual(
                window.editor.face_field("one", "1", "back", "text"), "answer")
        finally:
            window._closed = True
            window.window.destroy()

    def test_category_named_like_the_all_entry_can_be_filtered(self):
        from src.ui.editor import DeckEditorWindow

        path = make_deck(self.root_path, {
            "All categories": {"1": valid_card("first")},
            "other": {"2": valid_card("second")},
        }, "named.json")
        window = DeckEditorWindow(
            self.root, DeckEditor(path), self.preferences, persist=False)
        try:
            window._set_filter("All categories")
            window._refresh_table()
            self.assertEqual([entry.key for entry in window._rows], ["1"])
            window.filter_combo.current(0)
            window._on_filter_change()
            self.assertIsNone(window._filter_category)
            self.assertEqual(len(window._rows), 2)
        finally:
            window._closed = True
            window.window.destroy()

    def test_pending_details_survive_category_toggle(self):
        self.window._select_card("one", "1")
        self.assertEqual(self.window.category_enabled.cget("state"), "normal")
        widget = self.window._face_widgets[("front", "text")][0]
        widget.delete("1.0", "end")
        widget.insert("1.0", "edited")
        self.window.category_enabled_var.set(0)
        self.window._toggle_category_enabled()
        self.root.update()
        self.assertEqual(
            self.window.editor.face_field("one", "1", "front", "text"),
            "edited")
        self.assertFalse(self.window.editor.category_enabled("one"))

    def test_columns_and_category_toggle_do_not_need_a_save(self):
        self.window._column_vars["back.text"].set(0)
        self.window._toggle_column("back.text")
        self.assertNotIn("back.text", self.window.table["displaycolumns"])
        self.assertIn("back.text", self.preferences["editor_hidden_columns"])
        self.assertFalse(self.window.editor.dirty)

        self.window.category_list.selection_set(0)
        self.window._on_category_selected()
        self.window.category_enabled_var.set(0)
        self.window._toggle_category_enabled()
        self.assertFalse(self.window.editor.category_enabled("one"))
        self.assertTrue(self.window.editor.dirty)


if __name__ == "__main__":
    unittest.main()
