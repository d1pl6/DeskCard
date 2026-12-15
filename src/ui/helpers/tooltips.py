"""Small hover tooltips for the settings UI."""

import tkinter as tk

try:
    from ...i18n import DEFAULT_STRINGS, tr
    from .theme import THEME_BG, THEME_FG, THEME_FONT_SMALL, ui
except ImportError:  # started as a script, not as a package
    from i18n import DEFAULT_STRINGS, tr
    from theme import THEME_BG, THEME_FG, THEME_FONT_SMALL, ui


def _tooltip_text(value):
    """Resolve an i18n key to the active language, leaving literal text alone."""
    if isinstance(value, str) and value in DEFAULT_STRINGS:
        return tr(value)
    return value


SETTING_TOOLTIPS = {
    "answer_prompt": "tooltip.setting.answer_prompt",
    "enabled": "tooltip.setting.enabled",
    "advanced": "tooltip.setting.advanced",
    "prompt_sub": "tooltip.setting.sub",
    "answer_sub": "tooltip.setting.sub",
    "difficulty": "tooltip.setting.difficulty",
    "prompt_listens": "tooltip.setting.prompt_listens",
    "answer_choices": "tooltip.setting.answer_choices",
    "answer_connections": "tooltip.setting.answer_connections",
    "answer_time": "tooltip.setting.answer_time",
    "answer_match": "tooltip.setting.answer_match",
    "connect_scoring": "tooltip.setting.connect_scoring",
    "other_close_time": "tooltip.setting.other_close_time",
    "other_repeat": "tooltip.setting.other_repeat",
    "other_attempts": "tooltip.setting.other_attempts",
    "prompt_type": "tooltip.setting.prompt_type",
    "other_score": "tooltip.setting.other_score",
    "other_direction": "tooltip.setting.other_direction",
    "random_score": "tooltip.setting.random_score",
    "sub_always": "tooltip.setting.sub.always",
    "sub_after": "tooltip.setting.sub.after",
    "sub_never": "tooltip.setting.sub.never",
    "global_delay": "tooltip.setting.global_delay",
    "global_session": "tooltip.setting.global_session",
    "global_batch": "tooltip.setting.global_batch",
    "global_jitter": "tooltip.setting.global_jitter",
    "loaded_categories": "tooltip.setting.loaded_categories",
    "browse_deck": "tooltip.setting.browse_deck",
    "deck_entry": "tooltip.setting.deck_entry",
    "deck_status": "tooltip.setting.deck_status",
    "edit_deck": "tooltip.setting.edit_deck",
    "new_deck": "tooltip.setting.new_deck",
    "settings": "tooltip.setting.settings",
    "about": "tooltip.setting.about",
    "quit": "tooltip.setting.quit",
    "reset": "tooltip.setting.reset",
    "load_settings": "tooltip.setting.load_settings",
    "save_settings": "tooltip.setting.save_settings",
    "start": "tooltip.setting.start",
    "content_options": "tooltip.setting.content_options",
}

ANSWER_MATCH_TOOLTIPS = {
    "relaxed": "tooltip.setting.match.relaxed",
    "exact": "tooltip.setting.match.exact",
    "ignore_diacritics": "tooltip.setting.match.ignore_diacritics",
}

CONNECT_SCORING_TOOLTIPS = {
    "all_or_nothing": "tooltip.setting.connect.all_or_nothing",
    "per_pair": "tooltip.setting.connect.per_pair",
    "partial_credit": "tooltip.setting.connect.partial_credit",
    "penalty_only": "tooltip.setting.connect.penalty_only",
}


