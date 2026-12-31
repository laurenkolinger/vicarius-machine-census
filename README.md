# Machine Census (`machine_census`)

A weekly, read-only inventory of every VICARIUS machine that shows a developer where
each install belongs on both computers.

- Tags: UTILITY | Version: 1.2.3 | Status: active | Owner: Lauren K Olinger
- Repo: `https://github.com/laurenkolinger/vicarius-machine-census` | Related studies: none

## What it does and why it exists

VICARIUS runs on two machines, vicar-mainframe and dl (the second Bizon workstation),
which have acted as one merged platform since dl joined on 2026-08-17. Machine Census
takes a weekly snapshot of each machine's packages, applications, GPUs, conda and R
environments, and desktop dock configuration, then compares the two snapshots, so
drift between the machines appears in the report before it breaks an install.

A developer authoring or installing a module reads the resulting
`MACHINE_CONTEXT.md` (in the census data folder, `/mnt/rip/vicarius_data/machine_census/MACHINE_CONTEXT.md`) before choosing
where anything goes. No rules file loads it automatically, so the developer opens it by
hand. The file names the canonical install location for each kind of software
(apt, conda environments, `/opt`, `/usr/local/bin`) and lists the packages, applications
and conda environments each machine already carries. The file also states the platform
rule it helps authors satisfy: every module must run on all census hosts, or its README
must say why not. `report.py` writes that sentence directly, and `module.yaml`'s
`compat.rule` states the same rule independently; neither reads from the other.
`check_module_compat.py` lets any module author check a candidate `runtime:` block
against both machines' snapshots before writing it into their own `module.yaml`. The
rule itself stays a platform convention that the script leaves unenforced: a module can
still be registered and run with a `runtime:` block that fails on a host.

The census changes nothing on the machine it runs on. Every probe is read-only, and
the collector records a missing tool as `"absent"` and carries on without an error.
The module reports version differences between the two machines, Metashape's
included, and leaves every upgrade to a person.

## Where it sits in the pipeline

Machine Census sits outside the 3D survey chain (VOYAGER 1, Start manual edit,
VOYAGER 2, then VIGIL: `3D_phase_1` -> `manual_edit` -> `3D_phase2` -> `tagfab`). The
module declares no inputs and reads only the machine it runs on, never another
module's output.

Every other module is an indirect consumer of its output: a developer authoring or
installing any module reads `MACHINE_CONTEXT.md` first, and can run
`check_module_compat.py` against that module's own `runtime:` block to confirm both
machines satisfy it. `drive_inventory` is the platform's other `aggregate`-type module;
the two share no code or data.

## Inputs

`module.yaml` declares no inputs (`inputs: []`). The collector reads only the running
system, through local commands such as `dpkg`, `snap`, `conda`, `gsettings`, `dconf`
and `nvidia-smi`, and makes no network call.

## Parameters

`module.yaml` declares an empty parameter list (`parameters: []`), so the module's
page on the desktop shows no parameter fields. `collect.py` takes four command-line flags instead; see How
to run it, From the CLI.

## Outputs and data-dictionary entries

| Output dataset | Path template | Descriptor | What it is |
|----------------|---------------|------------|------------|
| `machine_census_snapshot` | `${data_root}/hosts/{hostname}/latest.json` | [machine_census_snapshot](../../../_METADATA/dictionary/datasets/machine_census_snapshot.yaml) | One machine's inventory, plus a dated copy, `census_YYYY-MM-DD.json`, beside `latest.json` on every run. |
| `machine_census_drift_report` | `${data_root}/DRIFT_REPORT.md` | [machine_census_drift_report](../../../_METADATA/dictionary/datasets/machine_census_drift_report.yaml) | A side-by-side host comparison, a VICARIUS desktop integration table, and any stale-snapshot warnings. |
| `machine_census_context` | `${data_root}/MACHINE_CONTEXT.md` | [machine_census_context](../../../_METADATA/dictionary/datasets/machine_census_context.yaml) | The install-location reference for module authors, plus each host's own facts. |

