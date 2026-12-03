"""
env_parsing.py — Small helpers that read list-like env values written in different styles.

Called by: core/config.py (ALGORITHMS, ADMIN_ROLES)
Calls:     nothing (pure)
Tested in: tests/unit/core/test_env_parsing.py

Why: values copied from other projects come in several shapes. `["RS256"]`, `RS256` and
`RS256, HS256` must all mean the same thing, so a copied .env never crashes start-up.
"""

from __future__ import annotations

import json


def parse_list(value: str | list[str] | None) -> list[str]:
    """Accept a JSON list, a comma-separated string, a single value, or nothing."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    text = value.strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            loaded = json.loads(text)
            if isinstance(loaded, list):
                return [str(item).strip() for item in loaded if str(item).strip()]
        except json.JSONDecodeError:
            text = text.strip("[]")
    return [part.strip().strip("'\"") for part in text.split(",") if part.strip().strip("'\"")]
