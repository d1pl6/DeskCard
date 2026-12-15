"""Shared media helpers for the exercise screens.

Audio uses pygame's mixer; images use Pillow when available. The helpers keep
PhotoImage objects alive in a cache so Tk never garbage-collects them while a
label is still displaying them.
"""

import importlib.util
import os
import tkinter as tk
from collections import OrderedDict

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

try:  # imported as src.ui.media
    from ..app_preferences import IMAGE_DISPLAY_MODES
    from ..i18n import tr
except ImportError:  # started as a script from src/ui
    from app_preferences import IMAGE_DISPLAY_MODES
    from i18n import tr

pygame = None
_PYGAME_CHECKED = False
_PYGAME_SPEC = None
Image = None
ImageTk = None
_PIL_CHECKED = False
_PIL_SPEC = None


_AUDIO_INITIALIZED = False
_SOUND = None
_IMAGE_CACHE_LIMIT = 32
_IMAGE_CACHE = OrderedDict()
_IMAGE_MODE = "fit"
_IMAGE_MAX = (0, 0)


def _pygame_spec_available():
    global _PYGAME_SPEC
    if _PYGAME_SPEC is None:
        _PYGAME_SPEC = importlib.util.find_spec("pygame") is not None
    return _PYGAME_SPEC


def _ensure_pygame():
    """Import pygame on first use so text-only sessions avoid startup cost."""
    global pygame, _PYGAME_CHECKED, _PYGAME_SPEC
    if pygame is not None:
        return pygame
    if _PYGAME_CHECKED:
        return None
    _PYGAME_CHECKED = True
    try:
        import pygame as _pygame
    except ImportError:  # pragma: no cover - exercised only on minimal installs
        _PYGAME_SPEC = False
        return None
    pygame = _pygame
    _PYGAME_SPEC = True
    return pygame


def _pil_spec_available():
    global _PIL_SPEC
    if _PIL_SPEC is None:
        _PIL_SPEC = importlib.util.find_spec("PIL.Image") is not None
    return _PIL_SPEC


def _ensure_pil():
    """Import Pillow on first use so text-only sessions avoid startup cost."""
    global Image, ImageTk, _PIL_CHECKED, _PIL_SPEC
    if Image is not None and ImageTk is not None:
        return Image, ImageTk
    if _PIL_CHECKED:
        return None, None
    _PIL_CHECKED = True
    try:
        from PIL import Image as _Image, ImageTk as _ImageTk
    except ImportError:  # pragma: no cover - exercised only on minimal installs
        _PIL_SPEC = False
        return None, None
    Image, ImageTk = _Image, _ImageTk
    _PIL_SPEC = True
    return Image, ImageTk


def audio_available():
    """Whether the audio backend can be imported."""
    if pygame is not None:
        return True
    if _PYGAME_CHECKED:
        return False
    return _pygame_spec_available()


def image_available():
    """Whether the image backend can be imported."""
    if Image is not None and ImageTk is not None:
        return True
    if _PIL_CHECKED:
        return False
    return _pil_spec_available()


def configure_images(mode="fit", max_width=0, max_height=0):
    """Set the shared image display mode and global size cap."""
    global _IMAGE_MODE, _IMAGE_MAX
    if mode not in IMAGE_DISPLAY_MODES:
        mode = "fit"
    try:
        maximum = (max(0, int(max_width)), max(0, int(max_height)))
    except (TypeError, ValueError):
        maximum = (0, 0)
    if mode == _IMAGE_MODE and maximum == _IMAGE_MAX:
        return
    _IMAGE_MODE = mode
    _IMAGE_MAX = maximum
    _IMAGE_CACHE.clear()


def _effective_size(max_size):
    """Apply the global cap without ever enlarging a screen's own slot."""
    width, height = int(max_size[0]), int(max_size[1])
    cap_width, cap_height = _IMAGE_MAX
    if cap_width:
        width = min(width, cap_width)
    if cap_height:
        height = min(height, cap_height)
    return max(1, width), max(1, height)


