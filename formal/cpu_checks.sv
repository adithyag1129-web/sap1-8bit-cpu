// Checks on cpu.sv, used two ways: proved by SymbiYosys, and watched during every
// simulation in Verilator. It only observes; it never drives the CPU.
//
// Each instruction is checked as a whole. The state before it is saved in FETCH1, the
// instruction and operand are taken from the bus as they are read, and the result is
// compared with the instruction set when the CPU returns to FETCH1 or halts.
//
// The two parameters describe the versions in rtl_variants. They change where a value is
// read and how many cycles an instruction takes, never what the result must be.
module cpu_checks #(
  parameter bit NO_B         = 1'b0,   // ADD and SUB finish in EXEC2, straight from RAM
  parameter bit DIRECT_FETCH = 1'b0    // FETCH1 reads the instruction; there is no FETCH2
) (
  input logic       clk, rst,
  input logic [2:0] state,
  input logic [2:0] bus_sel,
  input logic [7:0] data,
  input logic [3:0] pc, mar,
  input logic [3:0] ram_addr,          // the address RAM really gets
  input logic [7:0] ram_q,
  input logic [7:0] ir, a, out,
  input logic       carry_flag, zero_flag, halted,
  input logic       mar_load, ir_load, pc_load, a_load, b_load, out_load, ram_we
);
  localparam FETCH1 = 3'd0, FETCH2 = 3'd1, EXEC1 = 3'd2, EXEC2 = 3'd3,
             EXEC3 = 3'd4, HALT = 3'd5;
  localparam logic [2:0] FETCH = DIRECT_FETCH ? FETCH1 : FETCH2;   // reads the instruction

  // Saved at the start of the instruction
  logic       started = 1'b0;
  logic [3:0] pc0;
  logic [7:0] a0, out0;
  logic       c0, z0;
  // Seen while it runs
  logic [7:0] ins, operand;
  logic       wrote;
  logic [3:0] wrote_addr;
  logic [7:0] wrote_data;
  logic [2:0] cycles;
  // Previous cycle
  logic       was_reset = 1'b0, past = 1'b0;
  logic [2:0] state1;

  always_ff @(posedge clk) begin
    past      <= 1'b1;
    was_reset <= rst;
    state1    <= state;
    if (rst) started <= 1'b0;
    else if (state == FETCH1) begin
      started <= 1'b1;
      pc0 <= pc; a0 <= a; out0 <= out; c0 <= carry_flag; z0 <= zero_flag;
      wrote <= 1'b0; cycles <= 3'd1;
    end else if (state != HALT) cycles <= cycles + 3'd1;

    if (state == FETCH) ins <= data;
    if (state == EXEC2 && bus_sel == 3'd2) operand <= data;
    if (NO_B && state == EXEC2 && bus_sel == 3'd5) operand <= ram_q;   // the bus has the result
    if (ram_we) begin wrote <= 1'b1; wrote_addr <= mar; wrote_data <= data; end
  end

  // What the instruction should have done
  logic [3:0] op, n, next_pc;
  logic [8:0] sum, difference;
  assign op         = ins[7:4];
  assign n          = ins[3:0];
  assign next_pc    = pc0 + 4'd1;
  assign sum        = {1'b0, a0} + {1'b0, operand};
  assign difference = {1'b0, a0} - {1'b0, operand};

  logic [7:0] want_a;
  always_comb
    case (op)
      4'h1:    want_a = operand;
      4'h2:    want_a = sum[7:0];
      4'h3:    want_a = difference[7:0];
      4'h5:    want_a = {4'h0, n};
      default: want_a = a0;
    endcase

  logic jump, arithmetic;
  assign jump       = op == 4'h6 || (op == 4'h7 && c0) || (op == 4'h8 && z0);
  assign arithmetic = op == 4'h2 || op == 4'h3;

  logic [2:0] want_cycles;
  assign want_cycles = (arithmetic ? (NO_B ? 3'd4 : 3'd5) : (op == 4'h1 || op == 4'h4) ? 3'd4 : 3'd3)
                       - {2'b0, DIRECT_FETCH};

  logic finished;
  assign finished = started && (state == FETCH1 || (state == HALT && state1 != HALT));

  always_ff @(posedge clk) if (past && !rst) begin
    // Control
    a_state_legal:   assert (state <= HALT && !(DIRECT_FETCH && state == FETCH2)
                             && !(NO_B && state == EXEC3));
    a_one_target:    assert ($countones({mar_load, ir_load, pc_load, a_load, b_load,
                                         out_load, ram_we}) <= 1);
    a_target_driven: assert (!(mar_load || ir_load || pc_load || a_load || b_load ||
                               out_load || ram_we) || bus_sel != 3'd0);
    a_halted_output: assert (halted == (state == HALT));
    if (!was_reset && state1 == HALT) a_halt_stays: assert (state == HALT);
    if (was_reset) a_reset: assert (state == FETCH1 && pc == 0 && a == 0 && out == 0 &&
                                    !carry_flag && !zero_flag);

    // Reads use the right address
    if (DIRECT_FETCH ? state == FETCH1 : started && state == FETCH2)
      a_fetch_address: assert (ram_addr == (DIRECT_FETCH ? pc : pc0));
    if (started && state == EXEC2)  a_data_address:  assert (mar == n && ram_addr == n);
    if (started && state == EXEC1)  a_ir:            assert (ir == ins);

    // The finished instruction did exactly what the instruction set says
    if (finished) begin
      a_result:   assert (a == want_a);
      a_pc:       assert (pc == (jump ? n : next_pc));
      a_out:      assert (out == (op == 4'hE ? a0 : out0));
      a_carry:    assert (carry_flag == (op == 4'h2 ? sum[8] : op == 4'h3 ? !difference[8] : c0));
      a_zero:     assert (zero_flag == (arithmetic ? want_a == 8'd0 : z0));
      a_store:    assert (wrote == (op == 4'h4));
      a_stored:   assert (op != 4'h4 || (wrote_addr == n && wrote_data == a0));
      a_halts:    assert ((state == HALT) == (op == 4'hF));
      a_duration: assert (cycles == want_cycles);
    end
  end

`ifdef FORMAL
  initial assume (rst);          // power-up reset; later resets can come at any time

  // Every instruction can really finish, so the checks above are not empty
  always_ff @(posedge clk) begin
    c_add:   cover (finished && op == 4'h2 && carry_flag && zero_flag && a0 != 0);
    c_sub:   cover (finished && op == 4'h3 && !carry_flag);
    c_store: cover (finished && op == 4'h4 && a0 == 8'h09);
    c_jc:    cover (finished && op == 4'h7 && c0);
    c_jz:    cover (finished && op == 4'h8 && z0);
    c_halt:  cover (finished && op == 4'hF && out != 0);
  end
`endif
endmodule