`machine_census_snapshot` holds identity, CPU and RAM, GPU, storage, apt and snap
packages, Python and conda environments, R, AI services, applications and desktop
dock state. `machine_census_drift_report` compares OS, kernel, GPU, RAM, package
counts, R and Python versions, conda environments, Ollama models, per-application
versions and paths, and the apt package-set difference, plus the VICARIUS desktop
integration table and the stale-snapshot warnings; How it works inside below
describes what each part flags. `machine_census_context` adds each host's OS, CPU,
GPU, mounts, Metashape version and Ollama models to the install-location reference.
Each output has a draft data-dictionary descriptor, linked in the table.
`module.yaml` sets `eml: false` on all three, and the VICARIUS runner writes no
metadata sidecar beside them, because their path templates start at the module's own
folder instead of a folder the runner fills in, such as `${output_dir}`.

## Where the output goes

The snapshots name each machine's software, drives, mount points, user folder and
installed remote-access tools, and this repository is public, so the census never writes
inside it. Output goes to the census data folder, chosen in this order: the
`VICARIUS_MACHINE_CENSUS_DATA` setting when it is set, else
`/mnt/rip/vicarius_data/machine_census`, else (on a machine without that drive)
`~/.local/state/vicarius/machine_census`. The folder holds `hosts/<hostname>/` and the
two reports. `.gitignore` ignores the clone's `data/` folder, and `collect.py` refuses
any `--out` inside the clone, and a test fails if any file under `data/` is tracked.
The first snapshots (2026-08-17, two machines) and the two reports were tracked until
1.2.1; they now sit in the census data folder and are no longer in the current tree.
The repository's history still holds them, and removing them from history is the
owner's decision and act.

### Two machines, one comparison

Nothing moves a snapshot between the two machines. Before 1.2.0 the census folder sat
inside the synced drive and Synology Drive carried each machine's snapshot to the other;
that exchange stopped when the output moved to `/mnt/rip/vicarius_data/machine_census`,
which each machine keeps on its own disk. Each machine now writes only its own
`hosts/<hostname>/latest.json`, so `DRIFT_REPORT.md` compares two machines only after a
person brings the other machine's snapshot in. There are two ways, both manual: copy the
other machine's `hosts/<hostname>/latest.json` into this machine's `hosts/<hostname>/`
folder in the census data folder, or set `VICARIUS_MACHINE_CENSUS_DATA` on both machines
to one private folder that both can read. A folder inside this clone is refused by
`collect.py` and `report.py` alike. No scheduled job does either step.

## How to run it

### From the UI

`/modules/machine_census` renders the desktop's generic module-runner page
(`vicarius_ui_os/templates/module.html`): the description, a Manual link to this
README, one Hosts folder field (the `ui:` block in `module.yaml` hides the input
field, since the census reads no input folder), the Purpose field and a Run output console.
Type the clone's hosts folder,
`/mnt/rip/vicarius_data/machine_census/hosts`,
enter a Purpose, and press Run (in page) or Run in terminal. Both launch the weekly
cron's chain in one command, through the `cli.flag_map` in `module.yaml`:

```
python3 collect.py --out <Hosts folder> --purpose "<purpose>" --report
```

`collect.py` writes this machine's snapshot into the Hosts folder, then `--report`
rewrites `DRIFT_REPORT.md` and `MACHINE_CONTEXT.md` (the folder above `hosts`) from every host's
`latest.json` there. Any other folder stops the run before the collector starts (see
Gotchas and troubleshooting). The page shows no table of this module's outputs and
cannot open `DRIFT_REPORT.md`, `MACHINE_CONTEXT.md` or `latest.json`; to read a result,
open the file on disk. The Manual link shows the outputs table above as documentation,
with no live view of the files.

### From the CLI