def play_audio(path):
    """Play an audio file, stopping whatever was playing before it.

    Raises :class:`RuntimeError` with a readable message when pygame cannot
    open the device or decode the file, so exercise screens can show a warning
    instead of failing silently.
    """
    global _AUDIO_INITIALIZED, _SOUND
    if not path:
        return False
    backend = _ensure_pygame()
    if backend is None:
        raise RuntimeError(tr("media.audio.missing_pygame"))
    try:
        if not _AUDIO_INITIALIZED:
            backend.mixer.init()
            _AUDIO_INITIALIZED = True
        stop_audio()
        _SOUND = backend.mixer.Sound(str(path))
        _SOUND.play()
        return True
    except (backend.error, OSError, UnicodeError, ValueError) as error:
        raise RuntimeError(
            tr("media.audio.failed", path=path, error=error)
        ) from error


def stop_audio():
    """Stop current playback; safe to call when nothing is playing."""
    backend = pygame
    if backend is not None and _AUDIO_INITIALIZED:
        backend.mixer.stop()
    global _SOUND
    _SOUND = None


def forget_image(path):
    """Drop cached sizes of one file so a replaced image reloads from disk."""
    prefix = str(path)
    for key in [key for key in _IMAGE_CACHE if key[0] == prefix]:
        del _IMAGE_CACHE[key]


def audio_busy():
    backend = pygame
    return backend is not None and _AUDIO_INITIALIZED and backend.mixer.get_busy()


def load_image(path, max_size=(240, 150)):
    """Return a cached :class:`PhotoImage` for ``path``.

    The shared display mode decides how the image relates to ``max_size``:
    ``fit`` keeps its aspect ratio, ``stretch`` fills the slot, and ``original``
    leaves small images alone while centre-cropping larger ones to the slot.
    A global max-image preference can only shrink the slot size.
    """
    if not path:
        return None
    image_mod, image_tk = _ensure_pil()
    if image_mod is None or image_tk is None:
        return None
    size = _effective_size(max_size)
    key = (str(path), size, _IMAGE_MODE, _IMAGE_MAX)
    if key in _IMAGE_CACHE:
        _IMAGE_CACHE.move_to_end(key)
        return _IMAGE_CACHE[key]
    try:
        with image_mod.open(path) as source:
            resample = image_mod.Resampling.LANCZOS
            needs_alpha = "A" in source.getbands() or (
                source.mode == "P" and "transparency" in source.info
            )
            target_mode = "RGBA" if needs_alpha else "RGB"
            if _IMAGE_MODE == "stretch":
                image = source.resize(size, resample)
            elif _IMAGE_MODE == "fit":
                fitted = source.copy()
                fitted.thumbnail(size, resample)
                image = fitted
            else:  # original: keep native size, honour global cap, crop to slot
                cap_width, cap_height = _IMAGE_MAX
                cap = (cap_width or source.width, cap_height or source.height)
                image = source.copy()
                if cap != (source.width, source.height):
                    image.thumbnail(cap, resample)
                if image.width > size[0] or image.height > size[1]:
                    left = max(0, (image.width - size[0]) // 2)
                    top = max(0, (image.height - size[1]) // 2)
                    image = image.crop((
                        left, top,
                        min(image.width, left + size[0]),
                        min(image.height, top + size[1]),
                    ))
            if image.mode != target_mode:
                image = image.convert(target_mode)
            photo = image_tk.PhotoImage(image)
    except (OSError, UnicodeError, ValueError, tk.TclError):
        return None
    _IMAGE_CACHE[key] = photo
    while len(_IMAGE_CACHE) > _IMAGE_CACHE_LIMIT:
        _IMAGE_CACHE.popitem(last=False)
    return photo


def image_frame(parent, path, width=240, height=150, max_size=(240, 150),
                bg="#2a2a2a", font=None):
    """Build a bordered frame holding a photo, or a dark "image" placeholder."""
    frame = tk.Frame(
        parent, bg=bg, width=width, height=height,
        highlightthickness=1, highlightbackground="#4f4f4f",
    )
    frame.pack_propagate(False)
    photo = load_image(path, max_size)
    if photo is None:
        label = tk.Label(
            frame, text=tr("media.image.placeholder"), bg=bg,
            fg="#666666", font=font,
        )
    else:
        label = tk.Label(frame, image=photo, bg=bg)
        label.image = photo
    label.place(relx=0.5, rely=0.5, anchor="center")
    return frame
