"""Claude Code JSONL transcript adapter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from adapters.common import (
    SHELL_TOOL_NAMES,
    NormalizedBlock,
    detect_error_flag,
    env_path_list,
    extract_exit_code,
    serialize_value,
)

HARNESS_NAME = "claude-code"


def discover_logs() -> list[tuple[str, Path]]:
    """Discover Claude Code project session JSONL logs."""
    roots = env_path_list("CLAUDE_LOG_DIRS", [Path.home() / ".claude" / "projects"])
    discovered: list[tuple[str, Path]] = []
    for root in roots:
        if not root.is_dir():
            continue
        for jsonl_path in sorted(root.rglob("*.jsonl")):
            if jsonl_path.is_file():
                discovered.append((jsonl_path.stem, jsonl_path))
    return discovered


def parse_line(
    raw_line: str,
    session_id: str,
    default_seq: int,
    state: dict[str, str],
) -> list[NormalizedBlock]:
    """Parse one Claude Code JSONL event into normalized blocks."""
    event = json.loads(raw_line)
    if not isinstance(event, dict):
        return []

    sid = str(event.get("sessionId") or session_id)
    if event.get("cwd"):
        state["cwd"] = str(event["cwd"])
    cwd = state.get("cwd", "")
    timestamp = str(event.get("timestamp") or "")

    message = event.get("message")
    if not isinstance(message, dict):
        return []

    role = str(message.get("role") or event.get("type") or "assistant")
    content = message.get("content")
    blocks: list[NormalizedBlock] = []
    block_idx = 0

    def next_idx() -> int:
        nonlocal block_idx
        idx = block_idx
        block_idx += 1
        return idx

    if isinstance(content, str):
        if content:
            blocks.append(
                NormalizedBlock(
                    session_id=sid,
                    harness=HARNESS_NAME,
                    seq=default_seq,
                    block_index=next_idx(),
                    role=role,
                    block_type="text",
                    cwd=cwd,
                    timestamp=timestamp,
                    body=content,
                )
            )
        return blocks

    if not isinstance(content, list):
        return blocks

    for item in content:
        if not isinstance(item, dict):
            continue
        item_type = str(item.get("type") or "")
        if item_type == "text":
            text = serialize_value(item.get("text"))
            if text:
                blocks.append(
                    NormalizedBlock(
                        session_id=sid,
                        harness=HARNESS_NAME,
                        seq=default_seq,
                        block_index=next_idx(),
                        role=role,
                        block_type="text",
                        cwd=cwd,
                        timestamp=timestamp,
                        body=text,
                    )
                )
        elif item_type == "thinking":
            thinking = serialize_value(item.get("thinking"))
            if thinking:
                blocks.append(
                    NormalizedBlock(
                        session_id=sid,
                        harness=HARNESS_NAME,
                        seq=default_seq,
                        block_index=next_idx(),
                        role="assistant",
                        block_type="thinking",
                        cwd=cwd,
                        timestamp=timestamp,
                        body=thinking,
                    )
                )
        elif item_type == "tool_use":
            tool_name = str(item.get("name") or "")
            tool_input = item.get("input") if isinstance(item.get("input"), dict) else {}
            shell_cmd = ""
            if tool_name.lower() in SHELL_TOOL_NAMES:
                shell_cmd = str(tool_input.get("command") or tool_input.get("cmd") or "")
            blocks.append(
                NormalizedBlock(
                    session_id=sid,
                    harness=HARNESS_NAME,
                    seq=default_seq,
                    block_index=next_idx(),
                    role="assistant",
                    block_type="tool_call",
                    tool_name=tool_name,
                    shell_command=shell_cmd,
                    cwd=cwd,
                    timestamp=timestamp,
                    body=json.dumps({"name": tool_name, "input": tool_input}, ensure_ascii=False),
                )
            )
        elif item_type == "tool_result":
            result_body = _flatten_tool_result_content(item.get("content"))
            exit_code = extract_exit_code(result_body)
            err_flag = detect_error_flag(
                is_error=bool(item.get("is_error")),
                exit_code=exit_code,
            )
            blocks.append(
                NormalizedBlock(
                    session_id=sid,
                    harness=HARNESS_NAME,
                    seq=default_seq,
                    block_index=next_idx(),
                    role="tool",
                    block_type="tool_result",
                    tool_name=str(item.get("name") or ""),
                    error_flag=err_flag,
                    cwd=cwd,
                    timestamp=timestamp,
                    body=result_body,
                )
            )
    return blocks


def _flatten_tool_result_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for entry in content:
            if isinstance(entry, dict):
                parts.append(serialize_value(entry.get("text") or entry))
            else:
                parts.append(serialize_value(entry))
        return "\n".join(part for part in parts if part)
    return serialize_value(content)
