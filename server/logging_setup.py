"""Central logging configuration for the geezcodE server.

Logs go to data/logs/geezcode.log (rotating, 5 x 1 MB) and the console.
Every module should use `logging.getLogger(__name__)` — never bare print().
"""
from __future__ import annotations

import logging
import logging.handlers

from . import config

_CONFIGURED = False


def setup_logging(level: str = "INFO") -> None:
    """Idempotent root-logger setup. Safe to call multiple times."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    log_dir = config.DATA_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s :: %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "geezcode.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(levelname)-7s %(name)s :: %(message)s"))

    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.addHandler(file_handler)
    root.addHandler(console)

    # Uvicorn's loggers stay useful but shouldn't double-print via our handlers.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        lg = logging.getLogger(name)
        lg.handlers.clear()
        lg.propagate = True

    _CONFIGURED = True
