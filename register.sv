// Chunk 2: register with synchronous reset and load enable
module register #(
  parameter int WIDTH = 8
) (
  input  logic             clk,
  input  logic             rst,   // synchronous, active high, wins over load
  input  logic             load,  // 1 = store d on the rising clock edge
  input  logic [WIDTH-1:0] d,
  output logic [WIDTH-1:0] q
);
  always_ff @(posedge clk) begin
    if (rst)       q <= '0;
    else if (load) q <= d;
    // otherwise q holds its value
  end
endmodule