Run the collector, then the reporter, from the clone root, with the system
interpreter's absolute path. A bare `python3` can resolve to an active conda or
virtual environment; before shortening these commands, run `command -v python3` and
confirm it prints `/usr/bin/python3`. The absolute path shown is also what
`install_schedule.sh` installs into cron (see below):

```
cd /mnt/rip/vicarius_drive/vicarius/modules/machine_census/github_repo
/usr/bin/python3 collect.py [--out DIR] [--quiet] [--purpose TEXT] [--report]
/usr/bin/python3 report.py
```

`collect.py` flags:

- `--out DIR`: where to write `<hostname>/latest.json` and the dated archive.
  Defaults to `hosts/` in the census data folder (see Where the output goes). A folder
  inside this clone is refused with exit status 2, because the repository is public.
- `--quiet`: suppress the one-line summary `collect.py` otherwise prints after
  writing the snapshot.
- `--purpose TEXT`: the reason for the run; printed before the summary line unless
  `--quiet` is given. A desktop run passes the form's Purpose here.
- `--report`: after the snapshot, run `report.py`'s step in the same process, so
  one command does what the cron line's two do; the exit status is then the
  report's. It needs `--out` to be the default `hosts/` folder (the only folder
  `report.py` reads) and stops with exit status 2, before collecting, for any other.

`report.py` takes no flags. It reads every `hosts/<host>/latest.json` present in the data folder
(to compare machines, copy the other machine's `hosts/<host>/latest.json` into this
machine's hosts folder by hand, or set `VICARIUS_MACHINE_CENSUS_DATA` on both machines to
one private folder that both can read; never a folder inside this public repository) and needs at least one snapshot to exist; run `collect.py` first on a machine
that has none yet.

Check a candidate module's runtime needs against both machines:

```
/usr/bin/python3 check_module_compat.py <module_dir>
```

`<module_dir>` is a module's folder, either the one holding `module.yaml` directly or
the one holding `github_repo/module.yaml`. The script prints a PASS or FAIL line per
host and exits 1 if any host fails; a module whose `module.yaml` declares no
`runtime:` block passes on every host by definition.

Run the module's tests (standard library only, nothing probes the machine or writes
into the census data folder):

```
/usr/bin/python3 -B tests/test_collect.py
/usr/bin/python3 -B tests/test_cli_contract.py
/usr/bin/python3 -B tests/test_report_and_compat.py
/usr/bin/python3 -B tests/test_data_home.py
/usr/bin/python3 -B tests/test_one_check.py
/usr/bin/python3 -B tests/test_no_false_carrier.py
```

Install the weekly cron on the machine you run it from:

```
./install_schedule.sh
```

The script is idempotent (it replaces its own line on a rerun, matched by the marker
comment `# machine_census weekly`) and schedules 04:00 AST Sunday on vicar-mainframe,
04:30 AST Sunday elsewhere, so the two machines never write at the same moment into
a census folder they share. The line it installs runs the collector quietly, then the
reporter only if the collector exits zero, both through the absolute interpreter path
(cron's own PATH is minimal, so the script never relies on a bare `python3`):

```
( /usr/bin/python3 collect.py --quiet && /usr/bin/python3 report.py ) >> ~/.local/state/vicarius/machine_census/census_cron.log 2>&1
```

Both scripts' output (`report.py`'s `[machine_census] report over ...` success line,
and any error from either script) is appended to `census_cron.log` in
`~/.local/state/vicarius/machine_census/`, a folder on the machine's own disk that the
installer creates, so a run leaves no log inside the clone. `collect.py` prints
nothing on success because of `--quiet`.

## How it works inside

The module is three plain Python 3 scripts with no virtual environment, conda
environment or third-party package: everything comes from the standard library
(`argparse`, `json`, `re`, `subprocess`, `zoneinfo`) plus whatever system tools the
machine has.

