"""OpenAI Codex CLI JSONL transcript adapter."""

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

HARNESS_NAME = "codex"


def discover_logs() -> list[tuple[str, Path]]:
    """Discover Codex CLI session JSONL logs."""
    roots = env_path_list("CODEX_LOG_DIRS", [Path.home() / ".codex" / "sessions"])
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
    """Parse one Codex CLI JSONL event (top-level or payload-wrapped) into normalized blocks."""
    event = json.loads(raw_line)
    if not isinstance(event, dict):
        return []

    timestamp = str(event.get("timestamp") or "")
    outer_type = str(event.get("type") or "")
    payload = event.get("payload") if isinstance(event.get("payload"), dict) else event

    if outer_type == "session_meta":
        if payload.get("id"):
            state["session_id"] = str(payload["id"])
        if payload.get("cwd"):
            state["cwd"] = str(payload["cwd"])
        return []

    sid = state.get("session_id") or session_id
    if payload.get("cwd"):
        state["cwd"] = str(payload["cwd"])
    cwd = state.get("cwd", "")

    item_type = str(payload.get("type") or outer_type)
    blocks: list[NormalizedBlock] = []
    block_idx = 0

    def next_idx() -> int:
        nonlocal block_idx
        idx = block_idx
        block_idx += 1
        return idx

    if item_type == "message":
        role = str(payload.get("role") or "assistant")
        text = _extract_codex_message_text(payload.get("content"))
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
        return blocks

    if item_type == "reasoning":
        text = _extract_codex_message_text(payload.get("summary") or payload.get("content"))
        if text:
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
                    body=text,
                )
            )
        return blocks

    if item_type in {"function_call", "local_shell_call", "custom_tool_call"}:
        tool_name = str(payload.get("name") or item_type)
        raw_args = payload.get("arguments") or payload.get("action") or payload.get("input") or {}
        args = _parse_args(raw_args)
        shell_cmd = ""
        if tool_name.lower() in SHELL_TOOL_NAMES or item_type == "local_shell_call":
            cmd_val = args.get("command") or args.get("cmd")
            if isinstance(cmd_val, list):
                shell_cmd = " ".join(str(part) for part in cmd_val)
            elif cmd_val is not None:
                shell_cmd = str(cmd_val)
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
                body=json.dumps({"name": tool_name, "arguments": args}, ensure_ascii=False),
            )
        )
        return blocks

    if item_type in {"function_call_output", "custom_tool_call_output"}:
        output_text = serialize_value(payload.get("output"))
        exit_code = _parse_codex_exit_code(output_text, payload)
        err_flag = detect_error_flag(
            is_error=bool(payload.get("is_error")),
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
                tool_name=str(payload.get("name") or ""),
                error_flag=err_flag,
                cwd=cwd,
                timestamp=timestamp,
                body=output_text,
            )
        )
    return blocks


def _extract_codex_message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for entry in content:
            if isinstance(entry, dict):
                parts.append(serialize_value(entry.get("text") or entry.get("input_text") or ""))
            else:
                parts.append(serialize_value(entry))
        return "\n".join(part for part in parts if part)
    return serialize_value(content)


def _parse_args(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            return {"raw": raw_args}
    return {}


def _parse_codex_exit_code(output_text: str, payload: dict[str, Any]) -> int | None:
    if "exit_code" in payload and payload["exit_code"] is not None:
        try:
            return int(payload["exit_code"])
        except (TypeError, ValueError):
            pass
    try:
        parsed = json.loads(output_text)
        if isinstance(parsed, dict):
            meta = parsed.get("metadata") if isinstance(parsed.get("metadata"), dict) else parsed
            if "exit_code" in meta and meta["exit_code"] is not None:
                return int(meta["exit_code"])
    except (json.JSONDecodeError, TypeError, ValueError):
        pass
    return extract_exit_code(output_text)
