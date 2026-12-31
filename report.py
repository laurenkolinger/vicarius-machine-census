#!/usr/bin/env python3
"""Machine Census reporter: combined drift view + canonical machine context.

Reads every hosts/<host>/latest.json in the census data folder (see
resolve_data_dir) and writes DRIFT_REPORT.md and MACHINE_CONTEXT.md there.
Single-host mode degrades gracefully and says it is awaiting the second host.
"""
import glob, json, os, sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

AST = ZoneInfo("America/St_Thomas")
HERE = os.path.dirname(os.path.abspath(__file__))
STALE_DAYS = 10
REFUSED_EXIT = 2  # the status argparse uses for a bad command line
# Census output describes this machine's software, drives and user, and this
# clone is a public repository, so the output lives in the module's data folder.
DATA_ENV = "VICARIUS_MACHINE_CENSUS_DATA"
DEFAULT_DATA_HOME = "/mnt/rip/vicarius_data/machine_census"
STATE_HOME = "~/.local/state/vicarius"


def resolve_data_dir(environ=None, data_home=None, state_home=None):
    """Return the folder that holds hosts/ and the two reports; nothing is created.

    Parameters:
        environ: mapping to read DATA_ENV from; os.environ when None.
        data_home: the module's data folder; DEFAULT_DATA_HOME when None.
        state_home: this machine's state folder; STATE_HOME when None.
    Returns:
        DATA_ENV when it is set and not blank; else the data folder when its drive
        exists on this machine; else <state home>/machine_census on this machine's
        own disk, so a machine without the data drive still keeps its census.
    """
    environ = os.environ if environ is None else environ
    wanted = str(environ.get(DATA_ENV, "")).strip()
    if wanted:
        return wanted
    home = os.path.abspath(str(data_home or DEFAULT_DATA_HOME))
    if os.path.isdir(os.path.dirname(home)):
        return home
    state = os.path.expanduser(str(state_home or STATE_HOME))
    return os.path.join(state, "machine_census")


class CensusFolderInsideCloneError(ValueError):
    """A census folder was set inside this public clone."""


def is_inside_clone(folder):
    """True when folder, after links are followed, is this public clone or below it.

    The one check both entry points use: collect.py for --out, report.py for the
    census data folder.
    """
    clone = os.path.realpath(HERE)
    real = os.path.realpath(folder)
    return real == clone or real.startswith(clone + os.sep)


def require_outside_clone(folder):
    """Raise CensusFolderInsideCloneError when folder is this clone or below it.

    Parameters:
        folder: a census output folder, as a path string.
    Raises:
        CensusFolderInsideCloneError: the clone is a public repository and a
        census describes one machine, so the folder must be somewhere else.
    """
    if is_inside_clone(folder):
        raise CensusFolderInsideCloneError(
            f"{folder} is inside this clone, a public repository; a census describes this "
            f"machine and is written to the census data folder only (set {DATA_ENV} elsewhere)")


DATA = resolve_data_dir()


def load_hosts():
    hosts = {}
    for p in sorted(glob.glob(os.path.join(DATA, "hosts", "*", "latest.json"))):
        try:
            d = json.load(open(p))
            hosts[d["hostname"]] = d
        except Exception as e:
            print(f"[machine_census] WARN unreadable {p}: {e}", file=sys.stderr)
    return hosts


def row(label, vals, flag_diff=True):
    differ = flag_diff and len(set(vals)) > 1
    mark = "  <-- DIFFERS" if differ else ""
    return f"| {label} | " + " | ".join(str(v).replace("\n", "; ")[:90] for v in vals) + f" |{mark}", differ


