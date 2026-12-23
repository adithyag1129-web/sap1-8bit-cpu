"""The 5-stage pipeline: every hazard on its own, then random programs."""
import json
import shutil
import sys

import pytest

from sap1studio import pipeline, testbenches
from sap1studio.assembler import assemble
from sap1studio.simulator import ROOT

sys.path.insert(0, str(ROOT / "formal"))
from run_formal import PIPELINE_RUNS, properties, run_pipeline  # noqa: E402

needs_verilator = pytest.mark.skipif(shutil.which("verilator") is None,
                                     reason="Verilator is not installed")
FIBONACCI = [0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233]

# Each hazard and a line of the RTL that handles it, replaced by one that does not
BROKEN = {
    "no stall": ("&& ex_arith;", "&& 1'b0;"),
    "no flush": ("stopped || id_halt || jump)", "stopped || id_halt)"),
    "older A first": ("mem_writes_a ? mem_value : wb_writes_a ? wb_value : a;",
                      "wb_writes_a ? wb_value : mem_writes_a ? mem_value : a;"),
    "no A from WB": (": wb_writes_a ? wb_value : a;", ": a;"),
    "no RAM from EX": ("if (ex_store && ex_value[3:0] == n)", "if (1'b0)"),
    "no RAM from MEM": ("else if (mem_store && mem_addr == n)", "else if (1'b0)"),
}


def broken_rtl(change, folder):
    old, new = BROKEN[change]
    text = (pipeline.FOLDER / "cpu.sv").read_text(encoding="utf-8")
    assert text.count(old) == 1
    path = folder / "cpu.sv"
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    return [path if p.name == "cpu.sv" else p for p in pipeline.RTL]


def run(source):
    return pipeline.run([assemble(source).image])[0]


@needs_verilator
@pytest.mark.parametrize("source, a, cycles, events", [
    ("LDI 3\nADD 15\nHLT\n.org 15\n.byte 4", 7, 7, {"A from MEM": 1}),
    ("LDI 3\nNOP\nADD 15\nHLT\n.org 15\n.byte 4", 7, 8, {"A from WB": 1}),
    ("LDI 9\nSTA 14\nADD 14\nHLT", 18, 8, {"A from MEM": 1, "A from WB": 1, "RAM from EX": 1}),
    ("LDI 9\nSTA 14\nLDI 1\nADD 14\nHLT", 10, 9, {"A from MEM": 2, "RAM from MEM": 1}),
    ("LDA 14\nADD 15\nJC 5\nLDI 1\nHLT\n.org 14\n.byte 1, 1", 1, 10, {"A from MEM": 1, "stall": 1}),
    ("JMP 3\nLDI 1\nHLT\nLDI 7\nHLT", 7, 8, {"flush": 1}),
])
def test_each_hazard_on_its_own(source, a, cycles, events):
    result = run(source)
    assert (result["retired"][-1]["a"], result["cycles"]) == (a, cycles)
    assert {name: count for name, count in result["events"].items() if count} == events


@needs_verilator
def test_fibonacci():
    result = run((ROOT / "studio" / "programs" / "fibonacci.asm").read_text(encoding="utf-8"))
    assert [i["out"] for i in result["retired"] if i["ir"] >> 4 == 0xE] == FIBONACCI
    assert result["halted"] and result["cycles"] == 91 and len(result["retired"]) == 73


@needs_verilator
def test_random_programs_match_the_instruction_set():
    result = pipeline.simulate(3000, seed=11)
    assert result["failures"] == [] and result["random"] == 3000 and result["excluded"] > 0
    missing = {g["name"]: [n for n, hits in g["bins"].items() if not hits]
               for g in result["coverage"] if g["covered"] < g["total"]}
    assert missing == {}


@needs_verilator
def test_a_program_that_changes_itself_runs_its_original_bytes():
    """The documented limit: the SAP-1 would run LDI 9 at address 3, the pipeline runs NOP."""
    source = "LDA 15\nSTA 3\nLDI 1\nNOP\nHLT\n.org 15\n.byte 0x59"
    image = assemble(source).image
    assert pipeline.runs_what_it_stored(image)
    assert run(source)["retired"][-1]["a"] == 1
    assert not pipeline.runs_what_it_stored(assemble("LDI 1\nSTA 3\nHLT").image)


@needs_verilator
def test_the_hazard_testbench_passes():
    assert testbenches.run("pipeline") == (True, "PASS: all 203 tests correct")


@needs_verilator
@pytest.mark.parametrize("change", BROKEN)
def test_a_broken_hazard_is_caught(change, monkeypatch, tmp_path):
    """The assertions stop the simulation. tb_pipeline.sv finds these bugs without them."""
    monkeypatch.setattr(pipeline, "RTL", broken_rtl(change, tmp_path))
    monkeypatch.setattr(pipeline, "BUILD", tmp_path / "build")
    image = next(assemble(s).image for s in {
        "no stall": ["LDA 15\nADD 15\nJC 4\nHLT\nLDI 7\nHLT\n.org 15\n.byte 200"],
        "no flush": ["JMP 2\nLDI 1\nHLT"],
        "older A first": ["LDI 1\nLDI 2\nADD 15\nHLT"],
        "no A from WB": ["LDI 1\nNOP\nADD 15\nHLT"],
        "no RAM from EX": ["LDI 9\nSTA 14\nADD 14\nHLT"],
        "no RAM from MEM": ["LDI 9\nSTA 14\nNOP\nADD 14\nHLT"],
    }[change])
    assert "Assertion failed" in pipeline.run([image])[0]["error"]


def test_a_wrong_result_is_reported():
    """The comparison itself must notice every kind of wrong value."""
    if shutil.which("verilator") is None:
        pytest.skip("Verilator is not installed")
    image = assemble("LDI 9\nSTA 14\nSUB 14\nOUT\nHLT").image
    good = pipeline.run([image])[0]
    assert pipeline.compare(image, good, pipeline.Counter()) is None
    for key in ("cycle", "pc", "ir", "a", "out", "carry", "zero", "halted", "store"):
        bad = json.loads(json.dumps(good))
        bad["retired"][1][key] = 99
        assert pipeline.compare(image, bad, pipeline.Counter()) is not None, key
    bad = json.loads(json.dumps(good))
    bad["ram"][3] ^= 1
    assert pipeline.compare(image, bad, pipeline.Counter())["what"] == "RAM contents"


def test_every_property_is_proved_in_exactly_one_run():
    listed = " ".join(names for _, names in PIPELINE_RUNS).split()
    assert sorted(listed) == sorted(properties()) and len(listed) == 29


@pytest.mark.skipif(not all(map(shutil.which, ("cvc5", "z3", "yowasp-sby"))),
                    reason="the formal tools are not installed")
def test_the_proof_fails_on_a_broken_pipeline(tmp_path):
    result = run_pipeline(broken_rtl("no stall", tmp_path), only={"L_GAP_EX"})
    assert [r["passed"] for r in result] == [False]
