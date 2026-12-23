"""Disassembler for SAP-1 machine code.

SAP-1 keeps code and data in the same memory, so a data byte is shown as whatever
instruction it would be. Bytes that no assembly instruction produces become .byte,
so assembling the output always gives back the same bytes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .isa import BY_OPCODE, MEMORY_SIZE


@dataclass(frozen=True)
class Decoded:
    text: str           # can be assembled again
    valid: bool         # False for the unused opcodes 9 to D
    note: str = ""


def disassemble_byte(byte: int) -> Decoded:
    if not 0 <= byte <= 0xFF:
        raise ValueError(f"{byte} is not a byte")
    opcode, operand = byte >> 4, byte & 0xF
    instruction = BY_OPCODE.get(opcode)
    if instruction is None:
        return Decoded(f".byte 0x{byte:02X}", False,
                       f"unused opcode {opcode:X}, runs as NOP")
    if instruction.has_operand:
        return Decoded(f"{instruction.name} {operand}", True)
    if operand:
        return Decoded(f".byte 0x{byte:02X}", True,
                       f"runs as {instruction.name}, operand ignored")
    return Decoded(instruction.name, True)


def disassemble(image: list[int]) -> str:
    """Listing with addresses and bytes in comments. It can be assembled again."""
    if len(image) > MEMORY_SIZE:
        raise ValueError(f"program has {len(image)} bytes; memory holds {MEMORY_SIZE}")
    rows = []
    for address, byte in enumerate(image):
        decoded = disassemble_byte(byte)
        note = f"  {decoded.note}" if decoded.note else ""
        rows.append(f"        {decoded.text:<12} ; {address:2d}: {byte:02X}{note}")
    return "\n".join(rows) + "\n"


def parse_mem(text: str) -> list[int]:
    """Read a $readmemh file of bytes: // comments, /* */ comments and @ addresses."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m[0].count("\n"), text, flags=re.S)
    image, address = [0] * MEMORY_SIZE, 0
    for number, line in enumerate(text.splitlines(), start=1):
        for token in line.split("//", 1)[0].split():
            if re.fullmatch(r"@[0-9a-fA-F]+", token):
                address = int(token[1:], 16)
                continue
            if not re.fullmatch(r"[0-9a-fA-F]{1,2}", token):
                raise ValueError(f"line {number}: '{token}' is not a hex byte")
            if address >= MEMORY_SIZE:
                raise ValueError(f"line {number}: more than {MEMORY_SIZE} bytes")
            image[address] = int(token, 16)
            address += 1
    return image
