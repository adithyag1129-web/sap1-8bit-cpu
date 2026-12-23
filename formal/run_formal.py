"""Proves the checks in cpu_checks.sv. Prints JSON with --json.

    sudo apt install cvc5
    pip install yowasp-yosys
    python formal/run_formal.py [--variant combined]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from prepare import ROOT, prepare

TASKS = {
    "prove": "Every instruction matches the instruction set, for any program and any length",
    "memory": "RAM returns the last value written, for any length of time",
    "cover": "Every kind of check is reachable",
}


def command() -> list[str]:
    """SymbiYosys, tied to the Yosys it came with: mixing versions breaks it."""
    if shutil.which("cvc5") is None:
        raise RuntimeError("cvc5 was not found. Install it with: sudo apt install cvc5")
    if shutil.which("yowasp-sby"):
        return ["yowasp-sby", "--yosys", "yowasp-yosys", "--smtbmc", "yowasp-yosys-smtbmc"]
    if shutil.which("sby"):
        return ["sby"]
    raise RuntimeError("SymbiYosys was not found. Install it with: pip install yowasp-yosys")


def run(sources: list[Path] | None = None, variant: str = "baseline") -> list[dict]:
    sby = command()
    results = []
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        prepare(work, sources, checks=True, variant=variant)
        shutil.copy(ROOT / "formal" / "cpu.sby", work)
        for task, meaning in TASKS.items():
            began = time.monotonic()
            done = subprocess.run([*sby, "-f", "cpu.sby", task], cwd=work, timeout=1800,
                                  capture_output=True, text=True)
            log = done.stdout + done.stderr
            status = re.search(r"DONE \((\w+)", log)
            passed = done.returncode == 0 and status is not None and status[1] == "PASS"
            failed = sorted(set(re.findall(r"(?:Assert failed|Unreached cover).*?\b([ac]_\w+)", log)))
            results.append({"task": task, "meaning": meaning, "passed": passed,
                            "failed": failed, "seconds": round(time.monotonic() - began, 1),
                            "log": "" if passed else log[-3000:]})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--variant", default="baseline", help="a folder in rtl_variants")
    args = parser.parse_args()
    results = run(variant=args.variant)
    if args.json:
        print(json.dumps(results))
    else:
        for r in results:
            print(f"{'PASS' if r['passed'] else 'FAILED':6} {r['task']:7} {r['seconds']:6.1f} s  "
                  f"{r['meaning']} {' '.join(r['failed'])}\n{r['log']}", end="")
            print()
    raise SystemExit(not all(r["passed"] for r in results))
