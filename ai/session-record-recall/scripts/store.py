"""SQLite FTS5 session record store with exact-token matching and capped recall."""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TOKEN_RE = re.compile(r"[A-Za-z0-9.+]+")
MIN_TOKEN_BYTES = 3
MAX_TOKEN_BYTES = 50
MAX_EXCERPT_CHARS = 300
MAX_READ_ROWS = 50
MAX_READ_BODY_CHARS = 4000
MAX_FOLLOWED_EXCERPT_CHARS = 600


@dataclass(frozen=True)
class NormalizedBlock:
    """Canonical one-row-per-content-block record across all agent harnesses."""

    session_id: str
    harness: str
    seq: int
    block_index: int
    role: str
    block_type: str
    tool_name: str = ""
    shell_command: str = ""
    error_flag: bool = False
    cwd: str = ""
    timestamp: str = ""
    body: str = ""


def default_db_path() -> Path:
    """Return the configured session database path, defaulting to ~/.agent-record/sessions.db."""
    override = os.environ.get("AGENT_RECORD_DB", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".agent-record" / "sessions.db"


def extract_tokens(text: str) -> list[str]:
    """Extract lowercase [A-Za-z0-9.+] tokens between 3 and 50 UTF-8 bytes."""
    if not text:
        return []
    tokens: list[str] = []
    for match in TOKEN_RE.finditer(text):
        tok = match.group(0).lower()
        size = len(tok.encode("utf-8"))
        if MIN_TOKEN_BYTES <= size <= MAX_TOKEN_BYTES:
            tokens.append(tok)
    return tokens


def _unique_ordered(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _make_excerpt(text: str, terms: list[str], max_chars: int = MAX_EXCERPT_CHARS) -> str:
    if not text:
        return ""
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= max_chars:
        return compact

    lower = compact.lower()
    hit_pos = -1
    for term in terms:
        if not term:
            continue
        idx = lower.find(term.lower())
        if idx != -1 and (hit_pos == -1 or idx < hit_pos):
            hit_pos = idx

    if hit_pos == -1:
        return compact[: max_chars - 3] + "..."

    half = max_chars // 3
    start = max(0, hit_pos - half)
    end = start + max_chars
    if end > len(compact):
        end = len(compact)
        start = max(0, end - max_chars)

    snippet = compact[start:end]
    if start > 0:
        snippet = "..." + snippet[3:]
    if end < len(compact):
        snippet = snippet[:-3] + "..."
    return snippet[:max_chars]


def _extract_exit_code_from_text(text: str) -> int | None:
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


class RecordStore:
    """SQLite FTS5 store for normalized session blocks and incremental file state."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path).expanduser() if db_path else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> RecordStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _init_schema(self) -> None:
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS ingested_files (
                source_path TEXT PRIMARY KEY,
                harness TEXT NOT NULL,
                session_id TEXT NOT NULL,
                byte_offset INTEGER NOT NULL DEFAULT 0,
                next_seq INTEGER NOT NULL DEFAULT 0,
                mtime_ns INTEGER NOT NULL DEFAULT 0,
                file_size INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS blocks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                harness TEXT NOT NULL,
                seq INTEGER NOT NULL,
                block_index INTEGER NOT NULL,
                role TEXT NOT NULL,
                block_type TEXT NOT NULL,
                tool_name TEXT NOT NULL DEFAULT '',
                shell_command TEXT NOT NULL DEFAULT '',
                error_flag INTEGER NOT NULL DEFAULT 0,
                cwd TEXT NOT NULL DEFAULT '',
                timestamp TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL DEFAULT '',
                UNIQUE(session_id, seq, block_index)
            );

            CREATE INDEX IF NOT EXISTS idx_blocks_session_seq
                ON blocks(session_id, seq, block_index);
            CREATE INDEX IF NOT EXISTS idx_blocks_cwd_ts
                ON blocks(cwd, timestamp DESC);
            CREATE INDEX IF NOT EXISTS idx_blocks_shell
                ON blocks(shell_command) WHERE shell_command != '';

            -- Standard FTS5 table (not content='') so DELETE works on SQLite 3.37+.
            CREATE VIRTUAL TABLE IF NOT EXISTS blocks_fts USING fts5(
                search_tokens,
                tokenize="unicode61 tokenchars '.+'"
            );
            """
        )
        self.conn.commit()

    def get_file_state(self, source_path: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT * FROM ingested_files WHERE source_path = ?",
            (source_path,),
        ).fetchone()
        return dict(row) if row else None

    def upsert_file_state(
        self,
        source_path: str,
        harness: str,
        session_id: str,
        byte_offset: int,
        next_seq: int,
        mtime_ns: int,
        file_size: int,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO ingested_files (
                    source_path, harness, session_id, byte_offset, next_seq,
                    mtime_ns, file_size, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_path) DO UPDATE SET
                    harness = excluded.harness,
                    session_id = excluded.session_id,
                    byte_offset = excluded.byte_offset,
                    next_seq = excluded.next_seq,
                    mtime_ns = excluded.mtime_ns,
                    file_size = excluded.file_size,
                    updated_at = excluded.updated_at
                """,
                (source_path, harness, session_id, byte_offset, next_seq, mtime_ns, file_size, now),
            )

    def delete_session(self, session_id: str) -> None:
        with self.conn:
            rows = self.conn.execute(
                "SELECT id FROM blocks WHERE session_id = ?",
                (session_id,),
            ).fetchall()
            for row in rows:
                self.conn.execute("DELETE FROM blocks_fts WHERE rowid = ?", (row["id"],))
            self.conn.execute("DELETE FROM blocks WHERE session_id = ?", (session_id,))

    def insert_blocks(self, blocks: list[NormalizedBlock]) -> int:
        if not blocks:
            return 0
        inserted = 0
        with self.conn:
            for block in blocks:
                cursor = self.conn.execute(
                    """
                    INSERT OR IGNORE INTO blocks (
                        session_id, harness, seq, block_index, role, block_type,
                        tool_name, shell_command, error_flag, cwd, timestamp, body
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        block.session_id,
                        block.harness,
                        block.seq,
                        block.block_index,
                        block.role,
                        block.block_type,
                        block.tool_name,
                        block.shell_command,
                        1 if block.error_flag else 0,
                        block.cwd,
                        block.timestamp,
                        block.body,
                    ),
                )
                if cursor.rowcount <= 0:
                    continue
                inserted += 1
                row_id = cursor.lastrowid
                combined = " ".join(
                    part for part in (block.body, block.tool_name, block.shell_command, block.cwd) if part
                )
                tokens = " ".join(_unique_ordered(extract_tokens(combined)))
                self.conn.execute(
                    "INSERT INTO blocks_fts(rowid, search_tokens) VALUES (?, ?)",
                    (row_id, tokens),
                )
        return inserted

    def stats(self) -> dict[str, int]:
        row = self.conn.execute(
            "SELECT COUNT(*) AS block_count, COUNT(DISTINCT session_id) AS session_count FROM blocks"
        ).fetchone()
        return {
            "blocks": int(row["block_count"]) if row else 0,
            "sessions": int(row["session_count"]) if row else 0,
        }

    def _build_filters(
        self,
        session_id: str | None,
        cwd: str | None,
    ) -> tuple[list[str], list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if session_id:
            clauses.append("b.session_id = ?")
            params.append(session_id)
        if cwd:
            escaped = _escape_like(cwd.rstrip("/"))
            clauses.append("(b.cwd = ? OR b.cwd LIKE ? ESCAPE '\\')")
            params.append(cwd)
            params.append(f"{escaped}/%")
        return clauses, params

    def _classify_query_terms(self, query: str) -> tuple[list[str], list[str], list[str]]:
        raw_runs = [m.group(0).lower() for m in TOKEN_RE.finditer(query or "")]
        valid: list[str] = []
        oversized: list[str] = []
        undersized: list[str] = []
        for run in raw_runs:
            size = len(run.encode("utf-8"))
            if MIN_TOKEN_BYTES <= size <= MAX_TOKEN_BYTES:
                valid.append(run)
            elif size > MAX_TOKEN_BYTES:
                oversized.append(run)
            else:
                undersized.append(run)
        return _unique_ordered(valid), _unique_ordered(oversized), _unique_ordered(undersized)

    def _query_matching_rows(
        self,
        query: str,
        session_id: str | None,
        cwd: str | None,
        limit: int,
        prefer_tool_or_error: bool = False,
    ) -> tuple[list[sqlite3.Row], list[str]]:
        valid, oversized, undersized = self._classify_query_terms(query)
        clauses, params = self._build_filters(session_id, cwd)
        order_prefix = (
            "b.error_flag DESC, CASE WHEN b.block_type IN ('tool_call', 'tool_result') THEN 0 ELSE 1 END, "
            if prefer_tool_or_error
            else ""
        )

        if valid and not oversized:
            fts_query = " AND ".join(f'"{tok}"' for tok in valid)
            extra_where = f" AND {' AND '.join(clauses)}" if clauses else ""
            sql = f"""
                SELECT b.*
                FROM blocks_fts f
                JOIN blocks b ON b.id = f.rowid
                WHERE blocks_fts MATCH ?{extra_where}
                ORDER BY {order_prefix}bm25(blocks_fts), b.timestamp DESC, b.seq DESC
                LIMIT ?
            """
            rows = self.conn.execute(sql, [fts_query, *params, limit]).fetchall()
            return rows, valid + undersized

        terms = valid + oversized + undersized
        if not terms:
            stripped = (query or "").strip().lower()
            if stripped:
                terms = [stripped]
        if not terms:
            return [], []

        for term in terms:
            escaped = _escape_like(term)
            like_pat = f"%{escaped}%"
            clauses.append(
                "(LOWER(b.body) LIKE ? ESCAPE '\\' OR LOWER(b.shell_command) LIKE ? ESCAPE '\\' "
                "OR LOWER(b.tool_name) LIKE ? ESCAPE '\\')"
            )
            params.extend([like_pat, like_pat, like_pat])

        where_sql = " AND ".join(clauses)
        sql = f"""
            SELECT b.*
            FROM blocks b
            WHERE {where_sql}
            ORDER BY {order_prefix}b.timestamp DESC, b.seq DESC, b.block_index DESC
            LIMIT ?
        """
        rows = self.conn.execute(sql, [*params, limit]).fetchall()
        return rows, terms

    def search_record(
        self,
        query: str,
        session_id: str | None = None,
        cwd: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Search normalized session blocks using exact-token FTS5 and 300-char excerpts."""
        capped_limit = max(1, min(int(limit), 50))
        rows, highlight_terms = self._query_matching_rows(query, session_id, cwd, capped_limit)
        results = [
            {
                "session_id": row["session_id"],
                "harness": row["harness"],
                "seq": row["seq"],
                "block_index": row["block_index"],
                "role": row["role"],
                "block_type": row["block_type"],
                "tool_name": row["tool_name"],
                "shell_command": row["shell_command"],
                "error_flag": bool(row["error_flag"]),
                "cwd": row["cwd"],
                "timestamp": row["timestamp"],
                "excerpt": _make_excerpt(
                    row["body"] or row["shell_command"] or row["tool_name"],
                    highlight_terms,
                    MAX_EXCERPT_CHARS,
                ),
            }
            for row in rows
        ]
        payload: dict[str, Any] = {
            "query": query,
            "count": len(results),
            "results": results,
        }
        if not results and len(highlight_terms) > 1:
            payload["hint"] = (
                "No matches for all terms together; retry with a single key token or find_command."
            )
        return payload

    def read_record(self, session_id: str, start_seq: int, end_seq: int) -> dict[str, Any]:
        """Read up to 50 sequential blocks from a session, capping each body at 4,000 chars."""
        low = min(int(start_seq), int(end_seq))
        high = max(int(start_seq), int(end_seq))
        rows = self.conn.execute(
            """
            SELECT * FROM blocks
            WHERE session_id = ? AND seq BETWEEN ? AND ?
            ORDER BY seq ASC, block_index ASC
            LIMIT ?
            """,
            (session_id, low, high, MAX_READ_ROWS + 1),
        ).fetchall()

        has_more = len(rows) > MAX_READ_ROWS
        trimmed = rows[:MAX_READ_ROWS]
        items: list[dict[str, Any]] = []
        for row in trimmed:
            body = row["body"] or ""
            truncated = len(body) > MAX_READ_BODY_CHARS
            items.append(
                {
                    "seq": row["seq"],
                    "block_index": row["block_index"],
                    "role": row["role"],
                    "block_type": row["block_type"],
                    "tool_name": row["tool_name"],
                    "shell_command": row["shell_command"],
                    "error_flag": bool(row["error_flag"]),
                    "cwd": row["cwd"],
                    "timestamp": row["timestamp"],
                    "body": body[:MAX_READ_BODY_CHARS],
                    "truncated": truncated,
                }
            )
        return {
            "session_id": session_id,
            "start_seq": low,
            "end_seq": high,
            "count": len(items),
            "has_more": has_more,
            "blocks": items,
        }

    def what_followed(
        self,
        query: str,
        session_id: str | None = None,
        k: int = 5,
    ) -> dict[str, Any]:
        """Locate a matching tool call or error and return the next k tool calls/results."""
        capped_k = max(1, min(int(k), 20))
        anchors, highlight_terms = self._query_matching_rows(
            query,
            session_id,
            None,
            1,
            prefer_tool_or_error=True,
        )
        if not anchors:
            return {"query": query, "anchor": None, "followed_by": []}

        anchor = anchors[0]
        next_rows = self.conn.execute(
            """
            SELECT * FROM blocks
            WHERE session_id = ?
              AND block_type IN ('tool_call', 'tool_result')
              AND (seq > ? OR (seq = ? AND block_index > ?))
            ORDER BY seq ASC, block_index ASC
            LIMIT ?
            """,
            (anchor["session_id"], anchor["seq"], anchor["seq"], anchor["block_index"], capped_k),
        ).fetchall()

        return {
            "query": query,
            "anchor": {
                "session_id": anchor["session_id"],
                "seq": anchor["seq"],
                "block_index": anchor["block_index"],
                "block_type": anchor["block_type"],
                "tool_name": anchor["tool_name"],
                "shell_command": anchor["shell_command"],
                "error_flag": bool(anchor["error_flag"]),
                "timestamp": anchor["timestamp"],
                "excerpt": _make_excerpt(
                    anchor["body"] or anchor["shell_command"],
                    highlight_terms,
                    MAX_FOLLOWED_EXCERPT_CHARS,
                ),
            },
            "followed_by": [
                {
                    "seq": row["seq"],
                    "block_index": row["block_index"],
                    "block_type": row["block_type"],
                    "tool_name": row["tool_name"],
                    "shell_command": row["shell_command"],
                    "error_flag": bool(row["error_flag"]),
                    "exit_code": _extract_exit_code_from_text(row["body"]),
                    "timestamp": row["timestamp"],
                    "excerpt": _make_excerpt(
                        row["body"] or row["shell_command"],
                        [],
                        MAX_FOLLOWED_EXCERPT_CHARS,
                    ),
                }
                for row in next_rows
            ],
        }

    def find_command(
        self,
        command_substring: str,
        cwd: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """Search past shell commands newest-first and attach their subsequent exit status."""
        capped_limit = max(1, min(int(limit), 50))
        clauses = ["b.shell_command != ''"]
        params: list[Any] = []

        if command_substring:
            escaped = _escape_like(command_substring.strip().lower())
            clauses.append("LOWER(b.shell_command) LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        if cwd:
            escaped_cwd = _escape_like(cwd.rstrip("/"))
            clauses.append("(b.cwd = ? OR b.cwd LIKE ? ESCAPE '\\')")
            params.extend([cwd, f"{escaped_cwd}/%"])

        where_sql = " AND ".join(clauses)
        rows = self.conn.execute(
            f"""
            SELECT b.* FROM blocks b
            WHERE {where_sql}
            ORDER BY b.timestamp DESC, b.id DESC
            LIMIT ?
            """,
            [*params, capped_limit],
        ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            next_result = self.conn.execute(
                """
                SELECT error_flag, body FROM blocks
                WHERE session_id = ?
                  AND block_type = 'tool_result'
                  AND (seq > ? OR (seq = ? AND block_index > ?))
                  AND seq <= ?
                ORDER BY seq ASC, block_index ASC
                LIMIT 1
                """,
                (row["session_id"], row["seq"], row["seq"], row["block_index"], row["seq"] + 3),
            ).fetchone()

            out_body = next_result["body"] if next_result else ""
            err_flag = bool(next_result["error_flag"]) if next_result else bool(row["error_flag"])
            results.append(
                {
                    "session_id": row["session_id"],
                    "harness": row["harness"],
                    "seq": row["seq"],
                    "shell_command": row["shell_command"],
                    "cwd": row["cwd"],
                    "timestamp": row["timestamp"],
                    "error_flag": err_flag,
                    "exit_code": _extract_exit_code_from_text(out_body),
                    "output_excerpt": _make_excerpt(out_body, [], MAX_EXCERPT_CHARS),
                }
            )
        return {
            "command_substring": command_substring,
            "count": len(results),
            "results": results,
        }
