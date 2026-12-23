# Versions of the SAP-1

The baseline is the RTL in the repository root and is never edited. Each folder here
holds only the files that differ; every other file comes from the baseline.

| Folder | Change | Cycles: short / LDA, STA / ADD, SUB |
|---|---|---|
| (baseline) | | 3 / 4 / 5 |
| `no_b` | No B register: ADD and SUB feed the RAM output straight to the ALU | 3 / 4 / 4 |
| `direct_fetch` | The fetch addresses RAM with the program counter, without loading MAR first | 2 / 3 / 4 |
| `combined` | Both | 2 / 3 / 3 |

"Short" means NOP, LDI, JMP, JC, JZ, OUT and HLT.

Every version runs the same 11 instructions with the same results. From `studio`:

    python -m sap1studio verify --variant combined

compares it with the instruction set on random programs, watches the assertions, and
proves the same properties as for the baseline. Only the expected cycle counts, and
where the checks read the operand and the address, are different.

## `pipeline`: five stages

The same 11 instructions with up to five in progress at once.

| Stage | Work |
|---|---|
| IF | Read the instruction at PC |
| ID | Decode, read data memory, decide jumps |
| EX | Add, subtract or pass a value on. ADD and SUB set the flags |
| MEM | STA writes data memory |
| WB | Write A or the output register, or halt |

`ADD n` needs `RAM[n]` before the adder, so data memory is read in ID, the way a register
machine reads its registers. That is why nothing ever waits for a load.

| Hazard | Example | What happens | Cost |
|---|---|---|---|
| A is needed before WB wrote it | `LDI 3` then `ADD 15` | Forward from MEM or WB to EX | none |
| `RAM[n]` is needed before STA wrote it | `STA 14` then `ADD 14` | Forward from EX or MEM to ID | none |
| The flags are needed before EX set them | `ADD 15` then `JC 4` | Stall | 1 cycle |
| The instruction behind a taken jump | `JMP 3` | Flush it | 1 cycle |

A program of N instructions takes 4 + N + stalls + taken jumps clock cycles.

**Programs that change their own instructions are not supported.** The SAP-1 has one
memory. The pipeline has a program memory and a data memory, loaded with the same 16
bytes, and STA only writes the data memory. If a program stores to an address and then
runs it, the SAP-1 runs the new byte and the pipeline runs the old one. The random tests
leave such programs out and report how many.

This is a study, not the best design for this instruction set. With a single accumulator
and a tiny memory, a pipeline with fewer stages might do as well with less hardware. That
was not built or measured.

Checks: `run_pipeline.tcl` in Vivado, or from `studio`:

    python -m sap1studio verify --variant pipeline

`tb_pipeline.sv` tests each hazard on its own with answers and cycle counts worked out by
hand. `pipeline_checks.sv` runs a one-instruction-at-a-time model beside the pipeline and
compares every instruction, its results and its exact finishing cycle. The same file is
used for the formal proof.

## Results

Vivado 2020.2, `xc7z020clg484-1`, the CPU alone (out of context), placed and routed with
the same settings. Size is with a 10 ns clock. Cycles are for the Fibonacci program,
counted on the RTL in Verilator. Not tested on a real board; power is not reported.

| Version | LUTs | Flip-flops | Shortest period that met timing | Cycles | Total run time (cycles x period) | Against the baseline |
|---|---|---|---|---|---|---|
| Baseline | 61 | 48 | 4.4 ns (227.3 MHz) | 276 | 1214.4 ns | |
| `no_b` | 59 | 39 | 4.7 ns (212.8 MHz) | 262 | 1231.4 ns | **1.4% slower** |
| `direct_fetch` | 51 | 47 | 4.5 ns (222.2 MHz) | 203 | 913.5 ns | 24.8% faster |
| `combined` | 53 | 38 | 5.4 ns (185.2 MHz) | 189 | 1020.6 ns | 16.0% faster |
| `pipeline` (two memories) | 74 | 74 | 4.3 ns (232.6 MHz) | 91 | 391.3 ns | 67.8% faster |

- **Removing the B register makes the CPU slower overall.** It saves 14 cycles, but one
  cycle must now read RAM, add and set the flags, so the clock is slower. The difference
  is small: one 0.1 ns step in the clock search would reverse it. What the change does
  save is 9 flip-flops.
- **Direct fetch alone is the best version with one memory.** The clock is slightly slower, but
  every instruction takes one cycle less.
- **Both together are worse than direct fetch alone.** The fewest cycles do not make up
  for the slowest clock.
- **The pipeline is 3.1 times as fast as the baseline, and bigger:** 21% more LUTs and 54%
  more flip-flops. Nearly all of the speed comes from fewer cycles per instruction (1.25
  instead of 3.78), not from the clock.
- **The pipeline is not a like-for-like swap.** It has two 16-byte memories, so it can read
  an instruction and data in the same cycle. The SAP-1 cannot. The pipeline's program memory is
  read only.

Place and route results vary, so treat clock differences of a few percent as noise. The
reports, with every period tried, are in `ppa/reports`.
