# SAP-1 Studio

Tools built around the CPU in this repository. See
[docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) for the full plan.

## Assembler and disassembler

Needs only Python 3.11 or newer. From this folder:

    python -m sap1studio asm programs/fibonacci.asm -o fib.mem
    python -m sap1studio disasm fib.mem

The `.mem` file works with the CPU's `INIT_FILE` parameter.

| Syntax | Meaning |
|---|---|
| `loop: JMP loop` | A label is the address of what follows it |
| `; text` | Comment |
| `.byte 5, 0xFF, -1` | Data bytes |
| `.org 14` | Continue at address 14 |

Numbers are decimal, `0x` hex or `0b` binary. Every error is reported with its line
number. Only instructions the CPU has are accepted.

## Tests

    pip install -e .[dev]
    python -m pytest
