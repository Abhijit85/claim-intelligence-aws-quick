"""Project configuration loading.

Loads root .env first and backend/.env second, while preserving any environment
variables explicitly supplied by the shell or test process.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values


def load_project_env() -> None:
    root = Path(__file__).resolve().parent.parent
    original_keys = set(os.environ)
    for path in (root / ".env", root / "backend" / ".env"):
        for key, value in dotenv_values(path).items():
            if key in original_keys or value is None:
                continue
            os.environ[key] = value

    if os.getenv("AWS_PROFILE") == "":
        os.environ.pop("AWS_PROFILE", None)
