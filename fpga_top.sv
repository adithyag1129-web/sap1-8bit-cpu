// Chunk 8: ZedBoard wrapper - runs the CPU slowly enough to watch on the LEDs
module fpga_top #(
  parameter int STEP_DIV       = 5_000_000,  // board clocks per CPU clock: 20 steps/second
  parameter int RELEASE_CYCLES = 1_000_000   // button must be up this long (10 ms)
) (
  input  logic       clk,        // 100 MHz board clock
  input  logic       btn_reset,  // centre button, 1 = pressed
  output logic [7:0] led         // CPU output register
);
  // Two flip-flops bring the button safely into this clock domain
  (* ASYNC_REG = "TRUE" *) logic btn_meta = 1'b0, btn_sync = 1'b0;
  always_ff @(posedge clk) begin
    btn_meta <= btn_reset;
    btn_sync <= btn_meta;
  end

  // Starting values give a clean reset at power-up, with no button press
  logic rst    = 1'b1;
  logic cpu_ce = 1'b1;
  logic [$clog2(RELEASE_CYCLES)-1:0] up_count = '0;
  logic [$clog2(STEP_DIV)-1:0]       div      = '0;

  always_ff @(posedge clk) begin
    if (btn_sync) begin                      // pressed, or bouncing: reset now
      rst      <= 1'b1;
      cpu_ce   <= 1'b1;                      // full speed, so reset acts at once
      up_count <= '0;
      div      <= '0;
    end else if (rst) begin                  // wait until it has stayed up
      up_count <= up_count + 1'b1;
      if (up_count == RELEASE_CYCLES - 2) cpu_ce <= 1'b0;   // stop the clock first,
      if (up_count == RELEASE_CYCLES - 1) rst    <= 1'b0;   // then release reset
    end else begin                           // running: one step every STEP_DIV
      cpu_ce <= (div == STEP_DIV - 1);
      div    <= (div == STEP_DIV - 1) ? '0 : div + 1'b1;
    end
  end

  // Clock buffer with enable: lets single clock pulses through without glitches
  logic cpu_clk;
  BUFGCE #(.SIM_DEVICE("7SERIES")) u_cpu_clk (.I(clk), .CE(cpu_ce), .O(cpu_clk));

  cpu u_cpu (.clk(cpu_clk), .rst(rst), .out(led), .halted());
endmodule
