"""Logging setup for the backend."""

import logging


def setup_logging(level: str = "INFO") -> None:
    """Configure root logging once, with timestamps and module names."""
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # Quieten noisy third-party loggers a bit.
    for noisy in ("pymongo", "motor", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
