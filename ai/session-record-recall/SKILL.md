---
name: session-record-recall
description: Search and recover exact commands, errors, file paths, and prior session history across harnesses via session-recall MCP tools, and configure/install the session-record-recall pipeline.
---

# Session Record & Recall

Based on *You Don't Need Long Context, You Need the Record* (arXiv:2611.39334): default compaction summaries lose ~94% of exact historical details, and bloated 150k+ contexts degrade recall and multiply token/cache costs. Keeping active context compact and querying the external SQLite FTS5 record on demand preserves 81–94% recall at a fraction of the token budget.

## Runtime Behavioral Directive (Always Active)

Your active context window is intentionally short and does not contain full session history or prior workspace sessions. Whenever `session-recall` MCP tools (`search_record`, `read_record`, `what_followed`, `find_command`) are available:
- Before answering any question about earlier work, file paths, command outputs, errors, or previous attempts — or before claiming prior context is missing — query `session-recall` first.
- Never guess or extrapolate exact flags, error strings, exit codes, or file paths from a compaction summary.

## Retrieval Strategy & Model-Family Guidance

1. **Exact error / file / symbol lookup:** Call `search_record(query=..., cwd=...)` with a specific token (`ENOENT`, `foo.py`, `0x80070005`).
2. **Zero-hit fallback (especially for literal exact-match queries):** If a multi-word `search_record` returns 0 hits, immediately retry with a single key token or call `find_command(command_substring=...)`.
3. **Causal debugging chains ("what did we try after X failed?"):** Call `what_followed(query=..., k=5)` to inspect the next tool calls and exit codes without loading full transcripts.
4. **Deep inspection:** Only call `read_record(session_id, start_seq, end_seq)` on the narrow `seq` range identified by `search_record` or `what_followed`.
5. **Cost & quota discipline:** Compact aggressively (`/compact`) or start fresh sessions after idle cache TTL breaks, relying on `session-recall` to fetch only the 500–2,000 tokens needed on demand.

## Setup & Verification Workflow

Run these steps when installing or troubleshooting `session-record-recall`:
1. Inspect detected harnesses and DB status:
   `python3 scripts/detect_harness.py --json`
2. Register the `session-recall` MCP server, install the standing rule, and perform initial log ingestion:
   `python3 scripts/detect_harness.py --install`
3. Optional standalone ingestion (for cron/daemon or manual refresh; MCP queries also sync incrementally on demand):
   `python3 scripts/ingest_daemon.py --once`
4. Verify by restarting the harness or starting a fresh session and calling `search_record` for a token from an earlier session.
