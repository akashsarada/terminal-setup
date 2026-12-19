"""Unit and end-to-end tests for session-record-recall."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from adapters import antigravity, claude_code, codex
import detect_harness
from ingest_daemon import sync_once
from store import NormalizedBlock, RecordStore, extract_tokens


class TokenizerAndSearchTests(unittest.TestCase):
    def test_extract_tokens_parity(self) -> None:
        text = "ab ENOENT foo.py c++ v1.2.3 0x80070005 " + ("x" * 64)
        tokens = extract_tokens(text)
        self.assertEqual(tokens, ["enoent", "foo.py", "c++", "v1.2.3", "0x80070005"])

    def test_exact_boundary_and_long_fallback(self) -> None:
        sha = "a" * 64
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "test.db"
            with RecordStore(db) as store:
                store.insert_blocks(
                    [
                        NormalizedBlock(
                            session_id="s1",
                            harness="antigravity",
                            seq=0,
                            block_index=0,
                            role="tool",
                            block_type="tool_result",
                            error_flag=True,
                            cwd="/repo/app",
                            timestamp="2026-12-01T10:00:00Z",
                            body=f"Failed with ENOENT in foo.py using c++ digest {sha} and status=ab",
                        )
                    ]
                )
                self.assertEqual(store.search_record("foo.py")["count"], 1)
                self.assertEqual(store.search_record("c++")["count"], 1)
                self.assertEqual(store.search_record("enoent")["count"], 1)
                self.assertEqual(store.search_record("eno")["count"], 0)
                self.assertEqual(store.search_record(sha)["count"], 1)
                self.assertEqual(store.search_record("ab")["count"], 1)
                miss = store.search_record("enoent nonexistent_token")
                self.assertEqual(miss["count"], 0)
                self.assertIn("hint", miss)


class AdapterAndIngestionTests(unittest.TestCase):
    def test_adapters_and_incremental_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agy_brain = root / "agy_brain"
            claude_dir = root / "claude"
            codex_dir = root / "codex"

            agy_logs = agy_brain / "sess-agy-1" / ".system_generated" / "logs"
            agy_logs.mkdir(parents=True)
            (agy_logs / "transcript.jsonl").write_text("{\"step_index\":0}\n", encoding="utf-8")
            full_log = agy_logs / "transcript_full.jsonl"
            full_log.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "step_index": 0,
                                "type": "USER_INPUT",
                                "created_at": "2026-12-01T10:00:00Z",
                                "content": "Command Working Directory: /repo/demo\nFix pytest",
                            }
                        ),
                        json.dumps(
                            {
                                "step_index": 1,
                                "type": "PLANNER_RESPONSE",
                                "created_at": "2026-12-01T10:00:01Z",
                                "thinking": "Checking pytest failure",
                                "tool_calls": [
                                    {"name": "run_command", "args": {"CommandLine": "\"pytest -q\""}}
                                ],
                            }
                        ),
                        json.dumps(
                            {
                                "step_index": 2,
                                "type": "GENERIC",
                                "created_at": "2026-12-01T10:00:02Z",
                                "content": "Command exited with code 1\nE   AssertionError: boom",
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            claude_proj = claude_dir / "proj1"
            claude_proj.mkdir(parents=True)
            (claude_proj / "sess-claude-1.jsonl").write_text(
                json.dumps(
                    {
                        "sessionId": "sess-claude-1",
                        "cwd": "/repo/claude",
                        "timestamp": "2026-12-01T11:00:00Z",
                        "message": {
                            "role": "assistant",
                            "content": [
                                {"type": "tool_use", "name": "Bash", "input": {"command": "npm test"}},
                                {"type": "tool_result", "is_error": True, "content": "Exit code: 2\nENOENT"},
                            ],
                        },
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            codex_sess = codex_dir / "2026"
            codex_sess.mkdir(parents=True)
            (codex_sess / "rollout-1.jsonl").write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "type": "session_meta",
                                "timestamp": "2026-12-01T12:00:00Z",
                                "payload": {"id": "sess-codex-1", "cwd": "/repo/codex"},
                            }
                        ),
                        json.dumps(
                            {
                                "type": "response_item",
                                "timestamp": "2026-12-01T12:00:01Z",
                                "payload": {
                                    "type": "function_call",
                                    "name": "exec_command",
                                    "arguments": json.dumps({"cmd": "cargo test"}),
                                },
                            }
                        ),
                        json.dumps(
                            {
                                "type": "response_item",
                                "timestamp": "2026-12-01T12:00:02Z",
                                "payload": {
                                    "type": "function_call_output",
                                    "output": json.dumps({"output": "ok", "metadata": {"exit_code": 0}}),
                                },
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            old_env = {
                "ANTIGRAVITY_BRAIN_DIRS": os.environ.get("ANTIGRAVITY_BRAIN_DIRS"),
                "CLAUDE_LOG_DIRS": os.environ.get("CLAUDE_LOG_DIRS"),
                "CODEX_LOG_DIRS": os.environ.get("CODEX_LOG_DIRS"),
            }
            os.environ["ANTIGRAVITY_BRAIN_DIRS"] = str(agy_brain)
            os.environ["CLAUDE_LOG_DIRS"] = str(claude_dir)
            os.environ["CODEX_LOG_DIRS"] = str(codex_dir)
            try:
                agy_found = antigravity.discover_logs()
                self.assertEqual(len(agy_found), 1)
                self.assertEqual(agy_found[0][1].name, "transcript_full.jsonl")
                self.assertEqual(len(claude_code.discover_logs()), 1)
                self.assertEqual(len(codex.discover_logs()), 1)

                db_path = root / "records.db"
                with RecordStore(db_path) as store:
                    first = sync_once(store)
                    self.assertGreaterEqual(first["blocks_inserted"], 7)

                    second = sync_once(store)
                    self.assertEqual(second["files_updated"], 0)
                    self.assertEqual(second["blocks_inserted"], 0)

                    with full_log.open("a", encoding="utf-8") as fh:
                        fh.write('{"step_index": 3, "type": "PLANNER_RESPONSE", "content": "partial')
                    partial = sync_once(store)
                    self.assertEqual(partial["blocks_inserted"], 0)

                    with full_log.open("a", encoding="utf-8") as fh:
                        fh.write(' fixed", "created_at": "2026-12-01T10:00:03Z", "tool_calls": [{"name": "run_command", "args": {"CommandLine": "pytest -q --lf"}}]}\n')
                    appended = sync_once(store)
                    self.assertGreater(appended["blocks_inserted"], 0)

                    cmds = store.find_command("pytest", cwd="/repo/demo")
                    self.assertEqual(cmds["count"], 2)
                    self.assertEqual(cmds["results"][0]["shell_command"], "pytest -q --lf")

                    chain = store.what_followed("AssertionError", session_id="sess-agy-1", k=3)
                    self.assertIsNotNone(chain["anchor"])
                    self.assertGreaterEqual(len(chain["followed_by"]), 1)

                    full_log.write_text(
                        json.dumps(
                            {
                                "step_index": 0,
                                "type": "USER_INPUT",
                                "created_at": "2026-12-01T10:05:00Z",
                                "content": "reset session",
                            }
                        )
                        + "\n",
                        encoding="utf-8",
                    )
                    reset_sync = sync_once(store)
                    self.assertEqual(reset_sync["blocks_inserted"], 1)
                    self.assertEqual(store.search_record("AssertionError", session_id="sess-agy-1")["count"], 0)
            finally:
                for key, val in old_env.items():
                    if val is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = val


class OutputCapsAndMcpE2ETests(unittest.TestCase):
    def test_caps_and_mcp_stdio_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            agy_logs = root / "brain" / "cold-cache-sess" / ".system_generated" / "logs"
            agy_logs.mkdir(parents=True)
            long_body = "Error: ECONNREFUSED_TOKEN " + ("Z" * 5000)
            lines = [
                json.dumps(
                    {
                        "step_index": i,
                        "type": "GENERIC",
                        "created_at": f"2026-12-01T09:00:{i:02d}Z",
                        "content": long_body if i == 0 else f"step {i} ok",
                    }
                )
                for i in range(55)
            ]
            (agy_logs / "transcript_full.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

            db_path = root / "mcp.db"
            env = dict(os.environ)
            env["AGENT_RECORD_DB"] = str(db_path)
            env["ANTIGRAVITY_BRAIN_DIRS"] = str(root / "brain")
            env["CLAUDE_LOG_DIRS"] = str(root / "no_claude")
            env["CODEX_LOG_DIRS"] = str(root / "no_codex")

            requests = "\n".join(
                [
                    json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
                    json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                    json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": 3,
                            "method": "tools/call",
                            "params": {"name": "search_record", "arguments": {"query": "ECONNREFUSED_TOKEN"}},
                        }
                    ),
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": 4,
                            "method": "tools/call",
                            "params": {
                                "name": "read_record",
                                "arguments": {"session_id": "cold-cache-sess", "start_seq": 0, "end_seq": 54},
                            },
                        }
                    ),
                ]
            ) + "\n"

            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "recall_mcp_server.py")],
                input=requests,
                text=True,
                capture_output=True,
                env=env,
                check=True,
            )
            responses = [json.loads(line) for line in proc.stdout.strip().splitlines()]
            self.assertEqual(len(responses), 4)

            tool_names = [t["name"] for t in responses[1]["result"]["tools"]]
            self.assertEqual(tool_names, ["search_record", "read_record", "what_followed", "find_command"])

            search_payload = json.loads(responses[2]["result"]["content"][0]["text"])
            self.assertEqual(search_payload["count"], 1)
            self.assertLessEqual(len(search_payload["results"][0]["excerpt"]), 300)

            read_payload = json.loads(responses[3]["result"]["content"][0]["text"])
            self.assertEqual(read_payload["count"], 50)
            self.assertTrue(read_payload["has_more"])
            self.assertEqual(len(read_payload["blocks"][0]["body"]), 4000)
            self.assertTrue(read_payload["blocks"][0]["truncated"])


class InstallerIdempotencyTests(unittest.TestCase):
    def test_detect_and_install_preserves_existing_configs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            agy_cfg_dir = fake_home / ".gemini" / "config"
            agy_cfg_dir.mkdir(parents=True)
            agy_cfg = agy_cfg_dir / "mcp_config.json"
            agy_cfg.write_text(
                json.dumps({"mcpServers": {"other-tool": {"command": "echo"}}}),
                encoding="utf-8",
            )

            codex_dir = fake_home / ".codex"
            codex_dir.mkdir(parents=True)
            (codex_dir / "config.toml").write_text(
                'model = "gpt-5"\n\n[mcp_servers.existing]\ncommand = "node"\n',
                encoding="utf-8",
            )

            old_db = os.environ.get("AGENT_RECORD_DB")
            os.environ["AGENT_RECORD_DB"] = str(fake_home / ".agent-record" / "sessions.db")
            try:
                first = detect_harness.install_harnesses(
                    selected=["antigravity", "codex"],
                    dry_run=False,
                    home=fake_home,
                )
                self.assertTrue(first["installed"]["antigravity"]["mcp"]["changed"])
                self.assertTrue(first["installed"]["codex"]["mcp"]["changed"])

                second = detect_harness.install_harnesses(
                    selected=["antigravity", "codex"],
                    dry_run=False,
                    home=fake_home,
                )
                self.assertFalse(second["installed"]["antigravity"]["mcp"]["changed"])
                self.assertFalse(second["installed"]["codex"]["mcp"]["changed"])

                parsed_agy = json.loads(agy_cfg.read_text(encoding="utf-8"))
                self.assertIn("other-tool", parsed_agy["mcpServers"])
                self.assertIn("session-recall", parsed_agy["mcpServers"])

                toml_text = (codex_dir / "config.toml").read_text(encoding="utf-8")
                self.assertIn("[mcp_servers.existing]", toml_text)
                self.assertIn("[mcp_servers.session-recall]", toml_text)
            finally:
                if old_db is None:
                    os.environ.pop("AGENT_RECORD_DB", None)
                else:
                    os.environ["AGENT_RECORD_DB"] = old_db


if __name__ == "__main__":
    unittest.main()
