// Self-checking testbench: power-up, step rate, Fibonacci on the LEDs, bouncing button
`timescale 1ns/1ps
module tb_fpga_top;
  localparam int STEP_DIV = 5, RELEASE_CYCLES = 40;   // small, to keep this short

  logic       clk, btn;
  logic [7:0] led;
  integer     errors, tests, count;
  integer     got [0:31];
  integer     want [0:13] = '{0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233};
  realtime    last_step;

  fpga_top #(.STEP_DIV(STEP_DIV), .RELEASE_CYCLES(RELEASE_CYCLES)) dut
    (.clk(clk), .btn_reset(btn), .led(led));

  initial clk = 1'b0;
  always #5 clk = ~clk;

  task check(input string what, input integer g, input integer w);
    begin
      tests++;
      if (g !== w) begin
        errors++;
        if (errors <= 10)
          $display("  mismatch at %0t (%s): got %0d, expected %0d", $time, what, g, w);
      end
    end
  endtask

  // Every CPU clock while running must come exactly STEP_DIV board clocks after the last
  always @(posedge dut.cpu_clk) begin
    if (dut.rst !== 1'b0) last_step = 0;
    else begin
      if (last_step != 0) check("step spacing", $rtoi($realtime - last_step + 0.5), STEP_DIV * 10);
      last_step = $realtime;
      if (dut.u_cpu.out_load) begin
        #1;
        if (count < 32) got[count] = led;
        count++;
      end
    end
  end

  // Reset must stay on until the button has been up for RELEASE_CYCLES
  task check_release;
    begin
      repeat (RELEASE_CYCLES - 2) begin @(posedge clk); #1 check("reset held", dut.rst, 1); end
      repeat (6) @(posedge clk);
      #1 check("reset released", dut.rst, 0);
      check("LEDs clear", led, 0);
    end
  endtask

  // Press or let go with contact bounce, not lined up with the clock
  task bounce(input logic final_level);
    begin
      repeat (6) begin btn = ~btn; #($urandom_range(150, 23)); end
      btn = final_level;
    end
  endtask

  task press;
    begin
      #3.3 bounce(1'b1);
      repeat (5) @(posedge clk);
      repeat (60) begin @(posedge clk); #1 check("held: reset", dut.rst, 1); check("held: LEDs", led, 0); end
      #2.7 bounce(1'b0);
      count = 0;
      check_release;
    end
  endtask

  task full_program(input string name);
    integer waited;
    begin
      waited = 0;
      while (!dut.u_cpu.halted && waited < 5000) begin @(posedge clk); #2; waited++; end
      repeat (100) @(posedge clk);
      #2;
      $write("%s:", name);
      for (int i = 0; i < count && i < 32; i++) $write(" %0d", got[i]);
      $display("");
      check("halted", dut.u_cpu.halted, 1);
      check("OUT count", count, 14);
      for (int i = 0; i < 14; i++) check("OUT value", got[i], want[i]);
      check("last value stays on LEDs", led, 233);
    end
  endtask

  initial begin
    errors = 0; tests = 0; count = 0; last_step = 0; btn = 1'b0;

    check_release;                         // power-up, button never touched
    full_program("after power-up");
    press;
    full_program("reset after halt");
    press;
    repeat (600) @(posedge clk);           // part-way through
    check("still running", dut.u_cpu.halted, 0);
    press;
    full_program("reset mid-program");

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
