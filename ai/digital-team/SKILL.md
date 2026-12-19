---
name: digital-team
description: Apply when orchestrating end-to-end feature development with planning, test-driven implementation (TDD), code review, and automated review-fix loops using dedicated worker and reviewer agents.
---

# Digital Team Skill

Use this skill for multi-component features that need decoupled TDD, adversarial plan challenge, and read-only review. For small fixes or single-file edits, use the runtime's default mode instead.

## Execution Mode

- **Antigravity (`run_workflow` available):** Prefer running `adapters/antigravity_workflow.py` (in this skill's directory) via `run_workflow(ScriptPath=..., Args={feature_name, feature_slug, requirements, test_command, full_test_command?, targeted_test_command?, modules?, inputs?, max_cycles?, test_timeout_sec?, worker_agent?, challenger_agent?, reviewer_agent?, worker_model?, challenger_model?, reviewer_model?})`. It enforces bounded review loops (default `max_cycles=2`), JSON-schema verdicts, pre-executed verification outside reviewer context, a mandatory full test suite (`full_test_command` or `test_command`) gate as part of the final review before approving/returning, stateless per-cycle `challenger`/`reviewer` agents, and `workspace="share"` worktrees for parallel modules. Agent and model `Args` are opt-in (defaulting to each agent `.md` definition when omitted). Pass `targeted_test_command` for fast inner TDD/fix loops when the full suite is slow.
- **Manual / Other Runtimes:** Follow Steps 1–5 below directly using `invoke_subagent` and `workflow.md` (in this skill's directory).

When executing manually as the **ORCHESTRATOR**:

1. **Policy:** Follow the rules and brief templates in `workflow.md`.
2. **Step 1 — Feature Planning:**
   - Dispatch `worker-standard` with `[PLANNER-BRIEF v1]` to explore the codebase and write `.agents/plans/<feature-slug>.md` using `context/plan-template.md`.
3. **Step 2 — Plan Review & Adversarial Challenge:**
   - Dispatch `challenger` with `[PLAN-REVIEW-BRIEF v1]` to stress-test the plan against `context/plan-review-checklist.md`.
   - If `NEEDS-CHANGES`: Re-dispatch Step 1 (`worker-standard`) with objections to revise the plan (capped at 3 cycles).
   - If `PLAN-APPROVED`: Proceed to Step 3.
4. **Step 3 — Decoupled Test-Driven Implementation:**
   - Separate test authoring from implementation; use isolated worktrees (`workspace="share"` / `isolation: worktree`) when spawning concurrent workers across disjoint modules:
   - **Step 3a — Test Authoring Worker(s):**
     - Dispatch one or more `worker-standard` subagents with `[WORKER-BRIEF v1] role=test tier=standard` (spawn concurrently for independent components/modules).
     - Test workers write unit/integration tests first based on the plan and verify baseline failures.
     - Strictly author tests only; prohibited from editing application code.
   - **Step 3b — Implementation Worker(s):**
     - Once tests are established, dispatch one or more `worker-standard` subagents with `[WORKER-BRIEF v1] role=implementation tier=standard` (spawn concurrently for disjoint modules).
     - Implementation workers implement minimal application code to satisfy tests, running tests and linters until green.
     - Prohibited from modifying or weakening tests to force passes without orchestrator approval.
5. **Step 4 — Independent Code Review:**
   - Dispatch `reviewer` with `[REVIEWER-BRIEF v1] tier=reviewer`.
   - The reviewer audits diffs against acceptance criteria and executes test commands.
   - The reviewer is **strictly read-only** and never edits files.
   - Verdict must be `APPROVE` or `NEEDS-CHANGES` with numbered findings.
6. **Step 5 — Code Review Feedback Loop:**
   - If `NEEDS-CHANGES`: Re-dispatch `worker-standard` with reviewer findings (capped at 3 cycles).
   - If `APPROVE`: Complete the task and summarize accomplishments.
