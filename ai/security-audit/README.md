# Security Audit Skill

A defensive, source-first security auditing framework based on [Cloudflare's Security Audit Skill](https://github.com/cloudflare/security-audit-skill). Orchestrates isolated subagents through deterministic reconnaissance, coverage-led hunting, adversarial candidate validation, structured schema-validated findings, independent record verification, and neutral reporting.

```
security-audit/
├── SKILL.md                                 # Skill entry point (operating modes, safety, write isolation)
├── README.md                                # Architecture and reference guide
├── RECONNAISSANCE.md                        # Phase 1: Architecture mapping, trust boundaries, ledger seeding
├── HUNTING.md                               # Phase 2: Hunter assignment, coverage critic waves, ledger updates
├── ATTACK-CLASSES.md                        # Core attack classes, wildcards, and obvious vulnerabilities
├── VALIDATION-AND-REPORTING.md              # Phases 3-6: Verification, structured output, and reporting
├── report-schema.json                       # JSON Schema for confirmed, needs_validation, and rejected verdicts
├── validate-coverage-ledger.cjs             # Zero-dependency validator for coverage-ledger.json
├── validate-coverage-ledger.test.cjs        # Automated test suite for coverage ledger validator
├── validate-findings.cjs                    # Zero-dependency validator for findings.json
├── validate-findings.test.cjs               # Automated test suite for findings validator
└── Domain Companions/
    ├── AI-AND-LLM.md                        # Prompt injection, tool execution, output handling
    ├── CLIENT-SIDE.md                       # DOM injection, postMessage, UI redress, prototype pollution
    ├── CLOUD-AND-DEPLOYMENT.md              # IAM, IaC, containers, serverless, runtime configuration
    ├── DATA-ISOLATION-AND-LIFECYCLE.md      # Tenant isolation, cache/export/backup, deletion lifecycle
    ├── DESKTOP-MOBILE-AND-LOCAL-IPC.md      # Native apps, deep links, webviews, IPC, daemons
    ├── MEMORY-SAFETY-AND-BINARY.md          # Memory safety, binary targets, kernel interactions
    ├── PROTOCOLS-RPC-AND-MESSAGING.md       # RPC, custom serialization, queues, brokers, streaming
    ├── RESOURCE-EXHAUSTION-AND-AVAILABILITY.md # Quotas, thread pools, amplification, spend attacks
    ├── SUPPLY-CHAIN-AND-RELEASE.md          # Dependencies, CI pipelines, signing, update channels
    └── WEB-PROTOCOL-AND-AUTH.md             # HTTP request framing, caching, auth protocols (OAuth/SAML/JWT)
```

## Core Principles

1. **Require a Boundary and Concrete Result:** Every candidate must identify a lower-trust principal, accepted input or action, intended control, crossed boundary, affected principal/resource, and observed concrete outcome. Missing hardening or best-practice deviations without boundary violation are not vulnerabilities.
2. **Adversarial Candidate Verification:** The agent verifying a candidate is never the agent that found it. Every claim is independently tested to disprove it.
3. **Deterministic Coverage Ledger:** Run units map combinations of entry surface x trust boundary x subsystem x attack class. All work and states (`planned`, `in_progress`, `candidate`, `confirmed`, `needs_validation`, `rejected`, `deferred`, `out_of_scope`) are tracked in `coverage-ledger.json`.
4. **Universal Execution Safety:** Source inspection is strictly read-only. Dynamic verification runs only in an OS-enforced network-isolated sandbox with resource limits, dummy credentials, and write-isolation restricted to assigned `scratch/` directories.
5. **Zero-Dependency Schema Validation:** Run artifacts (`coverage-ledger.json` and `findings.json`) are strictly validated against `report-schema.json` via Node.js CLI validators before advancing phases.

## Operating Modes

- **Guidance Mode:** Default mode for security questions, triage, or focused code reviews. Launches targeted agents without creating run directories or full audit artifacts.
- **Full Audit Mode:** Explicitly triggered for end-to-end repository audits or penetration tests. Executes all 6 phases and writes artifacts outside the target repository (defaulting to `~/security-audit-skill/<repo-name>/run-<N>`).
  - `quick`: Bounded pass for small repos or re-runs; single hunter wave, single critic, combined verifier.
  - `standard`: Full 6-phase workflow with iterative critic waves and distinct verifiers.
  - `deep`: Exhaustive audit for high-stakes targets; splits units per subsystem and lifecycle mode, multi-wave critics until clean.

## Audit Workflow Phases

Phase | Objective | Primary Artifact
:--- | :--- | :---
1. Reconnaissance | Map architecture, trust boundaries, entry surfaces; seed coverage ledger. | `architecture.md`, `coverage-ledger.json`
2. Coverage Hunting | Assign isolated hunters to ledger units; run critic waves to identify gaps. | `coverage-ledger.json` updates
3. Candidate Validation | Fresh verifiers independently attempt to disprove each unique candidate. | Verifier verdicts
4. Structured Output | Write verified candidates to JSON; validate with CLI validator against schema. | `findings.json`
5. Record Verification | Fresh independent verification of final source claims and material replacements. | Verified `findings.json`
6. Neutral Reporting | Derive executive and detail reports directly from verified JSON records and ledger. | `REPORT.md`, `FINDINGS-DETAIL.md`

## Multi-Runtime Integration

- **Antigravity CLI:** Copied to `~/.gemini/skills/security-audit/`. Triggered automatically when security review, audit, or vulnerability analysis is requested.
- **Claude Code:** Synced to `~/.claude/skills/security-audit/`.
- **Kiro CLI:** Synced to `~/.kiro/steering/security-audit.md`.
