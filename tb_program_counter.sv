// Self-checking testbench: directed cases, full count with wrap, random cycles
`timescale 1ns/1ps
module tb_program_counter;
  logic       clk, rst, load, inc;
  logic [3:0] d, q, expected;
  integer     errors, tests;

  program_counter dut (.clk(clk), .rst(rst), .load(load), .inc(inc), .d(d), .q(q));

  initial clk = 1'b0;
  always #5 clk = ~clk;

  // Drive on the falling edge, check after the rising edge
  task cycle(input logic trst, input logic tload, input logic tinc, input logic [3:0] td);
    begin
      @(negedge clk);
      rst = trst; load = tload; inc = tinc; d = td;
      if (trst)       expected = 4'd0;
      else if (tload) expected = td;
      else if (tinc)  expected = (expected == 4'd15) ? 4'd0 : expected + 4'd1;
      @(posedge clk);
      #1;
      tests++;
      if (q !== expected) begin
        errors++;
        if (errors <= 10)
          $display("  mismatch at %0t: rst=%b load=%b inc=%b d=%0d q=%0d expected=%0d",
                   $time, rst, load, inc, d, q, expected);
      end
    end
  endtask

  task show(input string name, input logic trst, input logic tload,
            input logic tinc, input logic [3:0] td);
    begin
      cycle(trst, tload, tinc, td);
      $display("%-14s rst=%b load=%b inc=%b d=%2d -> q=%2d (expected %2d)",
               name, rst, load, inc, d, q, expected);
    end
  endtask

  initial begin
    errors = 0; tests = 0;
    rst = 1'b0; load = 1'b0; inc = 1'b0; d = 4'd0;

    show("reset",        1, 0, 0, 4'd9);
    show("count",        0, 0, 1, 4'd9);
    show("hold",         0, 0, 0, 4'd9);
    show("jump to 14",   0, 1, 0, 4'd14);
    show("count to 15",  0, 0, 1, 4'd3);
    show("wrap to 0",    0, 0, 1, 4'd3);
    show("load + inc",   0, 1, 1, 4'd6);
    show("reset + all",  1, 1, 1, 4'd6);

    for (int i = 0; i < 40; i++) cycle(0, 0, 1, 4'd5);   // several full laps

    for (int i = 0; i < 1000; i++)
      cycle($urandom_range(15) == 0, $urandom_range(3) == 0, $urandom_range(1) == 1, $urandom);

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
