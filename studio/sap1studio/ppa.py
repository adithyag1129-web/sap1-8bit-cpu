"""Reads the saved Vivado reports in ppa/reports. It never runs Vivado and never
estimates: a number that is not in a report is an error, not a guess."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from . import pipeline
from .simulator import ROOT, Simulator, SimulatorError
from .variants import VARIANTS

REPORTS = ROOT / "ppa" / "reports"
# id: (title, what changed, number of 16 x 8 memories)
VERSIONS = {**{name: (v.title, v.change, 1) for name, v in VARIANTS.items()},
            pipeline.NAME: (pipeline.TITLE, pipeline.CHANGE, 2)}


class ReportError(Exception):
    pass


def _find(pattern: str, text: str, what: str, name: str) -> float:
    found = re.search(pattern, text, re.S)
    if found is None:
        raise ReportError(f"{name}: no {what} in the report")
    return float(found[1])


def _point(folder: Path, name: str) -> dict:
    """One routed design: its clock, slack and size, from the two Vivado reports."""
    timing = (folder / f"{name}_timing.rpt").read_text(encoding="utf-8")
    usage = (folder / f"{name}_utilization.rpt").read_text(encoding="utf-8")
    where = f"{folder.name}/{name}"
    period = _find(r"\nclk\s+\{[^}]*\}\s+([\d.]+)\s", timing, "clock period", where)
    # Setup slack, then hold slack, then pulse width, from the design summary line
    summary = re.search(r"WNS\(ns\).*?\n[ -]+\n\s*(\S+)(?:\s+\S+){3}\s+(\S+)(?:\s+\S+){3}\s+(\S+)",
                        timing, re.S)
    if summary is None:
        raise ReportError(f"{where}: no timing summary in the report")
    setup, hold, pulse = map(float, summary.groups())
    return {
        "period_ns": period, "mhz": round(1000 / period, 1), "setup_slack_ns": setup,
        "hold_slack_ns": hold, "met": setup >= 0 and hold >= 0 and pulse >= 0,
        "luts": int(_find(r"\|\s*(?:Slice|CLB) LUTs\*?\s*\|\s*(\d+)", usage, "LUT count", where)),
        "memory_luts": int(_find(r"\|\s*LUT as Memory\s*\|\s*(\d+)", usage, "RAM LUT count", where)),
        "flip_flops": int(_find(r"\|\s*Register as Flip Flop\s*\|\s*(\d+)", usage,
                                "flip-flop count", where)),
        "latches": int(_find(r"\|\s*Register as Latch\s*\|\s*(\d+)", usage, "latch count", where)),
    }


def load(folder: Path) -> dict:
    """Everything known about one version, or ReportError."""
    try:
        about = json.loads((folder / "about.json").read_text(encoding="utf-8"))
        cycles = json.loads((folder / "fibonacci.json").read_text(encoding="utf-8"))
        with (folder / "sweep.csv").open(encoding="utf-8") as file:
            sweep = [{"period_ns": float(r["period_ns"]), "setup_slack_ns": float(r["wns_ns"]),
                      "met": r["met"] == "1"} for r in csv.DictReader(file)]
        fastest = _point(folder, "fastest")
        same_clock = _point(folder, "same_clock")
    except (OSError, KeyError, ValueError) as failure:
        raise ReportError(f"{folder.name}: {failure}") from failure
    if not fastest["met"]:
        raise ReportError(f"{folder.name}: the 'fastest' report does not meet timing")
    if fastest["period_ns"] != min(s["period_ns"] for s in sweep if s["met"]):
        raise ReportError(f"{folder.name}: the 'fastest' report is not the fastest in sweep.csv")
    return {
        "about": about, "same_clock": same_clock, "fastest": fastest,
        "sweep": sorted(sweep, key=lambda s: -s["period_ns"]),
        "fibonacci": {**cycles, "ns": round(cycles["cycles"] * fastest["period_ns"], 1),
                      "cpi": round(cycles["cycles"] / cycles["instructions"], 2)},
    }


def report(folder: Path = REPORTS) -> list[dict]:
    """All versions that have reports, baseline first."""
    return [{"id": name, "title": title, "change": change, "memories": memories,
             **load(folder / name)}
            for name, (title, change, memories) in VERSIONS.items() if (folder / name).is_dir()]


def measure(name: str, image: list[int],
            limit: int = 10_000) -> tuple[int, int, list[int]] | None:
    """Clock cycles, instructions and OUT values of a program, from the RTL. None if it does
    not halt within the limit."""
    if name == pipeline.NAME:
        result = pipeline.run([image], limit)[0]
        if "error" in result:
            raise SimulatorError(result["error"])
        if not result["halted"]:
            return None
        retired = result["retired"]
        return result["cycles"], len(retired), [i["out"] for i in retired if i["ir"] >> 4 == 0xE]
    with Simulator(image, history=limit + 1, variant=name) as sim:
        state = sim.run(limit)
        if not state.halted:
            return None
        return (state.cycle, sum(s.at_instruction_start for s in sim.history),
                [s.bus for s in sim.history if "out_load" in s.control])


def record_cycles(folder: Path = REPORTS) -> None:
    """Measure the Fibonacci program on each version's RTL in Verilator and save it."""
    from .assembler import assemble
    from .verify import commit
    source = (ROOT / "studio" / "programs" / "fibonacci.asm").read_text(encoding="utf-8")
    for name in VERSIONS:
        if not (folder / name).is_dir():
            continue
        result = measure(name, assemble(source).image)
        if result is None:
            raise ReportError(f"{name}: the Fibonacci program did not halt")
        cycles, instructions, outputs = result
        (folder / name / "fibonacci.json").write_text(json.dumps({
            "tool": "Verilator", "commit": commit(), "cycles": cycles,
            "instructions": instructions, "outputs": outputs}, indent=2) + "\n",
            encoding="utf-8", newline="\n")
        print(f"{name}: {cycles} cycles, {instructions} instructions")
