// Self-checking testbench: checks every control output in every cycle of every opcode
`timescale 1ns/1ps
module tb_control_unit;
  import sap1_pkg::*;

  logic       clk, rst, alu_carry, alu_zero;
  logic [3:0] opcode;
  bus_sel_t   bus_sel;
  logic       mar_load, ir_load, pc_inc, pc_load, a_load, b_load;
  logic       out_load, ram_we, sub, halted, carry_flag, zero_flag;
  logic       exp_c, exp_z;
  integer     errors, tests, errors_before;

  control_unit dut (.*);

  initial clk = 1'b0;
  always #5 clk = ~clk;

  // All outputs in one word: 3 bits of bus source, then one bit per control
  logic [12:0] word;
  assign word = {bus_sel, mar_load, ir_load, pc_inc, pc_load, a_load, b_load,
                 out_load, ram_we, sub, halted};

  // Expected words, written as plain bits:      bus  mar ir inc jmp a b out we sub hlt
  localparam logic [12:0] W_FETCH1  = 13'b001_1_0_0_0_0_0_0_0_0_0;
  localparam logic [12:0] W_FETCH2  = 13'b010_0_1_1_0_0_0_0_0_0_0;
  localparam logic [12:0] W_ADDR    = 13'b011_1_0_0_0_0_0_0_0_0_0;
  localparam logic [12:0] W_LDA     = 13'b010_0_0_0_0_1_0_0_0_0_0;
  localparam logic [12:0] W_LOADB   = 13'b010_0_0_0_0_0_1_0_0_0_0;
  localparam logic [12:0] W_ADD     = 13'b101_0_0_0_0_1_0_0_0_0_0;
  localparam logic [12:0] W_SUB     = 13'b101_0_0_0_0_1_0_0_0_1_0;
  localparam logic [12:0] W_STA     = 13'b100_0_0_0_0_0_0_0_1_0_0;
  localparam logic [12:0] W_LDI     = 13'b011_0_0_0_0_1_0_0_0_0_0;
  localparam logic [12:0] W_JUMP    = 13'b011_0_0_0_1_0_0_0_0_0_0;
  localparam logic [12:0] W_NOJUMP  = 13'b011_0_0_0_0_0_0_0_0_0_0;
  localparam logic [12:0] W_OUT     = 13'b100_0_0_0_0_0_0_1_0_0_0;
  localparam logic [12:0] W_NOTHING = 13'b000_0_0_0_0_0_0_0_0_0_0;
  localparam logic [12:0] W_HALT    = 13'b000_0_0_0_0_0_0_0_0_0_1;

  // One cycle: check outputs and flags, with chosen ALU flags on the inputs.
  // setf = 1 means the stored flags must update at the end of this cycle.
  task step(input logic [3:0] op, input logic [12:0] want, input logic setf,
            input logic c, input logic z);
    begin
      @(negedge clk);
      opcode = op; alu_carry = c; alu_zero = z;
      #1;
      tests++;
      if (word !== want || carry_flag !== exp_c || zero_flag !== exp_z) begin
        errors++;
        if (errors <= 10)
          $display("  mismatch at %0t: op=%h word=%b expected=%b flags=%b%b expected=%b%b",
                   $time, op, word, want, carry_flag, zero_flag, exp_c, exp_z);
      end
      @(posedge clk);
      if (setf) begin exp_c = c; exp_z = z; end
      #1;
      tests++;
      if (carry_flag !== exp_c || zero_flag !== exp_z) begin
        errors++;
        if (errors <= 10)
          $display("  flag mismatch at %0t: op=%h flags=%b%b expected=%b%b",
                   $time, op, carry_flag, zero_flag, exp_c, exp_z);
      end
    end
  endtask

  // Same, with random ALU flags that must be ignored
  task quiet(input logic [3:0] op, input logic [12:0] want);
    step(op, want, 1'b0, $urandom_range(1) == 1, $urandom_range(1) == 1);
  endtask

  // A whole instruction. During fetch the opcode input is random (old instruction).
  task run(input logic [3:0] op, input logic c, input logic z);
    begin
      quiet($urandom, W_FETCH1);
      quiet($urandom, W_FETCH2);
      case (op)
        4'h1: begin quiet(op, W_ADDR); quiet(op, W_LDA); end
        4'h2: begin quiet(op, W_ADDR); quiet(op, W_LOADB); step(op, W_ADD, 1'b1, c, z); end
        4'h3: begin quiet(op, W_ADDR); quiet(op, W_LOADB); step(op, W_SUB, 1'b1, c, z); end
        4'h4: begin quiet(op, W_ADDR); quiet(op, W_STA); end
        4'h5: quiet(op, W_LDI);
        4'h6: quiet(op, W_JUMP);
        4'h7: quiet(op, exp_c ? W_JUMP : W_NOJUMP);
        4'h8: quiet(op, exp_z ? W_JUMP : W_NOJUMP);
        4'hE: quiet(op, W_OUT);
        4'hF: begin
          quiet(op, W_NOTHING);
          for (int i = 0; i < 20; i++) quiet($urandom, W_HALT);   // must stay halted
        end
        default: quiet(op, W_NOTHING);                            // NOP and 9 to D
      endcase
    end
  endtask

  task do_reset;
    begin
      @(negedge clk); rst = 1'b1;
      @(posedge clk); exp_c = 1'b0; exp_z = 1'b0;
      #1 rst = 1'b0;
    end
  endtask

  initial begin
    errors = 0; tests = 0;
    rst = 1'b0; opcode = 4'h0; alu_carry = 1'b1; alu_zero = 1'b1;
    do_reset;

    // Every opcode with every flag combination, set beforehand by an ADD or SUB
    for (int op = 0; op < 16; op++) begin
      errors_before = errors;
      for (int f = 0; f < 4; f++) begin
        run(f[0] ? 4'h2 : 4'h3, f[1], f[0]);
        run(op[3:0], $urandom_range(1) == 1, $urandom_range(1) == 1);
        if (op == 15) do_reset;           // the only way out of HLT
      end
      $display("opcode %h: %s", op[3:0], (errors == errors_before) ? "ok" : "WRONG");
    end

    // Reset after 1 to 4 cycles of an ADD must restart at fetch with flags cleared
    for (int n = 1; n <= 4; n++) begin
      run(4'h2, 1'b1, 1'b1);
      for (int k = 0; k < n; k++) begin @(negedge clk); opcode = 4'h2; end
      do_reset;
      run(4'h0, 1'b0, 1'b0);
    end

    // Random instruction streams (HLT left out, it is tested above)
    for (int i = 0; i < 1000; i++)
      run($urandom_range(14), $urandom_range(1) == 1, $urandom_range(1) == 1);

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
