"""Exceptions raised by the KeyWe client."""


class KeyWeError(Exception):
    """Base class for KeyWe errors."""


class KeyWeConnectionError(KeyWeError):
    """The lock could not be reached or the session broke."""


class KeyWeTimeoutError(KeyWeConnectionError):
    """The lock did not answer in time."""


class KeyWeAuthError(KeyWeError):
    """The lock rejected the eKey, or is in registration mode."""


class KeyWeCommandError(KeyWeError):
    """The lock refused or failed a command."""
