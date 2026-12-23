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

## Running programs on the real RTL

`run` compiles this repository's `cpu.sv` with Verilator and runs your program on it.
No Python model of the CPU is involved.

    python -m sap1studio run programs/fibonacci.asm
    python -m sap1studio run programs/countdown.asm --trace
    python -m sap1studio run programs/fibonacci.asm --vcd fib.vcd

`--trace` prints every clock cycle. Each line is sampled before the rising edge: the
registers hold their current values, and the bus and control signals show what the edge
will do. Open the `.vcd` file with `gtkwave fib.vcd`.

### Installing Verilator on Windows

Use WSL2, which runs Ubuntu inside Windows. In PowerShell as administrator:

    wsl --install -d Ubuntu-24.04

Restart if asked, open Ubuntu, then:

    sudo apt update
    sudo apt install -y verilator g++ make git python3-venv gtkwave
    git clone https://github.com/adithyag1129-web/sap1-8bit-cpu
    cd sap1-8bit-cpu/studio
    python3 -m venv .venv
    source .venv/bin/activate
    pip install -e .[app,dev]
    python -m pytest

Tested from a clean clone inside WSL2 on Ubuntu 26.04 with Verilator 5.032. The GitHub
checks use Ubuntu 24.04. The interface was built with Node.js on Windows.
Native Windows builds have not been tested.

## Web application

![The workbench partway through an ADD instruction](../docs/images/workbench.png)

Build the interface once (Node.js 22), then start everything with one command:

    cd frontend && npm ci && npm run build && cd ..
    python -m sap1studio serve

Open http://localhost:8000. In the workbench you can:

- write a program, with errors shown as you type
- run, pause, resume, reset, or step by one clock cycle or one instruction
- click an address in the editor to set a breakpoint
- click a memory byte to change it
- follow the bus, control signals, registers and flags, all read from the RTL
- download the `.mem` file, or a `.vcd` waveform of the loaded program from reset

The diagram shows the cycle in progress: registers hold their current values, and the
highlighted wires carry the value that will be stored at the next clock edge.

To work on the interface itself, run `npm run dev` in `frontend` beside the backend.

## Backend

Interactive documentation for every
endpoint is at http://localhost:8000/docs.

| Group | Endpoints under `/api` |
|---|---|
| Toolchain | `assemble`, `disassemble`, `instructions`, `examples` |
| Simulation | `sessions` (create, inspect, `step`, `run`, `reset`, `poke`, delete), `waveform`, `rtl/build` |
| Live run | WebSocket `sessions/{id}/live`: run and pause at a chosen speed |
| Verification | `verification`: start a run, read progress and the last report |
| Comparison | `ppa` (saved Vivado reports), `architectures` (one program on every version) |
| Saved work | `programs`, `runs` (kept in `studio/data/studio.db`) |

It has no login, so it listens on this computer only. Do not expose it to a network.
At most 8 simulations stay open; the least recently used one is closed first.

## Verification

    python -m sap1studio verify

This also runs from the Verification tab. It needs `sudo apt install cvc5` and
`pip install -e .[formal]` for the proofs; add `--no-formal` to skip them.

| Part | What it shows |
|---|---|
| Programs | Directed and random programs match a separate reference model after every instruction: registers, flags, memory, ALU and cycle count |
| Coverage | Which opcodes, flag results, jumps, states and addresses those programs reached |
| Assertions | `formal/cpu_checks.sv` watches the CPU in every simulation |
| Testbenches | The original SystemVerilog testbenches, in Verilator |
| Formal proofs | SymbiYosys proves that every instruction does exactly what the instruction set says, for any program of any length, and that RAM returns the last value written |

What the proofs assume: the CPU gets a reset at power-up, and the RTL behaves as Yosys
reads it. Yosys cannot read two constructs in the RTL, so `formal/prepare.py` proves
temporary copies with small documented changes. The proofs cover the logic, not timing.

`tb_fpga_top` uses a stand-in for the Xilinx clock buffer, so it does not replace the
Vivado run. Test counts can differ slightly from Vivado because the random numbers differ.

Add `--variant no_b`, `direct_fetch`, `combined` or `pipeline` to check a version in
[rtl_variants](../rtl_variants/README.md) in the same way.

## Size and speed

    python -m sap1studio ppa

prints the saved Vivado results, and the PPA tab draws them. Both only read
the text reports in `ppa/reports`; a number that is missing there is an error. Total run
time is the Fibonacci cycle count times the shortest clock period that met timing.

To make the reports again (Vivado 2020.2, about half an hour per version), from the
repository root:

    python ppa/run_ppa.py baseline
    cd studio && python -m sap1studio ppa --record-cycles

The second command counts the cycles in Verilator. A test fails if the RTL no longer
matches the saved reports.

## Comparing architectures

The Architectures tab runs one program of your choice on the RTL of all five versions and
shows how each is built, its cycles and its total run time. It refuses programs that run
bytes they stored themselves, because the pipeline cannot run those.

## Tests of the tools

    python -m pytest

GitHub runs all of this on every pull request.
