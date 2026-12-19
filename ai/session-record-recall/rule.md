---
inclusion: always
trigger: always_on
---
# Session Record & Recall Rule

Your active context window is intentionally short and does not retain full prior turns or earlier workspace sessions. Whenever the `session-recall` MCP tools (`search_record`, `read_record`, `what_followed`, `find_command`) are available:
- Before answering about earlier work, exact error messages, file paths, command outputs, or previous attempts — or before claiming prior context is missing — query `session-recall` first.
- If a multi-term `search_record` returns 0 hits, retry with a single key token or `find_command`; use `what_followed` for error-to-fix causal chains and `read_record` only on narrow `seq` ranges.
