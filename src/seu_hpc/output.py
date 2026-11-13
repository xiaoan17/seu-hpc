"""Stable, redacted JSON output for terminal and programmatic use."""

import json
import re
import sys
from typing import Any

_SECRET_KEY = re.compile(r"(?:authorization|cookie|password|token|secret|api[-_]?key)", re.I)
_SECRET_TEXT = re.compile(
    r"(?i)(bearer\s+)[^\s,;\"']+|((?:access_token|refresh_token|authorization)=)[^&\s]+"
)


def redact_text(text: str) -> str:
    """Remove common credential forms from error messages."""
    return _SECRET_TEXT.sub(lambda match: (match.group(1) or match.group(2)) + "[REDACTED]", text)


def redact(value: Any) -> Any:
    """Recursively redact values whose keys look credential-related."""
    if isinstance(value, dict):
        return {
            str(key): "[REDACTED]" if _SECRET_KEY.search(str(key)) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def emit_ok(data: Any) -> None:
    """Write a successful JSON envelope to stdout."""
    json.dump({"ok": True, "data": redact(data)}, sys.stdout, ensure_ascii=False, default=str)
    sys.stdout.write("\n")


def emit_error(code: str, message: str) -> None:
    """Write an error JSON envelope to stdout."""
    json.dump(
        {"ok": False, "error": {"code": code, "message": redact_text(message)}},
        sys.stdout,
        ensure_ascii=False,
    )
    sys.stdout.write("\n")


def progress(message: str) -> None:
    """Write human-oriented progress separately from machine-readable output."""
    print(redact_text(message), file=sys.stderr)
