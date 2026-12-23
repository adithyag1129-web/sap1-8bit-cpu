"""Command line: python -m sap1studio asm|disasm ..."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .assembler import AssemblyFailed, assemble
from .disassembler import disassemble, parse_mem


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sap1studio")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("asm", "assemble a .asm file into a .mem file"),
                       ("disasm", "turn a .mem file back into assembly")):
        command = commands.add_parser(name, help=text)
        command.add_argument("input", type=Path)
        command.add_argument("-o", "--output", type=Path, help="default: print to the screen")
    args = parser.parse_args(argv)

    try:
        source = args.input.read_text(encoding="utf-8")
        if args.command == "asm":
            result = assemble(source).to_mem()
        else:
            result = disassemble(parse_mem(source))
        if args.output:
            args.output.write_text(result, encoding="utf-8", newline="\n")
        else:
            sys.stdout.write(result)
    except AssemblyFailed as failure:
        for error in failure.errors:
            print(f"{args.input}:{error.line}: error: {error.message}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as failure:
        print(f"error: {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
