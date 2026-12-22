// Self-checking testbench: tries every input combination
`timescale 1ns/1ps
module tb_alu;
  logic [7:0] a, b, result;
  logic       sub, carry, zero;
  integer     errors, tests;
  integer     expected;
  logic       exp_carry;

  alu dut (.a(a), .b(b), .sub(sub), .result(result), .carry(carry), .zero(zero));

  // Apply one input set and print it (easy to follow in the waveform)
  task show(input [7:0] ta, input [7:0] tb, input ts);
    begin
      a = ta; b = tb; sub = ts; #10;
      $display("%3d %s %3d = %3d  carry=%b zero=%b",
               a, sub ? "-" : "+", b, result, carry, zero);
    end
  endtask

  initial begin
    errors = 0; tests = 0;

    show(8'd5,   8'd3, 1'b0);
    show(8'd5,   8'd3, 1'b1);
    show(8'd3,   8'd5, 1'b1);
    show(8'd255, 8'd1, 1'b0);
    show(8'd7,   8'd7, 1'b1);

    // 2 x 256 x 256 = 131072 checks. #0.001 (1 ps) keeps total time short.
    for (int s = 0; s < 2; s++)
      for (int i = 0; i < 256; i++)
        for (int j = 0; j < 256; j++) begin
          sub = s[0]; a = i[7:0]; b = j[7:0]; #0.001;
          expected  = (s == 1) ? (i - j) : (i + j);
          exp_carry = (s == 1) ? (i >= j) : (expected > 255);
          tests++;
          if (result !== expected[7:0] || carry !== exp_carry ||
              zero !== (expected[7:0] == 8'd0)) begin
            errors++;
            if (errors <= 10)
              $display("FAIL a=%0d b=%0d sub=%b result=%0d carry=%b zero=%b",
                       a, b, sub, result, carry, zero);
          end
        end

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
