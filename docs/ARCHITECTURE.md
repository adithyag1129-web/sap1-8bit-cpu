# Computer Architecture Studio: assessment and plan

Phase 1 of turning the SAP-1 CPU into an interactive architecture platform.
Written after reading every RTL file, testbench and script in the repository.

## 1. Current architecture

| Property | Value |
|---|---|
| Data / address width | 8 bits / 4 bits |
| Memory | 16 x 8, shared by program and data, combinational read, synchronous write |
| Datapath | One 8-bit shared bus, built as a 6-way multiplexer |
| Control | 6-state FSM: `FETCH1 FETCH2 EXEC1 EXEC2 EXEC3 HALT` |
| Instructions | 11; opcodes 9 to D act as NOP |
| Cycles per instruction | 3 (NOP, LDI, JMP, JC, JZ, OUT, HLT), 4 (LDA, STA), 5 (ADD, SUB) |
| Flags | Carry and zero, written only by ADD and SUB |
| Reset | Synchronous, active high. Does not restore RAM |

What each state does:

| State | Bus source | Effect at the clock edge |
|---|---|---|
| FETCH1 | PC | MAR <- PC |
| FETCH2 | RAM | IR <- RAM[MAR], PC <- PC + 1 |
| EXEC1 | IR operand or A | MAR, A, PC or OUT is loaded; HLT goes to HALT |
| EXEC2 | RAM or A | A <- RAM, B <- RAM, or RAM <- A |
| EXEC3 | ALU | A <- result, flags updated |

## 2. Strengths

- Small modules with one job each and no latches by construction: the control
  unit gives every output a default.
- The bus is a multiplexer, so it maps to FPGA logic and every tool can simulate it.
- Self-checking testbenches. The ALU test is exhaustive, and the CPU test compares
  random programs with a model after every instruction, including cycle counts.
- The RTL is portable: the 7 module testbenches also pass unmodified in Verilator
  5.020. Only `fpga_top.sv` depends on a Xilinx primitive (`BUFGCE`).

## 3. Limitations

**Architecture**
- 16 bytes for code and data together. This is the tightest limit.
- LDI loads only 0 to 15. Larger constants need a data byte and LDA.
- No logic or shift operations, no stack, no indirect addressing.
- One bus means one transfer per cycle, which is why instructions take 3 to 5 cycles.

**Implementation**
- `cpu` exposes only `out` and `halted`, so a simulator must reach internal signals.
- No way to load a program at run time in hardware: it is fixed by `INIT_FILE`.
- Programs are written as hex by hand.

**Verification**
- No assertions, no functional coverage and no formal proofs.
- The testbench model and the RTL share an author, so a shared misreading of the
  specification could pass. A second, separate model reduces that risk.
- Never run on a physical board.

**Evidence**
- Vivado reports are not in the repository (`fpga_impl/` is ignored). The README
  numbers cannot be checked from a clone. Phase 8 will store reports as text.

## 4. Proposed software architecture

```mermaid
flowchart LR
    UI["React + TypeScript UI"] <-->|REST and WebSocket| API["FastAPI backend"]
    API --> ASM["Assembler / disassembler"]
    API --> SIM["Simulator wrapper (Python)"]
    SIM <-->|JSON lines over stdin and stdout| HAR["C++ harness"]
    HAR --> RTL["Verilated cpu.sv (the real RTL)"]
    API --> SYN["Yosys / Vivado report parsers"]
    API --> DB[("SQLite")]
```

Decisions:

1. **The RTL is the only source of truth.** Every value shown to a user comes from
   Verilated `cpu.sv`. A Python model exists only inside the test suite.
2. **The simulator is a separate process.** A crash or hang cannot take the backend
   down, and each session gets its own CPU.
3. **No RTL edits for visibility.** A Verilator configuration file makes the needed
   signals public, so the synthesized design stays the same.
4. **The baseline stays at the repository root.** The existing `run_*.tcl` scripts
   expect the files there, and moving them would break working flows.

## 5. Folder structure

```
/                    baseline RTL, testbenches and Vivado scripts (unchanged)
docs/                this document and later design notes
studio/
  sap1studio/        Python package: assembler, disassembler, simulator, later the API
  sim/               Verilator harness and signal configuration
  programs/          example assembly programs
  tests/             Python tests
  frontend/          React application (Phase 5)
rtl_variants/        optimized SAP-1 (Phase 8) and pipelined CPU (Phase 9)
formal/              SymbiYosys proofs (Phase 7)
ppa/                 synthesis scripts and stored reports (Phase 8)
```

## 6. Dependencies

| Tool | Needed from | Purpose |
|---|---|---|
| Python 3.11+ | Phase 2 | Toolchain and backend (toolchain uses only the standard library) |
| pytest | Phase 2 | Tests |
| Verilator 5.x, g++, make | Phase 3 | RTL simulation |
| GTKWave | Phase 3, optional | Viewing waveforms |
| FastAPI, uvicorn | Phase 4 | Backend |
| Node.js | Phase 5 | Frontend |
| Yosys, SymbiYosys | Phases 7 and 8 | Formal proofs and synthesis estimates |
| Vivado 2020.2 | Phase 8, optional | FPGA area and timing |

On Windows, run the simulator in WSL2 with Ubuntu 24.04, whose packages include
Verilator 5.020.

## 7. Roadmap

| Phase | Work | Done when |
|---|---|---|
| 1 | Analysis and this document | Reviewed |
| 2 | Assembler and disassembler | All 256 byte values survive a round trip |
| 3 | Verilator integration | Random programs match the reference model cycle for cycle |
| 4 | Backend APIs | Every endpoint is tested against the real simulator |
| 5 | CPU visualizer | Active paths come from RTL control signals |
| 6 | Debugger | Breakpoints, stepping and memory editing work |
| 7 | Verification dashboard, assertions, formal | Coverage and proofs come from real runs |
| 8 | PPA and optimization | Every claim links to a stored report |
| 9 | Pipelined processor | Passes its own tests; baseline untouched |
| 10 | Integration and documentation | A new user can install and run it |

Branches: `feature/*` -> `develop` -> `main`. Merges need the owner's approval.

## 8. Technical challenges

- **Pipeline and memory.** A 5-stage pipeline fetches and accesses data in the same
  cycle, but SAP-1 has one memory port. The Phase 9 design needs separate
  instruction and data ports, so its area is not directly comparable with SAP-1.
- **Hazards in an accumulator machine.** Nearly every instruction uses A, so
  dependencies are constant. Forwarding matters more here than in a register machine.
- **Fair PPA comparison.** The CPU is tiny (92 LUTs with the wrapper), so tool noise can
  hide small gains. Compare with the same tool, version, part and constraints.
- **Yosys is not Vivado.** Yosys gives LUT estimates for 7-series parts but no
  post-route timing. The two must never be mixed in one table.
- **Power.** There is no board and no switching data, so power will not be reported.
