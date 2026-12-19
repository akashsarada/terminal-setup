"""Shared normalization helpers for harness transcript adapters."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from store import NormalizedBlock

SHELL_TOOL_NAMES = frozenset(
    {
        "run_command",
        "bash",
        "terminal",
        "execute_command",
        "shell",
        "local_shell_call",
        "exec_command",
    }
)


def unwrap_json_str(value: Any) -> Any:
    """Decode double-JSON-encoded strings produced by some harness loggers."""
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if len(stripped) >= 2 and stripped[0] == '"' and stripped[-1] == '"':
        try:
            decoded = json.loads(stripped)
            if isinstance(decoded, str):
                return decoded
        except json.JSONDecodeError:
            pass
    return value


def extract_exit_code(text: str) -> int | None:
    """Extract a numeric process exit code from tool output text if present."""
    if not text:
        return None
    for pattern in (
        r"Command exited with code (\d+)",
        r"Exit code:\s*(\d+)",
        r"exit_code[\"']?\s*[:=]\s*(\d+)",
    ):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                return None
    return None


def detect_error_flag(
    is_error: bool | None = None,
    exit_code: int | None = None,
    status: str | None = None,
) -> bool:
    """Determine whether a tool result represents an error or non-zero exit."""
    if is_error:
        return True
    if exit_code is not None and exit_code != 0:
        return True
    if status and status.upper() in {"ERROR", "FAILED", "FAILURE"}:
        return True
    return False


def env_path_list(env_var: str, defaults: list[Path]) -> list[Path]:
    """Return colon-separated override paths from env_var or default paths."""
    raw = os.environ.get(env_var, "").strip()
    if not raw:
        return defaults
    return [Path(part).expanduser() for part in raw.split(os.pathsep) if part.strip()]


def serialize_value(value: Any) -> str:
    """Convert arbitrary JSON values into a compact string representation."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


__all__ = [
    "NormalizedBlock",
    "SHELL_TOOL_NAMES",
    "detect_error_flag",
    "env_path_list",
    "extract_exit_code",
    "serialize_value",
    "unwrap_json_str",
]
