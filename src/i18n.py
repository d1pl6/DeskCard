"""Localization support for DeskCard.

English is the built-in source of truth. Translations are INI catalogs in the
catalog directory beside the config package (``src/config/i18n``); a language
code selects exactly one ``<lang>.ini`` there. No other location is read.

A lookup resolves in this order: active-language catalog, ``DEFAULT_STRINGS``,
then the key itself. UI code reads strings when creating widgets, so a language
change takes effect on the next start rather than live.

Usage::

    from src.i18n import tr, trn

    label.config(text=tr("common.ok"))
    heading.config(text=trn("cards.reviewed", total, count=total))

Plurals use ``<key>.one`` / ``<key>.other`` catalog rows and a ``{count}``
placeholder. ``tr`` calls ``str.format`` only when keyword arguments are
passed, so catalog text containing literal braces is left alone otherwise.
"""

import io
import logging
import os
from configparser import ConfigParser, Error
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_LANGUAGE = "en"
STRING_SECTION = "strings"
I18N_DIR = Path(__file__).resolve().parent / "config" / "i18n"

#: English source of truth and fallback for every language, grouped by domain.
DEFAULT_STRINGS: dict[str, str] = {
    # --- common --------------------------------------------------------------
    "common.ok": "OK",
    "common.cancel": "Cancel",
    "common.close": "Close",
    "common.save": "Save",
    "common.error": "Error",
    # --- app and main window -------------------------------------------------
    "app.title": "DeskCard",
    "app.about": "About",
    "app.version": "Version: {version}",
    "app.author": "Author: {author}",
    "app.repository": "Repository: {url}",
    "main.quit": "Quit",
    "main.reset": "Reset",
    "main.load_settings": "Load settings",
    "main.save_settings": "Save settings",
    "main.start": "Start",
    "main.loaded_categories": "Loaded categories",
    "main.no_deck": "No deck loaded",
    # --- exercises -----------------------------------------------------------
    "exercise.anki": "Anki",
    "exercise.choose": "Choose",
    "exercise.connect": "Connect",
    "exercise.write": "Write",
    # --- exercise settings ---------------------------------------------------
    "settings.title": "Settings",
    "settings.language": "Language",
    "settings.language_hint": "Choose the interface language. Restart to apply.",
    "settings.lang_en": "English",
    "settings.lang_de": "Deutsch",
    "settings.prompt_settings": "Prompt settings",
    "settings.answer_settings": "Answer settings",
    "settings.other": "Other",
    "settings.prompt_content": "Prompt content",
    "settings.answer_content": "Answer content",
    "settings.show_sub": "Show Sub",
    "settings.difficulty": "Difficulty",
    "settings.direction": "Direction",
    "settings.score": "Score (0-100)",
    "settings.random_score": "Random score for next card",
    "settings.close_delay": "Delay before the window closes",
    "settings.answer_time": "Answer time limit",
    "settings.max_attempts": "Max attempts",
    "settings.repeat_until_correct": "Repeat until correct",
    "settings.scoring_mode": "Scoring mode",
    "settings.answer_choices": "Answer choices",
    "settings.answer_matching": "Answer matching",
    "settings.connections": "Number of connections (max 10)",
    "settings.re_listens": "Re-listens allowed",
    "settings.content.text_only": "Text only",
    "settings.content.audio_only": "Audio only",
    "settings.content.image_only": "Image only",
    "settings.content.text_audio": "Text + Audio",
    "settings.content.text_image": "Text + Image",
    "settings.content.audio_image": "Audio + Image",
    "settings.content.all": "All",
    "settings.sub.always": "Always",
    "settings.sub.after": "After answer",
    "settings.sub.never": "Never",
    "settings.direction.normal": "Normal (P - A)",
    "settings.direction.reverse": "Reverse (A - P)",
    "settings.direction.random": "Random",
    "settings.match.relaxed": "Relaxed case, strict diacritics",
    "settings.match.exact": "Exact string",
    "settings.match.ignore_diacritics": "Ignore diacritics",
    "settings.connect.all_or_nothing": "All or nothing",
    "settings.connect.per_pair": "Per pair",
    "settings.connect.partial_credit": "Partial credit / grade ladder",
    "settings.connect.penalty_only": "Penalty only",
    "settings.reset_settings": "Reset settings",
    "settings.reset_settings_ask": (
        "Reset all settings to their defaults and unload the current deck?\n\n"
        "This cannot be undone."
    ),
    "settings.save_failed": "Could not save settings. See the log for details.",
    "settings.load_failed": "Could not load settings. See the log for details.",
    # --- app preferences ----------------------------------------------------
    "preferences.tab_exercise": "Exercise",
    "preferences.tab_window": "Window",
    "preferences.tab_startup": "Startup",
    "preferences.tab_images": "Images",
    "preferences.tab_advanced": "Advanced",
    "preferences.tab_editor": "Editor",
    "preferences.tab_shortcuts": "Shortcuts",
    "preferences.window_geometry": "Remember window geometry",
    "preferences.window_position": "Remember window position / monitor",
    "preferences.always_on_top": "Always on top during exercises",
    "preferences.window_position_note": (
        "Position is remembered per window on the current desktop layout."
    ),    # --- tooltips: exercise settings ----------------------------------------
    "tooltip.setting.answer_prompt": (
        "What appears after you answer: text, audio, image, or a combination. "
        "Missing requested parts are shown as warnings; if none of the "
        "requested parts exist, the card is skipped."
    ),
    "tooltip.setting.enabled": "Run this exercise in the session.",
    "tooltip.setting.advanced": "Show experimental and fine-tuning options",
    "tooltip.setting.sub": 'Show "sub" from deck',
    "tooltip.setting.difficulty": (
        "Controls how hard a card is: re-listens, choice count, time limit"
    ),
    "tooltip.setting.prompt_listens": (
        "A number of extra prompt replays. (not a duration)"
    ),
    "tooltip.setting.answer_choices": "How many options to show. From 2 to 10",
    "tooltip.setting.answer_connections": "How many pairs to connect. From 2 to 10",
    "tooltip.setting.answer_time": (
        "Time to answer before the card counts as wrong. Empty/0 = no limit"
    ),
    "tooltip.setting.answer_match": (
        "How Write answers are graded: relaxed case, exact string, or ignoring "
        "diacritics."
    ),
    "tooltip.setting.connect_scoring": (
        "How correct and incorrect pairs affect card scores."
    ),
    "tooltip.setting.other_close_time": (
        "Time the answer stays on screen after a mistake. 0 = immediate"
    ),
    "tooltip.setting.other_repeat": (
        "The card is not dismissed until the answer has no mistakes "
        "(card cannot be scored wrong in this mode). Max attempts is blocked"
    ),
    "tooltip.setting.other_attempts": (
        "Tries before the card is scored as wrong. Disabled while Repeat until correct is on"
    ),
    "tooltip.setting.prompt_type": (
        "What is shown before you answer: text, audio, image, or a combination"
    ),
    "tooltip.setting.other_score": (
        "0-100, 55, 55-60. Empty or malformed input blocks Start."
    ),
    "tooltip.setting.other_direction": (
        "Normal: prompt→answer. Reverse: answer→prompt. Random: per card"
    ),
    "tooltip.setting.random_score": (
        "Adds 0–N to each card's score when choosing the next card. "
        "Default 10; 0 = exact lowest score"
    ),
    "tooltip.setting.sub.always": (
        "Show this side's sub text as soon as that side appears."
    ),
    "tooltip.setting.sub.after": "Show the sub only after the answer is revealed.",
    "tooltip.setting.sub.never": "Hide this sub.",
    "tooltip.setting.global_delay": (
        "Time to wait before each batch, including the first. Accepts 30s, "
        "1m30s, 1h5m30s, or plain 30 (= 30 s). 0/empty = immediate. Jitter "
        "is applied to this delay."
    ),
    "tooltip.setting.global_session": (
        "How many batches to play. Empty = unlimited. A batch contains Cards "
        "in batch cards, and the session stops after that many cards are shown."
    ),
    "tooltip.setting.global_batch": (
        "Cards shown per batch. Empty = 1. The delay is applied before each "
        "batch, including the first."
    ),
    "tooltip.setting.global_jitter": (
        "Randomness applied only to the pre-batch delay. 50% of 1m gives 30–90s. "
        "0/empty = exact delay."
    ),
    "tooltip.setting.loaded_categories": (
        "Categories come from the deck. Checkboxes control which categories "
        "are included in the session."
    ),
    "tooltip.setting.browse_deck": "Open a file picker to choose a deck JSON file.",
    "tooltip.setting.deck_entry": (
        "Path to the deck JSON file. Press Enter or use Browse deck to load it."
    ),
    "tooltip.setting.deck_status": (
        "Shows card/category counts and load warnings for the current deck."
    ),
    "tooltip.setting.edit_deck": "Open the loaded deck in the deck editor.",
    "tooltip.setting.new_deck": (
        "Create an empty deck file and open it in the deck editor."
    ),
    "tooltip.setting.settings": "Open app preferences.",
    "tooltip.setting.about": "Show version and about information.",
    "tooltip.setting.quit": "Close DeskCard immediately.",
    "tooltip.setting.reset": (
        "Restore all settings to defaults and unload the current deck. "
        "Requires confirmation."
    ),
    "tooltip.setting.load_settings": (
        "Load exercise and global settings from a JSON file, optionally "
        "including the deck path."
    ),
    "tooltip.setting.save_settings": (
        "Save current settings and deck path to a JSON file."
    ),
    "tooltip.setting.start": (
        "Validate settings, write category states to the deck, and begin the "
        "study session."
    ),
    "tooltip.setting.content_options": (
        "Use the corresponding field from the card. Combined modes can render "
        "several at once; missing parts produce warnings."
    ),
    "tooltip.setting.match.relaxed": (
        "Trim spaces and ignore capitalization; typed diacritics must still "
        "match the target (ř/ě/ů count as mistakes if omitted or changed)."
    ),
    "tooltip.setting.match.exact": (
        "Typed answer must match the target exactly, including capitalization."
    ),
    "tooltip.setting.match.ignore_diacritics": (
        "Trim spaces, ignore capitalization, and accept answers without "
        "diacritics (šest = sest)."
    ),
    "tooltip.setting.connect.all_or_nothing": (
        "Any wrong pair makes all cards Impossible; all correct makes all Easy."
    ),
    "tooltip.setting.connect.per_pair": (
        "Each card is graded by its own pair: correct gets Easy, wrong gets "
        "Impossible."
    ),
    "tooltip.setting.connect.partial_credit": (
        "Grade the whole group by percentage correct: 100% Easy, at least 80% "
        "Light, 60% Medium, 40% Hard, otherwise Impossible."
    ),
    "tooltip.setting.connect.penalty_only": (
        "Wrong pairs get Impossible; correct pairs get Easy."
    ),
    # --- tooltips: app preferences ------------------------------------------
    "tooltip.app.language": (
        "Interface language. Only languages with an installed catalog are "
        "listed; restart DeskCard to apply a change."
    ),
    "tooltip.app.exercise_opacity": (
        "Opacity of exercise windows, from 10% to 100%. Lower values let you "
        "see other windows through the card."
    ),
    "tooltip.app.show_skip_quit": (
        "Show the Skip and Quit buttons on exercise windows. Keyboard shortcuts "
        "keep working when the buttons are hidden."
    ),
    "tooltip.app.restrict_exercise_close": (
        "Ignore Quit, Escape, and system window-close requests during an "
        "exercise. The session can then only end by finishing the deck."
    ),
    "tooltip.app.confirm_quit_reset": (
        "Ask for confirmation before quitting the main window, resetting the "
        "main window, or leaving an exercise early."
    ),
    "tooltip.app.show_time_passed": (
        "Show time passed on the current card in the exercise status row. It "
        "resets for each new card."
    ),
    "tooltip.app.show_cards_in_batch": (
        "Show how many cards have been shown in the current batch."
    ),
    "tooltip.app.show_session_batches": (
        "Show the current batch number and the total number of batches."
    ),
    "tooltip.app.status_position": (
        "Place the exercise status row above or below the card."
    ),
    "tooltip.app.remember_geometry": "Save window sizes and restore them at startup.",
    "tooltip.app.remember_position": (
        "Save window positions and monitor placement, then restore them at startup."
    ),
    "tooltip.app.exercise_always_on_top": (
        "Keep exercise windows above other windows while a session is running."
    ),
    "tooltip.app.auto_load_last_deck": (
        "Open the most recently loaded deck when DeskCard starts."
    ),
    "tooltip.app.last_deck": "The deck that Auto-load last deck will try to open.",
    "tooltip.app.auto_load_last_settings": (
        "Apply the most recently loaded settings file when DeskCard starts."
    ),
    "tooltip.app.last_settings": (
        "The settings file that Auto-load last settings will try to apply."
    ),
    "tooltip.app.default_global_settings.delay": (
        "Initial Delay field value at startup and after Reset. The delay runs "
        "before each batch, including the first."
    ),
    "tooltip.app.default_global_settings.session": (
        "Initial Batches in session value at startup and after Reset. Empty "
        "means unlimited."
    ),
    "tooltip.app.default_global_settings.batch": (
        "Initial Cards in batch value at startup and after Reset."
    ),
    "tooltip.app.default_global_settings.jitter": (
        "Initial Delay Jitter value at startup and after Reset. 0 keeps the "
        "delay exact."
    ),
    "tooltip.app.recent_decks": (
        "How many decks are remembered for the Recent decks menu. Selecting "
        "one there loads that deck."
    ),
    "tooltip.app.clear_remembered_files": (
        "Forget the remembered deck, settings file, and recent decks. The "
        "files themselves are not deleted."
    ),
    "tooltip.app.image_display_mode": (
        "How images fit their card slot: fit keeps the aspect ratio, stretch "
        "fills the slot, original keeps the native size and centre-crops if needed."
    ),
    "tooltip.app.max_image_width": (
        "Maximum width in pixels for an image slot. 0 means no limit; images "
        "are never enlarged to reach the cap."
    ),
    "tooltip.app.max_image_height": (
        "Maximum height in pixels for an image slot. 0 means no limit; images "
        "are never enlarged to reach the cap."
    ),
    "tooltip.app.font_scale": (
        "Scale fonts and UI spacing from 50% to 200%. Changes apply to the "
        "main window immediately and to new exercise windows."
    ),
    "tooltip.app.enable_debug_log": (
        "Append load, save, and session diagnostics to debug.log beside the "
        "preferences file. The log rotates after about 1 MB."
    ),
    "tooltip.app.randomize_exercises": (
        "Run the enabled exercises in a random order each session instead of "
        "always Anki, then Choose, then Connect, then Write."
    ),
    "tooltip.app.randomize_prompt_content": (
        "Pick one of the checked Prompt content modes at random for each card "
        "instead of showing every checked mode together."
    ),
    "tooltip.app.randomize_answer_content": (
        "Pick one of the checked Answer content modes at random for each card "
        "instead of showing every checked mode together."
    ),
    "tooltip.app.choose_distractor_source": (
        "Where Choose gets wrong answers: deck-wide, only cards matching the "
        "exercise's Score filter, only the current category, or cards within "
        "10 score points of the correct card."
    ),
    "tooltip.app.keyboard_shortcuts": (
        "Key for this action. Enter a key name such as Return, Escape, space, "
        "1 or Ctrl+1; clear the field to disable it. Number keys also work on "
        "the numeric keypad."
    ),
    "tooltip.app.count_all_directions": (
        "Count a card's normal or reverse direction even when that direction "
        "is forced by settings. Random-mode counting has its own preference."
    ),
    "tooltip.app.count_random_direction": (
        "Increase the chosen normal or reverse counter when Direction is Random. "
        "Turn off to leave both counters unchanged in Random mode."
    ),
    "tooltip.app.preferences.save": "Save these preferences and close the dialog.",
    "tooltip.app.preferences.cancel": "Close the dialog without saving changes.",
    "tooltip.app.preferences.reset": (
        "Restore every field in this dialog to its default. Press Save to persist."
    ),
    "tooltip.app.editor_column_layout": (
        "Share one set of visible columns across decks, or remember a separate "
        "set for each deck."
    ),
    "tooltip.app.editor_columns": (
        "Columns shown in the deck editor's card table. Category, id, front "
        "text and back text are visible by default."
    ),
    "tooltip.app.editor_reset_columns": (
        "Show the default columns for the selected layout."
    ),
    # --- tooltips: deck editor ----------------------------------------------
    "tooltip.editor.add_category": "Add a category to this deck.",
    "tooltip.editor.rename_category": "Rename the selected category.",
    "tooltip.editor.delete_category": (
        "Delete the selected category. Its cards can be moved first."
    ),
    "tooltip.editor.move_all_cards": (
        "Move every card from the selected category to another category."
    ),
    "tooltip.editor.category_enabled": (
        "Include this category in study sessions."
    ),
    "tooltip.editor.add_card": "Add a card to the selected category.",
    "tooltip.editor.duplicate_card": (
        "Copy the selected card without its review progress."
    ),
    "tooltip.editor.delete_card": "Delete the selected card.",
    "tooltip.editor.move_card": "Move the selected card to another category.",
    "tooltip.editor.reset_progress": (
        "Clear the selected card's score, counters and last-reviewed date."
    ),
    "tooltip.editor.save": (
        "Validate and save the deck. A .bak copy of the previous file is kept."
    ),
    "tooltip.editor.cancel": "Close the editor without saving.",
    "tooltip.editor.validate": "Check the whole deck and list its problems.",
    "tooltip.editor.columns": "Choose which table columns are visible.",
    "tooltip.editor.search": "Filter cards by any value, including hidden columns.",
    "tooltip.editor.play_audio": "Play this face's audio file.",
    "tooltip.editor.stop_audio": "Stop audio playback.",
    "tooltip.editor.preview_image": "Open this face's image in a new window.",
    "tooltip.editor.face_audio": "Audio path, relative to the deck file.",
    "tooltip.editor.face_image": "Image path, relative to the deck file.",
    "tooltip.editor.card_id": "Card id. Must be unique across the whole deck.",
    "tooltip.editor.face_text": "Main text for this side of the card.",
    "tooltip.editor.face_sub": (
        "Supplemental line shown with this side, when the exercise settings allow it."
    ),
    "tooltip.editor.category_filter": "Show cards from one category only.",
    "tooltip.app.score_delta.impossible": (
        "Score change when you grade a card Impossible."
    ),
    "tooltip.app.score_delta.hard": "Score change when you grade a card Hard.",
    "tooltip.app.score_delta.medium": "Score change when you grade a card Medium.",
    "tooltip.app.score_delta.light": "Score change when you grade a card Light.",
    "tooltip.app.score_delta.easy": "Score change when you grade a card Easy.",
    # --- tooltips: locked content options -----------------------------------
    "tooltip.content_lock.locked": "{medium} option is locked: {reasons}.",
    "tooltip.content_lock.reason_joiner": " and ",
    "tooltip.content_lock.reason.audio_missing": (
        "install pygame-ce (or python-pygame) to play audio"
    ),
    "tooltip.content_lock.reason.image_missing": "install Pillow to display images",
    "tooltip.content_lock.reason.audio_deck": "the loaded deck has audio errors",
    "tooltip.content_lock.reason.image_deck": "the loaded deck has image errors",
    "tooltip.content_lock.reason.text_deck": "the loaded deck has text errors",
    # --- exercise UI ----------------------------------------------------------
    "common.skip": "Skip",
    "common.confirm": "Confirm",
    "common.warning_line": "⚠ {warnings}",
    "common.hint.retry": "Not quite — try again",
    "common.correct": "CORRECT",
    "common.wrong": "WRONG",
    "common.try_again": "TRY AGAIN",
    "common.correct_answer": "CORRECT ANSWER",
    "common.audio_remaining": "▶{count}",
    "common.window_title": "{title} - {exercise}",
    "anki.grade.impossible": "Impossible",
    "anki.grade.hard": "Hard",
    "anki.grade.medium": "Medium",
    "anki.grade.light": "Light",
    "anki.grade.easy": "Easy",
    "anki.grade.button": "{label}\n{delta}",
    "anki.hint.graded": "Graded {grade}",
    "anki.hint.grade": "Grade with 1–5 or click a button",
    "anki.hint.reveal": "Enter or Space shows the answer",
    "anki.reveal": "Show Answer",
    "choose.hint.continue": "Enter to continue",
    "choose.hint.pick": "1–9, 0 pick a choice",
    "choose.hint.change": "Enter confirms · pick another to change",
    "choose.chosen": "YOU CHOSE",
    "connect.hint.score": "{correct} of {total} correct",
    "connect.hint.remaining": "Connect {count} more",
    "connect.hint.confirm": "Enter confirms",
    "connect.hint.pick_other": "Pick the other side",
    "connect.column.prompts": "Prompts",
    "connect.column.answers": "Answers",
    "write.hint.exact": (
        "Type the exact answer, then press Enter to confirm"
    ),
    "write.hint.relaxed": "Type the answer, then press Enter to confirm",
    "write.hint.ignore_diacritics": (
        "Type the answer (accents ignored), then press Enter to confirm"
    ),
    "write.answer_heading": "YOUR ANSWER",
    "write.typed": "YOU TYPED: {text}",
    "runner.saved_closing": "Saved · closing…",
    "runner.status.time_passed": "time passed: {time}",
    "runner.status.cards_in_batch": "cards in batch: {current}/{total}",
    "runner.status.session_batches": "session batches: {current}/{total}",
    "runner.quit_title": "Quit session",
    "runner.quit_question": "Quit the current study session?",
    "media.image.placeholder": "image",
    "media.audio.missing_pygame": (
        "cannot play audio: pygame (pygame-ce) is not installed"
    ),
    "media.audio.failed": "cannot play audio {path}: {error}",

}

