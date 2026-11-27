"""Exceptions raised by igtcorpus."""


class IgtError(Exception):
    """Base class of all igtcorpus errors."""


class InvalidDocumentError(IgtError):
    """The input document is malformed or does not follow the expected structure."""


class LevelError(IgtError):
    """A unit was asked for a level it does not contain, or units were nested wrongly."""


class UnsupportedFormatError(IgtError):
    """The requested input or output format is not supported."""
