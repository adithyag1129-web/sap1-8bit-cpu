"""The SAP-1 instruction set. Must match sap1_pkg.sv (a test checks this)."""
from __future__ import annotations

from dataclasses import dataclass

MEMORY_SIZE = 16


@dataclass(frozen=True)
class Instruction:
    name: str
    opcode: int
    has_operand: bool
    cycles: int


INSTRUCTIONS = (
    Instruction("NOP", 0x0, False, 3),
    Instruction("LDA", 0x1, True, 4),
    Instruction("ADD", 0x2, True, 5),
    Instruction("SUB", 0x3, True, 5),
    Instruction("STA", 0x4, True, 4),
    Instruction("LDI", 0x5, True, 3),
    Instruction("JMP", 0x6, True, 3),
    Instruction("JC", 0x7, True, 3),
    Instruction("JZ", 0x8, True, 3),
    Instruction("OUT", 0xE, False, 3),
    Instruction("HLT", 0xF, False, 3),
)

BY_NAME = {i.name: i for i in INSTRUCTIONS}
BY_OPCODE = {i.opcode: i for i in INSTRUCTIONS}