_current_lang: str = DEFAULT_LANGUAGE
_catalog: dict[str, str] = {}
_warned_format_keys: set[str] = set()


def _validate_lang(lang: str) -> str:
    """Normalize a language code, returning English for invalid values.

    Only letters, digits, ``-`` and ``_`` are allowed, so a saved value cannot
    escape the catalog directory. Longer codes are treated as invalid too.
    """
    lang = (lang or "").strip().lower()
    if not lang or len(lang) > 32:
        return DEFAULT_LANGUAGE
    if not all(char.isalnum() or char in "-_" for char in lang):
        return DEFAULT_LANGUAGE
    return lang


def catalog_file(lang: str) -> Path:
    """Return the catalog path for *lang* inside the catalog directory."""
    return I18N_DIR / f"{_validate_lang(lang)}.ini"


def _new_parser() -> ConfigParser:
    """Catalog parser with interpolation disabled: values are shown verbatim."""
    return ConfigParser(interpolation=None)


def _read_config(path: Path) -> ConfigParser:
    """Read a catalog, returning an empty one when it is missing or malformed."""
    cfg = _new_parser()
    if not path.is_file():
        return cfg
    try:
        with path.open(encoding="utf-8") as stream:
            cfg.read_file(stream, source=str(path))
    except (OSError, UnicodeError, Error):
        logger.warning("Could not read catalog %s", path)
        return _new_parser()
    return cfg


