"""The versions in rtl_variants: same results as the instruction set, fewer cycles."""
import shutil

import pytest

from sap1studio import simulator
from sap1studio.assembler import assemble
from sap1studio.isa import BY_OPCODE
from sap1studio.simulator import ROOT, Simulator, SimulatorError, files
from sap1studio.variants import VARIANTS
from sap1studio.verify import simulate

OTHERS = [v for v in VARIANTS if v != "baseline"]
needs_verilator = pytest.mark.skipif(shutil.which("verilator") is None,
                                     reason="Verilator is not installed")


def test_baseline_uses_only_the_original_files():
    rtl, checks = files("baseline")
    assert {p.parent for p in rtl} == {ROOT} and {p.parent for p in checks} == {ROOT / "formal"}


@pytest.mark.parametrize("variant", OTHERS)
def test_a_version_replaces_only_the_cpu_and_its_control(variant):
    rtl, _ = files(variant)
    assert {p.name for p in rtl if p.parent != ROOT} == {"cpu.sv", "control_unit.sv"}


def test_baseline_timing_matches_the_instruction_table():
    for opcode in range(16):
        assert VARIANTS["baseline"].cycles(opcode) == (
            BY_OPCODE[opcode].cycles if opcode in BY_OPCODE else 3)


@needs_verilator
@pytest.mark.parametrize("variant", OTHERS)
def test_random_programs_match_the_instruction_set(variant):
    result = simulate(500, seed=11, variant=variant)
    assert result["failures"] == [] and result["random"] == 500
    missing = {g["name"]: [n for n, hits in g["bins"].items() if not hits]
               for g in result["coverage"] if g["covered"] < g["total"]}
    assert missing == {}


@needs_verilator
@pytest.mark.parametrize("variant, cycles", [
    ("no_b", (3, 4, 4)), ("direct_fetch", (2, 3, 4)), ("combined", (2, 3, 3))])
def test_cycles_of_each_instruction(variant, cycles):
    """Written out as numbers, so a wrong formula in variants.py is caught too."""
    with Simulator(variant=variant) as sim:
        for opcode in range(16):
            sim.load([opcode << 4 | 15] + [0] * 15)
            group = 2 if opcode in (2, 3) else 1 if opcode in (1, 4) else 0
            assert sim.step_instruction().cycle == cycles[group], f"opcode {opcode:X}"


@needs_verilator
@pytest.mark.parametrize("variant, old, new, check", [
    ("no_b", "sub = (opcode == OP_SUB);", "sub = 1'b0;", "a_result"),
    ("direct_fetch", "fetch = 1'b1;", "fetch = 1'b0;", "a_fetch_address"),
    ("combined", "OP_JZ:  begin bus_sel = BUS_IR; pc_load = zero_flag;",
     "OP_JZ:  begin bus_sel = BUS_IR; pc_load = 1'b0;", "a_pc"),
])
def test_the_assertions_catch_a_broken_version(variant, old, new, check, monkeypatch, tmp_path):
    rtl, checks = files(variant)
    broken = tmp_path / "control_unit.sv"
    text = next(p for p in rtl if p.name == broken.name).read_text(encoding="utf-8")
    assert text.count(old) == 1
    broken.write_text(text.replace(old, new), encoding="utf-8")
    rtl = [broken if p.name == broken.name else p for p in rtl]
    monkeypatch.setattr(simulator, "files", lambda _: (rtl, checks))
    monkeypatch.setattr(simulator, "BUILD", tmp_path / "build" / "cpu")
    program = "LDA 15\nSUB 15\nJZ 4\nHLT\nHLT\n.org 15\n.byte 7"
    with pytest.raises(SimulatorError, match=check):
        with Simulator(assemble(program).image, variant=variant) as sim:
            sim.run(50)
