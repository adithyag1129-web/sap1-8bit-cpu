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

- **Removing the B register makes the CPU slower overall.** It saves 14 cycles, but one
  cycle must now read RAM, add and set the flags, so the clock is slower. The difference
  is small: one 0.1 ns step in the clock search would reverse it. What the change does
  save is 9 flip-flops.
- **Direct fetch alone is the best of the four.** The clock is slightly slower, but
  every instruction takes one cycle less.
- **Both together are worse than direct fetch alone.** The fewest cycles do not make up
  for the slowest clock.

Place and route results vary, so treat clock differences of a few percent as noise. The
reports, with every period tried, are in `ppa/reports`.
