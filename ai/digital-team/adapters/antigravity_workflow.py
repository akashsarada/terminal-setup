"""Antigravity run_workflow adapter for the digital-team 5-step TDD pipeline.
Pass feature_name, feature_slug, requirements, and test_command via Args.
"""

from pathlib import Path
import subprocess

workspace_root = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()

feature_name = args["feature_name"]
feature_slug = args["feature_slug"]
requirements = args["requirements"]
test_command = args["test_command"]
full_test_command = (args.get("full_test_command") or test_command or "").strip()
targeted_test_command = (args.get("targeted_test_command") or test_command or "").strip()
modules = args.get("modules") or [feature_name]
inputs = args.get("inputs") or []
max_cycles = int(args.get("max_cycles", 2))
test_timeout_sec = int(args.get("test_timeout_sec", 600))
parallel_workspace = args.get("parallel_workspace", "share")

VALID_MODELS = {"inherit", "flash_lite", "flash", "pro"}
worker_agent = args.get("worker_agent") or "worker-standard"
challenger_agent = args.get("challenger_agent") or "challenger"
reviewer_agent = args.get("reviewer_agent") or "reviewer"
worker_model = args.get("worker_model") or None
challenger_model = args.get("challenger_model") or None
reviewer_model = args.get("reviewer_model") or None
for _label, _val in (
    ("worker_model", worker_model),
    ("challenger_model", challenger_model),
    ("reviewer_model", reviewer_model),
):
    if _val is not None and _val not in VALID_MODELS:
        raise ValueError(f"Invalid {_label}={_val!r}; expected one of {sorted(VALID_MODELS)}")

plan_path = workspace_root / ".agents" / "plans" / f"{feature_slug}.md"


def resolve_skill_root() -> Path:
    candidates = []
    if "__file__" in globals():
        candidates.append(Path(__file__).resolve().parent.parent)
    candidates.append(Path.home() / ".gemini" / "skills" / "digital-team")
    candidates.append(workspace_root / "ai" / "digital-team")
    for candidate in candidates:
        if (candidate / "context").is_dir():
            return candidate
    return candidates[0]


skill_root = resolve_skill_root()
plan_template_path = skill_root / "context" / "plan-template.md"
checklist_path = skill_root / "context" / "plan-review-checklist.md"

inputs_text = ", ".join(inputs) if inputs else str(workspace_root)
worker_workspace = parallel_workspace if len(modules) > 1 else "inherit"

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "plan_path": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["plan_path", "summary"],
}

CHALLENGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["PLAN-APPROVED", "NEEDS-CHANGES"]},
        "summary": {"type": "string"},
        "objections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["blocking", "non-blocking"]},
                    "challenge": {"type": "string"},
                    "risk": {"type": "string"},
                    "required_revision": {"type": "string"},
                },
                "required": ["severity", "challenge", "risk", "required_revision"],
            },
        },
    },
    "required": ["verdict", "summary", "objections"],
}

TEST_WORKER_SCHEMA = {
    "type": "object",
    "properties": {
        "module": {"type": "string"},
        "test_files": {"type": "array", "items": {"type": "string"}},
        "command": {"type": "string"},
        "baseline_output": {"type": "string"},
    },
    "required": ["module", "test_files", "command", "baseline_output"],
}

IMPL_WORKER_SCHEMA = {
    "type": "object",
    "properties": {
        "module": {"type": "string"},
        "source_files": {"type": "array", "items": {"type": "string"}},
        "command": {"type": "string"},
        "status": {"type": "string"},
    },
    "required": ["module", "source_files", "command", "status"],
}

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": ["APPROVE", "NEEDS-CHANGES"]},
        "test_evidence": {"type": "string"},
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["blocking", "non-blocking"]},
                    "target": {"type": "string", "enum": ["implementation", "test"]},
                    "location": {"type": "string"},
                    "issue": {"type": "string"},
                    "suggested_fix": {"type": "string"},
                },
                "required": ["severity", "target", "location", "issue", "suggested_fix"],
            },
        },
    },
    "required": ["verdict", "test_evidence", "findings"],
}


def format_items(items):
    return "\n".join(f"{idx}. {item}" for idx, item in enumerate(items, start=1))


def model_kw(val):
    return {"model": val} if val else {}


def run_shell(cmd: str, max_chars: int = 4000, timeout_sec: int | None = None) -> tuple[int | None, str]:
    if not cmd.strip():
        return None, "No test command configured."
    effective_timeout = test_timeout_sec if timeout_sec is None else timeout_sec
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(workspace_root),
            capture_output=True,
            text=True,
            timeout=effective_timeout,
        )
        combined = (proc.stdout + "\n" + proc.stderr).strip()
        if len(combined) > max_chars:
            combined = "...[truncated]...\n" + combined[-max_chars:]
        return proc.returncode, combined
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        combined = (out + "\n" + err).strip()
        if len(combined) > max_chars:
            combined = "...[truncated]...\n" + combined[-max_chars:]
        return -1, f"Command timed out after {effective_timeout}s.\n{combined}".strip()
    except OSError as exc:
        return -1, f"Unable to execute command: {exc}"


