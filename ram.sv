// Chunk 4: 16 x 8 RAM - holds the program and its data
// Write: on the rising clock edge.  Read: immediate (combinational).
module ram #(
  parameter INIT_FILE = ""     // hex file to preload, one byte per line. "" = all zeros
) (
  input  logic       clk,
  input  logic       we,       // 1 = store d at addr on the rising clock edge
  input  logic [3:0] addr,
  input  logic [7:0] d,
  output logic [7:0] q
);
  logic [7:0] mem [0:15];

  // Power-up contents. There is no reset: reset does not restore the program.
  initial begin
    for (int i = 0; i < 16; i++) mem[i] = 8'h00;
    if (INIT_FILE != "") $readmemh(INIT_FILE, mem);
  end

  // Plain 'always' (not always_ff) because the initial block also sets mem
  always @(posedge clk)
    if (we) mem[addr] <= d;

  assign q = mem[addr];
endmodule
