"""Configuration is evaluated by the entry point which needs it."""

import os
from urllib.parse import urlsplit


def positive(name, default, maximum=None):
    value = int(os.getenv(name, default))
    if value < 1 or maximum is not None and value > maximum:
        raise ValueError(f"Invalid {name}")
    return value


def url(name, default):
    value = os.getenv(name, default).rstrip("/")
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid {name}")
    return value


def dsn(role):
    name = role.upper() + "_DSN"
    if not os.getenv(name):
        raise ValueError(f"Missing {name}")
    return os.environ[name]
