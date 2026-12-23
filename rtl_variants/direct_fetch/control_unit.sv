// Variant direct_fetch: the fetch addresses RAM with the program counter itself instead
// of loading MAR first, which saves one cycle. Everything else is the baseline.
// Each state lasts one clock cycle. Outputs say what happens at its end.
module control_unit
  import sap1_pkg::*;
(
  input  logic       clk,
  input  logic       rst,         // synchronous, active high
  input  logic [3:0] opcode,      // upper 4 bits of the instruction register
  input  logic       alu_carry,
  input  logic       alu_zero,

  output bus_sel_t   bus_sel,     // who drives the bus
  output logic       fetch,       // RAM address: 1 = program counter, 0 = MAR
  output logic       mar_load,    // memory address register <- bus
  output logic       ir_load,     // instruction register <- bus
  output logic       pc_inc,
  output logic       pc_load,     // jump: program counter <- bus
  output logic       a_load,
  output logic       b_load,
  output logic       out_load,
  output logic       ram_we,      // RAM <- bus
  output logic       sub,         // ALU: 1 = subtract
  output logic       halted,      // 1 after HLT, until reset
  output logic       carry_flag,
  output logic       zero_flag
);
  // Same codes as the baseline, so the same checks and tools read both
  typedef enum logic [2:0] {
    FETCH = 3'd0,    // IR <- RAM[PC], PC + 1
    EXEC1 = 3'd2, EXEC2 = 3'd3, EXEC3 = 3'd4,
    HALT = 3'd5
  } state_t;

  state_t state, next_state;
  logic   flags_load;

  always_ff @(posedge clk) begin
    if (rst) state <= FETCH;
    else     state <= next_state;
  end

  // Flags change only when ADD or SUB finishes
  always_ff @(posedge clk) begin
    if (rst) begin
      carry_flag <= 1'b0;
      zero_flag  <= 1'b0;
    end else if (flags_load) begin
      carry_flag <= alu_carry;
      zero_flag  <= alu_zero;
    end
  end

  always_comb begin
    // Defaults for every output, so no latches can appear
    bus_sel    = BUS_NONE;
    fetch      = 1'b0;
    mar_load   = 1'b0;
    ir_load    = 1'b0;
    pc_inc     = 1'b0;
    pc_load    = 1'b0;
    a_load     = 1'b0;
    b_load     = 1'b0;
    out_load   = 1'b0;
    ram_we     = 1'b0;
    sub        = 1'b0;
    halted     = 1'b0;
    flags_load = 1'b0;
    next_state = FETCH;          // an instruction ends unless it says otherwise

    case (state)
      FETCH: begin
        fetch = 1'b1;
        bus_sel = BUS_RAM; ir_load = 1'b1; pc_inc = 1'b1;
        next_state = EXEC1;
      end

      EXEC1: begin
        case (opcode)
          OP_LDA, OP_ADD, OP_SUB, OP_STA: begin   // operand is an address
            bus_sel = BUS_IR; mar_load = 1'b1;
            next_state = EXEC2;
          end
          OP_LDI: begin bus_sel = BUS_IR; a_load  = 1'b1;       end
          OP_JMP: begin bus_sel = BUS_IR; pc_load = 1'b1;       end
          OP_JC:  begin bus_sel = BUS_IR; pc_load = carry_flag; end
          OP_JZ:  begin bus_sel = BUS_IR; pc_load = zero_flag;  end
          OP_OUT: begin bus_sel = BUS_A;  out_load = 1'b1;      end
          OP_HLT: next_state = HALT;
          default: ;                              // NOP and unused opcodes
        endcase
      end

      EXEC2: begin
        case (opcode)
          OP_LDA: begin bus_sel = BUS_RAM; a_load = 1'b1; end
          OP_STA: begin bus_sel = BUS_A;   ram_we = 1'b1; end
          OP_ADD, OP_SUB: begin
            bus_sel = BUS_RAM; b_load = 1'b1;
            next_state = EXEC3;
          end
          default: ;
        endcase
      end

      EXEC3: begin                                // only ADD and SUB get here
        bus_sel = BUS_ALU; a_load = 1'b1; flags_load = 1'b1;
        sub = (opcode == OP_SUB);
      end

      HALT: begin
        halted = 1'b1;
        next_state = HALT;
      end

      default: ;                                  // unused state codes: refetch
    endcase
  end
endmodule
