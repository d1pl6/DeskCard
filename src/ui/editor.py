"""Deck editor window: categories, card table, details and validation."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

try:
    from ..app_preferences import (
        apply_window_preferences, load_preferences,
        remember_window_preferences, save_preferences,
    )
    from ..editor import (
        COLUMN_KEYS, COLUMNS, DEFAULT_HIDDEN_COLUMNS, DeckEditor,
        PROGRESS_FIELDS, create_deck, is_blocking, normalize_hidden_columns,
        resolve_hidden_columns, store_hidden_columns,
    )
    from ..errors import EditorConflict, EditorError
    from .helpers.shortcuts import (
        bind_shortcut, normalize_shortcut_map, shortcut_sequences,
    )
    from .helpers.theme import (
        THEME_ACCENT, THEME_BG, THEME_DANGER, THEME_FIELD_BG, THEME_FG,
        THEME_FG_DIM, THEME_FONT_BOLD, THEME_FONT_SMALL, apply_theme, ui,
    )
    from .helpers.tooltips import EDITOR_TOOLTIPS, add_tooltip
    from .media import (
        audio_available, forget_image, image_available, image_frame,
        play_audio, stop_audio,
    )
except ImportError:  # started as a script from src/ui
    import sys

    here = Path(__file__).resolve().parent
    src = here.parent
    sys.path.insert(0, str(src.parent))
    sys.path.insert(0, str(here))
    sys.path.insert(0, str(src))
    sys.path.insert(0, str(here / "helpers"))
    from src.app_preferences import (
        apply_window_preferences, load_preferences,
        remember_window_preferences, save_preferences,
    )
    from src.editor import (
        COLUMN_KEYS, COLUMNS, DEFAULT_HIDDEN_COLUMNS, DeckEditor,
        PROGRESS_FIELDS, create_deck, is_blocking, normalize_hidden_columns,
        resolve_hidden_columns, store_hidden_columns,
    )
    from src.errors import EditorConflict, EditorError
    from helpers.shortcuts import (
        bind_shortcut, normalize_shortcut_map, shortcut_sequences,
    )
    from helpers.theme import (
        THEME_ACCENT, THEME_BG, THEME_DANGER, THEME_FIELD_BG, THEME_FG,
        THEME_FG_DIM, THEME_FONT_BOLD, THEME_FONT_SMALL, apply_theme, ui,
    )
    from helpers.tooltips import EDITOR_TOOLTIPS, add_tooltip
    from media import (
        audio_available, forget_image, image_available, image_frame,
        play_audio, stop_audio,
    )


SIDES = (("front", "Front"), ("back", "Back"))
FACE_FIELDS = (("text", "Text"), ("sub", "Sub"), ("audio", "Audio"),
               ("image", "Image"))
DIALOG_MAX_LINES = 12
ALL_CATEGORIES = "All categories"


def _display(value):
    """Text safe to hand to Tk widgets and dialogs.

    JSON can contain lone surrogates through ``\\uXXXX`` escapes, but Tk
    strings are encoded as UTF-8 and raise on them. Show the escape instead
    so the editor still opens and the value can be repaired.
    """
    text = value if isinstance(value, str) else str(value)
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def show_deck_editor(parent, path, preferences=None, persist=True,
                     on_saved=None, is_new=False, preferences_path=None):
    """Open the editor for one deck and wait; True when it was saved."""
    try:
        editor = DeckEditor(path, is_new=is_new)
    except EditorError as error:
        messagebox.showerror(
            "Cannot open deck", _display(str(error)), parent=parent)
        return False
    window = DeckEditorWindow(
        parent, editor, preferences, persist=persist, on_saved=on_saved,
        preferences_path=preferences_path)
    parent.wait_window(window.window)
    return window.saved


class DeckEditorWindow:
    """One modal editor window around a :class:`DeckEditor`."""

    def __init__(self, parent, editor: DeckEditor, preferences=None,
                 persist=True, on_saved=None, preferences_path=None):
        self.parent = parent
        self.editor = editor
        if preferences is None:
            # Saving column or window choices must not replace the user's
            # settings with an empty dictionary.
            preferences = load_preferences(preferences_path) if persist else {}
        self.preferences = preferences
        self.persist = persist
        self.preferences_path = preferences_path
        self.on_saved = on_saved
        self.saved = False
        self._closed = False
        self._current = None
        self._suppress_select = False
        self._suppress_apply = False
        self._applying = False
        self._syncing_category = False
        self._comments_ack = False
        self._rows = []
        self._category_names = []
        self._problems = []
        self._detail_display = {}
        self._sort_key = None
        self._sort_reverse = False

        self.hidden_columns = set(resolve_hidden_columns(
            self.preferences, editor.path))
        self._column_vars = {
            key: tk.BooleanVar(value=key not in self.hidden_columns)
            for key in COLUMN_KEYS
        }

        window = tk.Toplevel(parent)
        self.window = window
        window.title("Deck editor")
        window.transient(parent)
        window.protocol("WM_DELETE_WINDOW", self._on_close)
        apply_theme(window)
        window.geometry(f"{ui(1180)}x{ui(760)}")
        self._build()
        window.update_idletasks()
        self._center()
        apply_window_preferences(window, self.preferences, "deck_editor")
        window.minsize(ui(900), ui(560))
        window.grab_set()

        self._bind_keys()
        self._refresh_all()
        self._refresh_state()

    # -- construction --------------------------------------------------------

    def _tip(self, widget, key):
        add_tooltip(widget, EDITOR_TOOLTIPS[key])
        return widget

    def _build(self):
        self._build_toolbar()
        self._build_footer()
        self._build_problems()
        self._build_body()

    def _build_toolbar(self):
        bar = tk.Frame(self.window, borderwidth=1, relief=tk.GROOVE)
        bar.pack(side="top", fill="x")
        bar.columnconfigure(1, weight=1)

        self.path_label = tk.Label(
            bar, text=_display(self.editor.path), font=THEME_FONT_SMALL,
            fg=THEME_FG_DIM, anchor="w",
        )
        self.path_label.grid(column=0, row=0, columnspan=6, sticky="ew",
                             padx=ui(8), pady=ui((6, 0)))

        buttons = tk.Frame(bar)
        buttons.grid(column=0, row=1, sticky="w", padx=ui(8), pady=ui(6))
        self.add_category_button = self._tip(
            tk.Button(buttons, text="Add category",
                      command=self._add_category),
            "add_category")
        self.add_category_button.pack(side="left")
        self.rename_category_button = self._tip(
            tk.Button(buttons, text="Rename", command=self._rename_category),
            "rename_category")
        self.rename_category_button.pack(side="left", padx=ui((6, 0)))
        self.delete_category_button = self._tip(
            tk.Button(buttons, text="Delete", command=self._delete_category),
            "delete_category")
        self.delete_category_button.pack(side="left")
        self.move_all_button = self._tip(
            tk.Button(buttons, text="Move all cards",
                      command=self._move_all_cards),
            "move_all_cards")
        self.move_all_button.pack(side="left", padx=ui((6, 0)))

        search_box = tk.Frame(bar)
        search_box.grid(column=1, row=1, sticky="e", padx=ui(8))
        tk.Label(search_box, text="Search", bg=THEME_BG,
                 fg=THEME_FG).pack(side="left", padx=ui((0, 4)))
        self.search_var = tk.StringVar()
        self.search_entry = self._tip(
            tk.Entry(search_box, textvariable=self.search_var, width=22,
                     bg=THEME_FIELD_BG, fg=THEME_FG, insertbackground=THEME_FG),
            "search")
        self.search_entry.pack(side="left")
        self.search_var.trace_add("write", self._on_search_change)

        tk.Label(search_box, text="Category", bg=THEME_BG,
                 fg=THEME_FG).pack(side="left", padx=ui((10, 4)))
        self._filter_category = None
        self.filter_var = tk.StringVar(value=ALL_CATEGORIES)
        self.filter_combo = self._tip(
            ttk.Combobox(search_box, textvariable=self.filter_var, width=20,
                         state="readonly"),
            "category_filter")
        self.filter_combo.pack(side="left")
        self.filter_combo.bind(
            "<<ComboboxSelected>>", lambda _event: self._on_filter_change())

        self.columns_button = self._tip(
            tk.Menubutton(bar, text="Columns"), "columns")
        self.columns_button.grid(column=2, row=1, sticky="e", padx=ui((0, 8)))
        self.columns_menu = tk.Menu(self.columns_button, tearoff=False)
        for column in COLUMNS:
            self.columns_menu.add_checkbutton(
                label=column.label, variable=self._column_vars[column.key],
                command=lambda key=column.key: self._toggle_column(key))
        self.columns_menu.add_separator()
        self.columns_menu.add_command(
            label="Show defaults", command=self._reset_columns)
        self.columns_button.configure(menu=self.columns_menu)

    def _build_footer(self):
        footer = tk.Frame(self.window, borderwidth=1, relief=tk.GROOVE)
        footer.pack(side="bottom", fill="x")
        footer.columnconfigure(0, weight=1)

        self.status_label = tk.Label(
            footer, text="", font=THEME_FONT_SMALL, fg=THEME_FG_DIM,
            anchor="w")
        self.status_label.grid(column=0, row=0, sticky="w", padx=ui(8),
                               pady=ui(6))

        self.save_button = self._tip(
            tk.Button(footer, text="Save", command=self._save), "save")
        self.save_button.grid(column=1, row=0, padx=ui((0, 6)), pady=ui(6))
        self.cancel_button = self._tip(
            tk.Button(footer, text="Cancel", command=self._on_close), "cancel")
        self.cancel_button.grid(column=2, row=0, padx=ui((0, 8)), pady=ui(6))
        self.validate_button = self._tip(
            tk.Button(footer, text="Validate", command=self._validate_now),
            "validate")
        self.validate_button.grid(column=3, row=0, padx=ui((0, 6)), pady=ui(6))

    def _build_problems(self):
        frame = tk.Frame(self.window, borderwidth=1, relief=tk.GROOVE)
        frame.pack(side="bottom", fill="x")
        frame.columnconfigure(0, weight=1)

        self.problem_label = tk.Label(
            frame, text="Problems", font=THEME_FONT_BOLD, anchor="w")
        self.problem_label.grid(column=0, row=0, sticky="w", padx=ui(8),
                                pady=ui((4, 0)))
        self.problem_list = tk.Listbox(
            frame, height=5, bg=THEME_FIELD_BG, fg=THEME_FG,
            selectbackground=THEME_ACCENT, activestyle="none")
        self.problem_list.grid(column=0, row=1, sticky="ew", padx=ui(8),
                               pady=ui((2, 6)))
        problem_scroll = tk.Scrollbar(
            frame, orient="vertical", command=self.problem_list.yview)
        problem_scroll.grid(column=1, row=1, sticky="ns", pady=ui((2, 6)))
        self.problem_list.configure(yscrollcommand=problem_scroll.set)
        self.problem_list.bind(
            "<<ListboxSelect>>", lambda _event: self._jump_to_problem())

    def _build_body(self):
        body = tk.Frame(self.window)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, minsize=ui(200))
        body.columnconfigure(1, weight=1)
        body.columnconfigure(2, minsize=ui(380))
        body.rowconfigure(0, weight=1)

        self._build_categories(body)
        self._build_table(body)
        self._build_details(body)

    def _build_categories(self, body):
        frame = tk.Frame(body, borderwidth=1, relief=tk.GROOVE)
        frame.grid(column=0, row=0, sticky="nsew", padx=ui((6, 3)),
                   pady=ui(6))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        tk.Label(frame, text="Categories", font=THEME_FONT_BOLD).grid(
            column=0, row=0, sticky="ew", padx=ui(6), pady=ui((6, 2)))
        self.category_list = tk.Listbox(
            frame, exportselection=False, bg=THEME_FIELD_BG, fg=THEME_FG,
            selectbackground=THEME_ACCENT, activestyle="none", width=20)
        self.category_list.grid(column=0, row=1, sticky="nsew",
                                padx=ui(6))
        category_scroll = tk.Scrollbar(
            frame, orient="vertical", command=self.category_list.yview)
        category_scroll.grid(column=1, row=1, sticky="ns", padx=ui((0, 4)))
        self.category_list.configure(yscrollcommand=category_scroll.set)
        self.category_list.bind(
            "<<ListboxSelect>>", lambda _event: self._on_category_selected())

        self.category_enabled_var = tk.IntVar(value=1)
        self.category_enabled = self._tip(
            tk.Checkbutton(
                frame, text="Enabled", variable=self.category_enabled_var,
                command=self._toggle_category_enabled, anchor="w",
                bg=THEME_BG, fg=THEME_FG, selectcolor=THEME_BG,
                activebackground=THEME_BG, activeforeground=THEME_FG),
            "category_enabled")
        self.category_enabled.grid(column=0, row=2, sticky="w", padx=ui(6),
                                   pady=ui((4, 6)))

    def _build_table(self, body):
        frame = tk.Frame(body, borderwidth=1, relief=tk.GROOVE)
        frame.grid(column=1, row=0, sticky="nsew", padx=ui(3), pady=ui(6))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        actions = tk.Frame(frame)
        actions.grid(column=0, row=0, sticky="ew", padx=ui(6), pady=ui((6, 2)))
        actions.columnconfigure(1, weight=1)
        self.add_card_button = self._tip(
            tk.Button(actions, text="Add card", command=self._add_card),
            "add_card")
        self.add_card_button.grid(column=0, row=0, sticky="w")
        card_buttons = tk.Frame(actions)
        card_buttons.grid(column=1, row=0, sticky="w", padx=ui(6))
        self.duplicate_card_button = self._tip(
            tk.Button(card_buttons, text="Duplicate",
                      command=self._duplicate_card),
            "duplicate_card")
        self.duplicate_card_button.pack(side="left")
        self.delete_card_button = self._tip(
            tk.Button(card_buttons, text="Delete card",
                      command=self._delete_card),
            "delete_card")
        self.delete_card_button.pack(side="left", padx=ui((6, 0)))
        self.move_card_button = self._tip(
            tk.Button(card_buttons, text="Move card", command=self._move_card),
            "move_card")
        self.move_card_button.pack(side="left", padx=ui((6, 0)))
        self.reset_progress_button = self._tip(
            tk.Button(card_buttons, text="Reset progress",
                      command=self._reset_progress),
            "reset_progress")
        self.reset_progress_button.pack(side="left", padx=ui((6, 0)))
        self.table_count_label = tk.Label(
            actions, text="", font=THEME_FONT_SMALL, fg=THEME_FG_DIM)
        self.table_count_label.grid(column=2, row=0, sticky="e")

        self.table = ttk.Treeview(
            frame, columns=COLUMN_KEYS, show="headings", selectmode="browse")
        for column in COLUMNS:
            self.table.heading(
                column.key, text=column.label,
                command=lambda key=column.key: self._sort_by(key))
            self.table.column(
                column.key, width=ui(column.width), minwidth=ui(40),
                stretch=False, anchor="w")
        self.table.grid(column=0, row=1, sticky="nsew", padx=ui((6, 0)))
        self.table.bind("<<TreeviewSelect>>", self._on_select)
        self.table.bind("<Double-1>", lambda _event: self._focus_details())

        y_scroll = tk.Scrollbar(frame, orient="vertical",
                                command=self.table.yview)
        y_scroll.grid(column=1, row=1, sticky="ns")
        x_scroll = tk.Scrollbar(frame, orient="horizontal",
                                command=self.table.xview)
        x_scroll.grid(column=0, row=2, sticky="ew", padx=ui((6, 0)))
        self.table.configure(yscrollcommand=y_scroll.set,
                             xscrollcommand=x_scroll.set)
        self._apply_display_columns()

    def _build_details(self, body):
        frame = tk.Frame(body, borderwidth=1, relief=tk.GROOVE, width=ui(380))
        frame.grid(column=2, row=0, sticky="nsew", padx=ui((3, 6)),
                   pady=ui(6))
        frame.pack_propagate(False)
        frame.columnconfigure(0, weight=1)

        self.detail_title = tk.Label(
            frame, text="No card selected", font=THEME_FONT_BOLD, anchor="w")
        self.detail_title.grid(column=0, row=0, sticky="ew", padx=ui(8),
                               pady=ui((6, 2)))

        notebook = ttk.Notebook(frame)
        notebook.grid(column=0, row=1, sticky="nsew", padx=ui(8))
        frame.rowconfigure(1, weight=1)

        self._face_widgets = {}
        for side, label in SIDES:
            tab = tk.Frame(notebook, bg=THEME_BG)
            notebook.add(tab, text=label)
            tab.columnconfigure(1, weight=1)
            self._build_face(tab, side)

        progress = tk.Frame(frame)
        progress.grid(column=0, row=2, sticky="ew", padx=ui(8),
                      pady=ui((6, 8)))
        progress.columnconfigure(0, weight=1)
        self.progress_label = tk.Label(
            progress, text="", font=THEME_FONT_SMALL, fg=THEME_FG_DIM,
            anchor="w", justify="left", wraplength=ui(340))
        self.progress_label.grid(column=0, row=0, sticky="w")

        self.detail_hint = tk.Label(
            frame, text="", font=THEME_FONT_SMALL, fg=THEME_DANGER,
            anchor="w", justify="left", wraplength=ui(350))
        self.detail_hint.grid(column=0, row=3, sticky="ew", padx=ui(8),
                              pady=ui((0, 6)))

    def _build_face(self, tab, side):
        row = 0
        for field, label in FACE_FIELDS:
            tk.Label(tab, text=label, bg=THEME_BG, fg=THEME_FG,
                     anchor="nw").grid(
                column=0, row=row, sticky="nw", padx=ui((6, 6)),
                pady=ui(4))
            if field == "text":
                widget = tk.Text(
                    tab, height=5, wrap="word", bg=THEME_FIELD_BG,
                    fg=THEME_FG, insertbackground=THEME_FG, relief=tk.SOLID,
                    borderwidth=1)
                widget.grid(column=1, row=row, sticky="nsew", pady=ui(4),
                            padx=ui((0, 6)))
                tab.rowconfigure(row, weight=1)
                getter = (lambda w=widget: w.get("1.0", "end-1c"))
            else:
                var = tk.StringVar()
                widget = tk.Entry(
                    tab, textvariable=var, bg=THEME_FIELD_BG, fg=THEME_FG,
                    insertbackground=THEME_FG, relief=tk.SOLID,
                    borderwidth=1)
                widget.grid(column=1, row=row, sticky="ew", pady=ui(4),
                            padx=ui((0, 6)))
                getter = var.get
            self._face_widgets[(side, field)] = (widget, getter)
            widget.bind("<FocusOut>", lambda _event: self._apply_details())
            if field == "text":
                tooltip = "face_text"
            elif field == "sub":
                tooltip = "face_sub"
            elif field == "audio":
                tooltip = "face_audio"
            else:
                tooltip = "face_image"
            add_tooltip(widget, EDITOR_TOOLTIPS[tooltip])
            row += 1

        buttons = tk.Frame(tab, bg=THEME_BG)
        buttons.grid(column=1, row=row, sticky="w", pady=ui((0, 6)),
                     padx=ui((0, 6)))
        play = self._tip(
            tk.Button(buttons, text="Play",
                      command=lambda: self._play_audio(side)),
            "play_audio")
        play.pack(side="left")
        stop = self._tip(tk.Button(buttons, text="Stop", command=stop_audio),
                         "stop_audio")
        stop.pack(side="left", padx=ui(4))
        preview = self._tip(
            tk.Button(buttons, text="Preview image",
                      command=lambda: self._preview_image(side)),
            "preview_image")
        preview.pack(side="left", padx=ui(4))

    def _bind_keys(self):
        for sequence in getattr(self, "_shortcut_bindings", ()):
            try:
                self.window.unbind(sequence)
            except tk.TclError:
                pass
        shortcuts = normalize_shortcut_map(
            self.preferences.get("keyboard_shortcuts"))
        actions = {
            "editor_save": self._save,
            "editor_add_card": self._add_card,
            "editor_add_category": self._add_category,
            "editor_edit_card": self._edit_card,
            "editor_rename_id": self._rename_card_id,
            "editor_validate": self._validate_now,
            "editor_find": self._focus_search,
        }
        self._shortcut_bindings = []
        for action, command in actions.items():
            sequence = shortcuts.get(action, "")
            for item in shortcut_sequences(sequence):
                self.window.bind(item, lambda _event, fn=command: self._run_shortcut(fn), add="+")
                self._shortcut_bindings.append(item)
        self.window.bind("<Delete>", self._on_delete_key)

    def _run_shortcut(self, command):
        command()
        return "break"

    def _focus_search(self):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def _on_delete_key(self, event):
        # Only the card table owns Delete; text fields keep normal editing.
        if event.widget is not self.table:
            return None
        self._delete_card()
        return "break"

    def _center(self):
        window = self.window
        width = max(window.winfo_width(), window.winfo_reqwidth())
        height = max(window.winfo_height(), window.winfo_reqheight())
        x = self.parent.winfo_rootx() + (self.parent.winfo_width() - width) // 2
        y = self.parent.winfo_rooty() + (self.parent.winfo_height() - height) // 2
        window.geometry(f"+{max(0, x)}+{max(0, y)}")

    # -- column visibility ---------------------------------------------------

    def _apply_display_columns(self):
        visible = tuple(
            key for key in COLUMN_KEYS if key not in self.hidden_columns)
        self.table.configure(displaycolumns=visible)

    def _toggle_column(self, key):
        variable = self._column_vars[key]
        visible = tuple(
            key for key in COLUMN_KEYS if self._column_vars[key].get())
        if not visible:
            variable.set(1)
            messagebox.showinfo(
                "Columns", "At least one column must stay visible.",
                parent=self.window)
            return
        self.hidden_columns = {
            column_key for column_key in COLUMN_KEYS
            if not self._column_vars[column_key].get()
        }
        self._apply_display_columns()
        self._store_columns()

    def _store_columns(self):
        ordered = [
            key for key in COLUMN_KEYS if key in self.hidden_columns
        ]
        changed = store_hidden_columns(
            self.preferences, self.editor.path, ordered)
        if changed and self.persist:
            try:
                save_preferences(self.preferences, self.preferences_path)
            except (OSError, UnicodeError, ValueError) as error:
                messagebox.showwarning(
                    "Could not save column choices", _display(str(error)),
                    parent=self.window)

    def _reset_columns(self):
        self.hidden_columns = set(normalize_hidden_columns(
            DEFAULT_HIDDEN_COLUMNS))
        for key, variable in self._column_vars.items():
            variable.set(key not in self.hidden_columns)
        self._apply_display_columns()
        self._store_columns()

    # -- table ---------------------------------------------------------------

    def _category_filter(self):
        return self._filter_category

    def _set_filter(self, category):
        """Select a category filter without confusing it with the All entry."""
        self._filter_category = category
        self.filter_var.set(
            ALL_CATEGORIES if category is None else _display(category))
        names = self.editor.categories()
        try:
            index = names.index(category) + 1 if category in names else 0
            self.filter_combo.current(index)
        except (tk.TclError, ValueError):
            # The choice list is refreshed after category edits.
            pass

    def _entries(self):
        category = self._category_filter()
        entries = self.editor.card_entries(category)
        query = self.search_var.get().strip().casefold()
        if query:
            entries = [
                entry for entry in entries
                if query in " ".join(
                    entry.value(key) for key in COLUMN_KEYS).casefold()
            ]
        if self._sort_key:
            entries.sort(key=self._sort_value, reverse=self._sort_reverse)
        return entries

    def _sort_value(self, entry):
        value = entry.value(self._sort_key)
        if self._sort_key in PROGRESS_FIELDS:
            try:
                return (0, int(value))
            except ValueError:
                pass
        return (1, value.casefold())

    def _sort_by(self, key):
        self._commit_details()
        if self._sort_key == key:
            self._sort_reverse = not self._sort_reverse
        else:
            self._sort_key = key
            self._sort_reverse = False
        self._refresh_table(keep_selection=True)
        self._update_headings()

    def _update_headings(self):
        for column in COLUMNS:
            marker = ""
            if column.key == self._sort_key:
                marker = " ▼" if self._sort_reverse else " ▲"
            self.table.heading(column.key, text=column.label + marker)

    def _row_values(self, entry):
        values = []
        for key in COLUMN_KEYS:
            value = _display(entry.value(key)).replace("\n", " ")
            if key in ("front.text", "back.text"):
                # Media columns start hidden; keep their presence visible.
                side = key.partition(".")[0]
                face = entry.face(side)
                value += " [A]" if face.get("audio") else ""
                value += " [I]" if face.get("image") else ""
            values.append(value)
        return values

    def _refresh_table(self, keep_selection=False, select=None,
                       keep_view=False):
        previous = self._current if keep_selection else None
        top = self.table.yview()[0] if keep_view else 0.0
        self._suppress_select = True
        try:
            self.table.delete(*self.table.get_children())
            self._rows = self._entries()
            for index, entry in enumerate(self._rows):
                self.table.insert(
                    "", "end", iid=str(index), values=self._row_values(entry))
        finally:
            self._suppress_select = False
        self.table_count_label.configure(
            text=f"{len(self._rows)} card{'s' if len(self._rows) != 1 else ''}")
        if top:
            self.table.yview_moveto(top)
        target = select or previous
        if target:
            if not self._select_card(*target):
                self._clear_details()
        elif not keep_selection:
            self._clear_details()

    def _select_card(self, category, key):
        for index, entry in enumerate(self._rows):
            if entry.category == category and entry.key == key:
                self._suppress_select = True
                self.table.selection_set(str(index))
                self.table.focus(str(index))
                self.table.see(str(index))
                self._suppress_select = False
                self._load_details(index)
                self._select_category_row(entry.category)
                return True
        return False

    def _selected_entry(self):
        selection = self.table.selection()
        if not selection:
            return None
        try:
            return self._rows[int(selection[0])]
        except (ValueError, IndexError):
            return None

    def _on_select(self, _event=None):
        if self._suppress_select:
            return
        selection = self.table.selection()
        try:
            entry = self._rows[int(selection[0])]
        except (ValueError, IndexError):
            entry = None
        # Commit the previous card before loading the new one. The commit can
        # refresh the table (and change row order), so reselect by identity.
        self._commit_details()
        target = None if entry is None else (entry.category, entry.key)
        if target is None:
            self._clear_details()
        elif target != self._current:
            if not self._select_card(*target):
                self._clear_details()
        if target is not None:
            self._select_category_row(target[0])
        self._refresh_state()

    def _on_search_change(self, *_args):
        self._commit_details()
        self._refresh_table(keep_selection=True)

    def _on_filter_change(self):
        index = self.filter_combo.current()
        names = self.editor.categories()
        category = names[index - 1] if 0 < index <= len(names) else None
        self._commit_details()
        self._set_filter(category)
        self._refresh_table(keep_selection=True)

    # -- details -------------------------------------------------------------

    def _load_details(self, index):
        entry = self._rows[index]
        self._current = (entry.category, entry.key)
        self.detail_title.configure(
            text=f"{_display(entry.key)} · {_display(entry.category)}")
        self._suppress_apply = True
        self._set_face_enabled(True)
        try:
            self._fill_face("front", entry)
            self._fill_face("back", entry)
        finally:
            self._suppress_apply = False
        self._set_face_enabled(entry.is_object)
        self._fill_progress(entry)
        self._update_detail_hint()
        if not entry.is_object:
            self.detail_hint.configure(
                text="This card is not a JSON object; delete it to repair "
                     "the deck.")

    def _set_face_enabled(self, enabled):
        state = "normal" if enabled else "disabled"
        for widget, _getter in self._face_widgets.values():
            widget.configure(state=state)

    def _fill_face(self, side, entry):
        face = entry.face(side)
        for field, _label in FACE_FIELDS:
            widget, _getter = self._face_widgets[(side, field)]
            value = face.get(field)
            value = _display(value) if isinstance(value, str) else ""
            if isinstance(widget, tk.Text):
                widget.delete("1.0", "end")
                widget.insert("1.0", value)
                shown = widget.get("1.0", "end-1c")
            else:
                widget.delete(0, "end")
                widget.insert(0, value)
                shown = widget.get()
            # Store the widget-normalized value: Tk Text rewrites CR/VT line
            # endings on insert, and comparing raw text would mark unchanged
            # fields as edits.
            self._detail_display[(side, field)] = shown

    def _fill_progress(self, entry):
        data = entry.data if isinstance(entry.data, dict) else {}
        parts = [
            f"{field}: {_display(data[field])}"
            for field in PROGRESS_FIELDS if field in data
        ]
        self.progress_label.configure(
            text="  ·  ".join(parts) if parts else "No progress yet")

    def _clear_details(self):
        self._current = None
        self._detail_display = {}
        self.detail_title.configure(text="No card selected")
        self._suppress_apply = True
        try:
            # Disabled entry/text widgets ignore edits; enable them first.
            self._set_face_enabled(True)
            for widget, _getter in self._face_widgets.values():
                if isinstance(widget, tk.Text):
                    widget.delete("1.0", "end")
                else:
                    widget.delete(0, "end")
        finally:
            self._suppress_apply = False
        self._set_face_enabled(False)
        self.progress_label.configure(text="")
        self.detail_hint.configure(text="")

    def _commit_details(self):
        """Persist pending detail edits before an action reloads the card."""
        if self._current is None:
            return
        self._apply_details()

    def _apply_details(self):
        if (self._suppress_apply or self._current is None or self._closed
                or self._applying):
            return
        category, key = self._current
        entry = self.editor.find_card_in(category, key)
        if entry is None or not entry.is_object:
            return
        pending = []
        for side, _label in SIDES:
            for field, _field_label in FACE_FIELDS:
                _widget, getter = self._face_widgets[(side, field)]
                value = getter()
                shown = self._detail_display.get((side, field))
                if (side, field) in self._detail_display and value == shown:
                    continue
                if value != self.editor.face_field(
                        category, key, side, field):
                    pending.append((side, field, value))
        if not pending:
            return
        self._applying = True
        changed = False
        try:
            # Apply every field before any table refresh: refreshing can drop
            # a card from the current search results and clear the widgets.
            for side, field, value in pending:
                try:
                    self.editor.set_face_field(
                        category, key, side, field, value)
                except EditorError as error:
                    messagebox.showerror(
                        "Cannot update card", _display(str(error)),
                        parent=self.window)
                    break
                # Track the applied value so typing the old text back is not
                # mistaken for an unchanged field.
                self._detail_display[(side, field)] = value
                changed = True
            if changed:
                self._mark_changed(update_details=False)
                self._update_detail_hint()
        finally:
            self._applying = False

    def _update_detail_hint(self):
        if self._current is None:
            self.detail_hint.configure(text="")
            return
        category, key = self._current
        notes = [
            f"{'!' if is_blocking(problem) else '·'} {_display(problem.message)}"
            for problem in self._problems
            if problem.category == category and problem.card == key
        ]
        self.detail_hint.configure(text="\n".join(notes[:3]))

    def _focus_details(self):
        widget = self._face_widgets[("front", "text")][0]
        widget.focus_set()

    # -- refresh -------------------------------------------------------------

    def _refresh_all(self):
        self._commit_details()
        self._refresh_categories()
        self._refresh_filter()
        self._refresh_table(keep_selection=True)
        self._refresh_validation()
        self._refresh_state()

    def _refresh_categories(self):
        current = self._selected_category()
        names = self.editor.categories()
        self._category_names = names
        self._syncing_category = True
        try:
            self.category_list.delete(0, "end")
            for name in names:
                if self.editor.category_is_object(name):
                    count = self.editor.category_card_count(name)
                    suffix = (" (off)" if not self.editor.category_enabled(name)
                              else "")
                    self.category_list.insert(
                        "end", f"{_display(name)} ({count}){suffix}")
                else:
                    self.category_list.insert(
                        "end", f"{_display(name)} (invalid)")
            if current in names:
                self.category_list.selection_set(names.index(current))
        finally:
            self._syncing_category = False
        self._update_category_controls()

    def _refresh_filter(self):
        names = self.editor.categories()
        self.filter_combo.configure(
            values=[ALL_CATEGORIES, *(_display(name) for name in names)])
        if self._filter_category not in names:
            self._filter_category = None
        self._set_filter(self._filter_category)

    def _refresh_validation(self):
        self._problems = self.editor.validate()
        blocking = [
            problem for problem in self._problems if is_blocking(problem)
        ]
        new_blocking = self.editor.new_blocking_problems(self._problems)
        self.problem_list.delete(0, "end")
        for problem in self._problems:
            prefix = "!" if is_blocking(problem) else "·"
            self.problem_list.insert(
                "end",
                f"{prefix} {_display(problem.label)}: "
                f"{_display(problem.message)}")
        warnings = len(self._problems) - len(blocking)
        label = f"Problems: {len(new_blocking)} to fix · {warnings} warning(s)"
        if blocking and not new_blocking:
            label += f" · {len(blocking)} already in the file"
        self.problem_label.configure(text=label)
        self._update_detail_hint()

    def _mark_changed(self, update_details=True):
        self._refresh_categories()
        self._refresh_filter()
        self._refresh_table(keep_selection=True, keep_view=True)
        self._refresh_validation()
        if update_details and self._current and not self._select_card(
                *self._current):
            self._clear_details()
        self._refresh_state()

    def _refresh_state(self):
        if self._closed:
            return
        dirty = self.editor.dirty
        name = _display(self.editor.path.name)
        marker = " *" if dirty else ""
        self.window.title(f"Deck editor - {name}{marker}")
        category_count = len(self.editor.categories())
        card_count = len(self.editor.card_entries())
        text = (
            f"{category_count} "
            f"{'category' if category_count == 1 else 'categories'}, "
            f"{card_count} card{'s' if card_count != 1 else ''}"
        )
        if dirty:
            text += " · unsaved changes"
        self.status_label.configure(text=text)

    # -- category actions ----------------------------------------------------

    def _selected_category(self):
        selection = self.category_list.curselection()
        if not selection:
            return None
        index = selection[0]
        if 0 <= index < len(self._category_names):
            return self._category_names[index]
        return None

    def _select_category_row(self, name):
        """Show ``name`` in the category list without changing the filter."""
        if self._syncing_category or name not in self._category_names:
            return
        index = self._category_names.index(name)
        self._syncing_category = True
        try:
            if self.category_list.curselection() != (index,):
                self.category_list.selection_clear(0, "end")
                self.category_list.selection_set(index)
                self.category_list.see(index)
        finally:
            self._syncing_category = False
        if self.editor.category_is_object(name):
            self.category_enabled_var.set(
                1 if self.editor.category_enabled(name) else 0)
        self._update_category_controls()

    def _on_category_selected(self):
        if self._syncing_category:
            return
        name = self._selected_category()
        if name is None:
            return
        self._commit_details()
        if name not in self._category_names:
            return
        # Committing can refresh the list and move its selection; put the
        # clicked category back before changing the filter.
        self._select_category_row(name)
        if not self.editor.category_is_object(name):
            self.category_enabled_var.set(0)
            self._update_category_controls()
            # Keep the table consistent with the selected category: a
            # non-object category has no cards the editor can show.
            self._set_filter(name)
            self._refresh_table(keep_selection=False)
            return
        self.category_enabled_var.set(
            1 if self.editor.category_enabled(name) else 0)
        self._set_filter(name)
        self._refresh_table(keep_selection=False)
        self._update_category_controls()

    def _update_category_controls(self):
        name = self._selected_category()
        state = "normal" if name is not None else "disabled"
        for button in (self.rename_category_button,
                       self.delete_category_button):
            button.configure(state=state)
        self.move_all_button.configure(
            state="normal"
            if name is not None and self.editor.category_is_object(name)
            else "disabled")
        self.category_enabled.configure(
            state="normal"
            if name is not None and self.editor.category_is_object(name)
            else "disabled")

    def _toggle_category_enabled(self):
        name = self._selected_category()
        if name is None or not self.editor.category_is_object(name):
            return
        enabled = bool(self.category_enabled_var.get())
        self._commit_details()
        try:
            self.editor.set_category_enabled(name, enabled)
        except EditorError as error:
            messagebox.showerror(
                "Cannot update category", _display(str(error)),
                parent=self.window)
            return
        self._mark_changed()

    def _add_category(self):
        self._commit_details()
        name = simpledialog.askstring(
            "Add category", "Category name:", parent=self.window)
        if not name:
            return
        try:
            name = self.editor.add_category(name)
        except EditorError as error:
            messagebox.showerror(
                "Cannot add category", _display(str(error)),
                parent=self.window)
            return
        self._refresh_all()
        if name in self._category_names:
            self.category_list.selection_clear(0, "end")
            self.category_list.selection_set(self._category_names.index(name))
            self._on_category_selected()
        self._refresh_state()

    def _rename_category(self):
        name = self._selected_category()
        if name is None:
            return
        self._commit_details()
        current_label = _display(name)
        new = simpledialog.askstring(
            "Rename category", "New name:", initialvalue=current_label,
            parent=self.window)
        if not new or new == current_label or new.strip() == name:
            return
        try:
            renamed = self.editor.rename_category(name, new)
        except EditorError as error:
            messagebox.showerror(
                "Cannot rename category", _display(str(error)),
                parent=self.window)
            return
        if self._filter_category == name:
            self._set_filter(renamed)
        if self._current is not None and self._current[0] == name:
            self._current = (renamed, self._current[1])
        self._mark_changed()
        if renamed in self._category_names:
            self.category_list.selection_clear(0, "end")
            self.category_list.selection_set(
                self._category_names.index(renamed))
        self._update_category_controls()

    def _delete_category(self):
        name = self._selected_category()
        if name is None:
            return
        self._commit_details()
        count = self.editor.category_card_count(name)
        move_to = None
        if count:
            answer = messagebox.askyesnocancel(
                "Delete category",
                f"Delete {_display(repr(name))} and its {count} card(s)?\n\n"
                "Yes - delete the cards too\n"
                "No - move the cards to another category\n"
                "Cancel - keep the category",
                parent=self.window)
            if answer is None:
                return
            if not answer:
                others = [
                    item for item in self.editor.categories()
                    if item != name and self.editor.category_is_object(item)
                ]
                move_to = self._ask_category(
                    "Move cards", "Move the cards to:", others)
                if move_to is None:
                    return
        elif not messagebox.askyesno(
                "Delete category",
                f"Delete the empty category {_display(repr(name))}?",
                parent=self.window):
            return
        try:
            moved = self.editor.delete_category(name, move_to)
        except EditorError as error:
            messagebox.showerror(
                "Cannot delete category", _display(str(error)),
                parent=self.window)
            return
        self._clear_details()
        if self._filter_category == name:
            self._set_filter(move_to)
        self._mark_changed()
        if moved:
            self.status_label.configure(
                text=f"Moved {moved} card(s) to {_display(move_to)}")

    def _move_all_cards(self):
        name = self._selected_category()
        if name is None:
            return
        self._commit_details()
        others = [
            item for item in self.editor.categories()
            if item != name and self.editor.category_is_object(item)
        ]
        destination = self._ask_category(
            "Move all cards",
            f"Move every card from {_display(repr(name))} to:", others)
        if destination is None:
            return
        try:
            moved = self.editor.move_all_cards(name, destination)
        except EditorError as error:
            messagebox.showerror(
                "Cannot move cards", _display(str(error)),
                parent=self.window)
            return
        self._clear_details()
        if self._filter_category == name:
            self._set_filter(destination)
        self._refresh_all()
        self.status_label.configure(
            text=f"Moved {moved} card(s) to {_display(destination)}")

    def _ask_category(self, title, prompt, names):
        """Small modal list of category names; returns the choice or None."""
        if not names:
            messagebox.showinfo(
                title, "There is no other category to move to.",
                parent=self.window)
            return None
        dialog = tk.Toplevel(self.window)
        dialog.title(title)
        dialog.transient(self.window)
        dialog.resizable(False, False)
        apply_theme(dialog)
        tk.Label(dialog, text=prompt, bg=THEME_BG, fg=THEME_FG,
                 anchor="w").pack(fill="x", padx=ui(12), pady=ui((10, 4)))
        var = tk.StringVar(value=_display(names[0]))
        combo = ttk.Combobox(
            dialog, textvariable=var,
            values=[_display(name) for name in names],
            state="readonly", width=30)
        combo.current(0)
        combo.pack(fill="x", padx=ui(12))
        choice = {"value": None}

        def accept():
            index = combo.current()
            if 0 <= index < len(names):
                choice["value"] = names[index]
            dialog.destroy()

        buttons = tk.Frame(dialog)
        buttons.pack(fill="x", padx=ui(12), pady=ui(10))
        tk.Button(buttons, text="OK", command=accept).pack(side="right")
        tk.Button(buttons, text="Cancel",
                  command=dialog.destroy).pack(side="right", padx=ui(6))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.grab_set()
        dialog.wait_window()
        self.window.grab_set()
        return choice["value"]

    # -- card actions --------------------------------------------------------

    def _target_category(self):
        entry = self._selected_entry()
        if entry is not None:
            return entry.category
        # Add where the table is filtered when no row is selected.
        filtered = self._filter_category
        if filtered is not None and self.editor.category_is_object(filtered):
            return filtered
        name = self._selected_category()
        if name is not None and self.editor.category_is_object(name):
            return name
        names = [item for item in self.editor.categories()
                 if self.editor.category_is_object(item)]
        return names[0] if names else None

    def _add_card(self):
        self._commit_details()
        category = self._target_category()
        if category is None:
            messagebox.showinfo(
                "Add card", "Create a category before adding a card.",
                parent=self.window)
            return
        result = _ask_new_card(
            self.window, category, self.editor.next_card_id(),
            self.editor.all_card_ids())
        if result is None:
            return
        key, front_text, back_text = result
        try:
            key = self.editor.add_card(category, key, {
                "front": {"text": front_text},
                "back": {"text": back_text},
            })
        except EditorError as error:
            messagebox.showerror(
                "Cannot add card", _display(str(error)),
                parent=self.window)
            return
        self._set_filter(category)
        self._refresh_all()
        self._select_card(category, key)
        self._focus_details()

    def _edit_card(self):
        self._commit_details()
        entry = self._selected_entry()
        if entry is None:
            return
        if not entry.is_object:
            messagebox.showinfo(
                "Edit card",
                "This card is not a JSON object and cannot be edited as a card.",
                parent=self.window)
            return
        used_ids = {item.key for item in self.editor.card_entries()
                    if item.key != entry.key}
        result = _NewCardDialog(
            self.window, entry.category, entry.key, used_ids,
            front_text=entry.value("front.text"),
            back_text=entry.value("back.text"),
            title="Edit card", focus_field=1,
        ).result
        if result is None:
            return
        key, front_text, back_text = result
        try:
            target_key = key
            if key != entry.key:
                target_key = self.editor.rename_card(entry.category, entry.key, key)
            self.editor.set_face_field(
                entry.category, target_key, "front", "text", front_text)
            self.editor.set_face_field(
                entry.category, target_key, "back", "text", back_text)
        except EditorError as error:
            messagebox.showerror(
                "Cannot edit card", _display(str(error)),
                parent=self.window)
            return
        self._current = (entry.category, target_key)
        self._refresh_all()
        self._select_card(entry.category, target_key)
        self._focus_details()

    def _rename_card_id(self):
        self._commit_details()
        entry = self._selected_entry()
        if entry is None:
            return
        new = simpledialog.askstring(
            "Rename card ID",
            f"New ID for {_display(repr(entry.key))}:",
            initialvalue=_display(entry.key),
            parent=self.window,
        )
        if new is None:
            return
        if new.strip() == entry.key:
            return
        try:
            key = self.editor.rename_card(entry.category, entry.key, new)
        except EditorError as error:
            messagebox.showerror(
                "Cannot rename card", _display(str(error)),
                parent=self.window)
            return
        self._current = (entry.category, key)
        self._refresh_all()
        self._select_card(entry.category, key)

    def _duplicate_card(self):
        self._commit_details()
        entry = self._selected_entry()
        if entry is None:
            return
        try:
            key = self.editor.duplicate_card(entry.category, entry.key)
        except EditorError as error:
            messagebox.showerror(
                "Cannot duplicate card", _display(str(error)),
                parent=self.window)
            return
        self._set_filter(entry.category)
        self._refresh_all()
        self._select_card(entry.category, key)

    def _delete_card(self):
        self._commit_details()
        entry = self._selected_entry()
        if entry is None:
            return
        if not messagebox.askyesno(
                "Delete card",
                f"Delete card {_display(repr(entry.key))} from "
                f"{_display(repr(entry.category))}?",
                parent=self.window):
            return
        try:
            self.editor.delete_card(entry.category, entry.key)
        except EditorError as error:
            messagebox.showerror(
                "Cannot delete card", _display(str(error)),
                parent=self.window)
            return
        self._clear_details()
        self._refresh_all()

    def _move_card(self):
        self._commit_details()
        entry = self._selected_entry()
        if entry is None:
            return
        others = [
            item for item in self.editor.categories()
            if item != entry.category
            and self.editor.category_is_object(item)
        ]
        destination = self._ask_category(
            "Move card",
            f"Move card {_display(repr(entry.key))} to:", others)
        if destination is None:
            return
        try:
            self.editor.move_card(entry.category, entry.key, destination)
        except EditorError as error:
            messagebox.showerror(
                "Cannot move card", _display(str(error)),
                parent=self.window)
            return
        self._clear_details()
        self._set_filter(destination)
        self._refresh_all()
        self._select_card(destination, entry.key)

    def _reset_progress(self):
        self._commit_details()
        entry = self._selected_entry()
        if entry is None:
            return
        if not messagebox.askyesno(
                "Reset progress",
                f"Clear the score, counters and review date of card "
                f"{_display(repr(entry.key))}?",
                parent=self.window):
            return
        try:
            self.editor.reset_progress(entry.category, entry.key)
        except EditorError as error:
            messagebox.showerror(
                "Cannot reset progress", _display(str(error)),
                parent=self.window)
            return
        self._refresh_all()
        self._select_card(entry.category, entry.key)

    # -- media ---------------------------------------------------------------

    def _media_path(self, side, field):
        if self._current is None:
            return None
        category, key = self._current
        try:
            value = self.editor.face_field(category, key, side, field)
        except EditorError:
            return None
        if not value:
            return None
        # Keep the path exactly as stored: the loader and validator do not
        # trim it, and filenames may legitimately start or end with spaces.
        return self.editor.path.parent / value

    def _play_audio(self, side):
        self._commit_details()
        path = self._media_path(side, "audio")
        if path is None:
            messagebox.showinfo(
                "Audio", "This face has no audio path yet.",
                parent=self.window)
            return
        if not audio_available():
            messagebox.showinfo(
                "Audio",
                "Audio playback needs the pygame package.",
                parent=self.window)
            return
        if not _file_exists(path):
            messagebox.showerror(
                "Audio", f"No such file: {_display(path)}", parent=self.window)
            return
        try:
            play_audio(path)
        except RuntimeError as error:
            messagebox.showerror(
                "Cannot play audio", _display(str(error)),
                parent=self.window)

    def _preview_image(self, side):
        self._commit_details()
        path = self._media_path(side, "image")
        if path is None:
            messagebox.showinfo(
                "Image", "This face has no image path yet.",
                parent=self.window)
            return
        if not image_available():
            messagebox.showinfo(
                "Image", "Image preview needs the Pillow package.",
                parent=self.window)
            return
        if not _file_exists(path):
            messagebox.showerror(
                "Image", f"No such file: {_display(path)}", parent=self.window)
            return
        forget_image(path)
        dialog = tk.Toplevel(self.window)
        dialog.title(f"Image - {_display(path.name)}")
        dialog.transient(self.window)
        apply_theme(dialog)
        size = (ui(800), ui(600))
        image_frame(dialog, str(path), width=size[0], height=size[1],
                    max_size=size).pack(padx=ui(8), pady=ui(8))
        tk.Button(dialog, text="Close", command=dialog.destroy).pack(
            pady=ui((0, 8)))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)

    # -- problems ------------------------------------------------------------

    def _validate_now(self):
        self._commit_details()
        self._refresh_validation()
        self.status_label.configure(
            text=f"{len(self._problems)} problem(s) found")

    def _jump_to_problem(self):
        selection = self.problem_list.curselection()
        if not selection:
            return
        index = selection[0]
        if not 0 <= index < len(self._problems):
            return
        problem = self._problems[index]
        if not problem.category:
            return
        self._commit_details()
        self.search_var.set("")
        if problem.category in self.editor.categories():
            self._set_filter(problem.category)
            self._refresh_table(keep_selection=False)
        if problem.card and self._select_card(problem.category, problem.card):
            self._focus_details()

    # -- saving and closing --------------------------------------------------

    def _save(self):
        self._apply_details()
        problems = self.editor.validate()
        new_blocking = self.editor.new_blocking_problems(problems)
        if new_blocking:
            self._refresh_validation()
            self._show_problem_list(
                "Cannot save yet",
                "Fix these problems first:",
                new_blocking,
            )
            return
        warnings = [
            problem for problem in problems if not is_blocking(problem)
        ]
        if warnings and not self._confirm_problems(
                "Save with warnings?",
                f"The deck has {len(warnings)} warning(s). Save anyway?",
                warnings,
        ):
            return
        if self.editor.has_comments and not self._comments_ack:
            if not messagebox.askyesno(
                    "Comments are not kept",
                    "This file contains # comments. They are not written "
                    "back when the deck is saved. Save anyway?",
                    parent=self.window):
                return
            self._comments_ack = True

        force = False
        while True:
            try:
                self.editor.save(force=force)
            except EditorConflict:
                answer = messagebox.askyesno(
                    "Deck changed on disk",
                    f"{_display(str(self.editor.path))} was changed by "
                    "another program after this editor opened it.\n\n"
                    "Overwrite that version?",
                    parent=self.window)
                if not answer:
                    return
                force = True
                continue
            except EditorError as error:
                messagebox.showerror(
                    "Cannot save deck", _display(str(error)),
                    parent=self.window)
                return
            break

        self.saved = True
        stop_audio()
        self._remember_geometry()
        if self.on_saved is not None:
            self.on_saved(self.editor.path)
        self._closed = True
        self.window.destroy()

    def _confirm_problems(self, title, question, problems):
        text = "\n".join(
            f"{_display(problem.label)}: {_display(problem.message)}"
            for problem in problems[:DIALOG_MAX_LINES]
        )
        if len(problems) > DIALOG_MAX_LINES:
            text += f"\n…and {len(problems) - DIALOG_MAX_LINES} more."
        return messagebox.askyesno(
            title, f"{question}\n\n{text}", parent=self.window)

    def _show_problem_list(self, title, intro, problems):
        text = "\n".join(
            f"{_display(problem.label)}: {_display(problem.message)}"
            for problem in problems[:DIALOG_MAX_LINES]
        )
        if len(problems) > DIALOG_MAX_LINES:
            text += f"\n…and {len(problems) - DIALOG_MAX_LINES} more."
        messagebox.showerror(title, f"{intro}\n\n{text}",
                             parent=self.window)

    def _remember_geometry(self):
        changed = remember_window_preferences(
            self.window, self.preferences, "deck_editor")
        if changed and self.persist:
            try:
                save_preferences(self.preferences, self.preferences_path)
            except (OSError, UnicodeError, ValueError):
                pass

    def _on_close(self):
        if self._closed:
            return
        self._apply_details()
        if self.editor.dirty:
            if not messagebox.askyesno(
                    "Discard changes?",
                    "Close the editor and discard unsaved changes?",
                    parent=self.window):
                return
        elif self.editor.is_new:
            if not messagebox.askyesno(
                    "Delete new deck?",
                    "Close the editor and delete this new empty deck?",
                    parent=self.window):
                return
        stop_audio()
        self._remember_geometry()
        if self.editor.is_new:
            self.editor.discard_new_file()
        self._closed = True
        self.window.destroy()


def _file_exists(path):
    try:
        return path.is_file()
    except (OSError, UnicodeError, ValueError):
        return False


class _NewCardDialog:
    """Ask for a card id and its two text sides."""

    def __init__(self, parent, category, card_id, used_ids=(), *,
                 front_text="", back_text="", title="Add card",
                 focus_field=1):
        self.result = None
        self.used_ids = set(used_ids)
        dialog = tk.Toplevel(parent)
        self.dialog = dialog
        dialog.title(title)
        dialog.transient(parent)
        dialog.resizable(False, False)
        apply_theme(dialog)

        body = tk.Frame(dialog)
        body.pack(fill="both", expand=True, padx=ui(12), pady=ui(10))
        body.columnconfigure(1, weight=1)

        tk.Label(body, text=f"Category: {_display(category)}",
                 fg=THEME_FG_DIM, bg=THEME_BG).grid(
            column=0, row=0, columnspan=2, sticky="w", pady=ui((0, 6)))

        self.id_var = tk.StringVar(value=card_id)
        self.front_var = tk.StringVar(value=front_text)
        self.back_var = tk.StringVar(value=back_text)
        self.error_var = tk.StringVar()

        rows = (
            ("ID", self.id_var, "card_id"),
            ("Front text", self.front_var, "face_text"),
            ("Back text", self.back_var, "face_text"),
        )
        self.entries = []
        for index, (label, var, tip) in enumerate(rows, start=1):
            tk.Label(body, text=label, bg=THEME_BG, fg=THEME_FG).grid(
                column=0, row=index, sticky="w", pady=ui(4))
            entry = tk.Entry(
                body, textvariable=var, bg=THEME_FIELD_BG, fg=THEME_FG,
                insertbackground=THEME_FG, relief=tk.SOLID, borderwidth=1,
                width=40)
            entry.grid(column=1, row=index, sticky="ew", padx=ui((6, 0)),
                       pady=ui(4))
            add_tooltip(entry, EDITOR_TOOLTIPS[tip])
            self.entries.append(entry)
        tk.Label(body, textvariable=self.error_var, fg=THEME_DANGER,
                 bg=THEME_BG, wraplength=ui(360), justify="left").grid(
            column=0, row=4, columnspan=2, sticky="w", pady=ui((4, 0)))

        buttons = tk.Frame(dialog)
        buttons.pack(fill="x", padx=ui(12), pady=ui((0, 10)))
        tk.Button(buttons, text="OK", command=self._accept).pack(side="right")
        tk.Button(buttons, text="Cancel",
                  command=dialog.destroy).pack(side="right", padx=ui(6))
        dialog.bind("<Return>", lambda _event: self._accept())
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        focus = max(0, min(focus_field, len(self.entries) - 1))
        self.entries[focus].focus_set()
        dialog.grab_set()
        dialog.wait_window()
        parent.grab_set()

    def _accept(self):
        key = self.id_var.get().strip()
        front = self.front_var.get().strip()
        back = self.back_var.get().strip()
        if not key:
            self.error_var.set("Card id cannot be empty.")
            return
        if key in self.used_ids:
            self.error_var.set(
                f"Card id {_display(repr(key))} is already used in this deck.")
            return
        if not front:
            self.error_var.set("Front text cannot be empty.")
            return
        if not back:
            self.error_var.set("Back text cannot be empty.")
            return
        self.result = (key, front, back)
        self.dialog.destroy()


def _ask_new_card(parent, category, next_id, used_ids=()):
    return _NewCardDialog(parent, category, next_id, used_ids).result


def create_and_edit_deck(parent, preferences=None, persist=True, on_saved=None,
                         preferences_path=None):
    """Ask for a path, create an empty deck, then edit it. Returns True if saved."""
    path = filedialog.asksaveasfilename(
        parent=parent,
        title="Create new deck",
        defaultextension=".json",
        confirmoverwrite=False,
        filetypes=[("JSON", "*.json"), ("All files", "*")],
    )
    if not path:
        return False
    target = Path(path)
    if target.exists():
        # Replacing a deck would destroy it; offer to edit it instead.
        if not messagebox.askyesno(
                "Deck already exists",
                f"{target} already exists.\n\nOpen it in the editor instead?",
                parent=parent):
            return False
        return show_deck_editor(
            parent, target, preferences=preferences, persist=persist,
            on_saved=on_saved, preferences_path=preferences_path)
    try:
        created = create_deck(target)
    except EditorError as error:
        messagebox.showerror(
            "Cannot create deck", _display(str(error)), parent=parent)
        return False
    return show_deck_editor(
        parent, created, preferences=preferences, persist=persist,
        on_saved=on_saved, is_new=True,
        preferences_path=preferences_path)
