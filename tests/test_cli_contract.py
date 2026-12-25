"""Command-line contract of collect.py, report.py and check_module_compat.py.

The census has no web page, so this file stands in for the API kit: each
script answers --help or a bad command line cleanly, and module.yaml declares
what the desktop runner needs. Nothing here probes this machine or writes
outside a temporary folder.

Run with:
    /usr/bin/python3 -B tests/test_cli_contract.py
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_ROOT = Path(__file__).resolve().parent.parent
TIMEOUT_SECONDS = 20
USAGE_ERROR_STATUS = 2
# The nine top-level keys a complete module.yaml carries.
CONTRACT_KEYS = ("name", "display_name", "tags", "type", "inputs", "outputs",
                 "parameters", "runtime", "cli")


def run_script(name: str, *args: str) -> subprocess.CompletedProcess:
    """Run one module script with the given arguments and capture its output."""
    return subprocess.run([sys.executable, "-B", str(MODULE_ROOT / name), *args],
                          capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
                          cwd=tempfile.gettempdir())


class CommandLineContractTests(unittest.TestCase):
    """Every entry point refuses bad input with a message and a nonzero status."""

    def test_collect_help_names_the_flags_the_desktop_sends(self) -> None:
        result = run_script("collect.py", "--help")
        self.assertEqual(result.returncode, 0)
        for flag in ("--out", "--purpose", "--report", "--quiet"):
            self.assertIn(flag, result.stdout)

    def test_collect_refuses_an_unknown_flag(self) -> None:
        result = run_script("collect.py", "--no-such-flag")
        self.assertEqual(result.returncode, USAGE_ERROR_STATUS)
        self.assertIn("unrecognized arguments", result.stderr)

    def test_collect_refuses_report_for_a_foreign_hosts_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            result = run_script("collect.py", "--out", folder, "--report")
        self.assertEqual(result.returncode, USAGE_ERROR_STATUS)
        self.assertIn("--report rewrites the reports", result.stderr)

    def test_compat_checker_without_a_module_folder_is_refused_cleanly(self) -> None:
        result = run_script("check_module_compat.py")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Traceback", result.stderr.split("\n", 1)[0])

    def test_module_yaml_declares_contract_two(self) -> None:
        text = (MODULE_ROOT / "module.yaml").read_text(encoding="utf-8")
        self.assertIn("\ncontract: 2\n", text)
        self.assertIn('main_script: "collect.py"', text)

    def test_module_yaml_carries_every_contract_key(self) -> None:
        text = (MODULE_ROOT / "module.yaml").read_text(encoding="utf-8")
        top_keys = set(re.findall(r"^([a-z_]+):", text, re.M))
        missing = sorted(set(CONTRACT_KEYS) - top_keys)
        self.assertEqual(missing, [], f"module.yaml lacks top-level keys {missing}")

    def test_claude_md_points_at_the_platform_rules(self) -> None:
        """The clone's CLAUDE.md names this module and its remote, keeps no
        template placeholder, and holds no home-folder path (public repository)."""
        text = (MODULE_ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("`/mnt/rip/vicarius_drive/CLAUDE.md`", text)
        self.assertIn("laurenkolinger/vicarius-machine-census", text)
        self.assertNotRegex(text, r"\{module_name\}|\{remote\}|/home/")


if __name__ == "__main__":
    unittest.main(verbosity=2)