APP_SETTING_TOOLTIPS = {
    "language": "tooltip.app.language",
    "exercise_opacity": "tooltip.app.exercise_opacity",
    "show_skip_quit": "tooltip.app.show_skip_quit",
    "restrict_exercise_close": "tooltip.app.restrict_exercise_close",
    "confirm_quit_reset": "tooltip.app.confirm_quit_reset",
    "show_time_passed": "tooltip.app.show_time_passed",
    "show_cards_in_batch": "tooltip.app.show_cards_in_batch",
    "show_session_batches": "tooltip.app.show_session_batches",
    "status_position": "tooltip.app.status_position",
    "remember_geometry": "tooltip.app.remember_geometry",
    "remember_position": "tooltip.app.remember_position",
    "exercise_always_on_top": "tooltip.app.exercise_always_on_top",
    "auto_load_last_deck": "tooltip.app.auto_load_last_deck",
    "last_deck": "tooltip.app.last_deck",
    "auto_load_last_settings": "tooltip.app.auto_load_last_settings",
    "last_settings": "tooltip.app.last_settings",
    "default_global_settings.delay": "tooltip.app.default_global_settings.delay",
    "default_global_settings.session": "tooltip.app.default_global_settings.session",
    "default_global_settings.batch": "tooltip.app.default_global_settings.batch",
    "default_global_settings.jitter": "tooltip.app.default_global_settings.jitter",
    "recent_decks": "tooltip.app.recent_decks",
    "clear_remembered_files": "tooltip.app.clear_remembered_files",
    "image_display_mode": "tooltip.app.image_display_mode",
    "max_image_width": "tooltip.app.max_image_width",
    "max_image_height": "tooltip.app.max_image_height",
    "font_scale": "tooltip.app.font_scale",
    "enable_debug_log": "tooltip.app.enable_debug_log",
    "randomize_exercises": "tooltip.app.randomize_exercises",
    "randomize_prompt_content": "tooltip.app.randomize_prompt_content",
    "randomize_answer_content": "tooltip.app.randomize_answer_content",
    "choose_distractor_source": "tooltip.app.choose_distractor_source",
    "keyboard_shortcuts": "tooltip.app.keyboard_shortcuts",
    "count_all_directions": "tooltip.app.count_all_directions",
    "count_random_direction": "tooltip.app.count_random_direction",
    "preferences_save": "tooltip.app.preferences.save",
    "preferences_cancel": "tooltip.app.preferences.cancel",
    "preferences_reset": "tooltip.app.preferences.reset",
    "editor_column_layout": "tooltip.app.editor_column_layout",
    "editor_columns": "tooltip.app.editor_columns",
    "editor_reset_columns": "tooltip.app.editor_reset_columns",
}

for _grade in ("impossible", "hard", "medium", "light", "easy"):
    APP_SETTING_TOOLTIPS[f"score_deltas.{_grade}"] = (
        f"tooltip.app.score_delta.{_grade}"
    )


def tooltip_for_block(block):
    """Return the tooltip for a block, if it has one."""
    key = block.spec.get("key")
    if key:
        return SETTING_TOOLTIPS.get(key)
    if block.spec.get("text") == "Difficulty":
        return SETTING_TOOLTIPS["difficulty"]
    return None


EDITOR_TOOLTIPS = {
    "add_category": "tooltip.editor.add_category",
    "rename_category": "tooltip.editor.rename_category",
    "delete_category": "tooltip.editor.delete_category",
    "move_all_cards": "tooltip.editor.move_all_cards",
    "category_enabled": "tooltip.editor.category_enabled",
    "add_card": "tooltip.editor.add_card",
    "duplicate_card": "tooltip.editor.duplicate_card",
    "delete_card": "tooltip.editor.delete_card",
    "move_card": "tooltip.editor.move_card",
    "reset_progress": "tooltip.editor.reset_progress",
    "save": "tooltip.editor.save",
    "cancel": "tooltip.editor.cancel",
    "validate": "tooltip.editor.validate",
    "columns": "tooltip.editor.columns",
    "search": "tooltip.editor.search",
    "play_audio": "tooltip.editor.play_audio",
    "stop_audio": "tooltip.editor.stop_audio",
    "preview_image": "tooltip.editor.preview_image",
    "face_audio": "tooltip.editor.face_audio",
    "face_image": "tooltip.editor.face_image",
    "card_id": "tooltip.editor.card_id",
    "face_text": "tooltip.editor.face_text",
    "face_sub": "tooltip.editor.face_sub",
    "category_filter": "tooltip.editor.category_filter",
}


CONTENT_LOCK_TOOLTIPS = {
    "audio_missing": "tooltip.content_lock.reason.audio_missing",
    "image_missing": "tooltip.content_lock.reason.image_missing",
    "audio_deck": "tooltip.content_lock.reason.audio_deck",
    "image_deck": "tooltip.content_lock.reason.image_deck",
    "text_deck": "tooltip.content_lock.reason.text_deck",
}


def content_lock_tooltip(medium, *, library_missing, deck_error):
    """Explain why a content option is unavailable."""
    reasons = []
    if library_missing:
        reasons.append(tr(CONTENT_LOCK_TOOLTIPS[f"{medium}_missing"]))
    if deck_error:
        reasons.append(tr(CONTENT_LOCK_TOOLTIPS[f"{medium}_deck"]))
    joined = tr("tooltip.content_lock.reason_joiner").join(reasons)
    return tr("tooltip.content_lock.locked", medium=medium.title(), reasons=joined)


