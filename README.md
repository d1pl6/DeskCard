DeskCard - flashcard app that overlays on top of your screen until you finish the exercise

<img width="300" height="250" alt="showcase" src="https://github.com/d1pl6/DeskCard/blob/main/showcase/02_launcher.png" /><img width="300" height="250" alt="showcase" src="https://github.com/d1pl6/DeskCard/blob/main/showcase/05_anki.png" /><img width="300" height="250" alt="showcase" src="https://github.com/d1pl6/DeskCard/blob/main/showcase/08_choose.png" /><img width="300" height="250" alt="showcase" src="https://github.com/d1pl6/DeskCard/blob/main/showcase/15_editor.png" />

*[See more](https://github.com/d1pl6/DeskCard/tree/main/showcase)*

## Table of Contents
- [Install](#install)
- [Usage](#usage)
- [Editor](#editor)
- [Exercises](#exercises)
    - [Anki](#anki)
    - [Choose](#choose)
    - [Connect](#connect)
    - [Write](#write)
- [Global settings](#global-settings)
- [Settings](#settings)
- [Uninstall](#uninstall)
- [License](#license)

## Install
Python 3.10+

For audio, install `pygame-ce` (`python-pygame` or `python3-pygame-ce`, depending on your distro).

On Linux, install `tkinter` if it does not come with Python.

Install optional dependencies. `pygame-ce` for audio, `pillow` for images:
```sh
pip install pygame-ce pillow
```

Install or DeskCard on your system:
- CLI:
    ```sh
    pip install .
    ```
- App:
    ```
    # ~/.local/share/applications/deskcard.desktop
    [Desktop Entry]
    Type=Application
    Name=DeskCard
    Exec="/usr/bin/<python*>" "/path/to/app.py"
    # Or Exec="deskcard"
    Terminal=false
    ```

## Usage
Use `python tools/validator.py [all|text|sub|audio|image|other] FILE` to check a deck for problems. See `python tools/validator.py --help` for details.

```sh
# Launch
python -m app
python app.py
```

## Editor
**Edit deck** opens the loaded deck; **Create new deck** writes an empty deck and opens it.

- Categories: add, rename, delete (delete the cards or move them first), move all cards, enable/disable for study.
- Cards: add, edit both faces, duplicate, move between categories, delete, reset progress. Card ids stay unique across the deck.
- Table: search, category filter, sortable columns and a Columns menu. The category, id, front and back text columns are visible by default; sub, progress and media columns start hidden. The Columns menu changes either one layout for every deck or one per deck, depending on the Editor preference.
- Detail pane: text, sub, audio and image fields per face, audio Play/Stop, and image preview in its own window.
- Validation: blocking problems must be fixed before saving; warnings can be accepted. Invalid cards already in the file stay visible so they can be repaired.
- Saving keeps a `.bak` copy of the previous file and warns before overwriting a deck that changed on disk. `#` comments are not written back.

## Exercises
### Global Exercise settings
- Prompt settings:
    - Prompt content `[Text only|Audio only|Images only|Text+Audio|Text+Image|Audio+Image|All]` - What is shown in prompt.
- Answer settings:
    - Answer content `[Text only|Audio only|Images only|Text+Audio|Text+Image|Audio+Image|All]` - What appears after you answer.
- Other:
    - Direction `[Normal (P - A)|Reverse (A - P)|Random]`
    - Score (0-100) - set the score for cards per exercise (e.g you can set 0-49 in 'Anki', 50-99 in 'Choose' and 'Connect' and 100 in 'Write')

### Anki
Classic (almost) Anki.
Answer in your head, click **Show Answer**, then choose how difficult it was to answer.

### Choose
Pick the answer from the choices, then click **Confirm** (or press Enter).

- At least 2 choices are required.

### Connect
Connect left side with right one, then click **Confirm** (or press Enter).

- At least 2 connections are required.
- "Scoring mode" chooses how pairs affect scores: all or nothing, per pair, partial credit, or penalty only.

### Write
Write answer, then click **Confirm** (or press Enter).

- An empty answer counts as wrong.
- "Answer content" controls what appears after you answer.
- "Answer matching" controls how strictly your typing is graded: exact string, relaxed case with strict diacritics, or ignoring diacritics.

## Global settings
- Delay {T} - Wait before each batch, including the first, e.g. 30s, 1m30s, 3h.
- Batches in session {N} - Number of batches shown in the session.
- Cards in batch {N} - Cards shown per batch; the delay is applied before each batch.
- Delay Jitter {N} - % randomness added to the delay, e.g. 50% of 100s → 50–150s.

## Settings
- `Restrict closing exercise` - You cannot close the exercise window from within the app (force-closing is always available).
- `Score change` - Adjust the score change for "Impossible", "Hard", "Medium", "Light" and "Easy".
- `Always on top during exercises` - Exercise window stays on top of other windows.

- Other:
    - **Exercise**: `Exercise window opacity`; `Show "Skip" / "Quit"`; `Confirm on quit/reset`; `Randomize exercises`; `Randomize prompt content`; `Randomize answer content`; `Choose distractor source`; `Increase direction counter in normal/reverse modes`; `Increase direction counter in Random mode`; `Show "time passed: "`; `Show "cards in batch: "`; `Show "session batches: "`; `Position` (for the session status row).
    - **Window**: `Language`; `Remember window geometry`; `Remember window position / monitor`.
    - **Startup**: `Auto-load last deck on startup`; `Auto-load last settings file on startup`; `Default global settings` (Delay, Batches, Cards, Jitter).
    - **Images**: `Image display mode` (fit/stretch/original); `Max image size`; `Font scale`.
    - **Advanced**: `Enable debug log file`; `Increase direction counter in normal/reverse modes`.
    - **Editor**: `Editor column layout` (one set for every deck or one per deck); default visible columns; reset columns.
    - **Shortcuts**.

## Uninstall
Delete saved configs, decks, the DeskCard folder, and the DeskCard config directory:
- `~/.config/DeskCard` on Linux
- `%APPDATA%\DeskCard` on Windows
- `~/Library/Application Support/DeskCard` on macOS

Optional dependencies: `pygame-ce` for audio and `pillow` for images.

# Translation
```sh
python tools/i18n_report.py export              # (re)build the template
python tools/i18n_report.py diff de             # what is still English?
python tools/i18n_report.py diff de --list      # ... full key list
python tools/i18n_report.py diff de --write-missing=missing_de.ini # write missing in file
python tools/i18n_report.py diff de --strict    # exit 1 while gaps remain
```

## License
DeskCard is licensed under the GPL-2.0-or-later. If you did not get a copy, please see https://www.gnu.org/licenses/.
