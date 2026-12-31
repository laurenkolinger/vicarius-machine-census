"""One check keeps census output out of this public clone, for both entry points.

report.py owns the check; collect.py uses it too. A data folder given through
VICARIUS_MACHINE_CENSUS_DATA that points inside the clone is refused by
report.py and by collect.py alike, before anything is written. Every folder here
is temporary; nothing probes this machine.

Run with:
    /usr/bin/python3 -B tests/test_one_check.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
for folder in (MODULE_ROOT, HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import collect  # noqa: E402
import report  # noqa: E402

RUN_TIMEOUT_SECONDS = 60
REFUSED_EXIT = 2


class SharedCheckTests(unittest.TestCase):
    """The check is one function in report.py; collect.py calls that same function."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="census_check_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_collect_uses_the_check_of_report(self) -> None:
        self.assertIs(collect.is_inside_clone, report.is_inside_clone)

    def test_the_clone_and_anything_below_it_are_inside(self) -> None:
        self.assertTrue(report.is_inside_clone(str(MODULE_ROOT)))
        self.assertTrue(report.is_inside_clone(str(MODULE_ROOT / "data" / "hosts")))

    def test_a_folder_beside_the_clone_is_outside(self) -> None:
        self.assertFalse(report.is_inside_clone(str(MODULE_ROOT) + "_sibling"))
        self.assertFalse(report.is_inside_clone(str(self.tmp)))

    def test_a_link_into_the_clone_is_inside(self) -> None:
        link = self.tmp / "sneaky"
        os.symlink(MODULE_ROOT, link)
        self.assertTrue(report.is_inside_clone(str(link / "hosts")))

    def test_require_outside_clone_refuses_with_the_reason(self) -> None:
        with self.assertRaises(report.CensusFolderInsideCloneError) as caught:
            report.require_outside_clone(str(MODULE_ROOT / "data"))
        self.assertIn("public", str(caught.exception))
        self.assertIn(str(MODULE_ROOT / "data"), str(caught.exception))

    def test_require_outside_clone_passes_an_outside_folder(self) -> None:
        report.require_outside_clone(str(self.tmp))


class EntryPointTests(unittest.TestCase):
    """Both scripts, run as the desktop and cron run them, refuse an inside data folder."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="census_entry_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.inside = MODULE_ROOT / "data_refused_by_test"
        self.addCleanup(shutil.rmtree, self.inside, ignore_errors=True)

    def run_script(self, script: str, data_folder: Path, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, report.DATA_ENV: str(data_folder), "HOME": str(self.tmp)}
        return subprocess.run([sys.executable, "-B", str(MODULE_ROOT / script), *args],
                              capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS,
                              env=env, cwd=str(self.tmp))

    def test_report_refuses_an_inside_data_folder_from_the_environment(self) -> None:
        result = self.run_script("report.py", self.inside)
        self.assertEqual(result.returncode, REFUSED_EXIT, result.stderr)
        self.assertIn("public", result.stderr)
        self.assertFalse(self.inside.exists(), "nothing is written inside the clone")

    def test_report_refuses_through_a_link_into_the_clone(self) -> None:
        link = self.tmp / "sneaky"
        os.symlink(MODULE_ROOT, link)
        result = self.run_script("report.py", link / "out")
        self.assertEqual(result.returncode, REFUSED_EXIT, result.stderr)
        self.assertFalse((MODULE_ROOT / "out").exists())

    def test_collect_refuses_an_inside_data_folder_from_the_environment(self) -> None:
        result = self.run_script("collect.py", self.inside, "--quiet")
        self.assertEqual(result.returncode, REFUSED_EXIT, result.stderr)
        self.assertIn("public", result.stderr)
        self.assertFalse(self.inside.exists(), "nothing is written inside the clone")

    def test_report_still_runs_for_an_outside_data_folder(self) -> None:
        outside = self.tmp / "census"
        result = self.run_script("report.py", outside)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("no snapshots found", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
