// 16 x 8 data memory of the pipeline: one read port for ID, one write port for MEM.
// Starts with the same bytes as the program memory, so data placed in a program is there.
module data_memory #(
  parameter INIT_FILE = ""
) (
  input  logic       clk,
  input  logic       we,
  input  logic [3:0] waddr,
  input  logic [7:0] d,
  input  logic [3:0] raddr,
  output logic [7:0] q
);
  logic [7:0] mem [0:15];
  initial begin
    for (int i = 0; i < 16; i++) mem[i] = 8'h00;
    if (INIT_FILE != "") $readmemh(INIT_FILE, mem);
  end
  always @(posedge clk)
    if (we) mem[waddr] <= d;
  assign q = mem[raddr];
endmodule
