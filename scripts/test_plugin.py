"""Automated unit & stdio MCP integration tests for antigravity-update-notifier."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from changelog_fetcher import parse_changelog_markdown
from storage import StateStore, resolve_data_dir
from version_detector import compare_versions, normalize_version
from viewer_generator import generate_viewer_html


SAMPLE_CHANGELOG = """# Changelog

## Antigravity App

### [v2.4.0](/docs/changelog#v2-4-0)
Latest
December 20, 2026
### Faster MCP Apps & Apple HIG Polish
A streamlined update focusing on UI clarity and startup speed.

**Improvements**
* Added native Apple HIG frosted glass styling to update panels.
* Reduced cold-start latency by 30%.

**Fixes**
* Fixed high-DPI toast alignment on secondary monitors.

---

### [v2.3.1](/docs/changelog#v2-3-1)
December 10, 2026
### Stability Patch
Minor reliability fixes.

**Fixes**
* Fixed occasional cache lock contention.
"""


class UpdateNotifierTests(unittest.TestCase):
    def test_version_normalize_and_compare(self) -> None:
        self.assertEqual(normalize_version("v2.4.0.0"), "2.4.0")
        self.assertEqual(normalize_version("V1.12.3"), "1.12.3")
        self.assertEqual(normalize_version("2.4.0.5"), "2.4.0.5")
        self.assertEqual(compare_versions("2.4.0", "2.3.9"), 1)
        self.assertEqual(compare_versions("2.4.0", "2.4.0.0"), 0)
        self.assertEqual(compare_versions("1.9.8", "1.10.0"), -1)

    def test_parse_changelog_markdown(self) -> None:
        parsed = parse_changelog_markdown(SAMPLE_CHANGELOG)
        apps = parsed["products"].get("Antigravity App") or []
        self.assertEqual(len(apps), 2)
        latest = apps[0]
        self.assertEqual(latest["version"], "2.4.0")
        self.assertTrue(latest["is_latest"])
        self.assertEqual(latest["headline"], "Faster MCP Apps & Apple HIG Polish")
        self.assertEqual(latest["improvement_count"], 2)
        self.assertEqual(latest["fix_count"], 1)

    def test_state_store_and_viewer_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "notifier_data"
            store = StateStore(data_dir=data_dir)
            state = store.load_state()
            self.assertTrue(state["settings"]["auto_popup"])

            parsed = parse_changelog_markdown(SAMPLE_CHANGELOG)
            html_path = generate_viewer_html(
                store=store,
                changelog_data=parsed,
                current_version="2.4.0",
                focus_version="2.4.0",
                from_version="2.3.1",
            )
            self.assertTrue(html_path.exists())
            html = html_path.read_text(encoding="utf-8")
            self.assertIn("Antigravity Release Notes Viewer", html)
            self.assertIn("backdrop-filter: blur(20px) saturate(180%)", html)
            self.assertIn("Faster MCP Apps & Apple HIG Polish", html)
            self.assertNotIn("✨", html)
            self.assertNotIn("🛠", html)

    def test_resolve_data_dir_ignores_unexpanded_placeholder(self) -> None:
        old = os.environ.get("PLUGIN_DATA")
        try:
            os.environ["PLUGIN_DATA"] = "${PLUGIN_DATA}"
            resolved = resolve_data_dir("${PLUGIN_DATA}")
            self.assertNotIn("${PLUGIN_DATA}", str(resolved))
        finally:
            if old is None:
                os.environ.pop("PLUGIN_DATA", None)
            else:
                os.environ["PLUGIN_DATA"] = old

    def test_mcp_server_stdio_handshake(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.Popen(
                [sys.executable, "-u", str(SCRIPTS_DIR / "mcp_server.py"), f"--data-dir={tmp}"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
            )
            try:
                assert proc.stdin and proc.stdout
                init_req = {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "clientInfo": {"name": "test-client", "version": "1.0.0"},
                    },
                }
                proc.stdin.write(json.dumps(init_req) + "\n")
                proc.stdin.flush()
                init_resp = json.loads(proc.stdout.readline())
                self.assertEqual(init_resp["id"], 1)
                self.assertIn("result", init_resp)

                tools_req = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
                proc.stdin.write(json.dumps(tools_req) + "\n")
                proc.stdin.flush()
                tools_resp = json.loads(proc.stdout.readline())
                tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
                self.assertIn("agupdate_check_updates", tool_names)
                self.assertIn("agupdate_open_panel", tool_names)
            finally:
                for stream in (proc.stdin, proc.stdout, proc.stderr):
                    if stream:
                        try:
                            stream.close()
                        except OSError:
                            pass
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    unittest.main(verbosity=2)
