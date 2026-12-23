# SAP-1 8-bit computer in SystemVerilog

Built one chunk at a time.

## Plan

1. ALU (done)
2. Registers (done)
3. Program counter (done)
4. RAM 16x8 (done)
5. Shared bus (done)
6. Control unit (done)
7. Full CPU (done, synthesizes cleanly for xc7z020clg484-1)
8. FPGA (done: bitstream generated for J18 = 1.8 V, not yet tried on the board)

## Rules

- Every chunk gets a module, a self-checking testbench and a `run_<name>.tcl`.
- Explain each chunk simply (see NOTES.md).
- Only change files inside this folder.

## Running a simulation

From this folder:

    C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_<name>.tcl

If Vivado says `'compile.bat' is not recognized`, the terminal has
`NoDefaultCurrentDirectoryInExePath` set (Claude Code does this). Clear it for
that command first: `Remove-Item Env:NoDefaultCurrentDirectoryInExePath`.
Run one Vivado simulation at a time.

`run_synth.tcl` synthesizes `cpu.sv` and reports latches and critical warnings.

`run_alu.tcl` recreates `alu_project`, which erases the implementation results in it.

`run_impl.tcl` places and routes `fpga_top.sv` for the ZedBoard, then
`run_bitstream.tcl` makes the bitstream. Results go in `fpga_impl`.
Check jumper J18 before programming (see NOTES.md).

Synthesis scripts must `cd` into their output folder before `synth_design`.
Otherwise Vivado deletes `fibonacci.mem` from this folder when it finishes.

## Architecture Studio

Plan and phases: `docs/ARCHITECTURE.md`. Tools: `studio/README.md`.

- Phases 1 to 7: pull requests #1 to #6. Phase 8 (variants, place and route, PPA tab): done.
- Phase 9 (5-stage pipeline in `rtl_variants/pipeline`): done.
- Phase 10 (Architectures tab, README, `docs/INTERVIEW.md`): done. No phases are left.
- Still open: nothing has been tested on a real board.
- The full pipeline proof needs several GB of memory. Let the GitHub checks run it.
- Variants are in `rtl_variants/`, reports in `ppa/reports`. After changing a variant or
  `ppa/ppa.tcl`, run `python ppa/run_ppa.py <version>`, then record the cycles (below).
  Run at most two at a time: each Vivado needs over 1 GB of memory.
- `python -m sap1studio ppa --record-cycles` needs Verilator and git, so run it in WSL.
- The RTL in this folder is the baseline. Do not move or rewrite it.
- Show only values that come from the Verilated RTL. Python models are for tests.
- Never invent synthesis, timing or power numbers.
- Branch from `develop` as `feature/*` or `fix/*`, and open a pull request to `develop`.
- Merging any pull request needs the owner's explicit approval. Never push to `main`.
