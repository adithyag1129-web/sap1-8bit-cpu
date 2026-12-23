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
