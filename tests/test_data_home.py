"""Where the census writes: the data home, never this public clone.

The census output (host snapshots and the two reports) describes this machine's
software, drives and user, so it lives under the module's data folder and an
ignore rule keeps any census file out of git. Nothing here probes this machine,
writes into data/ of the clone, or reads real data: every folder is temporary.

Run with:
    /usr/bin/python3 -B tests/test_data_home.py
"""
from __future__ import annotations

import contextlib
import io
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
from test_collect import fake_snapshot  # noqa: E402

GIT_TIMEOUT_SECONDS = 20


class DataFolderResolutionTests(unittest.TestCase):
    """report.resolve_data_dir() picks the override, the data home, or this machine's state folder."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="census_home_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_the_environment_override_wins_and_is_not_created(self) -> None:
        wanted = self.tmp / "chosen"
        self.assertEqual(report.resolve_data_dir({report.DATA_ENV: str(wanted)}), str(wanted))
        self.assertFalse(wanted.exists(), "resolving a folder never makes it")

    def test_a_blank_override_is_ignored(self) -> None:
        got = report.resolve_data_dir({report.DATA_ENV: "   "}, data_home=self.tmp / "home")
        self.assertNotEqual(got.strip(), "")
        self.assertNotIn("   ", got)

    def test_the_data_home_is_used_when_its_drive_exists(self) -> None:
        parent = self.tmp / "vicarius_data"
        parent.mkdir()
        got = report.resolve_data_dir({}, data_home=parent / "machine_census")
        self.assertEqual(got, str(parent / "machine_census"))

    def test_a_machine_without_the_data_home_uses_its_own_state_folder(self) -> None:
        got = report.resolve_data_dir({}, data_home=self.tmp / "missing" / "machine_census",
                                      state_home=self.tmp / "state")
        self.assertEqual(got, str(self.tmp / "state" / "machine_census"))

    def test_the_default_is_outside_this_clone(self) -> None:
        got = Path(report.resolve_data_dir({})).resolve()
        self.assertNotIn(MODULE_ROOT.resolve(), [got, *got.parents])

    def test_the_module_default_matches_the_declared_location(self) -> None:
        text = (MODULE_ROOT / "module.yaml").read_text(encoding="utf-8")
        self.assertIn(report.DEFAULT_DATA_HOME, text)
        self.assertIn(report.DATA_ENV, text)


class CollectWritesOutsideTheCloneTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="census_out_"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        saved = (collect.collect, collect.DEFAULT_HOSTS_DIR, report.DATA)
        self.addCleanup(self._restore, saved)
        collect.collect = fake_snapshot

    @staticmethod
    def _restore(saved: tuple) -> None:
        collect.collect, collect.DEFAULT_HOSTS_DIR, report.DATA = saved

    def run_main(self, argv: list[str]) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = collect.main(argv)
            except SystemExit as stop:
                code = stop.code
        return code, err.getvalue()

    def test_an_output_folder_inside_the_clone_is_refused(self) -> None:
        code, err = self.run_main(["--out", str(MODULE_ROOT / "data" / "hosts")])
        self.assertEqual(code, 2)
        self.assertIn("public", err)
        self.assertFalse((MODULE_ROOT / "data" / "hosts" / "test-host").exists())

    def test_a_link_into_the_clone_is_refused_too(self) -> None:
        link = self.tmp / "sneaky"
        os.symlink(MODULE_ROOT, link)
        code, _err = self.run_main(["--out", str(link / "hosts")])
        self.assertEqual(code, 2)

    def test_the_default_run_writes_the_snapshot_and_reports_in_the_data_folder(self) -> None:
        data = self.tmp / "data"
        collect.DEFAULT_HOSTS_DIR = str(data / "hosts")
        report.DATA = str(data)
        code, _err = self.run_main(["--quiet", "--report", "--out", str(data / "hosts")])
        self.assertEqual(code, 0)
        self.assertTrue((data / "hosts" / "test-host" / "latest.json").is_file())
        self.assertTrue((data / "DRIFT_REPORT.md").is_file())
        self.assertTrue((data / "MACHINE_CONTEXT.md").is_file())

    def test_the_reports_point_readers_at_the_data_folder_not_the_clone(self) -> None:
        text = report.machine_context({"test-host": fake_snapshot()})
        self.assertNotIn("github_repo/data/hosts", text)
        self.assertIn(report.DATA_ENV, text)


class IgnoreRuleTests(unittest.TestCase):
    """New census files are ignored by git; read with git check-ignore, which writes nothing."""

    def ignored(self, relative: str) -> bool:
        result = subprocess.run(["git", "-C", str(MODULE_ROOT), "check-ignore", "--no-index", "-q", relative],
                                capture_output=True, timeout=GIT_TIMEOUT_SECONDS,
                                env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        return result.returncode == 0

    def test_new_snapshots_and_reports_are_ignored(self) -> None:
        for path in ("data/hosts/new-machine/latest.json", "data/hosts/dl/census_2027-01-02.json",
                     "data/DRIFT_REPORT.md", "data/MACHINE_CONTEXT.md", "data/other_report.md"):
            self.assertTrue(self.ignored(path), f"{path} could be committed")

    def test_code_and_tests_are_not_ignored(self) -> None:
        for path in ("collect.py", "report.py", "tests/test_data_home.py", "README.md"):
            self.assertFalse(self.ignored(path), f"{path} must stay trackable")


class NothingUnderDataIsTrackedTests(unittest.TestCase):
    """The repository is public: no file under data/ may be in the current tree."""

    def test_no_file_under_data_is_tracked(self) -> None:
        result = subprocess.run(["git", "-C", str(MODULE_ROOT), "ls-files", "--", "data"],
                                capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS,
                                env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.split(), [], "census files are tracked again; they belong in the data folder")


if __name__ == "__main__":
    unittest.main(verbosity=2)
