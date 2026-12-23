"""Command line: python -m sap1studio asm|disasm|run|serve|verify|ppa ..."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .assembler import AssemblyFailed, assemble
from .disassembler import disassemble, disassemble_byte, parse_mem
from . import pipeline
from .simulator import CpuState, Simulator, SimulatorError, build
from .ppa import ReportError, record_cycles, report
from .variants import VARIANTS
from .verify import summary, verify


def _trace_line(s: CpuState) -> str:
    return (f"{s.cycle:5} {s.state:6} pc={s.pc:X} mar={s.mar:X} ir={s.ir:02X} a={s.a:02X} "
            f"b={s.b:02X} out={s.out:02X} c={s.carry:d} z={s.zero:d} "
            f"bus={s.bus:02X}<-{s.bus_source:4} {' '.join(s.control)}").rstrip()


def _run(args: argparse.Namespace, source: str) -> int:
    image = parse_mem(source) if args.input.suffix == ".mem" else assemble(source).image
    with Simulator(image, history=args.max_cycles + 1) as sim:
        if args.vcd:
            sim.start_waveform(args.vcd)
        state = sim.run(args.max_cycles)
        if args.vcd:
            sim.stop_waveform()
        if args.trace:
            for past in sim.history:
                if past.state == "EXEC1":
                    print(f"      -- {disassemble_byte(past.ir).text}")
                print(_trace_line(past))
        shown = [str(s.bus) for s in sim.history if "out_load" in s.control]
    print(f"OUT: {' '.join(shown) or '(nothing)'}")
    print(f"{'halted' if state.halted else 'stopped at the cycle limit'} "
          f"after {state.cycle} cycles")
    return 0 if state.halted else 2


def _ppa() -> int:
    print(f"{'version':14} {'LUTs':>5} {'FFs':>4} {'max MHz':>8} {'CPI':>5} {'cycles':>7} {'x period':>9} {'= run time':>11}")
    for v in report():
        print(f"{v['id']:14} {v['same_clock']['luts']:5} {v['same_clock']['flip_flops']:4} "
              f"{v['fastest']['mhz']:8} {v['fibonacci']['cpi']:5} {v['fibonacci']['cycles']:7} "
              f"{v['fastest']['period_ns']:6} ns {v['fibonacci']['ns']:8} ns")
    return 0


def _serve(port: int) -> int:
    try:
        import uvicorn

        from .api import create_app
    except ImportError:
        print("error: install the backend first: pip install -e .[app]", file=sys.stderr)
        return 1
    build()               # report a missing Verilator now, not on the first click
    print(f"SAP-1 Studio: http://localhost:{port}   API: http://localhost:{port}/docs")
    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sap1studio")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("asm", "assemble a .asm file into a .mem file"),
                       ("disasm", "turn a .mem file back into assembly")):
        command = commands.add_parser(name, help=text)
        command.add_argument("input", type=Path)
        command.add_argument("-o", "--output", type=Path, help="default: print to the screen")
    run = commands.add_parser("run", help="run a .asm or .mem file on the Verilated RTL")
    run.add_argument("input", type=Path)
    run.add_argument("--max-cycles", type=int, default=10_000)
    run.add_argument("--trace", action="store_true", help="print every clock cycle")
    run.add_argument("--vcd", type=Path, help="write a waveform for GTKWave")
    serve = commands.add_parser("serve", help="start the web application")
    serve.add_argument("--port", type=int, default=8000)
    check = commands.add_parser("verify", help="run every check on the CPU")
    check.add_argument("--programs", type=int, default=500, help="random programs to compare")
    check.add_argument("--seed", type=int, default=1)
    check.add_argument("--no-formal", action="store_true", help="skip the formal proofs")
    check.add_argument("--variant", choices=[*VARIANTS, pipeline.NAME], default="baseline",
                       help="check a version from rtl_variants")
    ppa = commands.add_parser("ppa", help="print the saved Vivado results")
    ppa.add_argument("--record-cycles", action="store_true",
                     help="first measure the Fibonacci cycles again in Verilator")
    args = parser.parse_args(argv)

    try:
        if args.command == "serve":
            return _serve(args.port)
        if args.command == "verify":
            report = verify(args.programs, args.seed, not args.no_formal, variant=args.variant)
            print(summary(report))
            return 0 if report["passed"] else 1
        if args.command == "ppa":
            if args.record_cycles:
                record_cycles()
            return _ppa()
        source = args.input.read_text(encoding="utf-8")
        if args.command == "run":
            return _run(args, source)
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
    except (OSError, ValueError, SimulatorError, ReportError) as failure:
        print(f"error: {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
