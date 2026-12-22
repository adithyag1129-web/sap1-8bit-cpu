// Chunk 3: 4-bit program counter - holds the address of the next instruction
module program_counter (
  input  logic       clk,
  input  logic       rst,    // synchronous, active high, wins over everything
  input  logic       load,   // 1 = jump: take the address on d (wins over inc)
  input  logic       inc,    // 1 = count up by one (15 wraps to 0)
  input  logic [3:0] d,
  output logic [3:0] q
);
  always_ff @(posedge clk) begin
    if (rst)       q <= 4'd0;
    else if (load) q <= d;
    else if (inc)  q <= q + 4'd1;
    // otherwise q holds its value
  end
endmodule
