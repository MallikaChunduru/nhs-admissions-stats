"""Structured JSON logging for the nhs_stats library.

Every library module logs through get_logger. Records are single-line JSON
objects so they can be shipped to any log aggregator without parsing rules.
"""

from __future__ import annotations

import json
import logging
import sys
import time


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    """Return a logger with a JSON stderr handler attached exactly once."""
    logger = logging.getLogger(name)
    has_json = any(isinstance(h.formatter, JsonFormatter) for h in logger.handlers)
    if not has_json:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False
    return logger


def log_event(logger: logging.Logger, event: str, **fields) -> None:
    """Log a structured event with arbitrary key-value fields."""
    logger.info(event, extra={"extra_fields": fields})
