A model- and harness-agnostic skill plan for implementing the **Session Record & Recall** architecture from *arXiv:2611.39334* across coding agents (Antigravity, Claude Code, Codex, OpenCode, Cursor, etc.).

Because a skill alone only injects instructions into the model's context, this skill acts as an **installer, configurator, and behavioral rulebook** that sets up the background storage/MCP plumbing and enforces the standing search rule at runtime.

---

### 1. Skill Architecture & Directory Layout

Create a portable skill package (e.g., `session-record-recall/`) containing:

```text
session-record-recall/
├── SKILL.md                  # Core model-agnostic behavioral rule + setup workflow
├── scripts/
│   ├── ingest_daemon.py      # Watches & normalizes harness logs into SQLite FTS5 / Parquet
│   ├── recall_mcp_server.py  # Model-agnostic MCP server (search, read, what_followed)
│   └── detect_harness.py     # Auto-detects active harness, log paths, and MCP config location
└── references/
    └── harness_adapters.md   # Schema mappings & config paths per harness/model

```

---

### 2. Core Components of the Plan

#### Phase 1: Harness-Agnostic Normalization Schema (`scripts/ingest_daemon.py`)

To make the record work identically regardless of which model or harness generated the logs, normalize every session event into the paper's canonical **one-row-per-content-block** schema inside a global store (`~/.agent-record/sessions.db` using SQLite FTS5 or DuckDB/Parquet):

* **Required Columns:** `session_id`, `seq` (monotonic line/event number), `block_index`, `role` (`user`, `assistant`, `tool`), `block_type` (`text`, `thinking`, `tool_call`, `tool_result`), `tool_name`, `shell_command` (populated for bash/terminal calls so commands are directly searchable), `error_flag` (boolean: `true` on tool error or non-zero exit code), `cwd` (working directory/repo path), `timestamp`, and `body`.
* **Tokenizer Parity:** Apply the paper's exact-token matching rule (case-insensitive boundary matching on runs of letters, digits, `.`, and `+` of length 3–50 bytes) so exact file paths, flags, and error codes (`ENOENT`, `0x80070005`, `pytest`) match reliably without noisy substring false positives.

#### Phase 2: Model-Agnostic MCP Recall Surface (`scripts/recall_mcp_server.py`)

Expose a minimal, strict-output-capped MCP server over `stdio` so any MCP-capable harness can attach it without core modifications:

1. `search_record(query, session_id=None, cwd=None, limit=20)` — Returns matching rows with `session_id`, `seq`, `block_type`, `error_flag`, and a **300-character excerpt**.
2. `read_record(session_id, start_seq, end_seq)` — Fetches up to 50 sequential rows, truncating individual bodies at **4,000 characters** to protect the active context window.
3. `what_followed(query, session_id=None, k=5)` — Finds a matching tool call/error and returns the next `k` tool calls and exit statuses (crucial for cross-session debugging).
4. `find_command(command_substring, cwd=None)` — Searches past shell commands newest-first with exit status.

#### Phase 3: Model-Agnostic Standing Rule (`SKILL.md`)

The paper proved that models fail to query external records 48–89% of the time without an explicit system directive, and that tool-use phrasing matters across model families. `SKILL.md` must contain:

1. **Runtime Behavioral Directive (Always Active):**
> *"Your active context window is intentionally short and does not contain your full session history or prior workspace sessions. Before answering any question about earlier work, file paths, command outputs, errors, or previous attempts—or before claiming you cannot find prior context—you MUST query the `session-recall` MCP tools (`search_record`, `find_command`, `what_followed`)."*


2. **Setup & Verification Workflow:** When the user invokes the skill to install or configure the system, the agent runs `detect_harness.py`, registers the MCP server in the detected global config, starts/verifies the background watcher, and injects the standing rule into the harness's persistent global rules file.

---

### 3. Harness- & Model-Specific Information Needed

