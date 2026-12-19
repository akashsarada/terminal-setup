"""Registry of supported harness transcript adapters."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from adapters import antigravity, claude_code, codex
from adapters.common import NormalizedBlock

ParserFn = Callable[[str, str, int, dict[str, str]], list[NormalizedBlock]]


def discover_all() -> list[tuple[str, str, Path, ParserFn]]:
    """Return (harness, session_id, file_path, parser_fn) tuples for all discovered logs."""
    items: list[tuple[str, str, Path, ParserFn]] = []
    for mod in (antigravity, claude_code, codex):
        for session_id, path in mod.discover_logs():
            items.append((mod.HARNESS_NAME, session_id, path, mod.parse_line))
    return items
