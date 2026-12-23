"""Proves the checks in cpu_checks.sv. Prints JSON with --json.

    sudo apt install cvc5
    pip install yowasp-yosys z3-solver
    python formal/run_formal.py [--variant combined]

The pipeline has its own checks (pipeline_checks.sv). They are proved in several runs at
the same time, because one run with everything takes far too long. z3 is needed there.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from prepare import ROOT, prepare, prepare_pipeline

TASKS = {
    "prove": "Every instruction matches the instruction set, for any program and any length",
    "memory": "RAM returns the last value written, for any length of time",
    "cover": "Every kind of check is reachable",
}

# Which properties are proved together, and by which solver. Only speed depends on this.
PIPELINE_RUNS = (
    ("cvc5", "L_WB_KIND L_MEM_KIND L_EX_KIND L_EX_ARITH L_STOPPED L_DONE"),
    ("cvc5", "L_START L_WAIT L_ONE_MEM L_ONE_EX A_NO_HANG"),
    ("cvc5", "A_REGISTERS A_NOT_AFTER_HALT A_RIGHT_INSTRUCTION A_STORE A_STORED A_DURATION"),
    ("cvc5", "L_GAP_WB L_GAP_MEM"),
    ("z3", "L_ONE_ID A_MEMORY A_FLAGS"),
    ("z3", "L_ID L_IF"),
    ("z3", "L_GAP_EX"),
    ("z3", "L_WB"),
    ("z3", "L_MEM"),
    ("z3", "L_EX"),
    ("z3", "L_FLAGS"),
)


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


def properties() -> dict[str, int]:
    """The properties of the pipeline and their bit numbers, from pipeline_checks.sv."""
    text = (ROOT / "rtl_variants" / "pipeline" / "pipeline_checks.sv").read_text(encoding="utf-8")
    return {name: int(bit) for name, bit in re.findall(r"\b([AL]_\w+) = (\d+)\b", text)}


def run_pipeline(sources: list[Path] | None = None, only: set[str] | None = None) -> list[dict]:
    """Prove every property of the pipeline, or only the runs that include the given ones."""
    sby = command()
    if shutil.which("z3") is None:
        raise RuntimeError("z3 was not found. Install it with: pip install z3-solver")
    bits = properties()
    if sorted(" ".join(names for _, names in PIPELINE_RUNS).split()) != sorted(bits):
        raise RuntimeError("PIPELINE_RUNS does not list every property exactly once")

    def one(job: tuple[str, str, list[str]]) -> dict:
        solver, task, names = job
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            prepare_pipeline(work, sum(1 << bits[n] for n in names), solver, sources)
            done = subprocess.run([*sby, "-f", "pipeline.sby", task], cwd=work, timeout=1800,
                                  capture_output=True, text=True)
        log = done.stdout + done.stderr
        status = re.search(r"DONE \((\w+)", log)
        passed = done.returncode == 0 and status is not None and status[1] == "PASS"
        return {"task": task, "passed": passed, "failed": [] if passed else names,
                "log": "" if passed else log[-3000:]}

    jobs = [(solver, "prove", names.split()) for solver, names in PIPELINE_RUNS
            if only is None or only & set(names.split())]
    if only is None:
        jobs.append(("cvc5", "cover", []))
    began = time.monotonic()
    # The first start of YoWASP compiles Yosys into a shared file, without a lock. Do that
    # once before starting several at the same time.
    if shutil.which("yowasp-yosys"):
        subprocess.run(["yowasp-yosys", "-V"], capture_output=True)
    # Three at most: each solver can need a gigabyte or more
    with ThreadPoolExecutor(min(3, os.cpu_count() or 1)) as pool:
        parts = list(pool.map(one, jobs))
    seconds = round(time.monotonic() - began, 1)
    meanings = {"prove": f"Every instruction matches the instruction set, for any program and any "
                         f"length ({len(bits)} properties)",
                "cover": "Each kind of hazard can really happen"}
    return [{"task": task, "meaning": meaning, "passed": all(p["passed"] for p in mine),
             "failed": [n for p in mine for n in p["failed"]], "seconds": seconds,
             "log": "".join(p["log"] for p in mine)}
            for task, meaning in meanings.items()
            if (mine := [p for p in parts if p["task"] == task])]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--variant", default="baseline", help="a folder in rtl_variants")
    args = parser.parse_args()
    results = run_pipeline() if args.variant == "pipeline" else run(variant=args.variant)
    if args.json:
        print(json.dumps(results))
    else:
        for r in results:
            print(f"{'PASS' if r['passed'] else 'FAILED':6} {r['task']:7} {r['seconds']:6.1f} s  "
                  f"{r['meaning']} {' '.join(r['failed'])}\n{r['log']}", end="")
            print()
    raise SystemExit(not all(r["passed"] for r in results))