def drift_report(hosts):
    names = list(hosts)
    now = datetime.now(AST)
    L = [f"# Machine Census drift report", "",
         f"Generated {now.strftime('%Y-%m-%d %H:%M AST')} on {os.uname().nodename}.", ""]
    if len(hosts) < 2:
        L += ["Only one host snapshot present; awaiting the second machine's census",
              "(copy its hosts/<hostname>/latest.json into this census data folder; nothing does it automatically).", ""]
    for h, d in hosts.items():
        age = now - datetime.strptime(d["collected_at"][:16], "%Y-%m-%d %H:%M").replace(tzinfo=AST)
        if age > timedelta(days=STALE_DAYS):
            L.append(f"WARNING: {h} snapshot is {age.days} days old; its cron may be broken.")
    L += ["", "| Item | " + " | ".join(names) + " |",
          "|---|" + "---|" * len(names)]
    diffs = 0
    get = lambda fn: [fn(hosts[n]) for n in names]
    for label, fn, flag in [
        ("os", lambda d: d["identity"]["os"], True),
        ("kernel", lambda d: d["identity"]["kernel"], True),
        ("gpu", lambda d: d["gpu"]["cards"], False),
        ("ram", lambda d: d["cpu_ram"]["ram"], False),
        ("apt package count", lambda d: d["packages"]["apt_count"], True),
        ("snap count", lambda d: len(d["packages"]["snaps"]), True),
        ("R", lambda d: d["r"]["version"], True),
        ("system python3", lambda d: d["python"]["system_python3"], True),
        ("conda envs (named)", lambda d: ", ".join(sorted(e for e in d["python"]["conda_envs"] if "/" not in e)) or "none", True),
        ("ollama models", lambda d: d["services_ai"]["ollama_models"], True),
    ]:
        line, differ = row(label, get(fn), flag)
        L.append(line); diffs += differ
    L += ["", "## Major applications", "",
          "| App | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    apps = sorted({a for d in hosts.values() for a in d["apps"]})
    for a in apps:
        line, differ = row(a, [f"{hosts[n]['apps'].get(a, {}).get('version', '?')} @ {hosts[n]['apps'].get(a, {}).get('path', '?')}" for n in names])
        L.append(line); diffs += differ
    if len(hosts) >= 2:
        base, other = names[0], names[1]
        only_base = sorted(set(hosts[base]["packages"]["apt"]) - set(hosts[other]["packages"]["apt"]))
        only_other = sorted(set(hosts[other]["packages"]["apt"]) - set(hosts[base]["packages"]["apt"]))
        L += ["", "## Apt set differences", "",
              f"Only on {base} ({len(only_base)}): {', '.join(only_base[:40])}{' ...' if len(only_base) > 40 else ''}",
              "", f"Only on {other} ({len(only_other)}): {', '.join(only_other[:40])}{' ...' if len(only_other) > 40 else ''}"]
    L += ["", "## VICARIUS desktop integration", "",
          "| Check | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for label, fn in [("vicarius pinned", lambda d: d["desktop"]["vicarius_pinned"]),
                      ("screensaver pinned", lambda d: d["desktop"]["screensaver_pinned"]),
                      ("aspect-toggle pinned", lambda d: d["desktop"]["aspect_toggle_pinned"]),
                      ("launcher files", lambda d: all(d["desktop"]["launcher_files_present"].values())),
                      ("gnome extension", lambda d: d["desktop"]["vicarius_extension_present"])]:
        line, differ = row(label, get(fn))
        L.append(line); diffs += differ
    L += ["", f"Total flagged differences: {diffs}", ""]
    return "\n".join(L)


def machine_context(hosts):
    names = list(hosts)
    now = datetime.now(AST)
    L = ["# MACHINE_CONTEXT (generated by machine_census; do not hand-edit)", "",
         f"Refreshed {now.strftime('%Y-%m-%d %H:%M AST')}. VICARIUS runs on "
         f"{len(hosts)} machine(s): {', '.join(names)}. They are one merged platform:",
         "every module must run on ALL of them or say why not in its README.", "",
         "## Rules for agents (installing or authoring modules)", ""]
    conv = next(iter(hosts.values()))["conventions"]
    for k, v in conv.items():
        L.append(f"- {k.replace('_', ' ')}: {v}")
    L += ["- Before prescribing an install, check the per-host facts below and the",
          f"  full snapshots at hosts/<host>/latest.json in the census data folder ({DATA_ENV},",
          f"  default {DEFAULT_DATA_HOME}).",
          "- Validate a module's needs on both machines: run",
          "  `python3 modules/machine_census/github_repo/check_module_compat.py <module_dir>`.", ""]
    for h in names:
        d = hosts[h]
        L += [f"## {h}", "",
              f"- {d['identity']['os']}, kernel {d['identity']['kernel']}, {d['identity']['model']}",
              f"- CPU: {d['cpu_ram']['cpu']} ({d['cpu_ram']['threads']} threads), RAM {d['cpu_ram']['ram']}",
              f"- GPU: {d['gpu']['cards']}",
              f"- Mounts: {d['storage']['mounts']}".replace("\n", "; "),
              f"- Metashape: {d['apps']['metashape']['version']} at {d['apps']['metashape']['path']}",
              f"- Ollama models: {d['services_ai']['ollama_models']}".replace("\n", "; "), ""]
    return "\n".join(L)


def main():
    try:
        require_outside_clone(DATA)
    except CensusFolderInsideCloneError as refusal:
        print(f"[machine_census] refused: {refusal}", file=sys.stderr)
        return REFUSED_EXIT
    hosts = load_hosts()
    if not hosts:
        print("[machine_census] no snapshots found; run collect.py first", file=sys.stderr)
        return 1
    os.makedirs(DATA, exist_ok=True)
    open(os.path.join(DATA, "DRIFT_REPORT.md"), "w").write(drift_report(hosts))
    open(os.path.join(DATA, "MACHINE_CONTEXT.md"), "w").write(machine_context(hosts))
    print(f"[machine_census] report over {len(hosts)} host(s): {', '.join(hosts)} -> {DATA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
