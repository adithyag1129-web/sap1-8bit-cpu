# Interview questions about this design

Short answers, each checked against the RTL or a saved report in this repository.
Nothing here was measured on a real board.

## The CPU

**What is SAP-1?**
"Simple As Possible", a teaching CPU. This one has 8-bit data, 4-bit addresses, 16 bytes
of RAM shared by program and data, one bus, and 11 instructions.

**What happens during `ADD 15`?**
Five clock cycles. PC goes to the address register. RAM goes to the instruction register
and PC counts up. 15 goes to the address register. RAM goes to B. The ALU result goes to A
and the flags are stored.

**Why do instructions take 3, 4 or 5 cycles?**
The bus carries one value per cycle. Fetching needs two transfers. `LDI` needs one more,
`LDA` two more, `ADD` three more.

**Why is the bus a multiplexer and not tri-state?**
FPGAs have no tri-state wires inside. A multiplexer also makes it impossible for two
blocks to drive the bus at once.

**How does the control unit work?**
It is a state machine with six states: two for fetch, three for execute, one for halt.
From the state and the opcode it decides who drives the bus and who loads. Every output
gets a default first, so no latches appear.

**What does carry mean after `SUB`?**
Carry = 1 means there was no borrow, so A was at least as big as the operand. `JC` after
`SUB` is therefore "jump if A >= operand". ARM uses the same rule; x86 uses the opposite.

**Do `LDA` and `LDI` change the flags?**
No. Only `ADD` and `SUB` do. A loop can load a value between the `SUB` and the `JZ`.

**What happens with an unused opcode?**
9 to D act as `NOP`. It is defined behaviour and it is tested.

**Why is reset synchronous?**
All registers change only on the clock edge, so reset gets the same timing check as any
other signal. The board wrapper synchronizes the button and waits until it stops bouncing.

**Does reset clear the RAM?**
No. A program that changed itself does not get its original bytes back.

## The FPGA

**Why is there a BUFGCE instead of a clock divider?**
A counter output used as a clock would travel over ordinary wiring with a poor delay.
A clock buffer with an enable lets single pulses of the 100 MHz clock through on the
clock network, so the design stays in one clock domain.

**What limits the clock speed?**
The path from the A register through the ALU to the zero flag. In the ZedBoard build it
takes 5.8 ns, and the zero flag has to wait for all eight result bits.

**What is setup slack? Hold slack?**
Setup slack is the time left before the next edge when the slowest signal arrives. Hold
slack says the fastest signal does not arrive too early. A slower clock fixes setup, but
never hold.

**What does "out of context" mean in the size and speed results?**
The CPU was placed and routed alone, without pins or the board wrapper. That is fair for
comparing versions, but the numbers are not those of the whole board design.

**Was it tested on hardware?**
No. A bitstream exists, but it has never been loaded onto a board.

## Verification

**How do you know the CPU is correct?**
Four ways that do not depend on each other: a testbench for each module, random programs
compared with a separate model after every instruction, assertions that watch every
simulation, and formal proofs.

**What does the formal proof add over simulation?**
Simulation shows that the programs I tried work. The proof covers every program of any
length, because it shows that if one instruction ends correctly, the next one does too.

**What does the proof not cover?**
Timing, the board wrapper, and the difference between how Yosys and Vivado read the
code. It also assumes a reset at power-up.

**How do you know your checks work?**
By breaking the design on purpose. Tests remove a stall, a flush or a forwarding path and
expect a failure. This found a real mistake: an early version of the pipeline proof
passed on broken pipelines, because it assumed the thing it was proving.

**What is functional coverage?**
A list of situations the tests must reach, such as "JZ not taken" or "PC wraps from 15 to
0". Passing tests mean little if the interesting cases never happened.

## The faster versions

**Why remove the B register?**
RAM is read without a clock, so its output can feed the ALU directly. `ADD` and `SUB`
save a cycle. The price is a longer path: RAM and ALU now share one cycle.

**Why was MAR in the way of fetching?**
The baseline copies PC to the address register and only then reads RAM. Sending PC
straight to the RAM address saves one cycle on every instruction. The RAM address now
needs a choice between PC and MAR, yet the routed CPU got smaller: 51 LUTs instead of 61.

**Fewer cycles means faster, right?**
Only if the clock stays about as fast. Run time = cycles x clock period.
Removing the B register shows it: 276 cycles became 262, but the shortest clock period
grew from 4.4 to 4.7 ns. Total run time went from 1214.4 to 1231.4 ns, so it is slower
overall. The gap is only 1.4%, within the noise of place and route, so the honest summary
is "it saves 9 flip-flops and no time". Direct fetch alone was best with one memory:
203 x 4.5 ns = 913.5 ns.

## The pipeline

**What are the five stages?**
IF reads the instruction, ID decodes and reads data memory, EX calculates, MEM writes
data memory, WB writes A or the output.

**Why is data memory read in ID and not in MEM?**
`ADD 15` needs RAM[15] before the adder. Memory plays the role that the register file has
in a RISC pipeline. A nice result is that there is no load-use stall.

**Which hazards are there?**
Data: A, or a RAM byte, is needed before it was written. Forwarding solves both without
waiting. Flags: `JC` or `JZ` right behind `ADD` or `SUB` waits one cycle. Control: a taken
jump throws away one fetched instruction.

**Why forward from MEM before WB?**
Both may hold a new A. The one in MEM is younger, so it is the right one.

**Why is CPI not exactly 1?**
Stalls, taken jumps and filling the pipeline. The Fibonacci program runs 73 instructions
in 91 cycles: 4 to fill, 7 stalls and 7 taken jumps. That is 1.25, against 3.78 for the
baseline (276 cycles).

**What did the pipeline cost?**
74 LUTs instead of 61 and 74 flip-flops instead of 48. In return, Fibonacci takes
391.3 ns instead of 1214.4 ns. Separate program and data memories, more registers, and forwarding logic. Programs that
change their own instructions no longer work.

**Are five stages the right number here?**
Probably not. With one accumulator and a tiny memory, fewer stages might do as well. Five
stages were chosen to show the classic hazards. Shorter pipelines were not measured.

## Looking back

**What would you change first?**
More memory. 16 bytes for program and data is the tightest limit. It needs longer
addresses, so instructions of two bytes.

**What was the hardest bug?**
The proof that passed when it should not have. Clocked assertions are sampled one cycle
late in Yosys, so the assumption was about the same cycle as the property. Obviously false
properties showed the problem.

**How was AI used?**
The project was built with Claude Code as an assistant. It wrote much of the RTL, tests,
scripts and documentation. Be ready to explain every part yourself.
