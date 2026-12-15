"""Errors raised while reading DeskCard's data files."""


class ConfigError(Exception):
    """The config file could not be read or parsed at all (bad JSON, wrong shape)."""


class SettingsError(Exception):
    """A settings value is malformed and the session cannot be built from it."""


class EditorError(Exception):
    """A deck edit could not be applied (invalid name, duplicate id, write failure)."""


class EditorConflict(EditorError):
    """The deck file changed on disk after the editor opened it."""
