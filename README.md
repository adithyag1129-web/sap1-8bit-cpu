# SAP-1 8-bit CPU in SystemVerilog

- An 8-bit CPU with 11 instructions, based on the SAP-1 ("Simple As Possible") teaching design
- Architecture Studio: write, run and debug programs on the real RTL in a browser
- Self-checking testbenches, all passing, including 300 random programs checked against a software model
- Formally proved: every instruction does what the instruction set says, for any program of any length
- Meets 100 MHz on a Zynq-7020 (ZedBoard) with 92 LUTs and 94 flip-flops

> **Not tested on a real board yet.** Everything below comes from simulation
> and from Vivado's place-and-route reports. A bitstream has been generated,
> but it has never been loaded onto a ZedBoard.

## What it is

- 8-bit data, 4-bit addresses, 16 bytes of RAM shared by program and data
- One shared 8-bit bus, built as a multiplexer (no internal tri-states)
- 11 instructions, each taking 3 to 5 clock cycles
- Carry and zero flags with conditional jumps, so programs can loop and stop

## Block diagram

```mermaid
flowchart LR
    CU["Control unit<br/>+ carry and zero flags"]
    BUS{{"8-bit shared bus<br/>(multiplexer)"}}
    PC["Program counter<br/>4-bit"]
    MAR["Address register<br/>4-bit"]
    RAM["RAM<br/>16 x 8"]
    IR["Instruction register"]
    A["A register"]
    B["B register"]
    ALU["ALU<br/>add / subtract"]
    OUT["Output register"]
    LEDS["8 LEDs"]

    PC <--> BUS
    BUS --> MAR
    MAR -->|address| RAM
    RAM <--> BUS
    BUS --> IR
    IR -->|operand| BUS
    BUS <--> A
    BUS --> B
    A --> ALU
    B --> ALU
    ALU -->|result| BUS
    BUS --> OUT
    OUT --> LEDS

    IR -->|opcode| CU
    ALU -->|carry, zero| CU

    CU -.->|count, jump| PC
    CU -.->|load| MAR
    CU -.->|write| RAM
    CU -.->|load| IR
    CU -.->|load| A
    CU -.->|load| B
    CU -.->|subtract| ALU
    CU -.->|load| OUT
    CU -.->|source select| BUS
```

Solid lines carry data. Dotted lines are control signals.

| File | Part |
|---|---|
| `alu.sv` | 1. ALU |
| `register.sv` | 2. Register (used for the address, instruction, A, B and output registers) |
| `program_counter.sv` | 3. Program counter |
| `ram.sv` | 4. RAM |
| `bus.sv`, `sap1_pkg.sv` | 5. Shared bus, and names shared between modules |
| `control_unit.sv` | 6. Control unit |
| `cpu.sv` | 7. Full CPU |
| `fpga_top.sv`, `fpga_top.xdc` | 8. ZedBoard wrapper and pin constraints |

[NOTES.md](NOTES.md) explains each part in simple terms.

## Instructions

Each instruction is one byte: the upper 4 bits are the opcode and the lower 4
bits are the operand `n`.

| Opcode | Name | What it does | Cycles |
|---|---|---|---|
| `0` | NOP | Nothing | 3 |
| `1` | LDA n | A = RAM[n] | 4 |
| `2` | ADD n | A = A + RAM[n], sets the flags | 5 |
| `3` | SUB n | A = A - RAM[n], sets the flags | 5 |
| `4` | STA n | RAM[n] = A | 4 |
| `5` | LDI n | A = n | 3 |
| `6` | JMP n | Jump to address n | 3 |
| `7` | JC n | Jump to n if carry is 1 | 3 |
| `8` | JZ n | Jump to n if zero is 1 | 3 |
| `E` | OUT | Output register = A | 3 |
| `F` | HLT | Stop until reset | 3 |

Opcodes `9` to `D` are unused and act as NOP. Only ADD and SUB change the
flags. After SUB, carry = 1 means there was no borrow (A was at least RAM[n]).

## Fibonacci program

`fibonacci.mem` is loaded into RAM at power-up:

| Address | Byte | Instruction | Purpose |
|---|---|---|---|
| 0 | `51` | LDI 1 | |
| 1 | `4E` | STA 14 | y = 1 |
| 2 | `50` | LDI 0 | |
| 3 | `4F` | STA 15 | x = A (loop starts here) |
| 4 | `E0` | OUT | show x |
| 5 | `1E` | LDA 14 | |
| 6 | `2F` | ADD 15 | |
| 7 | `4E` | STA 14 | y = y + x |
| 8 | `E0` | OUT | show y |
| 9 | `1F` | LDA 15 | |
| 10 | `2E` | ADD 14 | A = x + y |
| 11 | `7D` | JC 13 | stop if it no longer fits in 8 bits |
| 12 | `63` | JMP 3 | otherwise repeat |
| 13 | `F0` | HLT | |
| 14, 15 | `00` | data | y and x |

Output: `0 1 1 2 3 5 8 13 21 34 55 89 144 233`, then it halts. The next number,
377, does not fit in 8 bits.

## Running the simulations

You need Vivado (made with 2020.2). From this folder, in a Windows terminal:

    C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_cpu.tcl

