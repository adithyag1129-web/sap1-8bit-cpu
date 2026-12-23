"""One verification run: random programs against a reference model, functional coverage,
the original testbenches and the formal proofs. Every number comes from that run."""
from __future__ import annotations

import json
import random
import shutil
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from . import pipeline, testbenches
from .assembler import assemble
from .isa import BY_OPCODE
from .reference_model import Model
from .simulator import ROOT, CpuState, Simulator, SimulatorError
from .variants import VARIANTS

# Situations random programs rarely reach
DIRECTED = (
    "LDA 15\nADD 15\nHLT\n.org 15\n.byte 128",                    # carry and zero
    "LDI 0\nADD 15\nHLT",                                         # zero without carry
    "LDI 7\nSUB 15\nHLT\n.org 15\n.byte 7",                       # SUB to zero
    "LDI 1\nSUB 15\nHLT\n.org 15\n.byte 2",                       # borrow
    ".org 15\nNOP",                                               # PC wraps from 15 to 0
)


class Coverage:
    """Functional coverage, sampled from RTL signals."""

    def __init__(self, variant: str = "baseline") -> None:
        names = {o: BY_OPCODE[o].name if o in BY_OPCODE else f"unused {o:X}" for o in range(16)}
        self._names = names
        self.groups: dict[str, dict[str, int]] = {
            "Opcodes run": dict.fromkeys(names.values(), 0),
            "Control states": dict.fromkeys(VARIANTS[variant].states, 0),
            # SUB cannot give zero with a borrow, so that case is left out
            "ADD and SUB flags": dict.fromkeys(
                [f"ADD carry {c} zero {z}" for c in (0, 1) for z in (0, 1)]
                + ["SUB carry 0 zero 0", "SUB carry 1 zero 0", "SUB carry 1 zero 1"], 0),
            "Conditional jumps": dict.fromkeys(
                ["JC taken", "JC not taken", "JZ taken", "JZ not taken"], 0),
            "RAM addresses written": {f"address {a}": 0 for a in range(16)},
            "RAM addresses read as data": {f"address {a}": 0 for a in range(16)},
            "Program counter": {"wraps from 15 to 0": 0},
        }

    def _hit(self, group: str, name: str) -> None:
        if name in self.groups[group]:
            self.groups[group][name] += 1

    def sample(self, s: CpuState) -> None:
        name = self._names[s.ir >> 4]
        self._hit("Control states", s.state)
        if s.state == "EXEC1":
            self._hit("Opcodes run", name)
            if name in ("JC", "JZ"):
                taken = "pc_load" in s.control
                self._hit("Conditional jumps", f"{name} {'taken' if taken else 'not taken'}")
        if s.bus_source == "ALU":                 # the cycle that finishes ADD or SUB
            self._hit("ADD and SUB flags", f"{name} carry {s.alu_carry:d} zero {s.alu_zero:d}")
        if "ram_we" in s.control:
            self._hit("RAM addresses written", f"address {s.mar}")
        if s.state == "EXEC2" and s.bus_source in ("RAM", "ALU"):
            self._hit("RAM addresses read as data", f"address {s.mar}")
        if "pc_inc" in s.control and s.pc == 15:
            self._hit("Program counter", "wraps from 15 to 0")

    def report(self) -> list[dict]:
        return [{"name": name, "covered": sum(map(bool, bins.values())), "total": len(bins),
                 "bins": bins} for name, bins in self.groups.items()]


def compare(sim: Simulator, image: list[int], limit: int, checks: Counter,
            coverage: Coverage, variant: str = "baseline") -> dict | None:
    """Run one program on both. Returns the first mismatch, or None."""
    sim.load(image)
    model = Model(list(image), timing=VARIANTS[variant].cycles)
    for number in range(1, limit + 1):
        address, before = model.pc, sim.state.cycle
        cycles = model.step()
        try:
            state = sim.step_instruction()
        except SimulatorError as failure:
            return {"image": image, "instruction": number, "address": address,
                    "what": "an RTL assertion", "expected": "to hold", "got": str(failure)}
        for past in list(sim.history)[-(state.cycle - before) - 1:-1]:
            coverage.sample(past)
            wanted = (past.a - past.b if "sub" in past.control else past.a + past.b) & 0xFF
            checks["ALU"] += 1
            if past.alu_result != wanted:
                return {"image": image, "instruction": number, "address": address,
                        "what": "ALU result", "expected": wanted, "got": past.alu_result}
        for group, what, expected, got in (
            ("Registers", "A register", model.a, state.a),
            ("Registers", "program counter", model.pc, state.pc),
            ("Registers", "output register", model.out, state.out),
            ("Flags", "carry flag", model.carry, state.carry),
            ("Flags", "zero flag", model.zero, state.zero),
            ("Memory", "RAM contents", model.ram, list(state.ram)),
            ("Timing", "cycles used", cycles, state.cycle - before),
            ("Halting", "halted", model.halted, state.halted),
        ):
            checks[group] += 1
            if expected != got:
                return {"image": image, "instruction": number, "address": address,
                        "what": what, "expected": expected, "got": got}
        if model.halted:
            coverage.sample(state)
            return None
    return None


