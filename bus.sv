// Chunk 5: 8-bit shared bus, built as a multiplexer (no internal tri-states)
module bus
  import sap1_pkg::*;
(
  input  bus_sel_t   sel,       // which source drives the bus
  input  logic [3:0] pc,
  input  logic [7:0] ram,
  input  logic [3:0] operand,
  input  logic [7:0] a,
  input  logic [7:0] alu,
  output logic [7:0] data
);
  always_comb begin
    case (sel)
      BUS_PC:  data = {4'b0, pc};
      BUS_RAM: data = ram;
      BUS_IR:  data = {4'b0, operand};
      BUS_A:   data = a;
      BUS_ALU: data = alu;
      default: data = 8'h00;    // BUS_NONE and unused codes
    endcase
  end
endmodule
