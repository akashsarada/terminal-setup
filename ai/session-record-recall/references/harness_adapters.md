# Harness Adapters & Retrieval Notes

Reference mappings for `detect_harness.py` and `scripts/adapters/`.

## Harness Mappings

| Harness | Log Location & Format | Global Rule Target | MCP Config Path | Compaction Behavior |
| :--- | :--- | :--- | :--- | :--- |
| Antigravity CLI | `~/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/transcript_full.jsonl` (fallback `transcript.jsonl`) | `~/.gemini/rules/session-record-recall.md` | `~/.gemini/config/mcp_config.json` (legacy `~/.gemini/antigravity/mcp_config.json`) | Fresh conversations / artifacts; double-JSON-encoded `tool_calls[].args` |
| Claude Code | `~/.claude/projects/<encoded-path>/*.jsonl` | `~/.claude/rules/session-record-recall.md` | `~/.claude.json` (`mcpServers`) | Summary message referencing `.jsonl` path; supports `PreCompact` hooks |
| OpenAI Codex CLI | `~/.codex/sessions/**/*.jsonl` | `~/.codex/instructions.md` | `~/.codex/config.toml` (`[mcp_servers]`) | Compaction item in session JSONL without external record path |
| Cursor | Workspace `state.vscdb` / local logs | `~/.cursor/rules/session-record-recall.mdc` | `~/.cursor/mcp.json` | Context truncation across turns / chats |

## Canonical Normalized Schema (`~/.agent-record/sessions.db`)

Every transcript event is normalized into one row per content block in `blocks` and indexed in `blocks_fts`:
- Columns: `session_id`, `harness`, `seq`, `block_index`, `role`, `block_type`, `tool_name`, `shell_command`, `error_flag`, `cwd`, `timestamp`, `body`.
- Tokenizer parity (arXiv:2611.39334): `unicode61 tokenchars '.+'` on lowercase tokens `[A-Za-z0-9.+]+` of length 3–50 UTF-8 bytes, with `LIKE` fallback for queries outside 3–50 bytes.

## Model-Family Retrieval Quirks

- Claude-family models: Strong at broad search, but need explicit instruction to use `what_followed` and `read_record` for multi-step causal chains and gist synthesis.
- GPT / Codex-family models: More literal with exact multi-word queries; retry with a single key token or `find_command` if an exact multi-word search returns 0 hits.
