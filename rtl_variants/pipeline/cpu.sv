// SAP-1 instruction set on a 5-stage pipeline: IF, ID, EX, MEM, WB
//
//   IF   read the instruction at PC
//   ID   decode, read data memory, decide jumps
//   EX   add, subtract or pass a value on; ADD and SUB set the flags
//   MEM  STA writes data memory
//   WB   write A or the output register, or halt
//
// ADD n needs RAM[n] before the adder, so data memory is read in ID, the way a register
// machine reads its registers. That is why no instruction ever waits for a load.
//
// Hazards
//   A needed before WB wrote it        forward from MEM or WB to EX
//   RAM[n] needed before STA wrote it  forward from EX or MEM to ID
//   JC, JZ right after ADD, SUB        stall one cycle, until the flags are stored
//   jump taken                         flush the one instruction already fetched
module cpu
  import sap1_pkg::*;
#(
  parameter INIT_FILE = "fibonacci.mem"   // loaded into both memories
) (
  input  logic       clk,
  input  logic       rst,       // synchronous, active high; memories keep their contents
  output logic [7:0] out,       // output register, written by OUT
  output logic       halted     // 1 after HLT, until reset
);
  // ---- IF ----
  logic [3:0] pc;
  logic [7:0] fetched;
  logic       stopped;          // HLT was decoded: fetch nothing more
  logic       stall, jump;

  // Kept as a separate block, so synthesis cannot simplify the CPU for one program
  (* DONT_TOUCH = "yes" *) instruction_memory #(.INIT_FILE(INIT_FILE)) u_imem
    (.addr(pc), .q(fetched));

  // ---- ID ----
  logic       id_valid;
  logic [7:0] ir;
  logic [3:0] opcode, n;
  assign {opcode, n} = ir;

  logic id_arith, id_sub, id_load, id_store, id_out, id_halt, id_writes_a;
  assign id_sub      = id_valid && opcode == OP_SUB;
  assign id_arith    = id_valid && (opcode == OP_ADD || opcode == OP_SUB);
  assign id_load     = id_valid && opcode == OP_LDA;
  assign id_store    = id_valid && opcode == OP_STA;
  assign id_out      = id_valid && opcode == OP_OUT;
  assign id_halt     = id_valid && opcode == OP_HLT;
  assign id_writes_a = id_arith || id_load || (id_valid && opcode == OP_LDI);

  // ---- EX, MEM and WB registers ----
  logic       ex_arith, ex_sub, ex_store, ex_out, ex_halt, ex_writes_a;
  logic [7:0] ex_value;         // RAM[n], or n itself for LDI and STA
  logic       mem_store, mem_out, mem_halt, mem_writes_a;
  logic [3:0] mem_addr;
  logic [7:0] mem_value;
  logic       wb_out, wb_halt, wb_writes_a;
  logic [7:0] wb_value;
  logic [7:0] a;
  logic       carry_flag, zero_flag;

  // Flags are stored at the end of EX, so a jump waits only if ADD or SUB is there now
  assign stall = id_valid && (opcode == OP_JC || opcode == OP_JZ) && ex_arith;
  assign jump  = id_valid && !stall && (opcode == OP_JMP || (opcode == OP_JC && carry_flag) ||
                                        (opcode == OP_JZ && zero_flag));

  // Data memory, with stores that have not reached it yet taken from EX or MEM
  logic [7:0] ram_q, a_now, id_ram;
  data_memory #(.INIT_FILE(INIT_FILE)) u_dmem
    (.clk(clk), .we(mem_store), .waddr(mem_addr), .d(mem_value), .raddr(n), .q(ram_q));
  always_comb begin
    if (ex_store && ex_value[3:0] == n)   id_ram = a_now;       // the newest store wins
    else if (mem_store && mem_addr == n)  id_ram = mem_value;
    else                                  id_ram = ram_q;
  end

  always_ff @(posedge clk) begin
    if (rst) begin
      pc       <= 4'd0;
      id_valid <= 1'b0;
      stopped  <= 1'b0;
    end else if (!stall) begin
      id_valid <= !(stopped || id_halt || jump);
      ir       <= fetched;
      if (id_halt) stopped <= 1'b1;
      if (jump) pc <= n;
      else      pc <= pc + 4'd1;
    end
  end

  // ---- EX ----
  // The newest value of A: from the instruction in MEM, else the one in WB, else A itself
  assign a_now = mem_writes_a ? mem_value : wb_writes_a ? wb_value : a;

  logic [7:0] alu_result, ex_result;
  logic       alu_carry, alu_zero;
  alu u_alu (.a(a_now), .b(ex_value), .sub(ex_sub), .result(alu_result),
             .carry(alu_carry), .zero(alu_zero));
  assign ex_result = ex_arith ? alu_result : ex_writes_a ? ex_value : a_now;

  always_ff @(posedge clk) begin
    if (rst) begin
      {ex_arith, ex_sub, ex_store, ex_out, ex_halt, ex_writes_a} <= '0;
      {mem_store, mem_out, mem_halt, mem_writes_a}               <= '0;
      {wb_out, wb_halt, wb_writes_a}                             <= '0;
      carry_flag <= 1'b0;
      zero_flag  <= 1'b0;
    end else begin
      ex_arith    <= id_arith;      // a stalled jump has none of these, so it sends a bubble
      ex_sub      <= id_sub;
      ex_store    <= id_store;
      ex_out      <= id_out;
      ex_halt     <= id_halt;
      ex_writes_a <= id_writes_a;
      if (ex_arith) begin
        carry_flag <= alu_carry;
        zero_flag  <= alu_zero;
      end
      mem_store    <= ex_store;
      mem_out      <= ex_out;
      mem_halt     <= ex_halt;
      mem_writes_a <= ex_writes_a;
      wb_out       <= mem_out;
      wb_halt      <= mem_halt;
      wb_writes_a  <= mem_writes_a;
    end
    // Values need no reset: the bits above say whether they mean anything
    ex_value  <= (id_arith || id_load) ? id_ram : {4'h0, n};
    mem_addr  <= ex_value[3:0];
    mem_value <= ex_result;
    wb_value  <= mem_value;
  end

  // ---- WB ----
  always_ff @(posedge clk) begin
    if (rst) begin
      a      <= 8'd0;
      out    <= 8'd0;
      halted <= 1'b0;
    end else begin
      if (wb_writes_a) a      <= wb_value;
      if (wb_out)      out    <= wb_value;
      if (wb_halt)     halted <= 1'b1;
    end
  end
endmodule
