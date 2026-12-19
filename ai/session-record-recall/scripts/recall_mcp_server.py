"""Zero-dependency stdio MCP server exposing capped session-recall query tools."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ingest_daemon import sync_once
from store import RecordStore

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "session-recall", "version": "1.0.0"}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_record",
        "description": (
            "Search indexed session transcripts across harnesses using exact-token matching. "
            "Returns matching blocks with session_id, seq, error_flag, and 300-char excerpts."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Exact token, error code, path, or terms to search."},
                "session_id": {"type": "string", "description": "Optional session ID filter."},
                "cwd": {"type": "string", "description": "Optional workspace path filter."},
                "limit": {"type": "integer", "description": "Max results (1-50, default 20)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_record",
        "description": (
            "Read up to 50 sequential blocks from a session_id between start_seq and end_seq. "
            "Each block body is capped at 4,000 characters."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "Target session ID."},
                "start_seq": {"type": "integer", "description": "Starting sequence number (inclusive)."},
                "end_seq": {"type": "integer", "description": "Ending sequence number (inclusive)."},
            },
            "required": ["session_id", "start_seq", "end_seq"],
        },
    },
    {
        "name": "what_followed",
        "description": (
            "Locate a matching tool call or error and return the next k tool calls and exit statuses "
            "in the same session."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Error string, command, or symbol to anchor on."},
                "session_id": {"type": "string", "description": "Optional session ID filter."},
                "k": {"type": "integer", "description": "Number of following tool events (1-20, default 5)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "find_command",
        "description": (
            "Search past shell/terminal commands newest-first with their subsequent exit status "
            "and 300-char output excerpt."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command_substring": {"type": "string", "description": "Substring of the shell command."},
                "cwd": {"type": "string", "description": "Optional workspace path filter."},
                "limit": {"type": "integer", "description": "Max commands to return (1-50, default 20)."},
            },
            "required": ["command_substring"],
        },
    },
]


def _write_message(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _error_response(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_result(data: dict[str, Any], is_error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
        "isError": is_error,
    }


def _dispatch_tool(store: RecordStore, name: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        sync_once(store)
    except Exception as exc:
        print(f"session-recall sync warning: {exc}", file=sys.stderr)

    if name == "search_record":
        query = args.get("query")
        if not isinstance(query, str) or not query.strip():
            return _tool_result({"error": "Missing non-empty 'query' string."}, is_error=True)
        return _tool_result(
            store.search_record(
                query=query,
                session_id=args.get("session_id"),
                cwd=args.get("cwd"),
                limit=int(args.get("limit", 20)),
            )
        )

    if name == "read_record":
        session_id = args.get("session_id")
        if not isinstance(session_id, str) or not session_id.strip():
            return _tool_result({"error": "Missing non-empty 'session_id' string."}, is_error=True)
        if "start_seq" not in args or "end_seq" not in args:
            return _tool_result({"error": "Missing 'start_seq' or 'end_seq' integer."}, is_error=True)
        return _tool_result(
            store.read_record(
                session_id=session_id,
                start_seq=int(args["start_seq"]),
                end_seq=int(args["end_seq"]),
            )
        )

    if name == "what_followed":
        query = args.get("query")
        if not isinstance(query, str) or not query.strip():
            return _tool_result({"error": "Missing non-empty 'query' string."}, is_error=True)
        return _tool_result(
            store.what_followed(
                query=query,
                session_id=args.get("session_id"),
                k=int(args.get("k", 5)),
            )
        )

    if name == "find_command":
        sub = args.get("command_substring")
        if not isinstance(sub, str):
            return _tool_result({"error": "Missing 'command_substring' string."}, is_error=True)
        return _tool_result(
            store.find_command(
                command_substring=sub,
                cwd=args.get("cwd"),
                limit=int(args.get("limit", 20)),
            )
        )

    return _tool_result({"error": f"Unknown tool: {name}"}, is_error=True)


def handle_request(store: RecordStore, message: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 request and return a response dict (or None for notifications)."""
    req_id = message.get("id")
    method = message.get("method")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}

    if method == "notifications/initialized" or req_id is None:
        return None

    if method == "initialize":
        client_proto = params.get("protocolVersion") or PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": client_proto,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if not isinstance(tool_name, str):
            return _error_response(req_id, -32602, "Invalid params: missing tool name")
        try:
            result = _dispatch_tool(store, tool_name, arguments)
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except (TypeError, ValueError) as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _tool_result({"error": str(exc)}, is_error=True),
            }

    return _error_response(req_id, -32601, f"Method not found: {method}")


def main() -> int:
    with RecordStore() as store:
        for raw_line in sys.stdin:
            stripped = raw_line.strip()
            if not stripped:
                continue
            try:
                message = json.loads(stripped)
            except json.JSONDecodeError as exc:
                _write_message(_error_response(None, -32700, f"Parse error: {exc}"))
                continue
            if not isinstance(message, dict):
                _write_message(_error_response(None, -32600, "Invalid Request"))
                continue
            response = handle_request(store, message)
            if response is not None:
                _write_message(response)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
