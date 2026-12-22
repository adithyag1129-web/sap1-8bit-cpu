// Names shared by the bus, control unit and CPU
package sap1_pkg;
  // Who drives the bus
  typedef enum logic [2:0] {
    BUS_NONE = 3'd0,   // nobody: bus reads 0
    BUS_PC   = 3'd1,   // program counter (lower 4 bits)
    BUS_RAM  = 3'd2,   // RAM output
    BUS_IR   = 3'd3,   // operand of the instruction (lower 4 bits)
    BUS_A    = 3'd4,   // A register
    BUS_ALU  = 3'd5    // ALU result
  } bus_sel_t;

  // Upper 4 bits of an instruction. 9 to D are unused and act as NOP.
  localparam logic [3:0] OP_NOP = 4'h0;
  localparam logic [3:0] OP_LDA = 4'h1;
  localparam logic [3:0] OP_ADD = 4'h2;
  localparam logic [3:0] OP_SUB = 4'h3;
  localparam logic [3:0] OP_STA = 4'h4;
  localparam logic [3:0] OP_LDI = 4'h5;
  localparam logic [3:0] OP_JMP = 4'h6;
  localparam logic [3:0] OP_JC  = 4'h7;
  localparam logic [3:0] OP_JZ  = 4'h8;
  localparam logic [3:0] OP_OUT = 4'hE;
  localparam logic [3:0] OP_HLT = 4'hF;
endpackage