Each testbench checks itself and ends with one `PASS` or `FAILED` line. Run one
at a time. The scripts are `run_alu.tcl`, `run_register.tcl`,
`run_program_counter.tcl`, `run_ram.tcl`, `run_bus.tcl`,
`run_control_unit.tcl`, `run_cpu.tcl` and `run_fpga_top.tcl`.

Each script recreates its own `<name>_project` folder, replacing anything in it.

## Test results

| Chunk | Result | Tests |
|---|---|---|
| 1. ALU | PASS | 131,072 |
| 2. Register | PASS | 1,005 |
| 3. Program counter | PASS | 1,048 |
| 4. RAM 16x8 | PASS | 2,116 |
| 5. Shared bus | PASS | 4,008 |
| 6. Control unit | PASS | 7,912 |
| 7. Full CPU | PASS | 224,112 |
| 8. FPGA wrapper | PASS | 1,576 |

The ALU test tries every input combination. The CPU test covers every
instruction, then compares 300 random programs with a software model after each
instruction, then runs the Fibonacci program. The FPGA wrapper test uses much
shorter delays than the real board.

## FPGA results

Vivado 2020.2 place-and-route for the ZedBoard (`xc7z020clg484-1`). These are
tool reports, not measurements from a board.

| | |
|---|---|
| Clock | 100 MHz, timing met |
| Spare time (setup) | 4.112 ns of 10 ns |
| Spare time (hold) | 0.083 ns |
| Size | 92 LUTs, 94 flip-flops |
| Latches, routing errors, critical warnings | 0 |

### Why 100 MHz, if the CPU runs at 20 steps per second?

They measure different things. 100 MHz is how fast the circuit is able to work.
20 steps per second is how often the wrapper lets it take a step, so that a
person can follow the LEDs.

The CPU does not get a slow clock. A clock buffer with an enable (BUFGCE) passes
one pulse of the 100 MHz clock out of every 5,000,000 and blocks the rest. Vivado
does not know that the steps are far apart, so it checks the CPU as if every
pulse could get through.

The routed design confirms this:

- All 55 clocked cells in the CPU are timed on the 100 MHz clock.
- Paths between them must finish within one 10 ns period. No multicycle or
  false-path exceptions relax them.
- The slowest path in the whole design is inside the CPU: from the A register,
  through the ALU, to the zero flag. It takes 5.8 ns and has 4.112 ns to spare.

Only the reset button input and the LED outputs are left out of the timing check,
because a person pressing a button or watching a light needs no exact timing.

### On the board

LD0 to LD7 show the output in binary, and the centre button resets.

To build the bitstream, run `run_impl.tcl` and then `run_bitstream.tcl`. The
result is `fpga_impl/fpga_top.bit`.

**Before programming a board, check jumper J18.** The reset button is set up for
1.8 V. See "Before programming" in [NOTES.md](NOTES.md) for 2.5 V and 3.3 V.

## Formal verification

Simulation shows that the tested programs work. A formal proof covers every program.
SymbiYosys (Yosys, with the cvc5 and z3 solvers) proves this for the baseline and for
each version below:

| Proof | Result |
|---|---|
| Every instruction gives the right registers, flags, memory and cycle count, for any program of any length | PASS |
| RAM returns the last value written, for any length of time | PASS |
| Every kind of check can really be reached | PASS |

The proofs assume a reset at power-up. They cover the logic, not the timing or the board
wrapper. For the pipeline the RAM is part of the first proof. Details are in
[studio/README.md](studio/README.md#verification).

## Architecture Studio

![The workbench partway through an ADD instruction](docs/images/workbench.png)

An assembler, a debugger that runs this repository's RTL in Verilator, a verification
dashboard, and a comparison of five versions of the CPU. See
[studio/README.md](studio/README.md) to install it.

## Faster versions

Vivado 2020.2 place-and-route of the CPU alone, without the ZedBoard wrapper, so these
numbers do not compare with the table above. Cycles are for the Fibonacci program, counted
in Verilator. **Not tested on a real board.**

| Version | LUTs | Flip-flops | Shortest clock period | Cycles | Total run time |
|---|---|---|---|---|---|
| Baseline | 61 | 48 | 4.4 ns | 276 | 1214.4 ns |
| No B register | 59 | 39 | 4.7 ns | 262 | 1231.4 ns, slower |
| Direct fetch | 51 | 47 | 4.5 ns | 203 | 913.5 ns |
| Both | 53 | 38 | 5.4 ns | 189 | 1020.6 ns |
| 5-stage pipeline | 74 | 74 | 4.3 ns | 91 | 391.3 ns |

Removing the B register saves cycles but slows the clock, so it is slower overall. The
1.4% difference is within the noise of place and route. The pipeline has two memories
where the SAP-1 has one, so it is not a like-for-like swap, and it cannot run programs
that change their own instructions. More in [rtl_variants](rtl_variants/README.md).

[docs/INTERVIEW.md](docs/INTERVIEW.md) has likely questions about the design, with short
answers.

## How this was built

This project was developed with [Claude Code](https://claude.com/claude-code) as
an AI assistant. It helped write the SystemVerilog, testbenches, Vivado scripts
and documentation, and ran the simulations and FPGA build.

It was built one chunk at a time, starting from the ALU, with each chunk's
testbench passing before the next one was started.