def _write_config(path: Path, cfg: ConfigParser, header: str = "") -> None:
    """Write a catalog atomically, with an optional leading comment block."""
    buffer = io.StringIO()
    buffer.write(header)
    cfg.write(buffer)
    payload = buffer.getvalue()
    try:
        if path.is_file() and path.read_text(encoding="utf-8") == payload:
            return
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.tmp")
    try:
        temp.write_text(payload, encoding="utf-8")
        os.replace(temp, path)
    except BaseException:
        if temp.exists():
            temp.unlink()
        raise


def _load_catalog(lang: str, cfg: ConfigParser | None = None) -> dict[str, str]:
    """English defaults overlaid by the catalog for *lang*."""
    if cfg is None:
        cfg = _read_config(catalog_file(lang))
    catalog = dict(DEFAULT_STRINGS)
    if cfg.has_section(STRING_SECTION):
        for key, value in cfg.items(STRING_SECTION):
            catalog[key] = value
    return catalog


def set_language(lang: str) -> None:
    """Activate *lang* for this process; missing catalogs fall back to English."""
    global _current_lang, _catalog
    requested = _validate_lang(lang)
    if requested == DEFAULT_LANGUAGE:
        _current_lang = DEFAULT_LANGUAGE
        _catalog = {}
        return
    path = catalog_file(requested)
    cfg = _read_config(path)
    if not cfg.has_section(STRING_SECTION):
        logger.warning("No usable catalog for language '%s'; using English", requested)
        _current_lang = DEFAULT_LANGUAGE
        _catalog = {}
        return
    _current_lang = requested
    _catalog = _load_catalog(requested, cfg)
    logger.debug("Language '%s' active (catalog %s)", requested, path)