Because log formats, global rule files, and compaction hooks vary across tools, `references/harness_adapters.md` and `detect_harness.py` must account for these specific differences:

| Dimension | What Varies Across Harnesses / Models | Specific Information Needed to Support Each |
| --- | --- | --- |
| **1. Raw Log Location & Format** | Every harness stores transcripts differently on disk. | • **Antigravity:** Global brain/trajectory storage directory structure (`~/.gemini/antigravity/...`) and JSON/protobuf event schema.<br>

<br>• **Claude Code:** `~/.claude/projects/<encoded-path>/*.jsonl` (content blocks split into `text`, `thinking`, `tool_use`, `tool_result` with `is_error`).<br>

<br>• **OpenAI Codex CLI:** `~/.codex/sessions/**/*.jsonl` (events split into `message`, `reasoning`, `function_call`, `function_call_output` with exit codes).<br>

<br>• **Cursor / Windsurf / OpenCode:** Workspace SQLite state DBs (`state.vscdb`) or local JSON session logs. |
| **2. Global Rules Injection Target** | Where persistent system/developer instructions live so the rule survives context resets. | • **Antigravity:** `~/.gemini/GEMINI.md` or global `.agent/rules/`<br>

<br>• **Claude Code:** `~/.claude/CLAUDE.md` (or `--append-system-prompt`)<br>

<br>• **Codex CLI:** `~/.codex/instructions.md` (`developer_instructions`)<br>

<br>• **Cursor:** Global User Rules (`Settings > Rules`) or `.cursor/rules/*.mdc` (`alwaysApply: true`) |
| **3. MCP Registration Path** | Where global `stdio` MCP servers are declared. | • **Antigravity:** `~/.gemini/antigravity/mcp_config.json`<br>

<br>• **Claude Code:** `~/.claude.json` (`mcpServers`)<br>

<br>• **Codex CLI:** `~/.codex/config.toml` (`[mcp_servers]`) |
| **4. Compaction / Context Reset Hooks** | How the harness signals or executes a window reset, and whether it supports pre-compaction hooks. | • **Claude Code:** Emits an explicit compaction summary user message containing the `.jsonl` path; supports `PreCompact` hooks to snapshot state.<br>

<br>• **Codex CLI:** Writes a compaction item into its own session file without mentioning the external record path (making the standing rule mandatory).<br>

<br>• **Antigravity / Others:** Relies on starting fresh conversations with lightweight handoff/running notes or workspace artifacts pointing to the `session_id`. |
| **5. Model-Family Retrieval Quirks** | Different model families show distinct failure modes when using recall tools (Section 5 of the paper). | • **Claude-family models (Sonnet/Haiku):** Strong at broad search, but need explicit instruction to use `what_followed` / `read_record` for multi-step causal chains and gist synthesis.<br>

<br>• **GPT/Codex-family models (Sol/Luna):** More literal with exact string queries; benefit from fallback query guidance (e.g., searching a shorter token or `find_command` if an exact multi-word search returns 0 hits) and stricter tool-call loop limits. |

---

### 4. Implementation Milestones

1. **Build `scripts/recall_mcp_server.py` + SQLite FTS5 Store:** Implement the normalized schema, exact-token matcher, and the 4 capped MCP tools (`search_record`, `read_record`, `what_followed`, `find_command`).
2. **Build Modular Log Parsers (`scripts/adapters/`):** Create isolated parser adapters for Antigravity, Claude Code, and Codex JSONL logs that emit unified normalized rows into the SQLite store.
3. **Write `SKILL.md` & `detect_harness.py`:** Package the installation workflow (auto-detecting the user's harness, wiring the MCP server, and appending the standing rule to the right global file) alongside the runtime behavioral instructions.
4. **Validate on Cold-Cache & Cross-Session Queries:** Test by starting a fresh session after a simulated 1-hour idle break, asking for an exact error string and subsequent fix from an earlier session, and verifying the agent calls `search_record` / `what_followed` on turn 1 without hallucinating.
