import random
import shutil
from pathlib import Path

import pytest


from sap1studio.__main__ import main
from sap1studio.assembler import assemble
from sap1studio.isa import BY_OPCODE
from sap1studio.reference_model import Model
from sap1studio.simulator import Simulator, SimulatorError

pytestmark = pytest.mark.skipif(shutil.which("verilator") is None,
                                reason="Verilator is not installed")
PROGRAMS = Path(__file__).resolve().parents[1] / "programs"
FIBONACCI = [0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233]


@pytest.fixture
def sim():
    with Simulator() as simulator:
        yield simulator


def program(name):
    return assemble((PROGRAMS / name).read_text(encoding="utf-8")).image


def outputs(sim):
    """Values the output register receives, read from the RTL control signals."""
    return [s.bus for s in sim.history if "out_load" in s.control]


def test_fibonacci_on_the_rtl(sim):
    sim.load(program("fibonacci.asm"))
    state = sim.run()
    assert state.halted and state.out == 233
    assert outputs(sim) == FIBONACCI
    assert state.cycle == 276


def test_countdown(sim):
    sim.load(program("countdown.asm"))
    assert sim.run().halted
    assert outputs(sim) == [5, 4, 3, 2, 1, 0]


def test_random_programs_match_the_model(sim):
    rng = random.Random(1)
    seen = set()
    for _ in range(500):
        image = [rng.randrange(256) for _ in range(16)]
        model = Model(list(image))
        sim.load(image)
        for _ in range(60):
            seen.add(model.ram[model.pc] >> 4)
            cycles = model.step()
            before = sim.state.cycle
            state = sim.step_instruction()
            assert state.cycle - before == cycles
            assert (state.a, state.pc, state.out, state.carry, state.zero, state.halted,
                    list(state.ram)) == (model.a, model.pc, model.out, model.carry,
                                         model.zero, model.halted, model.ram)
            if model.halted:
                break
    assert seen == set(range(16))


def test_cycle_counts_match_the_instruction_table(sim):
    for opcode, instruction in BY_OPCODE.items():
        sim.load([opcode << 4 | 15] + [0] * 15)
        assert sim.step_instruction().cycle == instruction.cycles, instruction.name


def test_add_shows_the_datapath_cycle_by_cycle(sim):
    sim.load(assemble("LDA 14\nADD 15\nHLT\n.org 14\n.byte 20, 30").image)
    sim.run()
    add = list(sim.history)[4:9]
    assert [(s.state, s.bus_source, s.bus, s.control) for s in add] == [
        ("FETCH1", "PC", 1, ("mar_load",)),
        ("FETCH2", "RAM", 0x2F, ("ir_load", "pc_inc")),
        ("EXEC1", "IR", 15, ("mar_load",)),
        ("EXEC2", "RAM", 30, ("b_load",)),
        ("EXEC3", "ALU", 50, ("a_load",)),
    ]


def test_breakpoint_stops_before_the_instruction_and_resumes(sim):
    sim.load(program("countdown.asm"))
    first = sim.run(breakpoints={2})
    assert (first.pc, first.state, first.a) == (2, "FETCH1", 5)
    assert sim.run(breakpoints={2}).a == 4
    assert sim.run().halted


def test_run_stops_at_the_cycle_limit(sim):
    sim.load(assemble("here: JMP here").image)
    state = sim.run(max_cycles=100)
    assert state.cycle == 100 and not state.halted


def test_halt_holds_until_reset_and_reset_keeps_ram(sim):
    sim.load(program("fibonacci.asm"))
    halted = sim.run()
    later = sim.step(20)
    assert later.halted and later.pc == halted.pc and later.ram == halted.ram
    state = sim.reset()
    assert (state.pc, state.a, state.out, state.cycle, state.halted) == (0, 0, 0, 0, False)
    assert state.ram == halted.ram


def test_poke_changes_what_the_cpu_reads(sim):
    sim.load(assemble("LDA 15\nOUT\nHLT").image)
    assert sim.poke(15, 77).ram[15] == 77
    assert sim.run().out == 77


def test_poke_shows_on_the_bus_at_once(sim):
    sim.load([0] * 16)
    sim.step()                                    # FETCH2: RAM drives the bus
    assert sim.poke(0, 0xAB).bus == 0xAB


@pytest.mark.parametrize("address, value", [(16, 0), (0, 256), (-1, 0), (0, -1)])
def test_bad_poke_is_rejected_and_the_simulator_survives(sim, address, value):
    with pytest.raises(SimulatorError):
        sim.poke(address, value)
    assert sim.step().cycle == 1


def test_bad_images_and_step_counts_are_rejected(sim):
    for image in ([0] * 15, [256] + [0] * 15):
        with pytest.raises(ValueError):
            sim.load(image)
    with pytest.raises(SimulatorError):
        sim.step(0)


def test_an_empty_image_is_rejected_not_replaced():
    with pytest.raises(ValueError):
        Simulator([])


def test_simulators_are_independent():
    with Simulator(assemble("LDI 1\nHLT").image) as one, \
            Simulator(assemble("LDI 2\nHLT").image) as two:
        assert (one.run().a, two.run().a) == (1, 2)


def test_a_dead_process_gives_a_clear_error(sim):
    sim._process.kill()
    sim._process.wait()
    with pytest.raises(SimulatorError):
        sim.step()


def test_waveform_file(sim, tmp_path):
    path = tmp_path / "with space.vcd"
    sim.load(program("fibonacci.asm"))
    sim.start_waveform(path)
    sim.run()
    sim.stop_waveform()
    text = path.read_text()
    assert "$enddefinitions" in text and "alu_result" in text and "#" in text
    with pytest.raises(SimulatorError):
        sim.start_waveform(tmp_path / "missing" / "x.vcd")


def test_run_command(tmp_path, capsys):
    vcd = tmp_path / "fib.vcd"
    assert main(["run", str(PROGRAMS / "fibonacci.asm"), "--trace", "--vcd", str(vcd)]) == 0
    text = capsys.readouterr().out
    assert "OUT: " + " ".join(map(str, FIBONACCI)) in text
    assert "halted after 276 cycles" in text and "-- LDI 1" in text
    assert vcd.stat().st_size > 1000
    loop = tmp_path / "loop.asm"
    loop.write_text("x: JMP x", encoding="utf-8")
    assert main(["run", str(loop), "--max-cycles", "50"]) == 2
