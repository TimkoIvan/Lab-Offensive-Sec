"""Consistent stdout logging configuration."""

import logging
import sys


def setup_logger(level: str = "INFO") -> logging.Logger:
    """Configure and return the top-level `nettool` logger."""
    logger = logging.getLogger("nettool")
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            fmt="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    logger.propagate = False
    return logger