`collect.py`'s `collect()` function builds one dictionary of facts about the local
machine by shelling out to `dpkg`, `snap`, `conda`, `R`, `nvidia-smi`, `lscpu`, `free`,
`lsblk`, `df`, `ollama`, `docker` and `gsettings` (falling back to `dconf` when no
desktop session bus is available). Every shell call goes through a helper, `sh()`,
whose default timeout is 25 seconds; the one exception is the `dpkg-query` package
listing, which gets 60 seconds. `sh()` returns the command's stdout as is, whatever
the exit status, so a failed command with no output and a missing tool both come back
as an empty string. `sh()` also returns an empty string when the `subprocess.run` call
itself raises a Python exception, a timeout included. Either way the run carries on,
and the missing tool appears as `"absent"` in the snapshot.
`main()` writes the result to `<out>/<hostname>/census_<date>.json` and
`<out>/<hostname>/latest.json`, then, with `--report`, calls `report.main()`.

`report.py`'s `load_hosts()` globs every `hosts/*/latest.json` in the census data folder
(only the snapshots a person has copied there from another machine join this machine's own). `drift_report()` builds the comparison table, marking a row
`<-- DIFFERS` when the hosts disagree, except the GPU and RAM rows, which it never
marks even when they differ (the code passes `flag_diff=False` for those two rows
only, with no comment on why). The function also flags any host whose `collected_at`
timestamp is more than 10 days old as a possible broken cron. Next it builds the
VICARIUS desktop integration table: for each host, whether `vicarius.desktop`,
`vicar-screensaver.desktop` and `aspect-toggle.desktop` are pinned to the GNOME dock
(read from the `favorite-apps` setting via `gsettings`, falling back to `dconf read`
when no desktop session bus is available), whether the matching three launcher files
exist under `~/.local/share/applications`, and whether the
`vicarius-launchers@vicar.lab` GNOME Shell extension folder exists under
`~/.local/share/gnome-shell/extensions`. `machine_context()` builds the
install-locations reference from the first host's `conventions` block plus each
host's identity, CPU, RAM, GPU, mounts, Metashape version and Ollama models.

`check_module_compat.py` carries its own small, regex-based reader for a
`module.yaml`'s `runtime:` block (`parse_runtime()`) and needs no YAML library. `check_host()` compares that block's `binaries`, `apt`, `conda_env` and
`min_vram_mib` entries against one host's snapshot and returns a list of failure
reasons, empty when the host satisfies every requirement.

The census itself runs without a GPU. `nvidia-smi` is one of the commands
`collect.py` probes; on a machine with no NVIDIA GPU or driver it returns nothing and
the snapshot records `"gpu": {"cards": "none", ...}`.

## Gotchas and troubleshooting

- The weekly cron is not running. As of 2026-12-31 vicar-mainframe's crontab carries
  no `# machine_census weekly` line, and both hosts' snapshots
  (collected 2026-08-17 23:50 and 23:51 AST) and the drift report (generated 2026-08-17
  23:52 AST) date from the first run, so
  the drift report and `MACHINE_CONTEXT.md` describe the machines as they were then.
  `bash install_schedule.sh` on each machine starts the weekly runs; until then, run
  `collect.py` and `report.py` by hand before relying on either file.
- A desktop run, or `collect.py --report`, given any folder other than the data
  folder's `hosts` stops with exit status 2 before it collects anything; its message
  names the folder to give instead, the only one the drift report reads. Type the
  path the Hosts folder tooltip names.
- `report.py` exits 1 with "no snapshots found; run collect.py first" when
  the data folder holds no `hosts/<host>` folder yet.
- `check_module_compat.py` exits 1 with "no census snapshots; run collect.py" under
  the same condition.
- A "snapshot is N days old" warning in `DRIFT_REPORT.md` usually means that host's
  weekly cron stopped running, or nobody has copied its latest
  `latest.json` over.
- The dock-pin checks read GNOME's `favorite-apps` setting through `gsettings`,
  falling back to `dconf read` when no live desktop session bus is available (inside a
  cron job, for example). Either source can miss a pin made moments before the check
  runs, if GNOME Shell has not written it out yet.
- Conda-environment discovery only looks at `~/anaconda3/bin/conda`. A conda
  distribution installed anywhere else on a machine reports as absent.

## Resume from cold

Environment: any VICARIUS machine's system `python3` interpreter, `/usr/bin/python3`.
The module needs no venv, conda environment or `requirements.txt`: `collect.py` and
`report.py` use nothing beyond the Python standard library. The system tools they shell out to
(`dpkg`, `snap`, `conda`, `R`, `ollama`, `docker`, `nvidia-smi`) are each optional and
fail soft when absent.

The only input is the machine itself. Outputs live in the census data folder (see Where the output goes), at
`hosts/<hostname>/` (one folder per machine, holding `latest.json`
and dated `census_YYYY-MM-DD.json` copies) and directly in it
(`DRIFT_REPORT.md`, `MACHINE_CONTEXT.md`). This module skips the platform's
`inprocess/run_*/project.json` run-state convention, because every census rewrites the
same files in the data folder and the processing log already records each desktop run; the
module keeps no run folders, and `vicarius/modules/machine_census/inprocess/` stays
empty.

The clone path below, `/mnt/rip/vicarius_drive/vicarius/modules/machine_census/github_repo`,
is confirmed only on vicar-mainframe. `collect.py` declares that `vicarius_drive`
mounts at the same point on both machines, as the `vicarius_platform` convention
it records and `report.py` copies into `MACHINE_CONTEXT.md`, but no code checks
that declaration against the machine running it. Confirm the path on the machine
itself, because a machine that has never run the collector has no snapshot to
consult, which is the cold-start case below. Before running the commands below, run
`ls /mnt/rip/vicarius_drive/vicarius/modules/machine_census/github_repo` (or, on a
different mount, find the equivalent path under wherever Synology Drive placed
`vicarius_drive` on that machine) and `command -v python3` or
`ls /usr/bin/python3`, and confirm both resolve.
Once a snapshot exists for that host, its `storage.mounts` field in
`hosts/<hostname>/latest.json` also records what was mounted at the last run,
though that record goes stale between weekly crons.

To run it cold on a machine that has never run it:

```
cd /mnt/rip/vicarius_drive/vicarius/modules/machine_census/github_repo
/usr/bin/python3 collect.py
/usr/bin/python3 report.py
```

Then run `bash install_schedule.sh` on that machine so the census repeats weekly (see
Gotchas and troubleshooting: as of 2026-12-31 the census has not repeated on either
host since 2026-08-17).

Success check: after `collect.py`, `hosts/<hostname>/latest.json` exists in the data folder and its
`collected_at` field matches the run time; `collect.py` also prints
`[machine_census] <hostname> snapshot -> <path> (<N> apt, <N> snaps)` unless run with
`--quiet`. After `report.py`, `DRIFT_REPORT.md` and `MACHINE_CONTEXT.md`
exist in the data folder and open with a `Generated` or `Refreshed` line carrying the current run's
timestamp; `report.py` prints `[machine_census] report over <N> host(s): <names> ->
<data folder>` on success.

## Provenance and links

- Repo: `https://github.com/laurenkolinger/vicarius-machine-census`
- Related studies: none. Machine Census is a platform utility and serves no TCRMP study.
- Related modules: none directly. Every module author is an indirect reader of
  `MACHINE_CONTEXT.md`, and any module can run `check_module_compat.py` against
  its own `runtime:` block.
- Data-dictionary descriptors: [machine_census_snapshot](../../../_METADATA/dictionary/datasets/machine_census_snapshot.yaml),
  [machine_census_drift_report](../../../_METADATA/dictionary/datasets/machine_census_drift_report.yaml),
  [machine_census_context](../../../_METADATA/dictionary/datasets/machine_census_context.yaml).
