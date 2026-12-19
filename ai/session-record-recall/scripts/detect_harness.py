"""Auto-detect installed coding harnesses and install session-recall MCP and rules."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ingest_daemon import sync_once
from store import RecordStore, default_db_path


def _antigravity_mcp_path(home: Path) -> Path:
    legacy = home / ".gemini" / "antigravity" / "mcp_config.json"
    modern = home / ".gemini" / "config" / "mcp_config.json"
    if not modern.exists() and legacy.exists():
        return legacy
    return modern


def detect_harnesses(home: Path | None = None) -> dict[str, dict[str, Any]]:
    """Detect installed coding agent harnesses, log paths, MCP configs, and rule targets."""
    root = home or Path.home()
    agy_dir = root / ".gemini" / "antigravity-cli"
    agy_legacy = root / ".gemini" / "antigravity"
    claude_dir = root / ".claude"
    codex_dir = root / ".codex"
    cursor_dir = root / ".cursor"

    return {
        "antigravity": {
            "detected": agy_dir.is_dir() or agy_legacy.is_dir() or (root / ".gemini").is_dir() or bool(shutil.which("agy")),
            "log_paths": [str(agy_dir / "brain"), str(agy_legacy / "brain")],
            "mcp_config": str(_antigravity_mcp_path(root)),
            "mcp_format": "json",
            "rule_path": str(root / ".gemini" / "rules" / "session-record-recall.md"),
        },
        "claude-code": {
            "detected": claude_dir.is_dir() or (root / ".claude.json").is_file() or bool(shutil.which("claude")),
            "log_paths": [str(claude_dir / "projects")],
            "mcp_config": str(root / ".claude.json"),
            "mcp_format": "json",
            "rule_path": str(claude_dir / "rules" / "session-record-recall.md"),
        },
        "codex": {
            "detected": codex_dir.is_dir() or bool(shutil.which("codex")),
            "log_paths": [str(codex_dir / "sessions")],
            "mcp_config": str(codex_dir / "config.toml"),
            "mcp_format": "toml",
            "rule_path": str(codex_dir / "instructions.md"),
        },
        "cursor": {
            "detected": cursor_dir.is_dir() or bool(shutil.which("cursor")),
            "log_paths": [],
            "mcp_config": str(cursor_dir / "mcp.json"),
            "mcp_format": "json",
            "rule_path": str(cursor_dir / "rules" / "session-record-recall.mdc"),
        },
    }


def _backup_if_exists(path: Path) -> str | None:
    if not path.exists():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f"{path.name}.bak.{stamp}")
    shutil.copy2(path, backup)
    return str(backup)


def _install_json_mcp(config_path: Path, server_script: Path, dry_run: bool) -> dict[str, Any]:
    data: dict[str, Any] = {}
    if config_path.is_file():
        raw = config_path.read_text(encoding="utf-8").strip()
        if raw:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError(f"Expected JSON object in {config_path}")
            data = parsed

    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers

    desired = {
        "command": sys.executable,
        "args": [str(server_script)],
    }
    changed = servers.get("session-recall") != desired
    servers["session-recall"] = desired

    backup_path = None
    if changed and not dry_run:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path = _backup_if_exists(config_path)
        config_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    return {"path": str(config_path), "changed": changed, "backup": backup_path}


def _install_toml_mcp(config_path: Path, server_script: Path, dry_run: bool) -> dict[str, Any]:
    existing = config_path.read_text(encoding="utf-8") if config_path.is_file() else ""
    esc_cmd = sys.executable.replace("\\", "\\\\").replace('"', '\\"')
    esc_script = str(server_script).replace("\\", "\\\\").replace('"', '\\"')
    block = (
        '[mcp_servers.session-recall]\n'
        f'command = "{esc_cmd}"\n'
        f'args = ["{esc_script}"]\n'
    )

    pattern = re.compile(
        r"(?ms)^\[mcp_servers\.session-recall\]\s*\n.*?(?=^\[|\Z)"
    )
    if pattern.search(existing):
        updated = pattern.sub(block + "\n", existing, count=1).rstrip() + "\n"
    else:
        prefix = existing.rstrip() + ("\n\n" if existing.strip() else "")
        updated = prefix + block

    changed = updated != existing
    backup_path = None
    if changed and not dry_run:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        backup_path = _backup_if_exists(config_path)
        config_path.write_text(updated, encoding="utf-8")

    return {"path": str(config_path), "changed": changed, "backup": backup_path}


def _install_rule(rule_target: Path, harness_name: str, dry_run: bool) -> dict[str, Any]:
    source_rule = SKILL_DIR / "rule.md"
    if not source_rule.is_file():
        return {"path": str(rule_target), "changed": False, "skipped": "rule.md missing"}

    rule_body = source_rule.read_text(encoding="utf-8").strip() + "\n"
    if harness_name == "codex":
        marker_start = "<!-- session-record-recall:start -->"
        marker_end = "<!-- session-record-recall:end -->"
        section = f"{marker_start}\n{rule_body}{marker_end}\n"
        existing = rule_target.read_text(encoding="utf-8") if rule_target.is_file() else ""
        pattern = re.compile(
            re.escape(marker_start) + r".*?" + re.escape(marker_end) + r"\n?",
            re.DOTALL,
        )
        if pattern.search(existing):
            updated = pattern.sub(section, existing, count=1)
        else:
            prefix = existing.rstrip() + ("\n\n" if existing.strip() else "")
            updated = prefix + section
        changed = updated != existing
        if changed and not dry_run:
            rule_target.parent.mkdir(parents=True, exist_ok=True)
            _backup_if_exists(rule_target)
            rule_target.write_text(updated, encoding="utf-8")
        return {"path": str(rule_target), "changed": changed}

    existing = rule_target.read_text(encoding="utf-8") if rule_target.is_file() else ""
    changed = existing != rule_body
    if changed and not dry_run:
        rule_target.parent.mkdir(parents=True, exist_ok=True)
        rule_target.write_text(rule_body, encoding="utf-8")
    return {"path": str(rule_target), "changed": changed}


def build_report(home: Path | None = None) -> dict[str, Any]:
    """Return detection status and current database statistics."""
    db_path = default_db_path()
    db_stats: dict[str, Any] = {"path": str(db_path), "exists": db_path.is_file()}
    if db_path.is_file():
        with RecordStore(db_path) as store:
            db_stats.update(store.stats())
    return {
        "server_script": str((SCRIPT_DIR / "recall_mcp_server.py").resolve()),
        "database": db_stats,
        "harnesses": detect_harnesses(home),
    }


def install_harnesses(
    selected: list[str] | None = None,
    dry_run: bool = False,
    home: Path | None = None,
) -> dict[str, Any]:
    """Register session-recall MCP server and standing rule for detected or selected harnesses."""
    server_script = (SCRIPT_DIR / "recall_mcp_server.py").resolve()
    harnesses = detect_harnesses(home)
    targets = selected or [name for name, info in harnesses.items() if info["detected"]]

    results: dict[str, Any] = {}
    for name in targets:
        info = harnesses.get(name)
        if not info:
            results[name] = {"error": f"Unknown harness: {name}"}
            continue
        mcp_path = Path(info["mcp_config"])
        if info["mcp_format"] == "toml":
            mcp_res = _install_toml_mcp(mcp_path, server_script, dry_run)
        else:
            mcp_res = _install_json_mcp(mcp_path, server_script, dry_run)
        rule_res = _install_rule(Path(info["rule_path"]), name, dry_run)
        results[name] = {"mcp": mcp_res, "rule": rule_res}

    sync_res: dict[str, Any] = {"skipped": True}
    if not dry_run:
        with RecordStore() as store:
            sync_res = sync_once(store)

    return {
        "dry_run": dry_run,
        "server_script": str(server_script),
        "installed": results,
        "sync": sync_res,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Detect and configure session-recall across harnesses.")
    parser.add_argument("--json", action="store_true", help="Output detection report as JSON (default).")
    parser.add_argument("--install", action="store_true", help="Install MCP config, standing rule, and sync logs.")
    parser.add_argument("--harness", action="append", help="Specific harness to configure (repeatable).")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing files.")
    args = parser.parse_args(argv)

    if args.install:
        output = install_harnesses(selected=args.harness, dry_run=args.dry_run)
    else:
        output = build_report()

    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
