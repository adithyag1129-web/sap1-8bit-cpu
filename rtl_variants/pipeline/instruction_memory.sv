// 16 x 8 program memory of the pipeline. Read only: a program cannot change itself.
module instruction_memory #(
  parameter INIT_FILE = ""
) (
  input  logic [3:0] addr,
  output logic [7:0] q
);
  logic [7:0] mem [0:15];
  initial begin
    for (int i = 0; i < 16; i++) mem[i] = 8'h00;
    if (INIT_FILE != "") $readmemh(INIT_FILE, mem);
  end
  assign q = mem[addr];
endmodule
