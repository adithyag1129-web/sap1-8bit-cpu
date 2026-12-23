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

This was tested on Ubuntu 24.04 with Verilator 5.020, but not inside WSL2 itself.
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
| Saved work | `programs`, `runs` (kept in `studio/data/studio.db`) |

It has no login, so it listens on this computer only. Do not expose it to a network.
At most 8 simulations stay open; the least recently used one is closed first.

## Tests

    python -m pytest             # toolchain and simulator
    python rtl_regression.py     # the original testbenches, without Vivado

The simulator tests compare 500 random programs with a separate model in
`tests/reference_model.py`, including cycle counts. They are skipped if Verilator is
missing. `rtl_regression.py` uses a simple stand-in for the Xilinx clock buffer, so it
does not replace the Vivado run of `tb_fpga_top`. Test counts can differ slightly from
Vivado because the random numbers differ.

GitHub runs both commands automatically on every pull request.
