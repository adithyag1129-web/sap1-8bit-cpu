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