def current_language() -> str:
    return _current_lang


def available_languages() -> list[str]:
    """Codes with a catalog, plus English; the translation template is excluded."""
    langs = {DEFAULT_LANGUAGE}
    try:
        paths = list(I18N_DIR.glob("*.ini"))
    except OSError:
        return sorted(langs)
    for path in paths:
        code = path.stem.lower()
        if code == "example" or code != _validate_lang(code):
            continue
        if catalog_file(code) != path:
            continue
        if _read_config(path).has_section(STRING_SECTION):
            langs.add(code)
    return sorted(langs)


def language_display(code: str) -> str:
    """Native display name for *code*, falling back to the code itself."""
    key = f"settings.lang_{code}"
    name = tr(key)
    return code if name == key else name


def language_code_for(display: str) -> str:
    """Resolve a display name from the picker back to its language code."""
    for code in available_languages():
        if language_display(code) == display:
            return code
    return current_language()


def tr(key: str, **fmt) -> str:
    """Translate *key*, optionally formatting it with ``**fmt``."""
    text = _catalog[key] if key in _catalog else DEFAULT_STRINGS.get(key, key)
    if fmt:
        try:
            text = text.format(**fmt)
        except (KeyError, IndexError, ValueError, AttributeError) as error:
            if key not in _warned_format_keys:
                _warned_format_keys.add(key)
                logger.warning(
                    "tr(%r) format failed (%s); returning the raw template", key, error
                )
    return text


def trn(key: str, n: int, **fmt) -> str:
    """Translate a plural key for *n* (``.one`` / ``.other`` rows)."""
    fmt.setdefault("count", n)
    plural_key = f"{key}.one" if n == 1 else f"{key}.other"
    return tr(plural_key, **fmt)
