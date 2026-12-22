// Chunk 1: 8-bit ALU (add / subtract) with carry and zero flags
module alu (
  input  logic [7:0] a,
  input  logic [7:0] b,
  input  logic       sub,     // 0 = A + B, 1 = A - B
  output logic [7:0] result,
  output logic       carry,   // add: carry out.  sub: 1 = no borrow (A >= B)
  output logic       zero     // 1 when result is 0
);
  logic [7:0] b_in;

  // Invert B when subtracting. The +1 comes from 'sub' used as carry-in.
  assign b_in = b ^ {8{sub}};

  // 9-bit sum: the extra top bit is the carry out
  assign {carry, result} = {1'b0, a} + {1'b0, b_in} + {8'b0, sub};

  assign zero = (result == 8'd0);
endmodule
