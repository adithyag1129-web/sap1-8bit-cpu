// Self-checking testbench: preload, write/read, timing of writes, random cycles
`timescale 1ns/1ps
module tb_ram;
  logic       clk, we;
  logic [3:0] addr;
  logic [7:0] d, q, q_blank;
  logic [7:0] model [0:15];      // what the RAM should contain
  integer     errors, tests;

  ram #(.INIT_FILE("fibonacci.mem")) dut (.clk(clk), .we(we), .addr(addr), .d(d), .q(q));
  ram blank (.clk(clk), .we(1'b0), .addr(addr), .d(d), .q(q_blank));   // no file: zeros

  initial clk = 1'b0;
  always #5 clk = ~clk;

  task check(input string what, input logic [7:0] got, input logic [7:0] want);
    begin
      tests++;
      if (got !== want) begin
        errors++;
        if (errors <= 10)
          $display("  mismatch at %0t (%s): addr=%0d got=%h expected=%h",
                   $time, what, addr, got, want);
      end
    end
  endtask

  // Read all 16 addresses between clock edges, so reads cannot depend on the clock
  task check_all(input string what);
    begin
      @(negedge clk); we = 1'b0;
      for (int i = 0; i < 16; i++) begin
        addr = i[3:0]; #0.1;
        check(what, q, model[i]);
      end
    end
  endtask

  // One clock cycle. The write must land on the rising edge, not before.
  task cycle(input logic twe, input logic [3:0] taddr, input logic [7:0] td);
    begin
      @(negedge clk);
      we = twe; addr = taddr; d = td;
      #1; check("before edge", q, model[taddr]);
      @(posedge clk);
      if (twe) model[taddr] = td;
      #1; check("after edge", q, model[taddr]);
    end
  endtask

  initial begin
    errors = 0; tests = 0;
    we = 1'b0; addr = 4'd0; d = 8'd0;

    // Written out here (not read from the file) so a bad preload is caught
    model = '{8'h51, 8'h4E, 8'h50, 8'h4F, 8'hE0, 8'h1E, 8'h2F, 8'h4E,
              8'hE0, 8'h1F, 8'h2E, 8'h7D, 8'h63, 8'hF0, 8'h00, 8'h00};
    check_all("preload");
    for (int i = 0; i < 16; i++) begin
      addr = i[3:0]; #0.1; check("no file", q_blank, 8'h00);
    end
    $display("preload checked: addr 0 = %h, addr 13 = %h", dut.mem[0], dut.mem[13]);

    cycle(1, 4'd3, 8'hAB);  $display("write AB to 3   -> q=%h (expected ab)", q);
    cycle(0, 4'd3, 8'h55);  $display("we=0, d=55      -> q=%h (expected ab)", q);
    check_all("one write changes one address");

    for (int i = 0; i < 16; i++) cycle(1, i[3:0], 8'hF0 ^ (i * 17));
    check_all("every address");

    for (int i = 0; i < 1000; i++) cycle($urandom_range(1) == 1, $urandom, $urandom);
    check_all("after random");

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
