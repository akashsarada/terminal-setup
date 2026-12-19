# Digital Team (Autonomous Feature Delivery Workflow)

The `digital-team` workflow provides a structured 5-step software delivery pipeline that turns the current chat session into an orchestrator with strict Test-Driven Development (TDD) and independent code review.

```
digital-team/
├── SKILL.md                     # Open Agent Skill definition for Antigravity & CLI
├── README.md                    # Architecture and usage guide
├── workflow.md                  # Runtime-agnostic orchestrator policy & brief templates
├── adapters/
│   └── antigravity_workflow.py  # Native Antigravity run_workflow adapter
└── context/
    ├── plan-template.md         # Blueprint for feature plan .md files
    └── plan-review-checklist.md # Critical review criteria for plan challenger
```

## Design Principles

1. **Adversarial Plan Challenge:** A dedicated `challenger` agent stress-tests plans, questions assumptions, verifies files on disk, and demands concrete verification commands before implementation starts.
2. **Dual Feedback Loops:** Automated review-fix loops on both the plan (Step 1 ⇄ Step 2) and code (Step 3 ⇄ Step 4), each capped at 3 cycles.
3. **Decoupled Test-Driven Discipline (TDD):** Separate subagents author tests and application code. Test workers author tests first and verify baseline failures without touching application code. Implementation workers author production code to pass tests without weakening test assertions. The orchestrator can spawn multiple subagents concurrently across independent modules.
4. **Read-Only Independent Review:** The reviewer executes test commands and audits diffs against the feature plan's acceptance criteria, strictly prohibited from editing code.
5. **Shared Agent Infrastructure:** Reuses shared agent specifications in `ai/agents/` (`challenger`, `worker-standard`, `reviewer`, `worker-cheap`).

## Lifecycle Overview

Step | Role / Persona | Agent Invoked | Output
:--- | :--- | :--- | :---
1. Planning | Feature Planner | worker-standard | .agents/plans/<feature>.md conforming to plan-template.md
2. Plan Challenge | Plan Challenger | challenger | PLAN-APPROVED or NEEDS-CHANGES with numbered challenges (loops back to Step 1 on changes)
3. Implementation | Decoupled TDD Workers | worker-standard (multi-agent) | 3a: test authoring (tests only) → baseline test run. 3b: implementation (code only) → green tests
4. Code Review | Independent Reviewer | reviewer | APPROVE or NEEDS-CHANGES with test evidence (read-only)
5. Review Loop | Orchestrator | Main Chat | Fix brief dispatch (max 3x) or completion summary

## Multi-Runtime Setup

- **Antigravity:** Copied to `~/.gemini/skills/digital-team/SKILL.md`. Supports both manual orchestration and deterministic execution via `run_workflow` using `adapters/antigravity_workflow.py` (JSON-schema verdicts, stateless per-cycle `challenger`/`reviewer`, opt-in per-run agent/model `Args`, pre-executed verification outside reviewer context, mandatory full test suite gate on final review, optional `targeted_test_command`, `workspace="share"` worktrees).
- **Claude Code:** Rule linked from `~/.claude/rules/digital-team.md` to `workflow.md` (pair with `isolation: worktree` on parallel subagents).
- **Kiro CLI:** Steering file linked from `~/.kiro/steering/digital-team.md` to `workflow.md`.
- **Codex:** Pair `workflow.md` with `.codex/agents/` role definitions and native worktree isolation.
