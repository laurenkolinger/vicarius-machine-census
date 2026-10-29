"""Tests for collect.py's command line: the desktop launch (T20260929-122209-11).

The desktop runs `collect.py --out <hosts folder> --purpose <text> --report`
(module.yaml cli.flag_map). --report refreshes DRIFT_REPORT.md and
MACHINE_CONTEXT.md after the snapshot, as the weekly cron's second step does,
and is refused for any hosts folder but this clone's data/hosts, the only one
report.py reads. collect.collect() is replaced with a fixed snapshot and every
folder is temporary, so no test probes this machine or writes into data/.

Run with:
    /usr/bin/python3 tests/test_collect.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULE_ROOT = HERE.parent
if str(MODULE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODULE_ROOT))

import collect  # noqa: E402
import report  # noqa: E402

try:
    import yaml
except ImportError:  # the census itself needs only the standard library
    yaml = None

HOSTNAME = "test-host"


def fake_snapshot() -> dict:
    """A snapshot shaped like collect.collect()'s, enough for report.py to render."""
    return {
        "schema_version": collect.SCHEMA_VERSION, "hostname": HOSTNAME,
        "collected_at": "2026-10-29 09:00 AST",
        "identity": {"os": "Ubuntu 24.04", "kernel": "6.8.0", "model": "Bizon", "vendor": "Bizon"},
        "cpu_ram": {"cpu": "Threadripper", "threads": "64", "ram": "256Gi"},
        "gpu": {"cards": "none", "cuda_apt": ""},
        "storage": {"disks": "nvme0n1", "mounts": "/ 1.8T"},
        "packages": {"apt_count": 2, "apt": {"bash": "5.2", "git": "2.43"}, "snaps": {"core": "16"}},
        "python": {"system_python3": "3.12.3", "anaconda_present": False, "conda_envs": {}},
        "r": {"version": "absent", "user_lib_packages": 0},
        "services_ai": {"ollama_models": "none", "docker_images": []},
        "apps": {"metashape": {"name": "metashape", "path": "absent", "version": "absent"}},
        "desktop": {"dock_favorites": "", "vicarius_pinned": False, "screensaver_pinned": False,
                    "aspect_toggle_pinned": False, "launcher_files_present": {}, "vicarius_extension_present": False},
        "conventions": {"python_envs": "conda"},
    }


class CollectCommandLineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="census_"))
        # Registered at once, so the folder goes even when the rest of setUp fails.
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.data = self.tmp / "data"
        self.hosts = self.data / "hosts"
        self.hosts.mkdir(parents=True)
        saved = (collect.collect, collect.DEFAULT_HOSTS_DIR, report.DATA)
        self.addCleanup(self._restore, saved)
        collect.collect = fake_snapshot
        collect.DEFAULT_HOSTS_DIR = str(self.hosts)
        report.DATA = str(self.data)

    @staticmethod
    def _restore(saved: tuple) -> None:
        """Put back the collector, the hosts folder and the report folder setUp replaced."""
        collect.collect, collect.DEFAULT_HOSTS_DIR, report.DATA = saved

    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        """Run collect.main(argv); return (exit code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = collect.main(argv)
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def test_report_writes_the_snapshot_then_both_reports(self) -> None:
        code, out, _err = self.run_main(["--out", str(self.hosts), "--purpose", "weekly check", "--report"])
        self.assertEqual(code, 0)
        latest = json.loads((self.hosts / HOSTNAME / "latest.json").read_text())
        self.assertEqual(latest["hostname"], HOSTNAME)
        self.assertIn("Total flagged differences", (self.data / "DRIFT_REPORT.md").read_text())
        self.assertIn(HOSTNAME, (self.data / "MACHINE_CONTEXT.md").read_text())
        self.assertIn("purpose: weekly check", out)

    def test_report_survives_another_hosts_half_synced_snapshot(self) -> None:
        """Synology Drive can leave another machine's latest.json half copied;
        the report skips it with a warning and still covers this machine."""
        other = self.hosts / "other-host"
        other.mkdir()
        (other / "latest.json").write_text('{"hostname": "other-host", "identity": {', encoding="utf-8")
        code, _out, err = self.run_main(["--out", str(self.hosts), "--report"])
        self.assertEqual(code, 0)
        self.assertIn("unreadable", err)
        self.assertIn(HOSTNAME, (self.data / "DRIFT_REPORT.md").read_text())

    def test_report_is_refused_for_any_other_hosts_folder(self) -> None:
        other = self.tmp / "elsewhere"
        code, _out, err = self.run_main(["--out", str(other), "--report"])
        self.assertEqual(code, 2)
        self.assertIn(str(self.hosts), err)
        self.assertFalse(other.exists(), "nothing is collected when the command line is refused")
        self.assertFalse((self.data / "DRIFT_REPORT.md").exists())

    def test_report_accepts_the_hosts_folder_through_a_link(self) -> None:
        link = self.tmp / "hosts_link"
        os.symlink(self.hosts, link)
        code, _out, _err = self.run_main(["--out", str(link), "--report"])
        self.assertEqual(code, 0)
        self.assertTrue((self.data / "DRIFT_REPORT.md").exists())

    def test_without_report_only_the_snapshot_is_written(self) -> None:
        other = self.tmp / "scratch_hosts"
        code, out, _err = self.run_main(["--out", str(other)])
        self.assertEqual(code, 0)
        self.assertTrue((other / HOSTNAME / "latest.json").exists())
        self.assertFalse((self.data / "DRIFT_REPORT.md").exists())
        self.assertNotIn("purpose:", out)

    def test_quiet_prints_nothing_and_a_blank_purpose_is_skipped(self) -> None:
        code, out, _err = self.run_main(["--out", str(self.hosts), "--quiet", "--purpose", "  "])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    @unittest.skipIf(yaml is None, "PyYAML is not installed")
    def test_the_module_yaml_flags_drive_a_full_run(self) -> None:
        """The exact flags module.yaml hands the VICARIUS runner are collect.py options."""
        cli = yaml.safe_load((MODULE_ROOT / "module.yaml").read_text(encoding="utf-8"))["cli"]
        self.assertEqual(cli["main_script"], "collect.py")
        self.assertTrue(cli["interactive"], "the runner honours flag_map only when interactive")
        flags = cli["flag_map"]
        self.assertEqual(sorted(flags), ["output_flag", "purpose_flag", "yes_flag"])
        code, _out, _err = self.run_main([flags["output_flag"], str(self.hosts), flags["purpose_flag"], "desktop run",
                                          flags["yes_flag"]])
        self.assertEqual(code, 0)
        self.assertTrue((self.data / "MACHINE_CONTEXT.md").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
