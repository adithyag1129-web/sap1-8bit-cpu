import shutil
from collections import Counter

import pytest

from sap1studio import simulator
from sap1studio.reference_model import Model
from sap1studio.simulator import Simulator, SimulatorError
from sap1studio.verify import Coverage, compare, simulate

pytestmark = pytest.mark.skipif(shutil.which("verilator") is None,
                                reason="Verilator is not installed")


def test_full_coverage_and_no_failures():
    result = simulate(300, seed=3)
    assert result["failures"] == []
    missing = {g["name"]: [n for n, hits in g["bins"].items() if not hits]
               for g in result["coverage"] if g["covered"] < g["total"]}
    assert missing == {}
    assert set(result["checks"]) == {"Registers", "Flags", "Memory", "Timing", "Halting", "ALU"}


def test_a_wrong_model_is_reported(monkeypatch):
    original = Model.step

    def wrong(self):
        cycles = original(self)
        self.a ^= self.ram[0] >> 4 == 5
        return cycles

    monkeypatch.setattr(Model, "step", wrong)
    with Simulator() as sim:
        failure = compare(sim, [0x53, 0xF0] + [0] * 14, 10, Counter(), Coverage())
    assert (failure["what"], failure["expected"], failure["got"]) == ("A register", 2, 3)


def test_stopping_early_is_reported(monkeypatch):
    monkeypatch.setattr("sap1studio.verify.compare", lambda *_: {"what": "x"})
    result = simulate(300, seed=1)
    assert (result["directed"], result["random"], result["requested"]) == (5, 15, 300)
    assert result["stopped_early"] and len(result["failures"]) == 20


def test_assertions_stop_a_broken_cpu(monkeypatch, tmp_path):
    broken = tmp_path / "control_unit.sv"
    text = (simulator.ROOT / "control_unit.sv").read_text(encoding="utf-8")
    broken.write_text(text.replace("pc_load = carry_flag", "pc_load = 1'b1"), encoding="utf-8")
    monkeypatch.setattr(simulator, "RTL", [
        broken if p.name == broken.name else p for p in simulator.RTL])
    monkeypatch.setattr(simulator, "BUILD", tmp_path / "build")
    with Simulator([0x75, 0xF0] + [0] * 14) as sim:
        with pytest.raises(SimulatorError, match="a_pc"):
            sim.run(20)
