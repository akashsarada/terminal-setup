---
inclusion: manual
---
# Delegation Adapter: Google Antigravity (`agy`)

Load only when delegating. Implements the abstract operations in `delegation/core.md` for
Antigravity (AGY CLI & Antigravity IDE).

## Spawn primitive

The `invoke_subagent` tool. For parallel fan-out, issue multiple `invoke_subagent` tool calls in the same turn.
Execution is asynchronous; the orchestrator automatically resumes upon completion (do NOT poll).

```json
invoke_subagent({
  "TypeName": "worker-cheap",
  "Role": "Search Worker",
  "Model": "flash_lite",
  "Workspace": "inherit",
  "Prompt": "[WORKER-BRIEF v1] tier=cheap\nGoal: ...\nInputs: ...\nExpected output: ..."
})
```

## Capability limits

| Capability | Status |
|---|---|
| Parallel fan-out | Yes — multiple `invoke_subagent` calls in one turn |
| Background / async execution | Yes — native non-blocking execution with reactive resume |
| Per-spawn model selection | Yes — via `Model` (`flash_lite`, `flash`, `pro`, `inherit`) |
| Custom lightweight workers | Yes — definitions in `ai/agents/antigravity/` or built-in `research`/`self` |
| Workspace isolation | Yes — `Workspace: "inherit" | "branch" | "share"` |
| Loops | Re-dispatch with tighter brief on failed verification (cap at 3 cycles) |

## Tier → worker map

| Tier | `TypeName` | `Model` | Available Tools | Best For |
|---|---|---|---|---|
| worker-cheap | `worker-cheap` | `flash_lite` | Read-only (`read_file`, `run_command`, `search_web`) | Search, file reads, log extraction |
| challenger | `challenger` | `pro` | Read-only (`read_file`, `run_command`) | Adversarial challenge, plan & design stress-testing |
| worker-standard | `worker-standard` | `flash` | Read + Write (`read_file`, `edit_file`, `write_file`, `run_command`, `manage_task`) | Code edits, bug fixes, unit tests |
| reviewer | `reviewer` | `pro` | Read + Command runner (`read_file`, `run_command`, `manage_task`) | Diff audit, running tests/builds |
| teacher | `teacher` | `pro` | Read-only (`read_file`, `search_web`) | Socratic teaching, concept abstraction, verified learning references |

Definitions live in `ai/agents/antigravity/`.

