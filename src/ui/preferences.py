"""App preferences dialog."""

from copy import deepcopy

import tkinter as tk
from tkinter import messagebox, ttk

try:
    from ..app_preferences import (
        CHOICE_DISTRACTOR_SOURCES, DEFAULT_KEYBOARD_SHORTCUTS,
        DEFAULT_PREFERENCES, DEFAULT_SCORE_DELTAS,
        GRADES, IMAGE_DISPLAY_MODES, KEYBOARD_SHORTCUT_ACTIONS,
        STATUS_POSITIONS, clear_remembered_files, load_preferences,
        save_preferences,
    )
    from ..editor import (
        COLUMNS, EDITOR_COLUMN_LAYOUTS, normalize_hidden_columns,
    )
    from ..errors import SettingsError
    from ..session import normalize_settings
    from .helpers.theme import (
        THEME_ACCENT, THEME_BG, THEME_FG, THEME_FG_DIM,
        THEME_FONT, THEME_FONT_BOLD, THEME_FONT_SMALL, apply_theme, ui,
    )
    from ..i18n import (
        available_languages, language_display, set_language, tr,
    )
    from .helpers.shortcuts import normalize_shortcut
    from .helpers.tooltips import APP_SETTING_TOOLTIPS, add_tooltip
except ImportError:  # started as a script from src/ui
    from app_preferences import (
        CHOICE_DISTRACTOR_SOURCES, DEFAULT_KEYBOARD_SHORTCUTS,
        DEFAULT_PREFERENCES, DEFAULT_SCORE_DELTAS,
        GRADES, IMAGE_DISPLAY_MODES, KEYBOARD_SHORTCUT_ACTIONS,
        STATUS_POSITIONS, clear_remembered_files, load_preferences,
        save_preferences,
    )
    from editor import (
        COLUMNS, EDITOR_COLUMN_LAYOUTS, normalize_hidden_columns,
    )
    from src.errors import SettingsError
    from src.session import normalize_settings
    from helpers.theme import (
        THEME_ACCENT, THEME_BG, THEME_FG, THEME_FG_DIM,
        THEME_FONT, THEME_FONT_BOLD, THEME_FONT_SMALL, apply_theme, ui,
    )
    from i18n import (
        available_languages, language_display, set_language, tr,
    )
    from helpers.shortcuts import normalize_shortcut
    from helpers.tooltips import APP_SETTING_TOOLTIPS, add_tooltip


DISTRACTOR_SOURCE_LABELS = {
    "deck_wide": "Deck-wide sourcing",
    "score_filter": "Cards matching the exercise score filter",
    "current_category": "Current category",
    "score_band": "Score band around the correct card (+/-10)",
}
SHORTCUT_LABELS = {
    "reveal": "Reveal / confirm",
    "reveal_alt": "Reveal (alternate)",
    "skip": "Skip card",
    "quit": "Quit exercise",
    "grade_impossible": "Grade: Impossible",
    "grade_hard": "Grade: Hard",
    "grade_medium": "Grade: Medium",
    "grade_light": "Grade: Light",
    "grade_easy": "Grade: Easy",
    **{f"choice_{index}": f"Choice {index}" for index in range(1, 11)},
    **{f"tab_{index}": f"Tab {index}" for index in range(1, 5)},
    "editor_save": "Save deck",
    "editor_add_card": "Add card",
    "editor_add_category": "Add category",
    "editor_edit_card": "Edit card",
    "editor_rename_id": "Rename card ID",
    "editor_validate": "Validate deck",
    "editor_find": "Find in editor",
}