phase("Plan & Challenge")

plan_approved = False
prior_objections = []
template_line = f"\nTemplate: {plan_template_path}" if plan_template_path.is_file() else ""
checklist_line = (
    f" against {checklist_path}" if checklist_path.is_file() else ""
)

for cycle in range(1, max_cycles + 1):
    revision_block = (
        f"\nAddress these challenger objections from cycle {cycle - 1}:\n{format_items(prior_objections)}"
        if prior_objections
        else ""
    )
    plan_result = await agent(
        f"""[PLANNER-BRIEF v1] tier=standard
Goal: Create or revise the feature plan for {feature_name}.
Context: {requirements}{revision_block}
Inputs: {inputs_text}{template_line}
Target Plan File: {plan_path}
Constraints: Write plan file only. Do not implement application code.""",
        schema=PLAN_SCHEMA,
        role=f"Planner (cycle {cycle})",
        type_name=worker_agent,
        **model_kw(worker_model),
    )
    log(f"Plan cycle {cycle}: {plan_result['summary']}")

    prior_context = (
        f"\nPrior cycle objections to verify resolved:\n{format_items(prior_objections)}"
        if prior_objections
        else ""
    )
    challenge_result = await agent(
        f"""[PLAN-REVIEW-BRIEF v1] tier=reviewer
Goal: Adversarially review cycle {cycle} of {plan_path}{checklist_line} and verify claims against actual files in {workspace_root}.{prior_context}
Constraints: READ-ONLY. Never edit, create, or delete files.""",
        schema=CHALLENGE_SCHEMA,
        role=f"Plan Challenger (cycle {cycle})",
        type_name=challenger_agent,
        **model_kw(challenger_model),
    )
    log(f"Challenge cycle {cycle}: {challenge_result['verdict']} - {challenge_result['summary']}")

    if challenge_result["verdict"] == "PLAN-APPROVED":
        plan_approved = True
        break
    prior_objections = challenge_result["objections"]

if not plan_approved:
    raise RuntimeError(f"Plan failed approval after {max_cycles} cycles: {prior_objections}")


phase("TDD Test Authoring")

test_results = await parallel(
    modules,
    lambda mod: agent(
        f"""[WORKER-BRIEF v1] role=test tier=standard
Goal: Author unit and integration tests for module '{mod}' following {plan_path}.
Inputs: {inputs_text}
Test Command: {targeted_test_command}
Instructions:
1. Write tests covering the acceptance criteria for '{mod}'.
2. Run `{targeted_test_command}` and confirm baseline failures are due to missing implementation.
Constraints: Author test files ONLY. Do NOT edit application/production code.""",
        schema=TEST_WORKER_SCHEMA,
        role=f"Test Worker: {mod}",
        type_name=worker_agent,
        workspace=worker_workspace,
        **model_kw(worker_model),
    ),
)
authored_test_files = [f for r in test_results for f in r["test_files"]]
log(f"Authored {len(authored_test_files)} test file(s): {authored_test_files}")


phase("TDD Implementation")

impl_results = await parallel(
    modules,
    lambda mod: agent(
        f"""[WORKER-BRIEF v1] role=implementation tier=standard
Goal: Implement minimal production code for module '{mod}' to pass authored tests.
Plan: {plan_path}
Authored Tests: {", ".join(authored_test_files)}
Inputs: {inputs_text}
Test Command: {targeted_test_command}
Constraints: Modify application code ONLY. Do NOT edit, weaken, or delete test files.""",
        schema=IMPL_WORKER_SCHEMA,
        role=f"Impl Worker: {mod}",
        type_name=worker_agent,
        workspace=worker_workspace,
        **model_kw(worker_model),
    ),
)
modified_source_files = [f for r in impl_results for f in r["source_files"]]
log(f"Modified {len(modified_source_files)} source file(s): {modified_source_files}")


phase("Code Review & Convergence")

review_approved = False
last_review = None
prior_findings = []
final_test_suite = {
    "command": full_test_command,
    "ran": False,
    "exit_code": None,
    "output_tail": "",
}

