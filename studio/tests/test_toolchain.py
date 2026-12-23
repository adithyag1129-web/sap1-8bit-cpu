import re
from pathlib import Path

import pytest

from sap1studio.__main__ import main
from sap1studio.assembler import AssemblyFailed, assemble
from sap1studio.disassembler import disassemble, disassemble_byte, parse_mem
from sap1studio.isa import BY_NAME, INSTRUCTIONS

ROOT = Path(__file__).resolve().parents[2]
PROGRAMS = ROOT / "studio" / "programs"


def errors_of(source):
    with pytest.raises(AssemblyFailed) as failure:
        assemble(source)
    return [(e.line, e.message) for e in failure.value.errors]


def test_isa_matches_the_rtl_package():
    text = (ROOT / "sap1_pkg.sv").read_text(encoding="utf-8")
    rtl = {n: int(v, 16) for n, v in re.findall(r"OP_(\w+)\s*=\s*4'h([0-9A-F])", text)}
    assert rtl == {i.name: i.opcode for i in INSTRUCTIONS}


def test_fibonacci_matches_the_existing_mem_file():
    program = assemble((PROGRAMS / "fibonacci.asm").read_text(encoding="utf-8"))
    assert program.image == parse_mem((ROOT / "fibonacci.mem").read_text(encoding="utf-8"))
    assert program.labels == {"loop": 3, "done": 13, "y": 14, "x": 15}


@pytest.mark.parametrize("instruction", INSTRUCTIONS, ids=lambda i: i.name)
def test_every_instruction_encodes(instruction):
    operand = " 0xA" if instruction.has_operand else ""
    expected = instruction.opcode << 4 | (0xA if instruction.has_operand else 0)
    assert assemble(instruction.name.lower() + operand).image[0] == expected


def test_every_byte_survives_a_round_trip():
    for start in range(0, 256, 16):
        image = list(range(start, start + 16))
        assert assemble(disassemble(image)).image == image


def test_unused_opcodes_are_flagged():
    invalid = {b >> 4 for b in range(256) if not disassemble_byte(b).valid}
    assert invalid == {0x9, 0xA, 0xB, 0xC, 0xD}


def test_mem_output_reads_back():
    program = assemble("LDI 7\nOUT\nHLT\n.org 15\n.byte -1")
    assert parse_mem(program.to_mem()) == program.image
    assert program.image[15] == 0xFF


def test_numbers_labels_and_comments():
    image = assemble("a: b: LDI 0b101 ; five\n\tLDA\tvalue\nvalue: .byte 0x10, 200, a").image
    assert image[:5] == [0x55, 0x12, 0x10, 200, 0]


@pytest.mark.parametrize("source, line, part", [
    ("NOP\nMUL 3", 2, "unknown instruction 'MUL'"),
    ("LDA", 1, "needs an operand"),
    ("HLT 1", 1, "takes no operand"),
    ("LDA 16", 1, "outside 0 to 15"),
    ("LDI 16", 1, "use LDA"),
    ("JMP -1", 1, "outside 0 to 15"),
    ("JMP nowhere", 1, "'nowhere' is not defined"),
    ("LDA 1 2", 1, "invalid operand"),
    ("LDA 0xG", 1, "invalid operand"),
    ("x: NOP\nx: NOP", 2, "already defined"),
    ("add: NOP", 1, "instruction name"),
    ("1x: NOP", 1, "invalid label"),
    (".org 16", 1, "0 to 15"),
    (".byte", 1, "at least one value"),
    (".byte 1,,2", 1, "invalid operand"),
    (".byte 256", 1, "outside -128 to 255"),
    (".word 1", 1, "unknown directive"),
    ("NOP\n.org 0\nHLT", 3, "already used by line 1"),
    ("NOP\n" * 17, 17, "does not fit"),
    ("JMP end\n" + "NOP\n" * 15 + "end:", 1, "outside 0 to 15"),
])
def test_errors_have_line_numbers(source, line, part):
    found = errors_of(source)
    assert any(n == line and part in m for n, m in found), found


def test_all_errors_are_reported_together():
    assert [n for n, _ in errors_of("FOO\nNOP\nLDA 99\nJMP gone")] == [1, 3, 4]


@pytest.mark.parametrize("text", ["XYZ", "123", "00 " * 17])
def test_bad_mem_files_are_rejected(text):
    with pytest.raises(ValueError):
        parse_mem(text)


def test_mem_address_and_block_comments():
    assert parse_mem("/* a\nb */ @E\n12 34 // end")[14:] == [0x12, 0x34]


def test_command_line(tmp_path, capsys):
    out = tmp_path / "fib.mem"
    assert main(["asm", str(PROGRAMS / "fibonacci.asm"), "-o", str(out)]) == 0
    assert main(["disasm", str(out)]) == 0
    assert "LDI 1" in capsys.readouterr().out
    bad = tmp_path / "bad.asm"
    bad.write_text("NOP\nFOO", encoding="utf-8")
    assert main(["asm", str(bad)]) == 1
    assert ":2: error: unknown instruction 'FOO'" in capsys.readouterr().err


def test_cycle_counts_are_listed():
    assert BY_NAME["ADD"].cycles == 5 and BY_NAME["LDA"].cycles == 4
