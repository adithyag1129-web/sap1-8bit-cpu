// Self-checking testbench for the pipeline: one small program per hazard, with the answer
// and the exact number of clock cycles worked out by hand.
//
// Cycles from reset to halted = 4 to fill the pipeline + 1 per instruction (HLT included)
//                               + 1 per stall + 1 per jump taken
`timescale 1ns/1ps
module tb_pipeline;
  logic       clk, rst;
  logic [7:0] out;
  logic       halted;
  integer     errors, tests, cycles, stalls, flushes;

  cpu #(.INIT_FILE("")) dut (.clk(clk), .rst(rst), .out(out), .halted(halted));

  initial clk = 1'b0;
  always #5 clk = ~clk;

  task check(input string name, input string what, input integer got, input integer want);
    begin
      tests++;
      if (got !== want) begin
        errors++;
        $display("  mismatch in '%s': %s is %0d, expected %0d", name, what, got, want);
      end
    end
  endtask

  // Load a program into both memories while in reset. Address 0 is the leftmost byte.
  // On a clock edge: Verilator 5.020 does not show the rest of the design a memory that
  // only a task writes.
  logic         load = 1'b0;
  logic [127:0] program_bytes;
  always @(posedge clk)
    if (load)
      for (int i = 0; i < 16; i++) begin
        dut.u_imem.mem[i] <= program_bytes[127 - 8*i -: 8];
        dut.u_dmem.mem[i] <= program_bytes[127 - 8*i -: 8];
      end

  task start(input logic [127:0] image);
    begin
      @(negedge clk); rst = 1'b1;         // a store may still finish at the next edge
      @(negedge clk); load = 1'b1; program_bytes = image;
      @(negedge clk); load = 1'b0;
      @(negedge clk); rst = 1'b0;         // the checker has copied the memory by now
      cycles = 0; stalls = 0; flushes = 0;
    end
  endtask

  task run(input string name, input logic [127:0] image, input integer a, input integer o,
           input integer want_stalls, input integer want_flushes, input integer want_cycles);
    begin
      start(image);
      while (halted !== 1'b1 && cycles < 1000) begin
        #1;
        stalls  += dut.stall ? 1 : 0;
        flushes += dut.jump ? 1 : 0;
        @(posedge clk); #1;
        cycles++;
        @(negedge clk);
      end
      check(name, "A", dut.a, a);
      check(name, "OUT", out, o);
      check(name, "stalls", stalls, want_stalls);
      check(name, "flushes", flushes, want_flushes);
      check(name, "cycles", cycles, want_cycles);
      repeat (8) @(posedge clk);            // nothing may change after HLT
      #1;
      check(name, "A after HLT", dut.a, a);
      check(name, "OUT after HLT", out, o);
      check(name, "halted", halted, 1);
      $display("%-34s A=%3d OUT=%3d stalls=%0d flushes=%0d cycles=%0d", name, dut.a, out,
               stalls, flushes, cycles);
    end
  endtask

  // Fibonacci: record every OUT
  integer count;
  integer got [0:31];
  integer fibonacci [0:13] = '{0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233};
  logic   recording;
  always @(posedge clk)
    if (recording && !rst && dut.wb_out) begin
      if (count < 32) got[count] = dut.wb_value;
      count++;
    end

  initial begin
    errors = 0; tests = 0; count = 0; recording = 1'b0; rst = 1'b1;

    //                                   address: 0 1 2 3 4 5 6 7 8 9 A B C D E F       A  OUT st fl cycles
    run("no hazard",                      128'h55000000E0F00000_0000000000000000,        5,   5, 0, 0, 10);
    run("A forwarded from MEM",           128'h532FF00000000000_0000000000000004,        7,   0, 0, 0, 7);
    run("A forwarded from WB",            128'h53002FF000000000_0000000000000004,        7,   0, 0, 0, 8);
    run("A already written",              128'h5300002FF0000000_0000000000000004,        7,   0, 0, 0, 9);
    run("the newest A is used",           128'h51522FF000000000_0000000000000004,        6,   0, 0, 0, 8);
    run("load used by the next one",      128'h1E3FF00000000000_0000000000000904,        5,   0, 0, 0, 7);
    run("OUT right after ADD",            128'h1E2FE0F000000000_0000000000001405,       25,  25, 0, 0, 8);
    run("RAM forwarded from EX",          128'h594E2EF000000000_0000000000000000,       18,   0, 0, 0, 8);
    run("RAM forwarded from MEM",         128'h594E512EF0000000_0000000000000000,       10,   0, 0, 0, 9);
    run("RAM already written",            128'h594E51002EF00000_0000000000000000,       10,   0, 0, 0, 10);
    run("store to another address",       128'h594D2EF000000000_0000000000000100,       10,   0, 0, 0, 8);
    run("JC waits for ADD, taken",        128'h1E2F7551F057F000_000000000000C864,        7,   0, 1, 1, 11);
    run("JC waits for ADD, not taken",    128'h1E2F7551F057F000_0000000000000101,        1,   0, 1, 0, 10);
    run("JC one later does not wait",     128'h1E2F007651F057F0_000000000000C864,        7,   0, 0, 1, 11);
    run("JZ waits for SUB, taken",        128'h1E3F8551F057F000_0000000000000505,        7,   0, 1, 1, 11);
    run("JZ waits for SUB, not taken",    128'h1E3F8551F057F000_0000000000000604,        1,   0, 1, 0, 10);
    run("LDI does not change the flags",  128'h1E2F507651F057F0_000000000000C864,        7,   0, 0, 1, 11);
    run("JMP removes the next one",       128'h6351F057F0000000_0000000000000000,        7,   0, 0, 1, 8);
    run("a removed STA does not write",   128'h624F1FF000000000_0000000000000009,        9,   0, 0, 1, 8);
    run("jump straight to a jump",        128'h62F064F057F00000_0000000000000000,        7,   0, 0, 2, 10);
    run("nothing runs after HLT",         128'h54F04FE051000000_0000000000000009,        4,   0, 0, 0, 6);
    check("nothing runs after HLT", "RAM 15", dut.u_dmem.mem[15], 9);
    run("PC wraps from 15 to 0",          128'h741D2D6FF0000000_000000000080005C,       12,   0, 0, 2, 13);

    // Reset in the middle of a loop, with every stage busy
    start(128'h512E6100_00000000_00000000_00000100);
    repeat (13) @(posedge clk);
    @(negedge clk); rst = 1'b1; @(posedge clk); #1;
    check("reset while busy", "A", dut.a, 0);
    check("reset while busy", "halted", halted, 0);
    check("reset while busy", "stages in use", {dut.id_valid, dut.ex_writes_a, dut.mem_writes_a,
                                                dut.wb_writes_a}, 0);

    recording = 1'b1;
    run("Fibonacci",                      128'h514E504FE01E2F4E_E01F2E7D63F00000,      121, 233, 7, 7, 91);
    check("Fibonacci", "number of OUTs", count, 14);
    for (int i = 0; i < 14; i++) check("Fibonacci", "OUT", got[i], fibonacci[i]);

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
