# SAP-1 8-bit CPU in SystemVerilog

A small 8-bit computer based on the SAP-1 ("Simple As Possible") teaching
design, written in SystemVerilog and built for the ZedBoard FPGA board.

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
    BUS{{"8-bit shared bus (multiplexer)"}}

    PC["Program counter<br/>4-bit"] <--> BUS
    BUS --> MAR["Address register<br/>4-bit"]
    MAR -->|address| RAM["RAM<br/>16 x 8"]
    RAM <--> BUS
    BUS --> IR["Instruction register"]
    IR -->|operand| BUS
    BUS <--> A["A register"]
    BUS --> B["B register"]
    A --> ALU["ALU<br/>add / subtract"]
    B --> ALU
    ALU -->|result| BUS
    BUS --> OUT["Output register"]
    OUT --> LEDS["8 LEDs"]

    IR -->|opcode| CU["Control unit<br/>+ carry and zero flags"]
    ALU -->|carry, zero| CU
    CU -.->|control signals to every block| BUS
```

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

The wrapper slows the CPU to 20 steps per second so the LEDs can be followed.
LD0 to LD7 show the output in binary, and the centre button resets.

To build the bitstream, run `run_impl.tcl` and then `run_bitstream.tcl`. The
result is `fpga_impl/fpga_top.bit`.

**Before programming a board, check jumper J18.** The reset button is set up for
1.8 V. See "Before programming" in [NOTES.md](NOTES.md) for 2.5 V and 3.3 V.