def tooltip_for_option(block_key, option_key):
    """Return a tooltip for an individual radio/check option, if it has one."""
    if block_key in ("prompt_sub", "answer_sub"):
        return SETTING_TOOLTIPS.get(f"sub_{option_key}")
    content_options = (
        "text_only", "audio_only", "image_only", "text_audio", "text_image",
        "audio_image", "all",
    )
    if block_key in ("prompt_type", "answer_prompt") and option_key in content_options:
        return SETTING_TOOLTIPS["content_options"]
    if block_key == "answer_match":
        return ANSWER_MATCH_TOOLTIPS.get(option_key)
    if block_key == "connect_scoring":
        return CONNECT_SCORING_TOOLTIPS.get(option_key)
    return None


_TOOLTIP_WINDOWS = {}


def _widget_alive(widget):
    try:
        return bool(widget.winfo_exists())
    except tk.TclError:
        return False


def _tooltip_window(root):
    """Reuse one tooltip window per root; creating one on every hover is
    unreliable with some window managers (it can stay hidden until a click)."""
    for saved_root, saved_window in list(_TOOLTIP_WINDOWS.items()):
        if not _widget_alive(saved_root) or not _widget_alive(saved_window):
            del _TOOLTIP_WINDOWS[saved_root]
    window = _TOOLTIP_WINDOWS.get(root)
    if window is not None:
        return window
    window = tk.Toplevel(root)
    window.withdraw()
    window.wm_overrideredirect(True)
    window.transient(root)
    window.attributes("-topmost", True)
    try:  # X11 only; helps WMs map the window without a click.
        window.attributes("-type", "tooltip")
    except tk.TclError:
        pass
    window.configure(bg=THEME_BG)
    label = tk.Label(
        window, justify="left", wraplength=ui(320),
        bg=THEME_BG, fg=THEME_FG, font=THEME_FONT_SMALL,
        relief="solid", borderwidth=1, padx=ui(8), pady=ui(6),
    )
    label.pack()
    window._tooltip_label = label
    _TOOLTIP_WINDOWS[root] = window
    return window


class _Tooltip:
    """One hover bubble bound to one widget."""

    DELAY_MS = 400

    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.root = widget.winfo_toplevel()
        self.window = None
        self.job = None
        widget._tooltip_text = text
        self.bindings = (
            ("<Enter>", widget.bind("<Enter>", self._schedule, add="+")),
            ("<Leave>", widget.bind("<Leave>", self._hide, add="+")),
            ("<Destroy>", widget.bind("<Destroy>", self._on_destroy, add="+")),
        )

    def _schedule(self, event):
        self._hide()
        x = getattr(event, "x_root", 0) or self.widget.winfo_pointerx()
        y = getattr(event, "y_root", 0) or self.widget.winfo_pointery()
        try:
            self.job = self.widget.after(self.DELAY_MS, lambda: self._show(x, y))
        except tk.TclError:
            pass

    def _show(self, x, y):
        self.job = None
        if not self.widget.winfo_exists():
            return
        window = _tooltip_window(self.root)
        label = window._tooltip_label
        label.configure(text=self.text)
        window.update_idletasks()
        width = label.winfo_reqwidth()
        height = label.winfo_reqheight()
        screen_w = window.winfo_screenwidth()
        screen_h = window.winfo_screenheight()
        x = min(max(0, x + 16), max(0, screen_w - width - 8))
        y = min(max(0, y + 22), max(0, screen_h - height - 8))
        window.wm_geometry(f"{width}x{height}+{x}+{y}")
        window.deiconify()
        window.lift()
        window.attributes("-topmost", True)
        self.window = window

    def _hide(self, _event=None):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.window is not None:
            try:
                self.window.withdraw()
            except tk.TclError:
                pass
            self.window = None

    def _on_destroy(self, event):
        if event.widget is self.widget:
            self._hide()


def set_tooltip(widget, text, *, remember_default=False):
    """Replace a widget's tooltip, keeping the original for later restoration."""
    text = _tooltip_text(text)
    if remember_default or not hasattr(widget, "_tooltip_default"):
        widget._tooltip_default = text
    old = getattr(widget, "_tooltip", None)
    if old is not None and old.text == text:
        widget._tooltip_text = text
        return
    if old is not None:
        old._hide()
        for sequence, command in old.bindings:
            try:
                widget.unbind(sequence, command)
            except tk.TclError:
                pass
        del widget._tooltip
    if not text:
        widget._tooltip_text = None
        return
    widget._tooltip = _Tooltip(widget, text)


def add_tooltip(widget, text):
    """Bind a tooltip to a widget and all of its descendants."""
    if not text:
        return
    for item in [widget, *_descendants(widget)]:
        if getattr(item, "_tooltip", None) is not None:
            continue
        set_tooltip(item, text, remember_default=True)


def _descendants(widget):
    found = []
    for child in widget.winfo_children():
        found.append(child)
        found.extend(_descendants(child))
    return found