def simulate(programs: int, seed: int, progress: Callable[[str], None] = lambda _: None,
             variant: str = "baseline") -> dict:
    rng, checks, coverage = random.Random(seed), Counter(), Coverage(variant)
    images = [assemble(source).image for source in DIRECTED]
    images += [[rng.randrange(256) for _ in range(16)] for _ in range(programs)]
    failures: list[dict] = []
    compared = 0
    sim = Simulator(variant=variant)
    try:
        for done, image in enumerate(images):
            if done % 50 == 0:
                progress(f"Comparing programs with the model: {done} of {len(images)}")
            mismatch = compare(sim, image, 60, checks, coverage, variant)
            compared += 1
            if mismatch:
                failures.append(mismatch)
                sim.close()
                if len(failures) == 20:
                    break
                sim = Simulator(variant=variant)
    finally:
        sim.close()
    directed = min(compared, len(DIRECTED))
    return {"directed": directed, "random": compared - directed, "requested": programs,
            "stopped_early": compared < len(images), "seed": seed, "checks": dict(checks),
            "failures": failures, "coverage": coverage.report()}


def verify(programs: int = 500, seed: int = 1, formal: bool = True, benches: bool = True,
           progress: Callable[[str], None] = lambda _: None, variant: str = "baseline") -> dict:
    began = time.monotonic()
    report: dict = {"started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "commit": commit(), "variant": variant,
                    "simulation": (pipeline.simulate(programs, seed, progress)
                                   if variant == pipeline.NAME
                                   else simulate(programs, seed, progress, variant)),
                    "testbenches": [], "formal": [], "formal_error": None}
    names = {"baseline": testbenches.TESTS, pipeline.NAME: (pipeline.NAME,)}.get(variant, ())
    for name in names if benches else ():
        progress(f"Testbench: {name}")
        passed, text = testbenches.run(name)
        report["testbenches"].append({"name": name, "passed": passed, "text": text})
    if formal:
        progress("Formal proofs")
        done = subprocess.run([sys.executable, str(ROOT / "formal" / "run_formal.py"), "--json",
                               "--variant", variant],
                              capture_output=True, text=True)
        try:
            report["formal"] = json.loads(done.stdout)
        except json.JSONDecodeError:
            report["formal_error"] = (done.stderr.strip().splitlines() or ["no output"])[-1]
    report["passed"] = (not report["simulation"]["failures"] and not report["formal_error"]
                        and all(t["passed"] for t in report["testbenches"] + report["formal"]))
    report["seconds"] = round(time.monotonic() - began, 1)
    return report


def commit() -> str:
    """The commit that was tested, marked if the RTL had uncommitted changes."""
    if shutil.which("git") is None:
        return "unknown"
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    changed = git("status", "--porcelain", "--", "*.sv")
    return (git("rev-parse", "--short", "HEAD") or "unknown") + (" with changes" if changed else "")


def summary(report: dict) -> str:
    sim = report["simulation"]
    rows = [f"version: {report['variant']}",
            f"{sum(sim['checks'].values()):,} checks on {sim['directed'] + sim['random']} programs, "
            f"{len(sim['failures'])} failures"]
    if "excluded" in sim:
        rows.append(f"{sim['excluded']} more programs were left out: they run bytes they stored, "
                    "which needs one shared memory")
    rows += [f"  program {bytes(f['image']).hex()} instruction {f['instruction']}: {f['what']} "
             f"should be {f['expected']}, was {f['got']}" for f in sim["failures"]]
    rows += [f"coverage {g['covered']:3}/{g['total']:<3} {g['name']}" for g in sim["coverage"]]
    rows += [f"testbench {t['name']:16} {t['text']}" for t in report["testbenches"]]
    for f in report["formal"]:
        rows.append(f"formal {f['task']:7} {'PASS' if f['passed'] else 'FAILED'}  {f['meaning']}")
        if not f["passed"]:
            rows.append(f"  not proved: {' '.join(f['failed'])}\n{f['log']}")
    if report["formal_error"]:
        rows.append(f"formal not run: {report['formal_error']}")
    rows.append(f"{'PASS' if report['passed'] else 'FAILED'} in {report['seconds']} s "
                f"(commit {report['commit']})")
    return "\n".join(rows)
