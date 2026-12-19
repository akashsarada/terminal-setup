"""Incremental log ingester that normalizes harness transcripts into SQLite FTS5."""

from __future__ import annotations

import argparse
import contextlib
import json
import signal
import sys
import time
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from adapters import ParserFn, discover_all
from adapters.common import NormalizedBlock
from store import RecordStore

try:
    import fcntl
except ImportError:
    fcntl = None  # type: ignore[assignment]


@contextlib.contextmanager
def _file_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+", encoding="utf-8")
    try:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        if fcntl is not None:
            with contextlib.suppress(OSError):
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()


def _seed_session_cwd(store: RecordStore, session_id: str) -> dict[str, str]:
    row = store.conn.execute(
        "SELECT cwd FROM blocks WHERE session_id = ? AND cwd != '' ORDER BY id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    return {"cwd": str(row["cwd"])} if row else {}


def _ingest_file(
    store: RecordStore,
    harness: str,
    session_id: str,
    file_path: Path,
    parser_fn: ParserFn,
) -> tuple[int, bool]:
    stat = file_path.stat()
    source_key = str(file_path.resolve())
    prev = store.get_file_state(source_key)

    if prev and prev["mtime_ns"] == stat.st_mtime_ns and prev["file_size"] == stat.st_size:
        return 0, False

    byte_offset = int(prev["byte_offset"]) if prev else 0
    next_seq = int(prev["next_seq"]) if prev else 0

    if prev and stat.st_size < byte_offset:
        store.delete_session(session_id)
        byte_offset = 0
        next_seq = 0

    with file_path.open("rb") as fh:
        fh.seek(byte_offset)
        chunk = fh.read()

    if not chunk:
        store.upsert_file_state(
            source_key,
            harness,
            session_id,
            byte_offset,
            next_seq,
            stat.st_mtime_ns,
            stat.st_size,
        )
        return 0, True

    last_nl = chunk.rfind(b"\n")
    if last_nl == -1:
        return 0, False

    complete_bytes = chunk[: last_nl + 1]
    new_offset = byte_offset + len(complete_bytes)
    lines = complete_bytes.decode("utf-8", errors="replace").splitlines()

    parse_state = _seed_session_cwd(store, session_id) if byte_offset > 0 else {}
    blocks: list[NormalizedBlock] = []
    seq_cursor = next_seq

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            seq_cursor += 1
            continue
        try:
            parsed = parser_fn(stripped, session_id, seq_cursor, parse_state)
        except (json.JSONDecodeError, TypeError, ValueError):
            seq_cursor += 1
            continue
        blocks.extend(parsed)
        seq_cursor += 1

    inserted = store.insert_blocks(blocks)
    effective_sid = parse_state.get("session_id") or session_id
    store.upsert_file_state(
        source_key,
        harness,
        effective_sid,
        new_offset,
        seq_cursor,
        stat.st_mtime_ns,
        stat.st_size,
    )
    return inserted, True


def sync_once(store: RecordStore) -> dict[str, Any]:
    """Incrementally ingest all modified harness logs into store under an advisory file lock."""
    lock_path = store.db_path.with_suffix(store.db_path.suffix + ".lock")
    files_checked = 0
    files_updated = 0
    blocks_inserted = 0
    errors = 0

    with _file_lock(lock_path):
        for harness, session_id, file_path, parser_fn in discover_all():
            files_checked += 1
            try:
                inserted, updated = _ingest_file(store, harness, session_id, file_path, parser_fn)
                blocks_inserted += inserted
                if updated:
                    files_updated += 1
            except OSError:
                errors += 1

    return {
        "files_checked": files_checked,
        "files_updated": files_updated,
        "blocks_inserted": blocks_inserted,
        "errors": errors,
        **store.stats(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest coding agent transcripts into SQLite FTS5.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--once", action="store_true", help="Run a single incremental sync and exit.")
    mode.add_argument("--watch", action="store_true", help="Poll and sync continuously.")
    parser.add_argument("--interval", type=float, default=5.0, help="Polling interval in seconds.")
    parser.add_argument("--db", type=str, default=None, help="Override SQLite database path.")
    args = parser.parse_args(argv)

    running = True

    def _stop(_signum: int, _frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    with RecordStore(args.db) as store:
        if not args.watch:
            summary = sync_once(store)
            print(json.dumps(summary))
            return 0

        while running:
            sync_once(store)
            time.sleep(max(0.5, args.interval))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
