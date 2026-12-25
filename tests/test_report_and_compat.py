"""Tests for the two-host drift report and the module compatibility check.

report.drift_report() is fed two fixed snapshots that differ in known ways,
and check_module_compat.check_host() a runtime block that one fixed snapshot
meets and another does not. Nothing here probes this machine or reads data/.

Run with:
    /usr/bin/python3 -B tests/test_report_and_compat.py
"""
from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
for folder in (MODULE_ROOT, HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import check_module_compat  # noqa: E402
import report  # noqa: E402
from test_collect import fake_snapshot  # noqa: E402

FLAG = "<-- DIFFERS"
FULL_RUNTIME = {"binaries": ["ffmpeg"], "apt": ["git"], "conda_env": "vicarius-tagfab",
                "min_vram_mib": 24000}


def two_hosts() -> dict:
    """Two snapshots: same OS, different kernel, GPU, one apt package each and ffmpeg version."""
    a, b = fake_snapshot(), copy.deepcopy(fake_snapshot())
    a["hostname"], b["hostname"] = "host-a", "host-b"
    a["collected_at"] = datetime.now(report.AST).strftime("%Y-%m-%d %H:%M AST")
    b["collected_at"] = "2026-01-01 04:00 AST"
    b["identity"]["kernel"] = "6.11.0"
    b["gpu"]["cards"] = "NVIDIA GeForce RTX 5090, 570.1, 32607 MiB"
    a["packages"]["apt"]["curl"] = "8.5"
    b["packages"]["apt"]["zsh"] = "5.9"
    a["packages"]["apt_count"] = b["packages"]["apt_count"] = 3
    a["apps"]["ffmpeg"] = {"name": "ffmpeg", "path": "/usr/bin/ffmpeg", "version": "6.1.1"}
    b["apps"]["ffmpeg"] = {"name": "ffmpeg", "path": "/usr/bin/ffmpeg", "version": "7.0"}
    return {"host-a": a, "host-b": b}


def row_of(text: str, label: str) -> str:
    """The drift report table line whose first cell is label."""
    return next(line for line in text.splitlines() if line.startswith(f"| {label} |"))


class TwoHostDriftReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.text = report.drift_report(two_hosts())

    def test_rows_that_differ_are_marked_and_equal_rows_are_not(self) -> None:
        self.assertTrue(row_of(self.text, "kernel").endswith(FLAG))
        self.assertTrue(row_of(self.text, "ffmpeg").endswith(FLAG))
        self.assertNotIn(FLAG, row_of(self.text, "os"))
        self.assertNotIn(FLAG, row_of(self.text, "apt package count"))

    def test_gpu_differences_are_shown_but_never_marked(self) -> None:
        gpu = row_of(self.text, "gpu")
        self.assertIn("RTX 5090", gpu)
        self.assertNotIn(FLAG, gpu)

    def test_apt_set_differences_name_each_hosts_own_packages(self) -> None:
        self.assertIn("Only on host-a (1): curl", self.text)
        self.assertIn("Only on host-b (1): zsh", self.text)

    def test_total_counts_only_marked_rows_and_only_the_old_snapshot_is_stale(self) -> None:
        self.assertIn("Total flagged differences: 2", self.text)
        self.assertIn("WARNING: host-b snapshot is", self.text)
        self.assertNotIn("WARNING: host-a", self.text)
        self.assertNotIn("awaiting the second machine", self.text)


class CheckHostTests(unittest.TestCase):
    def test_a_host_that_meets_every_need_passes(self) -> None:
        snap = fake_snapshot()
        snap["apps"]["ffmpeg"] = {"name": "ffmpeg", "path": "/usr/bin/ffmpeg", "version": "6.1.1"}
        snap["python"]["conda_envs"] = {"vicarius-tagfab": "3.11"}
        snap["gpu"]["cards"] = "NVIDIA GeForce RTX 5090, 570.1, 32607 MiB"
        self.assertEqual(check_module_compat.check_host(FULL_RUNTIME, snap), [])

    def test_a_host_that_meets_no_need_fails_each_one(self) -> None:
        snap = fake_snapshot()
        snap["packages"]["apt"] = {"bash": "5.2"}
        fails = check_module_compat.check_host(FULL_RUNTIME, snap)
        self.assertEqual(fails, ["binary/pkg 'ffmpeg' not found", "apt 'git' missing",
                                 "conda env 'vicarius-tagfab' missing",
                                 "needs 24000 MiB VRAM; host max 0"])

    def test_a_binary_found_only_as_an_apt_package_passes(self) -> None:
        snap = fake_snapshot()
        snap["packages"]["apt"]["libgdal-dev"] = "3.8"
        self.assertEqual(check_module_compat.check_host({"binaries": ["libgdal"]}, snap), [])

    def test_the_runtime_block_is_read_from_module_yaml(self) -> None:
        text = ("name: demo\nruntime:\n  binaries: [ffmpeg]\n  apt: ['git']\n"
                "  conda_env: vicarius-tagfab\n  min_vram_mib: 24000\ncli: {}\n")
        with tempfile.TemporaryDirectory() as folder:
            yml = Path(folder) / "module.yaml"
            yml.write_text(text, encoding="utf-8")
            self.assertEqual(check_module_compat.parse_runtime(str(yml)), FULL_RUNTIME)


if __name__ == "__main__":
    unittest.main(verbosity=2)