for cycle in range(1, max_cycles + 1):
    is_final_cycle = cycle == max_cycles
    run_full_now = bool(full_test_command) and (is_final_cycle or targeted_test_command == full_test_command)
    pre_cmd = full_test_command if run_full_now else targeted_test_command
    pre_label = "Full Test Suite" if run_full_now else "Targeted Verification"

    # Run tests and diff outside the reviewer agent so slow suites never expire its prompt cache.
    test_rc, test_output = run_shell(pre_cmd)
    _, diff_stat = run_shell("git status --short && git diff --stat")
    if run_full_now:
        final_test_suite = {
            "command": full_test_command,
            "ran": test_rc is not None,
            "exit_code": test_rc,
            "output_tail": test_output,
        }
    log(f"Pre-review verification ({pre_label}, cycle {cycle}): exit {test_rc}")

    prior_block = (
        f"\nPrior cycle findings to verify fixed:\n{format_items(prior_findings)}"
        if prior_findings
        else ""
    )
    last_review = await agent(
        f"""[REVIEWER-BRIEF v1] tier=reviewer
Goal: Independent code review (cycle {cycle}) for {feature_name}.
Plan: {plan_path}
Changed source files: {modified_source_files}
Test files: {authored_test_files}
Git status & diff stat:
{diff_stat}

Pre-executed {pre_label} Command: `{pre_cmd}`
Exit Status: {test_rc}
Output (tail):
{test_output}{prior_block}

Constraints: READ-ONLY. Never edit, create, or delete files. Audit git diff against acceptance criteria. Do NOT return APPROVE if Exit Status is non-zero. Do NOT re-run the full test suite unless inspecting a specific failure.""",
        schema=REVIEW_SCHEMA,
        role=f"Code Reviewer (cycle {cycle})",
        type_name=reviewer_agent,
        **model_kw(reviewer_model),
    )
    log(f"Review cycle {cycle}: {last_review['verdict']} ({last_review['test_evidence']})")

    if last_review["verdict"] == "APPROVE":
        if not run_full_now and full_test_command:
            full_rc, full_output = run_shell(full_test_command)
            final_test_suite = {
                "command": full_test_command,
                "ran": full_rc is not None,
                "exit_code": full_rc,
                "output_tail": full_output,
            }
            log(f"Final full test suite (cycle {cycle}): exit {full_rc}")
            if full_rc == 0:
                review_approved = True
                break
            last_review = {
                **last_review,
                "verdict": "NEEDS-CHANGES",
                "findings": [
                    *last_review["findings"],
                    {
                        "severity": "blocking",
                        "target": "implementation",
                        "location": "full test suite",
                        "issue": f"Full test suite `{full_test_command}` exited {full_rc}: {full_output[-1000:]}",
                        "suggested_fix": "Fix the regressions causing the full test suite to fail without weakening tests.",
                    },
                ],
            }
        elif test_rc in (0, None):
            review_approved = True
            break
        else:
            last_review = {
                **last_review,
                "verdict": "NEEDS-CHANGES",
                "findings": [
                    *last_review["findings"],
                    {
                        "severity": "blocking",
                        "target": "implementation",
                        "location": "full test suite",
                        "issue": f"Full test suite `{pre_cmd}` exited {test_rc}: {test_output[-1000:]}",
                        "suggested_fix": "Fix the regressions causing the full test suite to fail without weakening tests.",
                    },
                ],
            }

    if cycle == max_cycles:
        break

    blocking = [f for f in last_review["findings"] if f["severity"] == "blocking"]
    actionable = blocking or last_review["findings"]
    prior_findings = actionable

    test_findings = [f for f in actionable if f["target"] == "test"]
    impl_findings = [f for f in actionable if f["target"] == "implementation"]

    if test_findings:
        await agent(
            f"""[WORKER-BRIEF v1] role=test tier=standard
Goal: Fix test findings from review cycle {cycle} for {feature_name}.
Plan: {plan_path}
Findings:
{format_items(test_findings)}
Test Command: {targeted_test_command}
Constraints: Modify test files ONLY.""",
            schema=TEST_WORKER_SCHEMA,
            role=f"Test Fixer (cycle {cycle})",
            type_name=worker_agent,
            **model_kw(worker_model),
        )

    if impl_findings:
        await agent(
            f"""[WORKER-BRIEF v1] role=implementation tier=standard
Goal: Fix implementation findings from review cycle {cycle} for {feature_name}.
Plan: {plan_path}
Findings:
{format_items(impl_findings)}
Test Command: {targeted_test_command}
Constraints: Modify application code ONLY. Do NOT weaken tests.""",
            schema=IMPL_WORKER_SCHEMA,
            role=f"Impl Fixer (cycle {cycle})",
            type_name=worker_agent,
            **model_kw(worker_model),
        )

result = {
    "status": "APPROVED" if review_approved else "ESCALATE",
    "plan_path": str(plan_path),
    "test_files": authored_test_files,
    "source_files": modified_source_files,
    "final_test_suite": final_test_suite,
    "review": last_review,
}
print(result)
