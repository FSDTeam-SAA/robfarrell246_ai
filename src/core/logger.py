"""Application logging setup; feature decisions and request formatting do not belong here."""

import logging


def get_logger(name: str) -> logging.Logger:
    """Return a named standard-library logger."""
    return logging.getLogger(name)
