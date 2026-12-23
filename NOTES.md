# SAP-1 notes

## Chunk 1: ALU (`alu.sv`)

The calculator. It adds or subtracts two 8-bit numbers. To subtract, it flips
every bit of B and adds 1, so one adder does both jobs. It also reports:

- **carry**: for add, the answer was bigger than 255. For subtract, 1 means A >= B.
- **zero**: the answer is 0.

It has no clock: the answer follows the inputs.

## Chunk 2: Register (`register.sv`)

Eight bits of memory. On each rising clock edge, `rst` clears it, otherwise
`load` stores `d`, otherwise it keeps its value. `WIDTH` makes other sizes.

## Chunk 3: Program counter (`program_counter.sv`)

The CPU's bookmark: the address (0 to 15) of the next instruction. On each
rising clock edge, the first of these that is on wins:

1. `rst`: go to 0
2. `load`: jump to the address on `d`
3. `inc`: add 1 (15 wraps to 0)

If none is on, it stays put.

## Chunk 4: RAM (`ram.sv`)

Sixteen boxes of 8 bits, holding both the program and its data. Reading is
immediate: put an address on `addr` and the byte appears on `q`. Writing
happens on the rising clock edge when `we` is 1.

`INIT_FILE` names a hex file to load at power-up, such as `fibonacci.mem`.
Reset does not reload it, so anything the program stored stays there.

## Chunk 5: Shared bus (`bus.sv`, `sap1_pkg.sv`)

The one road all data travels on. Only one part may drive it at a time, and
`sel` picks which: program counter, RAM, instruction operand, A register or ALU.
The 4-bit sources are padded with zeros on the left. With nothing selected it reads 0.

The original SAP-1 used tri-state chips. FPGAs have no tri-states inside, so
this is a multiplexer, which also means two parts can never fight over the bus.
`sap1_pkg.sv` holds the shared names for the bus sources and the opcodes.

## Chunk 6: Control unit (`control_unit.sv`)

The conductor. It does no maths itself; each clock cycle it tells the other
parts what to do. Every instruction starts with the same two fetch cycles:

| Cycle | What happens |
|---|---|
| FETCH1 | send the program counter to the RAM address register |
| FETCH2 | read the instruction from RAM, and add 1 to the program counter |

Then it looks at the opcode (decode) and runs one to three execute cycles:

| Instruction | EXEC1 | EXEC2 | EXEC3 | Total cycles |
|---|---|---|---|---|
| LDA | address | RAM to A | | 4 |
| ADD, SUB | address | RAM to B | ALU to A, store flags | 5 |
| STA | address | A to RAM | | 4 |
| LDI | operand to A | | | 3 |
| JMP | operand to PC | | | 3 |
| JC, JZ | operand to PC if the flag is 1 | | | 3 |
| OUT | A to output | | | 3 |
| NOP | nothing | | | 3 |
| HLT | stop until reset | | | 3 |

The carry and zero flags are remembered here. Only ADD and SUB change them, so
a jump can test a result even if other instructions ran in between.

## Chunk 7: Full CPU (`cpu.sv`)

All the chunks wired together around the bus. `register.sv` is used five times:

- **MAR** (4 bits): the address given to the RAM
- **IR**: the current instruction (upper half = opcode, lower half = operand)
- **A**: the working value, and where ALU answers go
- **B**: the second number for the ALU
- **OUT**: what the outside world sees

Example, `ADD 15`: fetch the instruction (2 cycles), send 15 to MAR, copy
RAM[15] to B, then copy A + B back to A and store the flags.

The test runs a small program for each instruction, then 300 random programs
next to a simple software model, then the Fibonacci program in `fibonacci.mem`:
0 1 1 2 3 5 8 13 21 34 55 89 144 233. The next sum, 377, does not fit in
8 bits, so carry is set, JC jumps to HLT and the CPU stops.

Synthesis (`run_synth.tcl`) turns the design into real FPGA parts:
61 LUTs, 48 flip-flops, no latches, no critical warnings.

## Chunk 8: FPGA wrapper (`fpga_top.sv`, `fpga_top.xdc`)

Fits the CPU to the ZedBoard. The board clock is 100 MHz, far too fast to watch,
so a counter lets one clock pulse through every 5,000,000: 20 CPU steps a second.
The pulses go through a clock buffer with an enable (BUFGCE), so the CPU files
did not have to change. `STEP_DIV` sets the speed.

- **LEDs LD0 to LD7** show the output register in binary (LD0 = 1, LD7 = 128).
  The program takes about 14 seconds and stops on 233 = 11101001.
- **Centre button** resets. Real buttons bounce, so reset ends only after the
  button has been up for 10 ms. The same circuit gives a reset at power-up.

`fpga_top.xdc` says which FPGA pin each signal uses and how fast the clock is.
Placed and routed (`run_impl.tcl`): 92 LUTs, 94 flip-flops, no latches, and
4.1 ns to spare out of the 10 ns clock period.

## Faster versions (`rtl_variants`)

Run time = clock cycles x clock period. Saving cycles only helps if the clock does not get
much slower.

- **No B register:** RAM feeds the ALU directly. ADD and SUB save a cycle, but one cycle
  must now read RAM and add. Slower overall: 1231.4 ns instead of 1214.4 ns.
- **Direct fetch:** the program counter addresses RAM itself. Every instruction saves a
  cycle and the clock hardly changes: 913.5 ns.
- **Both:** fewest cycles of the three, but the slowest clock: 1020.6 ns.

## Pipeline (`rtl_variants/pipeline`)

Like an assembly line: five instructions are in progress at once, each at a different
stage. Usually one finishes every cycle. Problems appear when one instruction needs
something that the one ahead has not finished:

- **Forwarding:** take the result straight from a later stage instead of waiting.
- **Stall:** JC or JZ right behind ADD or SUB waits one cycle for the flags.
- **Flush:** after a taken jump, the instruction already fetched is thrown away.

Fibonacci takes 91 cycles instead of 276, and 391.3 ns instead of 1214.4 ns. It needs two
memories, so a program can no longer change its own instructions.

## Formal proofs (`formal`)

A test tries examples. A proof shows that no example can fail. The idea: if the CPU is
right after one instruction, it is still right after the next, whatever that is. Then it
is right forever.

A proof can also be wrong. An early pipeline proof passed on broken pipelines because it
assumed what it had to prove. So the tests now break the CPU on purpose and check that
the proof fails.

## Before programming

**Check jumper J18 on the ZedBoard first.** It sets the voltage of the bank the
reset button is on, and `fpga_top.xdc` must match it. The current bitstream
was made for 1.8 V, and J18 has not been checked yet.

| J18 | Setting on the `btn_reset` line in `fpga_top.xdc` |
|---|---|
| 1.8 V | `LVCMOS18` (current) |
| 2.5 V | `LVCMOS25` |
| 3.3 V | `LVCMOS33` |

If you change it, regenerate the bitstream by running these in order:

    C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_impl.tcl
    C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_bitstream.tcl

The result is `fpga_impl\fpga_top.bit`.
