"""Runs programs on the pipelined CPU in rtl_variants/pipeline and checks it.

The pipeline has several instructions in flight, so it does not fit the clock-by-clock
simulator of the other versions. This one runs a whole program and returns every
instruction as it finished. All of that comes from the Verilated RTL.
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from .assembler import assemble
from .isa import BY_OPCODE
from .reference_model import Model
from .simulator import ROOT, SIM, SimulatorError

NAME = "pipeline"
TITLE = "5-stage pipeline"
CHANGE = "Up to five instructions at once, with separate program and data memories"
FOLDER = ROOT / "rtl_variants" / NAME
RTL = [ROOT / "sap1_pkg.sv", ROOT / "alu.sv", FOLDER / "instruction_memory.sv",
       FOLDER / "data_memory.sv", FOLDER / "cpu.sv"]
CHECKS = [FOLDER / "pipeline_checks.sv", FOLDER / "pipeline_checks_bind.sv"]
BUILD = ROOT / "studio" / "build" / "cpu_pipeline"
HAZARDS = ("stall", "flush", "A from MEM", "A from WB", "RAM from EX", "RAM from MEM")
LIMIT = 150                  # clock cycles per random program; many never halt

# Situations random programs rarely reach
DIRECTED = (
    "LDA 15\nADD 15\nJC 4\nHLT\nJZ 6\nHLT\nOUT\nHLT\n.org 15\n.byte 128",  # both flags, both jumps
    "LDI 7\nSUB 15\nJZ 4\nHLT\nOUT\nHLT\n.org 15\n.byte 7",               # SUB to zero
    "LDI 1\nSUB 15\nJC 0\nHLT\n.org 15\n.byte 2",                         # borrow, no jump
    "LDI 9\nSTA 14\nADD 14\nOUT\nHLT",                                    # RAM from EX
    "LDI 9\nSTA 14\nLDI 1\nADD 14\nOUT\nHLT",                             # RAM from MEM
    ".org 15\nNOP",                                                       # PC wraps
)


def build(force: bool = False) -> Path:
    """Compile the RTL if it, or the harness, changed since the last build."""
    binary = BUILD / ("Vcpu.exe" if os.name == "nt" else "Vcpu")
    harness, config = SIM / "pipeline_harness.cpp", SIM / "pipeline.vlt"
    sources = [*RTL, *CHECKS, harness, config]
    if not force and binary.exists():
        built = binary.stat().st_mtime
        if all(s.stat().st_mtime <= built for s in sources):
            return binary
    verilator = shutil.which("verilator")
    if verilator is None:
        raise SimulatorError("Verilator was not found. See studio/README.md.")
    BUILD.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [verilator, "--cc", "--exe", "--build", "--assert", "-Wall", "-O3",
         "--Mdir", str(BUILD), "--top-module", "cpu", "-GINIT_FILE=\"\"",
         str(config), *map(str, [*RTL, *CHECKS]), str(harness)],
        capture_output=True, text=True, cwd=ROOT)
    if result.returncode:
        raise SimulatorError(f"Verilator build failed:\n{result.stderr or result.stdout}")
    os.utime(binary)
    return binary


def run(images: list[list[int]], limit: int = LIMIT) -> list[dict]:
    """Run each program from reset until HLT or the limit.

    A program that breaks an RTL assertion ends the simulator. Its entry is
    {"error": text}, and a new simulator runs the rest.
    """
    results: list[dict] = []
    while len(results) < len(images):
        lines = "".join(f"{bytes(i).hex()} {limit}\n" for i in images[len(results):])
        done = subprocess.run([str(build())], input=lines, capture_output=True, text=True,
                              timeout=600)
        for line in done.stdout.splitlines():
            try:
                reply = json.loads(line)
            except json.JSONDecodeError:                 # the assertion printed over it
                break
            if "error" in reply:
                raise SimulatorError(reply["error"])
            results.append(reply)
        if done.returncode:
            found = re.search(r"%Error:.*", done.stdout + done.stderr)
            results.append({"error": found[0] if found else done.stderr[-300:]})
        elif len(results) < len(images):
            raise SimulatorError("the simulator stopped early")
    return results


def runs_what_it_stored(image: list[int], limit: int = LIMIT) -> bool:
    """True if the program executes an address after storing to it.

    The SAP-1 would run the stored byte. The pipeline has separate memories and runs the
    original one, so these programs are not supported and cannot be compared.
    """
    model, stored = Model(list(image)), set()
    for _ in range(limit):
        if model.pc in stored:
            return True
        byte = model.ram[model.pc]
        model.step()
        if byte >> 4 == 0x4:
            stored.add(byte & 15)
        if model.halted:
            return False
    return False


class Coverage:
    def __init__(self) -> None:
        self._names = {o: BY_OPCODE[o].name if o in BY_OPCODE else f"unused {o:X}"
                       for o in range(16)}
        self.groups: dict[str, dict[str, int]] = {
            "Opcodes run": dict.fromkeys(self._names.values(), 0),
            "Hazards handled": dict.fromkeys(HAZARDS, 0),
            "ADD and SUB flags": dict.fromkeys(
                [f"ADD carry {c} zero {z}" for c in (0, 1) for z in (0, 1)]
                + ["SUB carry 0 zero 0", "SUB carry 1 zero 0", "SUB carry 1 zero 1"], 0),
            "Conditional jumps": {f"{jump} {taken}{after}": 0 for jump in ("JC", "JZ")
                                  for taken in ("taken", "not taken")
                                  for after in ("", " right after ADD or SUB")},
            "RAM addresses written": {f"address {a}": 0 for a in range(16)},
            "Program counter": {"wraps from 15 to 0": 0},
        }

    def sample(self, retired: list[dict], events: dict[str, int]) -> None:
        for name, count in events.items():
            self.groups["Hazards handled"][name] += count
        before = None
        for now in retired:
            opcode = now["ir"] >> 4
            name = self._names[opcode]
            self.groups["Opcodes run"][name] += 1
            if name in ("ADD", "SUB"):
                self.groups["ADD and SUB flags"][f"{name} carry {now['carry']} zero {now['zero']}"] += 1
            if name in ("JC", "JZ"):
                taken = "taken" if now["carry" if name == "JC" else "zero"] else "not taken"
                close = " right after ADD or SUB" if before in (0x2, 0x3) else ""
                self.groups["Conditional jumps"][f"{name} {taken}{close}"] += 1
            if now["store"]:
                self.groups["RAM addresses written"][f"address {now['store'][0]}"] += 1
            if now["pc"] == 15 and name not in ("JMP", "JC", "JZ", "HLT"):
                self.groups["Program counter"]["wraps from 15 to 0"] += 1
            before = opcode

    def report(self) -> list[dict]:
        return [{"name": name, "covered": sum(map(bool, bins.values())), "total": len(bins),
                 "bins": bins} for name, bins in self.groups.items()]


def compare(image: list[int], result: dict, checks: Counter) -> dict | None:
    """Check one finished run against the reference model. Returns the first mismatch."""
    def wrong(number: int, address: int, what: str, expected: object, got: object) -> dict:
        return {"image": image, "instruction": number, "address": address, "what": what,
                "expected": expected, "got": got}
    if "error" in result:
        return wrong(0, 0, "an RTL assertion", "to hold", result["error"])
    model = Model(list(image))
    cycle, before = 4, None                      # four cycles fill the pipeline
    for number, now in enumerate(result["retired"], 1):
        address, byte = model.pc, model.ram[model.pc]
        opcode, operand = byte >> 4, byte & 15
        # One cycle each, one more for JC or JZ right behind ADD or SUB
        cycle += 1 + (opcode in (0x7, 0x8) and before in (0x2, 0x3))
        jumped = opcode == 0x6 or (opcode == 0x7 and model.carry) or (opcode == 0x8 and model.zero)
        finished_at = cycle
        cycle += jumped                          # and one more behind a jump that is taken
        before = opcode
        model.step()
        for group, what, expected, got in (
            ("Order", "address", address, now["pc"]),
            ("Order", "instruction", byte, now["ir"]),
            ("Registers", "A register", model.a, now["a"]),
            ("Registers", "output register", model.out, now["out"]),
            ("Flags", "carry flag", int(model.carry), now["carry"]),
            ("Flags", "zero flag", int(model.zero), now["zero"]),
            ("Memory", "store", [operand, model.a] if opcode == 0x4 else None, now["store"]),
            ("Halting", "halted", int(model.halted), now["halted"]),
            ("Timing", "clock cycle", finished_at, now["cycle"]),
        ):
            checks[group] += 1
            if expected != got:
                return wrong(number, address, what, expected, got)
    number = len(result["retired"])
    checks["Halting"] += 1
    if model.halted != bool(result["halted"]):
        return wrong(number, model.pc, "halted at the end", model.halted, result["halted"])
    if model.halted:                             # otherwise a store may still be on its way
        checks["Memory"] += 1
        if model.ram != result["ram"]:
            return wrong(number, model.pc, "RAM contents", model.ram, result["ram"])
    elif cycle < LIMIT - 4:
        return wrong(number, model.pc, "cycles without a finished instruction", 0, LIMIT - cycle)
    return None


def simulate(programs: int, seed: int, progress: Callable[[str], None] = lambda _: None) -> dict:
    """Same report as verify.simulate, plus how many random programs were left out."""
    rng, checks, coverage = random.Random(seed), Counter(), Coverage()
    images = [assemble(source).image for source in DIRECTED]
    excluded = 0
    while len(images) < len(DIRECTED) + programs:
        image = [rng.randrange(256) for _ in range(16)]
        if runs_what_it_stored(image):
            excluded += 1
        else:
            images.append(image)
    progress(f"Comparing {len(images)} programs with the model")
    failures = []
    for image, result in zip(images, run(images)):
        mismatch = compare(image, result, checks)
        if mismatch:
            failures.append(mismatch)
        else:
            coverage.sample(result["retired"], result["events"])
    return {"directed": len(DIRECTED), "random": programs, "requested": programs,
            "stopped_early": False, "excluded": excluded, "seed": seed, "checks": dict(checks),
            "failures": failures[:20], "coverage": coverage.report()}
