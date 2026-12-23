"""Instruction-level SAP-1 model, used only to verify the RTL. Nothing it produces is ever
shown as a simulation result."""
from dataclasses import dataclass, field


@dataclass
class Model:
    ram: list[int]
    a: int = 0
    pc: int = 0
    out: int = 0
    carry: bool = False
    zero: bool = False
    halted: bool = False
    cycles: int = 0
    outputs: list[int] = field(default_factory=list)

    def step(self) -> int:
        """Run one instruction and return how many clock cycles it takes."""
        byte = self.ram[self.pc]
        opcode, operand = byte >> 4, byte & 15
        self.pc = (self.pc + 1) % 16
        cycles = 3
        if opcode == 0x1:
            self.a, cycles = self.ram[operand], 4
        elif opcode in (0x2, 0x3):
            value = self.ram[operand]
            self.carry = self.a + value > 255 if opcode == 0x2 else self.a >= value
            self.a = (self.a + value if opcode == 0x2 else self.a - value) % 256
            self.zero, cycles = self.a == 0, 5
        elif opcode == 0x4:
            self.ram[operand], cycles = self.a, 4
        elif opcode == 0x5:
            self.a = operand
        elif opcode == 0x6 or opcode == 0x7 and self.carry or opcode == 0x8 and self.zero:
            self.pc = operand
        elif opcode == 0xE:
            self.out = self.a
            self.outputs.append(self.a)
        elif opcode == 0xF:
            self.halted = True
        self.cycles += cycles
        return cycles
