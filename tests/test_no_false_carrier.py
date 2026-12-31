"""No text the module writes or shows names Synology as the carrier of snapshots.

Snapshots are copied between machines by hand (README.md, "Two machines, one
comparison"). The scan reads every string in the module's own source and the two
reports it generates, and fails on a sentence that ties Synology or syncing to a
snapshot, latest.json or a census. Nothing probes this machine.

Run with:
    /usr/bin/python3 -B tests/test_no_false_carrier.py
"""
from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
for folder in (MODULE_ROOT, HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import report  # noqa: E402
from test_collect import fake_snapshot  # noqa: E402

SOURCES = ("collect.py", "report.py", "check_module_compat.py")
CARRIER = re.compile(r"synology|\bsyncs?\b|\bsynced\b", re.I)
SUBJECT = re.compile(r"snapshot|latest\.json|census", re.I)


def offending(text: str) -> list[str]:
    """Sentences (split on a period and space, or a newline) naming a carrier and a snapshot together."""
    return [s for s in re.split(r"\.\s|\n", text) if CARRIER.search(s) and SUBJECT.search(s)]


class NoFalseCarrierTests(unittest.TestCase):
    def test_no_source_string_makes_synology_the_carrier_of_snapshots(self) -> None:
        for name in SOURCES:
            tree = ast.parse((MODULE_ROOT / name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertEqual(offending(node.value), [], f"{name} line {node.lineno}")

    def test_the_drift_report_with_one_host_does_not_promise_a_sync(self) -> None:
        text = report.drift_report({"test-host": fake_snapshot()})
        self.assertEqual(offending(text), [])
        self.assertNotRegex(text, r"(?i)synology|appears automatically")
        self.assertIn("copy", text.lower())

    def test_the_machine_context_does_not_name_a_carrier(self) -> None:
        self.assertEqual(offending(report.machine_context({"test-host": fake_snapshot()})), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
