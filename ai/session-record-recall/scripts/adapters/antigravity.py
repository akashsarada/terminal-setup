"""Antigravity CLI/IDE transcript adapter."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from adapters.common import (
    SHELL_TOOL_NAMES,
    NormalizedBlock,
    detect_error_flag,
    env_path_list,
    extract_exit_code,
    serialize_value,
    unwrap_json_str,
)

HARNESS_NAME = "antigravity"
CWD_PATTERNS = (
    re.compile(r"Command Working Directory:\s*(.+)", re.IGNORECASE),
    re.compile(r"Active Workspaces:\s*\n\s*-\s*(.+)", re.IGNORECASE),
)


def discover_logs() -> list[tuple[str, Path]]:
    """Discover Antigravity transcripts, preferring transcript_full.jsonl over transcript.jsonl."""
    roots = env_path_list(
        "ANTIGRAVITY_BRAIN_DIRS",
        [
            Path.home() / ".gemini" / "antigravity-cli" / "brain",
            Path.home() / ".gemini" / "antigravity" / "brain",
        ],
    )
    discovered: dict[str, Path] = {}
    for root in roots:
        if not root.is_dir():
            continue
        for session_dir in sorted(root.iterdir()):
            if not session_dir.is_dir():
                continue
            logs_dir = session_dir / ".system_generated" / "logs"
            if not logs_dir.is_dir():
                continue
            full_log = logs_dir / "transcript_full.jsonl"
            compact_log = logs_dir / "transcript.jsonl"
            chosen = full_log if full_log.is_file() else compact_log
            if chosen.is_file() and session_dir.name not in discovered:
                discovered[session_dir.name] = chosen
    return sorted(discovered.items(), key=lambda item: item[0])


def _extract_cwd(text: str) -> str:
    for pattern in CWD_PATTERNS:
        match = pattern.search(text)
        if match:
            candidate = match.group(1).strip().strip("`")
            if candidate:
                return candidate
    return ""


def _parse_tool_args(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, dict):
        return {k: unwrap_json_str(v) for k, v in raw_args.items()}
    if isinstance(raw_args, str):
        unwrapped = unwrap_json_str(raw_args)
        if isinstance(unwrapped, str):
            try:
                parsed = json.loads(unwrapped)
                if isinstance(parsed, dict):
                    return {k: unwrap_json_str(v) for k, v in parsed.items()}
            except json.JSONDecodeError:
                return {"raw": unwrapped}
        return {"raw": serialize_value(unwrapped)}
    return {}


def parse_line(
    raw_line: str,
    session_id: str,
    default_seq: int,
    state: dict[str, str],
) -> list[NormalizedBlock]:
    """Parse one Antigravity transcript JSONL line into normalized blocks."""
    event = json.loads(raw_line)
    if not isinstance(event, dict):
        return []

    seq = int(event.get("step_index", default_seq))
    timestamp = str(event.get("created_at") or "")
    event_type = str(event.get("type") or "").upper()
    blocks: list[NormalizedBlock] = []
    block_idx = 0

    def next_idx() -> int:
        nonlocal block_idx
        idx = block_idx
        block_idx += 1
        return idx

    if event_type == "USER_INPUT":
        content = serialize_value(event.get("content"))
        found_cwd = _extract_cwd(content)
        if found_cwd:
            state["cwd"] = found_cwd
        if content:
            blocks.append(
                NormalizedBlock(
                    session_id=session_id,
                    harness=HARNESS_NAME,
                    seq=seq,
                    block_index=next_idx(),
                    role="user",
                    block_type="text",
                    cwd=state.get("cwd", ""),
                    timestamp=timestamp,
                    body=content,
                )
            )
        return blocks

    cwd = state.get("cwd", "")
    if event_type == "PLANNER_RESPONSE":
        thinking = serialize_value(event.get("thinking"))
        if thinking:
            blocks.append(
                NormalizedBlock(
                    session_id=session_id,
                    harness=HARNESS_NAME,
                    seq=seq,
                    block_index=next_idx(),
                    role="assistant",
                    block_type="thinking",
                    cwd=cwd,
                    timestamp=timestamp,
                    body=thinking,
                )
            )
        content = serialize_value(event.get("content") or event.get("response"))
        if content:
            blocks.append(
                NormalizedBlock(
                    session_id=session_id,
                    harness=HARNESS_NAME,
                    seq=seq,
                    block_index=next_idx(),
                    role="assistant",
                    block_type="text",
                    cwd=cwd,
                    timestamp=timestamp,
                    body=content,
                )
            )
        for call in event.get("tool_calls") or []:
            if not isinstance(call, dict):
                continue
            tool_name = str(call.get("name") or "")
            args = _parse_tool_args(call.get("args"))
            shell_cmd = ""
            if tool_name.lower() in SHELL_TOOL_NAMES:
                shell_cmd = str(args.get("CommandLine") or args.get("command") or args.get("cmd") or "")
            blocks.append(
                NormalizedBlock(
                    session_id=session_id,
                    harness=HARNESS_NAME,
                    seq=seq,
                    block_index=next_idx(),
                    role="assistant",
                    block_type="tool_call",
                    tool_name=tool_name,
                    shell_command=shell_cmd,
                    cwd=cwd,
                    timestamp=timestamp,
                    body=json.dumps({"name": tool_name, "args": args}, ensure_ascii=False),
                )
            )
        return blocks

    content = serialize_value(event.get("content") or event.get("output"))
    status = str(event.get("status") or "")
    exit_code = extract_exit_code(content)
    err_flag = detect_error_flag(
        is_error=bool(event.get("is_error")),
        exit_code=exit_code,
        status=status,
    )
    if content or err_flag:
        blocks.append(
            NormalizedBlock(
                session_id=session_id,
                harness=HARNESS_NAME,
                seq=seq,
                block_index=next_idx(),
                role="tool",
                block_type="tool_result",
                tool_name=str(event.get("tool_name") or ""),
                error_flag=err_flag,
                cwd=cwd,
                timestamp=timestamp,
                body=content,
            )
        )
    return blocks
