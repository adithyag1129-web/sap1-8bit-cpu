"""Runs Vivado place and route for the CPU alone and saves the reports as text.

    python ppa/run_ppa.py                    every version
    python ppa/run_ppa.py baseline no_b      only these

Needs Vivado 2020.2. Set VIVADO if it is not in the usual place. Commit the RTL first:
each report names the commit it was made from, so uncommitted RTL is refused.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "studio"), str(ROOT / "formal")]
from prepare import sources_of                                        # noqa: E402

VIVADO = os.environ.get("VIVADO", r"C:\Xilinx\Vivado\2020.2\bin\vivado.bat")
VERSIONS = ("baseline", "no_b", "direct_fetch", "combined", "pipeline")
REPORTS = ROOT / "ppa" / "reports"


def fingerprint(paths: list[Path]) -> str:
    """The same on Windows and Linux, whatever the line endings."""
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode() + b"\0" + path.read_bytes().replace(b"\r", b"") + b"\0")
    return digest.hexdigest()


def inputs(version: str) -> list[Path]:
    return [*sources_of(version), ROOT / "fibonacci.mem"]


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout.strip()


def run(version: str) -> None:
    paths = inputs(version)
    if git("status", "--porcelain", "--", *map(str, paths), str(ROOT / "ppa" / "ppa.tcl")):
        raise SystemExit(f"{version}: commit the RTL and ppa.tcl first")
    commit = git("rev-parse", "--short=10", "HEAD")
    work = ROOT / "ppa" / "build" / version / "out"
    shutil.rmtree(work.parent, ignore_errors=True)
    work.mkdir(parents=True)
    source = work.parent / "src"             # apart from out: see ppa.tcl
    source.mkdir()
    for path in paths:
        shutil.copy(path, source)
    environment = {k: v for k, v in os.environ.items()
                   if k.lower() != "nodefaultcurrentdirectoryinexepath"}   # see CLAUDE.md
    done = subprocess.run([VIVADO, "-mode", "batch", "-nojournal", "-log", "vivado.log",
                           "-source", str(ROOT / "ppa" / "ppa.tcl"),
                           "-tclargs", *(p.name for p in paths)],
                          cwd=work, env=environment, capture_output=True, text=True)
    log = (work / "vivado.log").read_text(encoding="utf-8", errors="replace")
    if done.returncode or "PPA DONE" not in log:
        raise SystemExit(f"{version}: Vivado failed\n{done.stdout[-3000:]}")

    rows = list(csv.DictReader((work / "sweep.csv").open()))
    best = min((r for r in rows if r["met"] == "1"), key=lambda r: float(r["period_ns"]))
    about = {
        "version": version,
        "commit": commit,
        "tool": re.search(r"Vivado v\S+", log)[0],
        "part": "xc7z020clg484-1",
        "mode": "out of context, routed; default synth, opt, place and route",
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_sha256": fingerprint(paths),
        "script_sha256": fingerprint([ROOT / "ppa" / "ppa.tcl"]),
        "critical_warnings": len(re.findall(r"^CRITICAL WARNING", log, re.M)),
        "latches": len(re.findall(r"inferring latch", log)),
    }
    target = REPORTS / version
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    stamp = "".join(f"# {k}: {about[k]}\n" for k in ("version", "commit", "tool", "part", "mode", "date"))
    for name, period in (("same_clock", "10.0"), ("fastest", best["period_ns"])):
        for kind in ("timing", "utilization"):
            text = (work / f"{period}_{kind}.rpt").read_text(encoding="utf-8")
            (target / f"{name}_{kind}.rpt").write_text(stamp + text, encoding="utf-8", newline="\n")
    shutil.copy(work / "sweep.csv", target)
    (target / "about.json").write_text(json.dumps(about, indent=2) + "\n", encoding="utf-8",
                                       newline="\n")
    print(f"{version}: fastest clock that met timing {best['period_ns']} ns", flush=True)


if __name__ == "__main__":
    for chosen in sys.argv[1:] or VERSIONS:
        run(chosen)
