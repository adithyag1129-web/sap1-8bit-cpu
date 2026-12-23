// Variant direct_fetch: the fetch addresses RAM with the program counter itself instead
// of loading MAR first, which saves one cycle. Everything else is the baseline.
module cpu
  import sap1_pkg::*;
#(
  parameter INIT_FILE = "fibonacci.mem"   // program to preload into RAM
) (
  input  logic       clk,
  input  logic       rst,       // synchronous, active high
  output logic [7:0] out,       // output register, written by OUT
  output logic       halted     // 1 after HLT, until reset
);
  // Control signals
  bus_sel_t bus_sel;
  logic     fetch;
  logic     mar_load, ir_load, pc_inc, pc_load, a_load, b_load, out_load, ram_we, sub;
  logic     carry_flag, zero_flag;

  // Data
  logic [7:0] data;             // the shared bus
  logic [3:0] pc, mar, ram_addr;
  logic [7:0] ir, a, b, ram_q, alu_result;
  logic       alu_carry, alu_zero;

  program_counter u_pc (.clk(clk), .rst(rst), .load(pc_load), .inc(pc_inc),
                        .d(data[3:0]), .q(pc));

  register #(.WIDTH(4)) u_mar (.clk(clk), .rst(rst), .load(mar_load), .d(data[3:0]), .q(mar));
  register #(.WIDTH(8)) u_ir  (.clk(clk), .rst(rst), .load(ir_load),  .d(data), .q(ir));
  register #(.WIDTH(8)) u_a   (.clk(clk), .rst(rst), .load(a_load),   .d(data), .q(a));
  register #(.WIDTH(8)) u_b   (.clk(clk), .rst(rst), .load(b_load),   .d(data), .q(b));
  register #(.WIDTH(8)) u_out (.clk(clk), .rst(rst), .load(out_load), .d(data), .q(out));

  // The fetch reads RAM straight from the program counter, without loading MAR first
  assign ram_addr = fetch ? pc : mar;
  ram #(.INIT_FILE(INIT_FILE)) u_ram (.clk(clk), .we(ram_we), .addr(ram_addr), .d(data), .q(ram_q));

  alu u_alu (.a(a), .b(b), .sub(sub), .result(alu_result), .carry(alu_carry), .zero(alu_zero));

  // The program counter never drives the bus in this version
  bus u_bus (.sel(bus_sel), .pc(4'd0), .ram(ram_q), .operand(ir[3:0]), .a(a),
             .alu(alu_result), .data(data));

  control_unit u_control (
    .clk(clk), .rst(rst), .opcode(ir[7:4]), .alu_carry(alu_carry), .alu_zero(alu_zero),
    .bus_sel(bus_sel), .fetch(fetch), .mar_load(mar_load), .ir_load(ir_load), .pc_inc(pc_inc),
    .pc_load(pc_load), .a_load(a_load), .b_load(b_load), .out_load(out_load),
    .ram_we(ram_we), .sub(sub), .halted(halted),
    .carry_flag(carry_flag), .zero_flag(zero_flag)
  );
endmodule
