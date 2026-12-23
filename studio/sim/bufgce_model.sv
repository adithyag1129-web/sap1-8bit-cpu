// Simulation stand-in for the Xilinx BUFGCE clock buffer. Never synthesized.
// The enable is captured while the clock is low, so a pulse is never cut short.
module BUFGCE #(
  parameter SIM_DEVICE = "7SERIES"
) (
  input  logic I,
  input  logic CE,
  output logic O
);
  logic enabled;
  always_latch if (!I) enabled = CE;
  assign O = I & enabled;
endmodule