def show_preferences(parent, preferences=None, path=None, persist=True):
    """Open the app preferences window and wait until it is closed.

    A supplied preferences dict is copied for editing and updated in place on
    Save. ``path`` selects the file to read/write; ``persist=False`` keeps an
    injected dict in memory only.
    """
    source = preferences
    preferences = deepcopy(source) if source is not None else load_preferences(path)
    language_codes = available_languages()
    language_by_display = {language_display(code): code for code in language_codes}
    requested_language = preferences.get("language", DEFAULT_PREFERENCES["language"])
    if requested_language not in language_codes:
        requested_language = DEFAULT_PREFERENCES["language"]

    window = tk.Toplevel(parent)
    window.title("DeskCard - Preferences")
    window.resizable(False, False)
    window.transient(parent)
    apply_theme(window)

    language = tk.StringVar(value=language_display(requested_language))
    opacity = tk.IntVar(value=preferences["exercise_opacity"])
    show_skip_quit = tk.IntVar(value=int(preferences["show_skip_quit"]))
    restrict_close = tk.IntVar(value=int(preferences["restrict_exercise_close"]))
    confirm_quit_reset = tk.IntVar(value=int(preferences["confirm_quit_reset"]))
    show_time_passed = tk.IntVar(value=int(preferences["show_time_passed"]))
    show_cards_in_batch = tk.IntVar(value=int(preferences["show_cards_in_batch"]))
    show_session_batches = tk.IntVar(value=int(preferences["show_session_batches"]))
    status_position = tk.StringVar(value=preferences["status_position"])
    shortcut_vars = {
        action: tk.StringVar(
            value=preferences["keyboard_shortcuts"].get(
                action, DEFAULT_KEYBOARD_SHORTCUTS[action]))
        for action in KEYBOARD_SHORTCUT_ACTIONS
    }
    remember_geometry = tk.IntVar(value=int(preferences["remember_geometry"]))
    remember_position = tk.IntVar(value=int(preferences["remember_position"]))
    always_on_top = tk.IntVar(value=int(preferences["exercise_always_on_top"]))
    auto_deck = tk.IntVar(value=int(preferences["auto_load_last_deck"]))
    auto_settings = tk.IntVar(value=int(preferences["auto_load_last_settings"]))
    image_mode = tk.StringVar(value=preferences["image_display_mode"])
    max_width = tk.StringVar(value=str(preferences["max_image_width"]))
    max_height = tk.StringVar(value=str(preferences["max_image_height"]))
    font_scale = tk.IntVar(value=preferences["font_scale"])
    debug_log = tk.IntVar(value=int(preferences["enable_debug_log"]))
    randomize_exercises = tk.IntVar(value=int(preferences["randomize_exercises"]))
    randomize_prompt_content = tk.IntVar(
        value=int(preferences["randomize_prompt_content"]))
    randomize_answer_content = tk.IntVar(
        value=int(preferences["randomize_answer_content"]))
    distractor_source = tk.StringVar(
        value=preferences["choose_distractor_source"])
    count_all_directions = tk.IntVar(value=int(preferences["count_all_directions"]))
    count_random_direction = tk.IntVar(
        value=int(preferences["count_random_direction"]))
    default_global_vars = {
        key: tk.StringVar(value=preferences["default_global_settings"][key])
        for key in ("delay", "session", "batch", "jitter")
    }
    last_deck_text = tk.StringVar(value=preferences.get("last_deck") or "(none)")
    last_settings_text = tk.StringVar(value=preferences.get("last_settings") or "(none)")
    recent_decks_text = tk.StringVar(
        value=f"{len(preferences.get('recent_decks', []))} deck(s)")
    score_vars = {
        grade: tk.IntVar(value=preferences["score_deltas"][grade])
        for grade in GRADES
    }
    editor_layout = tk.StringVar(
        value=preferences.get("editor_column_layout", "global"))
    hidden_columns = set(normalize_hidden_columns(
        preferences.get("editor_hidden_columns",
                        DEFAULT_PREFERENCES["editor_hidden_columns"])))
    column_vars = {
        column.key: tk.IntVar(value=0 if column.key in hidden_columns else 1)
        for column in COLUMNS
    }

    notebook = ttk.Notebook(window)
    notebook.pack(fill="both", expand=True, padx=ui(20), pady=ui(16))

    check_options = dict(
        bg=THEME_BG, fg=THEME_FG, selectcolor=THEME_BG,
        activebackground=THEME_BG, activeforeground=THEME_FG, anchor="w",
    )

    def tip(widget, key):
        add_tooltip(widget, APP_SETTING_TOOLTIPS[key])
        return widget

    def make_tab(text):
        frame = tk.Frame(notebook, bg=THEME_BG)
        notebook.add(frame, text=text)
        canvas = tk.Canvas(frame, bg=THEME_BG, highlightthickness=0)
        scrollbar = tk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        body = tk.Frame(canvas, bg=THEME_BG)
        window_id = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>",
                  lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda event: canvas.itemconfigure(window_id, width=event.width))
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        body.columnconfigure(1, weight=1)
        return body, canvas

    def bind_wheel(widget, canvas):
        # Windows/macOS report delta; X11 reports button 4/5.
        widget.bind(
            "<MouseWheel>",
            lambda event: canvas.yview_scroll(-1 if event.delta > 0 else 1, "units"),
        )
        widget.bind(
            "<Button-4>", lambda _event: canvas.yview_scroll(-1, "units"))
        widget.bind(
            "<Button-5>", lambda _event: canvas.yview_scroll(1, "units"))
        for child in widget.winfo_children():
            bind_wheel(child, canvas)

    exercise, exercise_canvas = make_tab(tr("preferences.tab_exercise"))
    window_tab, window_canvas = make_tab(tr("preferences.tab_window"))
    startup, startup_canvas = make_tab(tr("preferences.tab_startup"))
    images, images_canvas = make_tab(tr("preferences.tab_images"))
    advanced, advanced_canvas = make_tab(tr("preferences.tab_advanced"))
    editor_tab, editor_canvas = make_tab(tr("preferences.tab_editor"))
    shortcuts_tab, shortcuts_canvas = make_tab(tr("preferences.tab_shortcuts"))

    tip(tk.Label(exercise, text="Exercise window opacity", font=THEME_FONT_BOLD,
                 bg=THEME_BG, fg=THEME_FG), "exercise_opacity").grid(
        row=0, column=0, columnspan=2, sticky="w")
    tip(tk.Scale(
        exercise, from_=10, to=100, orient="horizontal", variable=opacity,
        bg=THEME_BG, fg=THEME_FG, highlightbackground=THEME_BG,
        troughcolor=THEME_BG, length=ui(260),
    ), "exercise_opacity").grid(
        row=1, column=0, columnspan=2, sticky="ew", pady=ui((6, 12)))

    tip(tk.Checkbutton(exercise, text="Show \"Skip\" / \"Quit\"",
                       variable=show_skip_quit, **check_options),
        "show_skip_quit").grid(
        row=2, column=0, sticky="w", pady=ui(4), padx=ui((0, 12)))
    tip(tk.Checkbutton(exercise, text="Restrict closing exercise",
                       variable=restrict_close, **check_options),
        "restrict_exercise_close").grid(row=2, column=1, sticky="w", pady=ui(4))
    tip(tk.Checkbutton(exercise, text="Confirm on quit/reset",
                       variable=confirm_quit_reset, **check_options),
        "confirm_quit_reset").grid(
        row=3, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tip(tk.Checkbutton(exercise, text="Randomize exercises",
                       variable=randomize_exercises, **check_options),
        "randomize_exercises").grid(
        row=4, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tip(tk.Checkbutton(exercise, text="Randomize prompt content",
                       variable=randomize_prompt_content, **check_options),
        "randomize_prompt_content").grid(
        row=5, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tip(tk.Checkbutton(exercise, text="Randomize answer content",
                       variable=randomize_answer_content, **check_options),
        "randomize_answer_content").grid(
        row=6, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tip(tk.Label(exercise, text="Choose distractor source", font=THEME_FONT,
                 bg=THEME_BG, fg=THEME_FG_DIM),
        "choose_distractor_source").grid(
        row=7, column=0, sticky="w", pady=ui((6, 0)))
    source_menu = tk.OptionMenu(
        exercise, distractor_source, *CHOICE_DISTRACTOR_SOURCES)
    for index, key in enumerate(CHOICE_DISTRACTOR_SOURCES):
        source_menu["menu"].entryconfigure(
            index, label=DISTRACTOR_SOURCE_LABELS[key])
    tip(source_menu, "choose_distractor_source").grid(
        row=7, column=1, sticky="e", pady=ui((6, 0)))

    tk.Label(exercise, text="Session status", font=THEME_FONT_BOLD,
             bg=THEME_BG, fg=THEME_FG).grid(
        row=8, column=0, columnspan=2, sticky="w", pady=ui((10, 4)))
    tip(tk.Checkbutton(exercise, text="Show \"time passed: \"",
                       variable=show_time_passed, **check_options),
        "show_time_passed").grid(
        row=9, column=0, columnspan=2, sticky="ew", pady=ui(2))
    tip(tk.Checkbutton(exercise, text="Show \"cards in batch: \"",
                       variable=show_cards_in_batch, **check_options),
        "show_cards_in_batch").grid(
        row=10, column=0, columnspan=2, sticky="ew", pady=ui(2))
    tip(tk.Checkbutton(exercise, text="Show \"session batches: \"",
                       variable=show_session_batches, **check_options),
        "show_session_batches").grid(
        row=11, column=0, columnspan=2, sticky="ew", pady=ui(2))
    tip(tk.Label(exercise, text="Position", font=THEME_FONT,
                 bg=THEME_BG, fg=THEME_FG_DIM), "status_position").grid(
        row=12, column=0, sticky="w", pady=ui((6, 0)))
    tip(tk.OptionMenu(exercise, status_position, *STATUS_POSITIONS),
        "status_position").grid(row=12, column=1, sticky="e", pady=ui((6, 0)))

    score_frame = tk.Frame(exercise, bg=THEME_BG)
    score_frame.grid(row=13, column=0, columnspan=2, sticky="w", pady=ui((10, 4)))
    tk.Label(score_frame, text="Score change", font=THEME_FONT_BOLD,
             bg=THEME_BG, fg=THEME_FG).grid(
        row=0, column=0, columnspan=len(GRADES), sticky="w")
    for column, grade in enumerate(GRADES):
        tip(tk.Label(score_frame, text=grade.title(), font=THEME_FONT_SMALL,
                     bg=THEME_BG, fg=THEME_FG_DIM),
            f"score_deltas.{grade}").grid(
            row=1, column=column, padx=ui((0 if column == 0 else 4, 0)))
        tip(tk.Entry(score_frame, textvariable=score_vars[grade], width=5,
                     justify="center"), f"score_deltas.{grade}").grid(
            row=2, column=column, padx=ui((0 if column == 0 else 4, 0)),
            pady=ui((2, 0)))

    tip(tk.Label(window_tab, text=tr("settings.language"), font=THEME_FONT_BOLD,
                 bg=THEME_BG, fg=THEME_FG), "language").grid(
        row=0, column=0, columnspan=2, sticky="w")
    tip(tk.OptionMenu(
        window_tab, language, *language_by_display),
        "language").grid(
        row=1, column=0, columnspan=2, sticky="w", pady=ui((6, 4)))
    tk.Label(window_tab, text=tr("settings.language_hint"), font=THEME_FONT,
             bg=THEME_BG, fg=THEME_FG_DIM, wraplength=ui(280),
             justify="left").grid(
        row=2, column=0, columnspan=2, sticky="w", pady=ui((0, 6)))

    tip(tk.Checkbutton(window_tab, text=tr("preferences.window_geometry"),
                       variable=remember_geometry, **check_options),
        "remember_geometry").grid(
        row=3, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tip(tk.Checkbutton(window_tab, text=tr("preferences.window_position"),
                       variable=remember_position, **check_options),
        "remember_position").grid(
        row=4, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tip(tk.Checkbutton(window_tab, text=tr("preferences.always_on_top"),
                       variable=always_on_top, **check_options),
        "exercise_always_on_top").grid(
        row=5, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tk.Label(
        window_tab,
        text=tr("preferences.window_position_note"),
        font=THEME_FONT, bg=THEME_BG, fg=THEME_FG_DIM,
        wraplength=ui(280), justify="left",
    ).grid(row=6, column=0, columnspan=2, sticky="w", pady=ui((10, 4)))

    def clear_remembered():
        clear_remembered_files(preferences)
        last_deck_text.set("(none)")
        last_settings_text.set("(none)")
        recent_decks_text.set("0 deck(s)")

    tip(tk.Checkbutton(startup, text="Auto-load last deck on startup",
                       variable=auto_deck, **check_options),
        "auto_load_last_deck").grid(
        row=0, column=0, columnspan=2, sticky="ew", pady=ui(2))
    tip(tk.Label(startup, textvariable=last_deck_text, font=THEME_FONT_SMALL,
                 bg=THEME_BG, fg=THEME_FG_DIM, wraplength=ui(280),
                 justify="left"), "last_deck").grid(
        row=1, column=0, columnspan=2, sticky="w", padx=ui((20, 0)))
    tip(tk.Checkbutton(startup, text="Auto-load last settings file on startup",
                       variable=auto_settings, **check_options),
        "auto_load_last_settings").grid(
        row=2, column=0, columnspan=2, sticky="ew", pady=ui(2))
    tip(tk.Label(startup, textvariable=last_settings_text, font=THEME_FONT_SMALL,
                 bg=THEME_BG, fg=THEME_FG_DIM, wraplength=ui(280),
                 justify="left"), "last_settings").grid(
        row=3, column=0, columnspan=2, sticky="w", padx=ui((20, 0)))

    tk.Label(startup, text="Default global settings", font=THEME_FONT_BOLD,
             bg=THEME_BG, fg=THEME_FG).grid(
        row=4, column=0, columnspan=2, sticky="w", pady=ui((10, 4)))
    for offset, (key, label) in enumerate((
        ("delay", "Delay:"), ("session", "Batches in session:"),
        ("batch", "Cards in batch:"), ("jitter", "Delay Jitter:"),
    )):
        row = 5 + offset
        tooltip_key = f"default_global_settings.{key}"
        tip(tk.Label(startup, text=label, font=THEME_FONT_SMALL,
                     bg=THEME_BG, fg=THEME_FG_DIM), tooltip_key).grid(
            row=row, column=0, sticky="w")
        tip(tk.Entry(startup, textvariable=default_global_vars[key], width=12),
            tooltip_key).grid(row=row, column=1, sticky="e")

    tk.Label(startup, text="Remembered files", font=THEME_FONT_BOLD,
             bg=THEME_BG, fg=THEME_FG).grid(
        row=9, column=0, columnspan=2, sticky="w", pady=ui((10, 4)))
    tip(tk.Label(startup, textvariable=recent_decks_text, font=THEME_FONT_SMALL,
                 bg=THEME_BG, fg=THEME_FG_DIM), "recent_decks").grid(
        row=10, column=0, sticky="w", pady=ui((4, 0)))
    tip(tk.Button(startup, text="Clear remembered files",
                  command=clear_remembered), "clear_remembered_files").grid(
        row=10, column=1, sticky="e", pady=ui((4, 0)))

    tip(tk.Label(images, text="Image display mode", font=THEME_FONT,
                 bg=THEME_BG, fg=THEME_FG_DIM), "image_display_mode").grid(
        row=0, column=0, sticky="w", pady=ui((10, 0)))
    tip(tk.OptionMenu(images, image_mode, *IMAGE_DISPLAY_MODES),
        "image_display_mode").grid(row=0, column=1, sticky="e", pady=ui((10, 0)))
    tk.Label(images, text="Max image size (0 = no limit)", font=THEME_FONT,
             bg=THEME_BG, fg=THEME_FG_DIM).grid(
        row=1, column=0, columnspan=2, sticky="w", pady=ui((8, 0)))
    tip(tk.Label(images, text="Width", font=THEME_FONT_SMALL,
                 bg=THEME_BG, fg=THEME_FG), "max_image_width").grid(
        row=2, column=0, sticky="w")
    tip(tk.Entry(images, textvariable=max_width, width=8),
        "max_image_width").grid(row=2, column=1, sticky="e")
    tip(tk.Label(images, text="Height", font=THEME_FONT_SMALL,
                 bg=THEME_BG, fg=THEME_FG), "max_image_height").grid(
        row=3, column=0, sticky="w", pady=ui((2, 0)))
    tip(tk.Entry(images, textvariable=max_height, width=8),
        "max_image_height").grid(row=3, column=1, sticky="e", pady=ui((2, 0)))

    tip(tk.Label(images, text="Font scale", font=THEME_FONT,
                 bg=THEME_BG, fg=THEME_FG_DIM), "font_scale").grid(
        row=4, column=0, sticky="w", pady=ui((10, 0)))
    tip(tk.Label(images, textvariable=font_scale, font=THEME_FONT_SMALL,
                 bg=THEME_BG, fg=THEME_FG), "font_scale").grid(
        row=4, column=1, sticky="e")
    tip(tk.Scale(
        images, from_=50, to=200, resolution=5, orient="horizontal",
        variable=font_scale, bg=THEME_BG, fg=THEME_FG,
        highlightbackground=THEME_BG, troughcolor=THEME_BG, length=ui(260),
    ), "font_scale").grid(
        row=5, column=0, columnspan=2, sticky="ew", pady=ui((4, 0)))

    tip(tk.Checkbutton(advanced, text="Enable debug log file",
                       variable=debug_log, **check_options),
        "enable_debug_log").grid(
        row=0, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tip(tk.Checkbutton(
        advanced, text="Increase direction counter in normal/reverse modes",
        variable=count_all_directions, **check_options),
        "count_all_directions").grid(
        row=1, column=0, columnspan=2, sticky="ew", pady=ui(4))
    tip(tk.Checkbutton(
        advanced, text="Increase direction counter in Random mode",
        variable=count_random_direction, **check_options),
        "count_random_direction").grid(
        row=2, column=0, columnspan=2, sticky="ew", pady=ui(4))

    tk.Label(editor_tab, text="Column layout", font=THEME_FONT_BOLD,
             bg=THEME_BG, fg=THEME_FG).grid(
        row=0, column=0, columnspan=2, sticky="w")
    for offset, (value, label) in enumerate((
        ("global", "One set for every deck"),
        ("per_deck", "Remember a set for each deck"),
    )):
        tip(tk.Radiobutton(
            editor_tab, text=label, value=value, variable=editor_layout,
            **check_options), "editor_column_layout").grid(
            row=1 + offset, column=0, columnspan=2, sticky="w", pady=ui(2))
    tk.Label(
        editor_tab,
        text="These are the default visible columns. The editor's Columns "
             "menu changes the active layout per deck when that is enabled.",
        font=THEME_FONT_SMALL, bg=THEME_BG, fg=THEME_FG_DIM,
        wraplength=ui(280), justify="left",
    ).grid(row=3, column=0, columnspan=2, sticky="w", pady=ui((4, 8)))

    def _keep_one_editor_column(key):
        if not any(variable.get() for variable in column_vars.values()):
            column_vars[key].set(1)

    tk.Label(editor_tab, text="Default visible columns", font=THEME_FONT_BOLD,
             bg=THEME_BG, fg=THEME_FG).grid(
        row=4, column=0, columnspan=2, sticky="w", pady=ui((4, 2)))
    for index, column in enumerate(COLUMNS):
        tip(tk.Checkbutton(
            editor_tab, text=column.label, variable=column_vars[column.key],
            command=lambda key=column.key: _keep_one_editor_column(key),
            **check_options),
            "editor_columns").grid(
            row=5 + index // 2, column=index % 2, sticky="w", pady=ui(1))
    reset_row = 5 + (len(COLUMNS) + 1) // 2
    tip(tk.Button(editor_tab, text="Reset columns",
                  command=lambda: _reset_editor_columns()),
        "editor_reset_columns").grid(
        row=reset_row, column=0, columnspan=2, sticky="w", pady=ui((8, 0)))

    reset_editor_layout = {"active": False}

    def _reset_editor_columns(clear_deck_layouts=False):
        reset_editor_layout["active"] = clear_deck_layouts
        default_hidden = set(normalize_hidden_columns(
            DEFAULT_PREFERENCES["editor_hidden_columns"]))
        for key, variable in column_vars.items():
            variable.set(0 if key in default_hidden else 1)

    shortcut_row = 0
    for group_title, actions in (
        ("Exercise", ["reveal", "reveal_alt", "skip", "quit"]),
        ("Anki grades", [
            "grade_impossible", "grade_hard", "grade_medium",
            "grade_light", "grade_easy",
        ]),
        ("Choose choices", [f"choice_{index}" for index in range(1, 11)]),
        ("Main window", [f"tab_{index}" for index in range(1, 5)]),
        ("Editor", [
            "editor_save", "editor_add_card", "editor_add_category",
            "editor_edit_card", "editor_rename_id", "editor_validate",
            "editor_find",
        ]),
    ):
        tk.Label(shortcuts_tab, text=group_title, font=THEME_FONT_BOLD,
                 bg=THEME_BG, fg=THEME_FG).grid(
            row=shortcut_row, column=0, columnspan=2, sticky="w",
            pady=ui((10, 4)))
        shortcut_row += 1
        for action in actions:
            tip(tk.Label(shortcuts_tab, text=SHORTCUT_LABELS[action],
                         font=THEME_FONT_SMALL, bg=THEME_BG,
                         fg=THEME_FG_DIM), "keyboard_shortcuts").grid(
                row=shortcut_row, column=0, sticky="w", pady=ui(2))
            tip(tk.Entry(shortcuts_tab, textvariable=shortcut_vars[action],
                         width=14), "keyboard_shortcuts").grid(
                row=shortcut_row, column=1, sticky="ew", pady=ui(2))
            shortcut_row += 1

    for body, canvas in (
        (exercise, exercise_canvas), (window_tab, window_canvas),
        (startup, startup_canvas), (images, images_canvas),
        (advanced, advanced_canvas), (editor_tab, editor_canvas),
        (shortcuts_tab, shortcuts_canvas),
    ):
        bind_wheel(body, canvas)

    actions = tk.Frame(window, bg=THEME_BG)
    actions.pack(fill="x", padx=ui(20), pady=ui((0, 16)))

    def reset():
        language.set(language_display(DEFAULT_PREFERENCES["language"]))
        opacity.set(DEFAULT_PREFERENCES["exercise_opacity"])
        show_skip_quit.set(int(DEFAULT_PREFERENCES["show_skip_quit"]))
        restrict_close.set(int(DEFAULT_PREFERENCES["restrict_exercise_close"]))
        confirm_quit_reset.set(int(DEFAULT_PREFERENCES["confirm_quit_reset"]))
        show_time_passed.set(int(DEFAULT_PREFERENCES["show_time_passed"]))
        show_cards_in_batch.set(int(DEFAULT_PREFERENCES["show_cards_in_batch"]))
        show_session_batches.set(int(DEFAULT_PREFERENCES["show_session_batches"]))
        status_position.set(DEFAULT_PREFERENCES["status_position"])
        for action, variable in shortcut_vars.items():
            variable.set(DEFAULT_KEYBOARD_SHORTCUTS[action])
        remember_geometry.set(int(DEFAULT_PREFERENCES["remember_geometry"]))
        remember_position.set(int(DEFAULT_PREFERENCES["remember_position"]))
        always_on_top.set(int(DEFAULT_PREFERENCES["exercise_always_on_top"]))
        auto_deck.set(int(DEFAULT_PREFERENCES["auto_load_last_deck"]))
        auto_settings.set(int(DEFAULT_PREFERENCES["auto_load_last_settings"]))
        image_mode.set(DEFAULT_PREFERENCES["image_display_mode"])
        max_width.set(str(DEFAULT_PREFERENCES["max_image_width"]))
        max_height.set(str(DEFAULT_PREFERENCES["max_image_height"]))
        font_scale.set(DEFAULT_PREFERENCES["font_scale"])
        debug_log.set(int(DEFAULT_PREFERENCES["enable_debug_log"]))
        randomize_exercises.set(int(DEFAULT_PREFERENCES["randomize_exercises"]))
        randomize_prompt_content.set(int(DEFAULT_PREFERENCES["randomize_prompt_content"]))
        randomize_answer_content.set(int(DEFAULT_PREFERENCES["randomize_answer_content"]))
        distractor_source.set(DEFAULT_PREFERENCES["choose_distractor_source"])
        count_all_directions.set(int(DEFAULT_PREFERENCES["count_all_directions"]))
        count_random_direction.set(int(DEFAULT_PREFERENCES["count_random_direction"]))
        editor_layout.set(DEFAULT_PREFERENCES["editor_column_layout"])
        _reset_editor_columns(clear_deck_layouts=True)
        for key, variable in default_global_vars.items():
            variable.set(DEFAULT_PREFERENCES["default_global_settings"][key])
        for grade in GRADES:
            score_vars[grade].set(DEFAULT_SCORE_DELTAS[grade])
        preferences["windows"] = {}
        clear_remembered_files(preferences)
        last_deck_text.set("(none)")
        last_settings_text.set("(none)")
        recent_decks_text.set("0 deck(s)")

    def save():
        defaults = {key: variable.get().strip()
                    for key, variable in default_global_vars.items()}
        try:
            normalize_settings({"global": defaults})
        except SettingsError as error:
            messagebox.showerror("Invalid default settings", str(error), parent=window)
            return
        preferences["language"] = language_by_display.get(
            language.get(), DEFAULT_PREFERENCES["language"])
        set_language(preferences["language"])
        preferences["exercise_opacity"] = opacity.get()
        preferences["show_skip_quit"] = bool(show_skip_quit.get())
        preferences["restrict_exercise_close"] = bool(restrict_close.get())
        preferences["confirm_quit_reset"] = bool(confirm_quit_reset.get())
        preferences["show_time_passed"] = bool(show_time_passed.get())
        preferences["show_cards_in_batch"] = bool(show_cards_in_batch.get())
        preferences["show_session_batches"] = bool(show_session_batches.get())
        preferences["status_position"] = status_position.get()
        preferences["keyboard_shortcuts"] = {
            action: normalize_shortcut(variable.get())
            for action, variable in shortcut_vars.items()
        }
        preferences["remember_geometry"] = bool(remember_geometry.get())
        preferences["remember_position"] = bool(remember_position.get())
        preferences["exercise_always_on_top"] = bool(always_on_top.get())
        preferences["auto_load_last_deck"] = bool(auto_deck.get())
        preferences["auto_load_last_settings"] = bool(auto_settings.get())
        preferences["image_display_mode"] = image_mode.get()
        for key, variable in (("max_image_width", max_width),
                              ("max_image_height", max_height)):
            try:
                preferences[key] = max(0, min(4096, int(variable.get())))
            except (tk.TclError, ValueError):
                preferences[key] = 0
        try:
            preferences["font_scale"] = max(50, min(200, int(font_scale.get())))
        except (tk.TclError, ValueError):
            preferences["font_scale"] = 100
        preferences["enable_debug_log"] = bool(debug_log.get())
        preferences["randomize_exercises"] = bool(randomize_exercises.get())
        preferences["randomize_prompt_content"] = bool(randomize_prompt_content.get())
        preferences["randomize_answer_content"] = bool(randomize_answer_content.get())
        distractor_value = distractor_source.get()
        preferences["choose_distractor_source"] = (
            distractor_value if distractor_value in CHOICE_DISTRACTOR_SOURCES
            else DEFAULT_PREFERENCES["choose_distractor_source"]
        )
        preferences["count_all_directions"] = bool(count_all_directions.get())
        preferences["count_random_direction"] = bool(count_random_direction.get())
        layout = editor_layout.get()
        preferences["editor_column_layout"] = (
            layout if layout in EDITOR_COLUMN_LAYOUTS
            else DEFAULT_PREFERENCES["editor_column_layout"]
        )
        preferences["editor_hidden_columns"] = list(normalize_hidden_columns([
            column.key for column in COLUMNS if not column_vars[column.key].get()
        ]))
        if reset_editor_layout["active"] and layout == "global":
            preferences["editor_deck_columns"] = {}
        preferences["default_global_settings"] = defaults
        for grade, variable in score_vars.items():
            try:
                value = int(variable.get())
            except (tk.TclError, ValueError):
                messagebox.showerror(
                    "Invalid score change",
                    f"{grade.capitalize()} must be a whole number.",
                    parent=window,
                )
                return
            preferences["score_deltas"][grade] = max(-100, min(100, value))
        if persist:
            save_preferences(preferences, path)
        if source is not None:
            source.clear()
            source.update(preferences)
        window.destroy()

    tip(tk.Button(actions, text="Cancel", command=window.destroy, width=10),
        "preferences_cancel").pack(side="right", padx=ui((8, 0)))
    tip(tk.Button(actions, text="Reset", command=reset, width=10),
        "preferences_reset").pack(side="right", padx=ui((8, 0)))
    tip(tk.Button(
        actions, text="Save", command=save, width=10,
        bg=THEME_ACCENT, fg=THEME_BG, activebackground=THEME_ACCENT,
    ), "preferences_save").pack(side="right")

    width = min(ui(520), parent.winfo_screenwidth() - ui(40))
    height = min(ui(560), parent.winfo_screenheight() - ui(80))
    window.geometry(f"{width}x{height}")
    window.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - window.winfo_width()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - window.winfo_height()) // 2
    window.geometry(f"+{x}+{y}")
    try:
        window.grab_set()
    except tk.TclError:  # another window may already hold the grab
        pass
    parent.wait_window(window)
