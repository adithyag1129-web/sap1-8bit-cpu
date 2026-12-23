"""Runs the real cpu.sv, compiled by Verilator, in a separate process.

There is no CPU model in this file. Every value comes from the RTL.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .isa import MEMORY_SIZE
from .variants import VARIANTS

ROOT = Path(__file__).resolve().parents[2]
SIM = ROOT / "studio" / "sim"
BUILD = ROOT / "studio" / "build" / "cpu"
RTL = [ROOT / name for name in (
    "sap1_pkg.sv", "alu.sv", "register.sv", "program_counter.sv", "ram.sv",
    "bus.sv", "control_unit.sv", "cpu.sv")]

CHECKS = [ROOT / "formal" / "cpu_checks.sv", ROOT / "formal" / "cpu_checks_bind.sv"]

STATES = ("FETCH1", "FETCH2", "EXEC1", "EXEC2", "EXEC3", "HALT")
BUS_SOURCES = ("NONE", "PC", "RAM", "IR", "A", "ALU")
CONTROL_SIGNALS = ("mar_load", "ir_load", "pc_inc", "pc_load", "a_load", "b_load",
                   "out_load", "ram_we", "sub")


class SimulatorError(Exception):
    pass


@dataclass(frozen=True)
class CpuState:
    """One clock cycle, sampled before its rising edge.

    Registers hold their current values. Control signals, bus and ALU show what the
    next edge will do.
    """
    cycle: int
    state: str
    pc: int
    mar: int
    ir: int
    a: int
    b: int
    out: int
    carry: bool
    zero: bool
    halted: bool
    bus: int
    bus_source: str
    alu_result: int
    alu_carry: bool
    alu_zero: bool
    control: tuple[str, ...]      # names of the active control signals
    ram: tuple[int, ...]

    @property
    def at_instruction_start(self) -> bool:
        return self.state == "FETCH1"


def files(variant: str = "baseline") -> tuple[list[Path], list[Path]]:
    """RTL and checks of one version: files in its folder replace the baseline files."""
    if variant not in VARIANTS:
        raise SimulatorError(f"no version called {variant}")
    if variant == "baseline":
        return RTL, CHECKS
    own = ROOT / "rtl_variants" / variant
    return ([own / p.name if (own / p.name).exists() else p for p in RTL],
            [CHECKS[0], own / CHECKS[1].name])


def build(force: bool = False, variant: str = "baseline") -> Path:
    """Compile the RTL if it, or the harness, changed since the last build."""
    rtl, checks = files(variant)
    folder = BUILD if variant == "baseline" else BUILD.with_name(f"cpu_{variant}")
    binary = folder / ("Vcpu.exe" if os.name == "nt" else "Vcpu")
    sources = [*rtl, *checks, SIM / "harness.cpp", SIM / "public.vlt"]
    if not force and binary.exists():
        built = binary.stat().st_mtime
        if all(s.stat().st_mtime <= built for s in sources):
            return binary
    verilator = shutil.which("verilator")
    if verilator is None:
        raise SimulatorError("Verilator was not found. See studio/README.md.")
    folder.mkdir(parents=True, exist_ok=True)
    options = ["-CFLAGS", "-DSAP1_NO_B"] if VARIANTS[variant].no_b else []
    result = subprocess.run(
        [verilator, "--cc", "--exe", "--build", "--trace", "--assert", "-Wall", "-O3",
         "--Mdir", str(folder), "--top-module", "cpu", "-GINIT_FILE=\"\"",
         str(SIM / "public.vlt"), *map(str, [*rtl, *checks]), str(SIM / "harness.cpp"), *options],
        capture_output=True, text=True, cwd=ROOT)
    if result.returncode:
        raise SimulatorError(f"Verilator build failed:\n{result.stderr or result.stdout}")
    os.utime(binary)              # make may leave an up-to-date binary untouched
    return binary


class Simulator:
    """One CPU. Use it as a context manager so its process always ends."""

    def __init__(self, image: list[int] | None = None, history: int = 10_000,
                 timeout: float = 30.0, variant: str = "baseline"):
        self._timeout = timeout
        self._errors = tempfile.TemporaryFile()
        self._process = subprocess.Popen(
            [str(build(variant=variant))], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self._errors, text=True, encoding="utf-8")
        self.history: deque[CpuState] = deque(maxlen=history)
        try:
            self.load([0] * MEMORY_SIZE if image is None else image)
        except BaseException:
            self.close()
            raise

    # ---- control ----
    def load(self, image: list[int]) -> CpuState:
        """Write all of RAM and reset the CPU."""
        if len(image) != MEMORY_SIZE or not all(0 <= b <= 255 for b in image):
            raise ValueError(f"a program is exactly {MEMORY_SIZE} bytes")
        return self._restart(f"load {bytes(image).hex()}")

    def reset(self) -> CpuState:
        """Reset the CPU. RAM keeps its contents, as in the hardware."""
        return self._restart("reset")

    def step(self, cycles: int = 1) -> CpuState:
        for raw in self._ask(f"step {cycles}")["states"]:
            self.history.append(_decode(raw))
        return self.history[-1]

    def step_instruction(self) -> CpuState:
        """Run to the start of the next instruction, or to HALT."""
        state = self.step()
        while not (state.at_instruction_start or state.halted):
            state = self.step()
        return state

    def run(self, max_cycles: int = 10_000, breakpoints: set[int] = frozenset()) -> CpuState:
        """Run until HLT, a breakpoint or the limit. A breakpoint stops before the
        instruction at that address; the one at the starting point is skipped."""
        state = self.state
        for _ in range(max_cycles):
            if state.halted:
                break
            state = self.step()
            if state.at_instruction_start and state.pc in breakpoints:
                break
        return state

    def poke(self, address: int, value: int) -> CpuState:
        """Change one RAM byte."""
        state = _decode(self._ask(f"poke {address} {value}"))
        self.history[-1] = state
        return state

    @property
    def state(self) -> CpuState:
        return self.history[-1]

    # ---- waveforms ----
    def start_waveform(self, path: str | Path) -> None:
        if "\n" in str(path):
            raise ValueError("invalid file name")
        self._ask(f"wave {Path(path).absolute()}")

    def stop_waveform(self) -> None:
        self._ask("wave")

    # ---- process ----
    def _restart(self, command: str) -> CpuState:
        state = _decode(self._ask(command))
        self.history.clear()
        self.history.append(state)
        return state

    def _ask(self, command: str) -> dict:
        timer = threading.Timer(self._timeout, self._process.kill)
        timer.start()
        try:
            self._process.stdin.write(command + "\n")
            self._process.stdin.flush()
            line = self._process.stdout.readline()
        except (OSError, ValueError) as failure:
            raise SimulatorError("the simulator is not running") from failure
        finally:
            timer.cancel()
        if not line:
            self._process.wait()
            self._errors.seek(0)
            detail = self._errors.read().decode(errors="replace").strip()
            raise SimulatorError("the simulator stopped unexpectedly"
                                 + (f": {detail[-500:]}" if detail else ""))
        try:
            reply = json.loads(line)
        except json.JSONDecodeError as failure:      # Verilator printed over the reply
            self.close()
            found = re.search(r"%Error:.*", line)
            raise SimulatorError(f"the simulator stopped: {found[0] if found else line[:300]}"
                                 ) from failure
        if "error" in reply:
            raise SimulatorError(reply["error"])
        return reply

    def close(self) -> None:
        if self._process.poll() is None:
            try:
                self._process.communicate("quit\n", timeout=5)
            except (subprocess.TimeoutExpired, OSError):
                self._process.kill()
                self._process.wait()
        for stream in (self._process.stdin, self._process.stdout, self._errors):
            if not stream.closed:
                try:
                    stream.close()
                except OSError:
                    pass

    def __enter__(self) -> Simulator:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _decode(raw: dict) -> CpuState:
    return CpuState(
        cycle=raw["cycle"], state=STATES[raw["state"]], pc=raw["pc"], mar=raw["mar"],
        ir=raw["ir"], a=raw["a"], b=raw["b"], out=raw["out"], carry=bool(raw["carry"]),
        zero=bool(raw["zero"]), halted=bool(raw["halted"]), bus=raw["bus"],
        bus_source=BUS_SOURCES[raw["bus_sel"]], alu_result=raw["alu_result"],
        alu_carry=bool(raw["alu_carry"]), alu_zero=bool(raw["alu_zero"]),
        control=tuple(name for name in CONTROL_SIGNALS if raw[name]),
        ram=tuple(raw["ram"]))
