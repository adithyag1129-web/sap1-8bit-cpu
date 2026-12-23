"""Runs the original SystemVerilog testbenches in Verilator, without Vivado.

    python -m sap1studio.testbenches            all of them
    python -m sap1studio.testbenches alu cpu    only these
"""
import re
import shutil
import subprocess
import sys

from . import pipeline
from .simulator import ROOT, RTL, SIM

TESTS = ("alu", "register", "program_counter", "ram", "bus", "control_unit", "cpu", "fpga_top")


def run(name: str) -> tuple[bool, str]:
    folder = ROOT / "studio" / "build" / f"tb_{name}"
    folder.mkdir(parents=True, exist_ok=True)
    extra, rtl, bench = [], RTL, ROOT / f"tb_{name}.sv"
    if name == pipeline.NAME:
        rtl, bench = [*pipeline.RTL, *pipeline.CHECKS], pipeline.FOLDER / "tb_pipeline.sv"
        extra = ["--assert"]
    if name == "fpga_top":
        # Verilator 5.020 has no 64-bit $urandom_range. The testbench only asks for
        # values below 200, so the 32-bit function gives correct results.
        extra = [ROOT / "fpga_top.sv", SIM / "bufgce_model.sv",
                 "-CFLAGS", "-DVL_URANDOM_RANGE_Q=VL_URANDOM_RANGE_I"]
    build = subprocess.run(
        ["verilator", "--binary", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style",
         "--Mdir", str(folder), "--top-module", f"tb_{name}",
         *map(str, [*rtl, *extra, bench])],
        capture_output=True, text=True, cwd=ROOT)
    if build.returncode:
        return False, "build failed:\n" + build.stderr
    try:
        result = subprocess.run([str(folder / f"Vtb_{name}")], capture_output=True,
                                text=True, cwd=ROOT, timeout=300)
    except subprocess.TimeoutExpired:
        return False, "timed out"
    verdict = re.findall(r"^(?:PASS|FAILED).*$", result.stdout, re.M)
    ok = result.returncode == 0 and len(verdict) == 1 and verdict[0].startswith("PASS")
    return ok, verdict[0] if verdict else "no PASS or FAILED line\n" + result.stdout[-2000:]


def main() -> int:
    names = sys.argv[1:] or TESTS
    unknown = set(names) - {*TESTS, pipeline.NAME}
    if unknown:
        print(f"unknown testbench: {', '.join(sorted(unknown))}")
        return 2
    if shutil.which("verilator") is None:
        print("Verilator was not found. See studio/README.md.")
        return 2
    failures = 0
    for name in names:
        ok, text = run(name)
        failures += not ok
        print(f"{name:16} {text}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
