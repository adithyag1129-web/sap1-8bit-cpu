// Self-checking testbench: every select code, with fixed and random sources
`timescale 1ns/1ps
module tb_bus;
  import sap1_pkg::*;

  bus_sel_t   sel;
  logic [3:0] pc, operand;
  logic [7:0] ram, a, alu, data;
  integer     errors, tests;

  bus dut (.sel(sel), .pc(pc), .ram(ram), .operand(operand), .a(a), .alu(alu), .data(data));

  task check(input logic [2:0] code);
    logic [7:0] want;
    begin
      sel = bus_sel_t'(code);
      #1;
      // Plain numbers on purpose, so a wrong code in the package is caught too
      want = 8'd0;
      if (code == 1) want = pc;
      if (code == 2) want = ram;
      if (code == 3) want = operand;
      if (code == 4) want = a;
      if (code == 5) want = alu;
      tests++;
      if (data !== want) begin
        errors++;
        if (errors <= 10)
          $display("  mismatch: sel=%0d data=%h expected=%h", code, data, want);
      end
    end
  endtask

  initial begin
    errors = 0; tests = 0;

    // All sources different, so picking the wrong one always shows
    pc = 4'h1; ram = 8'h22; operand = 4'h3; a = 8'h44; alu = 8'h55;
    for (int s = 0; s < 8; s++) begin
      check(s[2:0]);
      $display("sel=%0d -> data=%h", sel, data);
    end

    for (int i = 0; i < 500; i++) begin
      pc = $urandom; ram = $urandom; operand = $urandom; a = $urandom; alu = $urandom;
      for (int s = 0; s < 8; s++) check(s[2:0]);
    end

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
