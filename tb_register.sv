// Self-checking testbench: 5 printed cases, then 1000 random cycles
`timescale 1ns/1ps
module tb_register;
  localparam int WIDTH = 8;

  logic             clk, rst, load;
  logic [WIDTH-1:0] d, q;
  logic [WIDTH-1:0] expected;   // what q should be after each rising edge
  integer           errors, tests;

  register #(.WIDTH(WIDTH)) dut (.clk(clk), .rst(rst), .load(load), .d(d), .q(q));

  // 10 ns clock: rises at 5, 15, 25... and falls at 10, 20, 30...
  initial clk = 1'b0;
  always #5 clk = ~clk;

  // Run one clock cycle: drive on the falling edge, check after the rising edge
  task cycle(input logic trst, input logic tload, input logic [WIDTH-1:0] td);
    begin
      @(negedge clk);
      rst = trst; load = tload; d = td;

      if (trst)       expected = '0;
      else if (tload) expected = td;

      @(posedge clk);
      #1;   // let q settle after the edge
      tests++;
      if (q !== expected) begin
        errors++;
        if (errors <= 10)
          $display("  mismatch at %0t: rst=%b load=%b d=%0d q=%0d expected=%0d",
                   $time, rst, load, d, q, expected);
      end
    end
  endtask

  // Same as cycle, but also print the result
  task show(input string name, input logic trst, input logic tload,
            input logic [WIDTH-1:0] td);
    begin
      cycle(trst, tload, td);
      $display("%-14s rst=%b load=%b d=%3d -> q=%3d (expected %3d)",
               name, rst, load, d, q, expected);
    end
  endtask

  initial begin
    errors = 0; tests = 0;
    rst = 1'b0; load = 1'b0; d = '0;

    show("reset",        1'b1, 1'b0, 8'd99);
    show("load 42",      1'b0, 1'b1, 8'd42);
    show("hold",         1'b0, 1'b0, 8'd77);
    show("load 200",     1'b0, 1'b1, 8'd200);
    show("reset + load", 1'b1, 1'b1, 8'd55);

    // Reset about 1 cycle in 8, load about 1 in 2, any data
    for (int i = 0; i < 1000; i++)
      cycle($urandom_range(7) == 0, $urandom_range(1) == 1, $urandom);

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
