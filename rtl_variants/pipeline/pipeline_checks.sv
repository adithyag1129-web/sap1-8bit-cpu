// Runs a simple one-instruction-at-a-time model beside the pipeline and compares the two
// whenever an instruction leaves WB. Used in every simulation and in the formal check.
// It only observes; it never drives the CPU.
module pipeline_checks #(
  // verilator lint_off UNUSEDPARAM
  parameter logic [31:0] GOALS = 32'hFFFF_FFFF  // formal only: which properties this run proves
  // verilator lint_on UNUSEDPARAM
) (
  input logic         clk, rst,
  input logic [3:0]   pc,
  input logic         id_valid, stall,
  input logic [7:0]   ir,
  input logic         stopped,
  input logic         ex_arith, ex_sub, ex_store, ex_out, ex_halt, ex_writes_a,
  input logic [7:0]   ex_value,
  input logic         mem_store, mem_out, mem_halt, mem_writes_a,
  input logic [3:0]   mem_addr,
  input logic [7:0]   mem_value,
  input logic         wb_out, wb_halt, wb_writes_a,
  input logic [7:0]   wb_value,
  input logic         carry_flag, zero_flag,
  input logic [7:0]   a, out,
  input logic         halted,
  input logic [127:0] imem, dmem       // address 0 in the lowest byte
);
  // Follow each instruction down the pipeline
  logic [3:0] id_pc, ex_pc, mem_pc, wb_pc;
  logic [7:0] ex_ir, mem_ir, wb_ir;
  logic       ex_v = 1'b0, mem_v = 1'b0, wb_v = 1'b0;
  logic       wb_carry, wb_zero, wb_store;
  logic [3:0] wb_addr;
  logic [7:0] wb_data;
  always_ff @(posedge clk) begin
    if (!stall) id_pc <= pc;
    ex_v  <= !rst && id_valid && !stall; ex_pc  <= id_pc;  ex_ir  <= ir;
    mem_v <= !rst && ex_v;               mem_pc <= ex_pc;  mem_ir <= ex_ir;
    wb_v  <= !rst && mem_v;              wb_pc  <= mem_pc; wb_ir  <= mem_ir;
    wb_carry <= carry_flag;              // the flags as this instruction left them
    wb_zero  <= zero_flag;
    wb_store <= !rst && mem_store; wb_addr <= mem_addr; wb_data <= mem_value;
  end

  // The model runs one whole instruction at a time.
  // State: {halted, carry, zero, A, PC, memory}
  function automatic logic [142:0] after(input logic valid, input logic [142:0] s,
                                         input logic [127:0] program_bytes);
    logic         h, c, z;
    logic [7:0]   acc, i, v;
    logic [8:0]   r;
    logic [3:0]   p;
    logic [127:0] m;
    {h, c, z, acc, p, m} = s;
    i = program_bytes[{p, 3'b000} +: 8];
    v = m[{i[3:0], 3'b000} +: 8];
    r = i[7:4] == 4'h2 ? {1'b0, acc} + {1'b0, v} : {1'b0, acc} - {1'b0, v};
    if (valid) begin
      p = (i[7:4] == 4'h6 || (i[7:4] == 4'h7 && c) || (i[7:4] == 4'h8 && z)) ? i[3:0] : p + 4'd1;
      case (i[7:4])
        4'h1: acc = v;
        4'h2: begin acc = r[7:0]; c = r[8];  z = r[7:0] == 8'd0; end
        4'h3: begin acc = r[7:0]; c = !r[8]; z = r[7:0] == 8'd0; end
        4'h4: m[{i[3:0], 3'b000} +: 8] = acc;
        4'h5: acc = {4'h0, i[3:0]};
        4'hF: h = 1'b1;
        default: ;
      endcase
    end
    after = {h, c, z, acc, p, m};      // Yosys has no 'return'
  endfunction

  // s0 is the model's state: everything before the instruction in WB. s1 is the state after
  // that one, s2 after the one in MEM as well, s3 after the one in EX as well.
  // Only parts of some of these are needed
  // verilator lint_off UNUSEDSIGNAL
  logic [142:0] s0, s1, s2, s3;
  // verilator lint_on UNUSEDSIGNAL
  assign s1 = after(wb_v,  s0, imem);
  assign s2 = after(mem_v, s1, imem);
  assign s3 = after(ex_v,  s2, imem);

  logic         m_halt, m_c, m_z;
  logic [7:0]   m_a, m_out, a1, a2, ins, ex_ins, ex_operand;
  logic [3:0]   m_pc, pc1, pc2, pc3, op, n;
  assign {m_halt, m_c, m_z, m_a, m_pc} = s0[142:128];
  assign {a1, pc1}  = s1[139:128];
  assign {a2, pc2}  = s2[139:128];
  assign pc3        = s3[131:128];
  assign ins        = imem[{m_pc, 3'b000} +: 8];
  assign {op, n}    = ins;
  assign ex_ins     = imem[{pc2, 3'b000} +: 8];
  assign ex_operand = s2[{1'b0, ex_ins[3:0], 3'b000} +: 8];

  // Exact timing: one instruction per cycle, plus one cycle after a taken jump and one for
  // a conditional jump right behind ADD or SUB
  logic         started = 1'b0;
  logic [2:0]   wait_cycles, want_wait;
  logic         first, after_jump, after_arithmetic;
  assign want_wait = first ? 3'd4
                   : {2'b0, after_jump} + {2'b0, (op == 4'h7 || op == 4'h8) && after_arithmetic};

  always_ff @(posedge clk) begin
    s0 <= s1;                            // unchanged when WB is empty
    if (rst) begin
      started <= 1'b1;
      s0 <= {15'd0, dmem};               // reset keeps memory, and any store finishing now
      if (mem_store) s0[{1'b0, mem_addr, 3'b000} +: 8] <= mem_value;
      m_out <= 8'd0;
      wait_cycles <= 3'd0; first <= 1'b1; after_jump <= 1'b0; after_arithmetic <= 1'b0;
    end else if (wb_v) begin
      if (op == 4'hE) m_out <= m_a;
      wait_cycles <= 3'd0; first <= 1'b0;
      after_jump       <= op == 4'h6 || (op == 4'h7 && m_c) || (op == 4'h8 && m_z);
      after_arithmetic <= op == 4'h2 || op == 4'h3;
    end else if (!m_halt) wait_cycles <= wait_cycles + 3'd1;
  end

  // Names starting with a_ are what the instruction set promises. Names starting with l_ say
  // what every stage must hold at every moment. The l_ ones make the proof possible: without
  // them the solver would have to follow whole programs.

  // {writes A, STA, OUT, HLT} of an instruction
  function automatic logic [3:0] kind(input logic valid, input logic [3:0] o);
    kind = valid ? {o == 4'h1 || o == 4'h2 || o == 4'h3 || o == 4'h5,
                    o == 4'h4, o == 4'hE, o == 4'hF} : 4'b0000;
  endfunction

  // Where empty slots may be. An instruction leaves one behind it if it jumps, or if it is
  // ADD or SUB with JC or JZ next. There are never two in a row, except when starting.
  function automatic logic jumps(input logic [3:0] o, input logic c, input logic z);
    jumps = o == 4'h6 || (o == 4'h7 && c) || (o == 4'h8 && z);
  endfunction
  function automatic logic holds_up(input logic [3:0] o, input logic [3:0] next);
    holds_up = (o == 4'h2 || o == 4'h3) && (next == 4'h7 || next == 4'h8);
  endfunction
  logic wb_gap, mem_gap, ex_jumps;
  assign wb_gap   = jumps(wb_ir[7:4], m_c, m_z)
                    || holds_up(wb_ir[7:4], imem[{pc1, 3'b100} +: 4]);
  assign mem_gap  = jumps(mem_ir[7:4], s1[141], s1[140])
                    || holds_up(mem_ir[7:4], imem[{pc2, 3'b100} +: 4]);
  assign ex_jumps = jumps(ex_ir[7:4], s2[141], s2[140]);

  // Every property is one bit of ok: true in this cycle, or not applicable
  localparam int L_WB_KIND = 0, L_MEM_KIND = 1, L_EX_KIND = 2, L_EX_ARITH = 3, L_WB = 4,
    L_MEM = 5, L_EX = 6, L_ID = 7, L_IF = 8, L_FLAGS = 9, L_STOPPED = 10, L_GAP_WB = 11,
    L_GAP_MEM = 12, L_GAP_EX = 13, L_START = 14, L_WAIT = 15, L_ONE_MEM = 16, L_ONE_EX = 17,
    L_ONE_ID = 18, L_DONE = 19, A_MEMORY = 20, A_REGISTERS = 21, A_NO_HANG = 22,
    A_NOT_AFTER_HALT = 23, A_RIGHT_INSTRUCTION = 24, A_FLAGS = 25, A_STORE = 26, A_STORED = 27,
    A_DURATION = 28, COUNT = 29;
  logic [COUNT-1:0] ok;
  always_comb begin
    ok = {COUNT{1'b1}};        // not '1: Yosys reads that as a single 1
    if (started) begin
      ok[L_WB_KIND] = ({wb_writes_a, wb_store, wb_out, wb_halt} == kind(wb_v, wb_ir[7:4]));
      ok[L_MEM_KIND] = ({mem_writes_a, mem_store, mem_out, mem_halt} == kind(mem_v, mem_ir[7:4]));
      ok[L_EX_KIND] = ({ex_writes_a, ex_store, ex_out, ex_halt} == kind(ex_v, ex_ir[7:4]));
      ok[L_EX_ARITH] = (ex_arith == (ex_v && (ex_ir[7:4] == 4'h2 || ex_ir[7:4] == 4'h3)) &&
                          ex_sub == (ex_v && ex_ir[7:4] == 4'h3));
      if (wb_v)  ok[L_WB] = (wb_pc == m_pc && wb_ir == ins && wb_value == a1 &&
                                (!wb_store || wb_addr == wb_ir[3:0]) && wb_data == wb_value &&
                                {wb_carry, wb_zero} == s1[141:140] && !m_halt);
      if (mem_v) ok[L_MEM] = (mem_pc == pc1 && mem_ir == imem[{pc1, 3'b000} +: 8] &&
                                mem_value == a2 && (!mem_store || mem_addr == mem_ir[3:0]) && !s1[142]);
      if (ex_v)  ok[L_EX] = (ex_pc == pc2 && ex_ir == ex_ins && !s2[142] && ex_value ==
                                (ex_ir[7:4] == 4'h1 || ex_arith ? ex_operand : {4'h0, ex_ir[3:0]}));
      if (id_valid) ok[L_ID] = (id_pc == pc3 && ir == imem[{pc3, 3'b000} +: 8] &&
                                  pc == pc3 + 4'd1 && !stopped);
      if (!id_valid && !stopped) ok[L_IF] = (pc == pc3);
      ok[L_FLAGS] = ({carry_flag, zero_flag} == s2[141:140]);
      ok[L_STOPPED] = (stopped == s3[142]);
      if (wb_v && !s1[142])  ok[L_GAP_WB] = (mem_v == !wb_gap);
      if (mem_v && !s2[142]) ok[L_GAP_MEM] = (ex_v == !mem_gap);
      if (ex_v && !s3[142])  ok[L_GAP_EX] = (id_valid == !ex_jumps);
      if (first) ok[L_START] = (wait_cycles <= 3'd4 && wb_v == (wait_cycles == 3'd4) &&
                                  (wait_cycles >= 3'd4 || mem_v == (wait_cycles == 3'd3)) &&
                                  (wait_cycles >= 3'd3 || ex_v == (wait_cycles == 3'd2)) &&
                                  (wait_cycles >= 3'd2 || id_valid == (wait_cycles == 3'd1)));
      if (!first && !m_halt)
        ok[L_WAIT] = (wb_v ? wait_cycles == want_wait
                             : wait_cycles == 3'd0 && want_wait == 3'd1 && mem_v);
      if (!mem_v && !s1[142] && !(first && wait_cycles < 3'd4)) ok[L_ONE_MEM] = (ex_v);
      if (!ex_v && !s2[142] && !(first && wait_cycles < 3'd3))  ok[L_ONE_EX] = (id_valid);
      if (!id_valid) ok[L_ONE_ID] = (stopped || (first && wait_cycles == 3'd0)
                                       || (ex_v && ex_jumps));
      if (m_halt) ok[L_DONE] = (!wb_v && !mem_v && !ex_v && !id_valid);
      // Not during reset, when a new program may be loaded; reset copies memory to the model
      if (!rst) ok[A_MEMORY] = (dmem == s1[127:0]);
      ok[A_REGISTERS] = (a == m_a && out == m_out && halted == m_halt);
      if (!rst) begin
        ok[A_NO_HANG] = (m_halt || wait_cycles <= want_wait);
        if (wb_v) begin
          ok[A_NOT_AFTER_HALT] = (!m_halt);
          ok[A_RIGHT_INSTRUCTION] = (wb_pc == m_pc && wb_ir == ins);
          ok[A_FLAGS] = ({wb_carry, wb_zero} == s1[141:140]);
          ok[A_STORE] = (wb_store == (op == 4'h4));
          ok[A_STORED] = (op != 4'h4 || (wb_addr == n && wb_data == m_a));
          ok[A_DURATION] = (wait_cycles == want_wait);
        end
      end
    end
  end

`ifndef FORMAL
  always_ff @(posedge clk) begin
    l_wb_kind: assert (ok[L_WB_KIND]);
    l_mem_kind: assert (ok[L_MEM_KIND]);
    l_ex_kind: assert (ok[L_EX_KIND]);
    l_ex_arith: assert (ok[L_EX_ARITH]);
    l_wb: assert (ok[L_WB]);
    l_mem: assert (ok[L_MEM]);
    l_ex: assert (ok[L_EX]);
    l_id: assert (ok[L_ID]);
    l_if: assert (ok[L_IF]);
    l_flags: assert (ok[L_FLAGS]);
    l_stopped: assert (ok[L_STOPPED]);
    l_gap_wb: assert (ok[L_GAP_WB]);
    l_gap_mem: assert (ok[L_GAP_MEM]);
    l_gap_ex: assert (ok[L_GAP_EX]);
    l_start: assert (ok[L_START]);
    l_wait: assert (ok[L_WAIT]);
    l_one_mem: assert (ok[L_ONE_MEM]);
    l_one_ex: assert (ok[L_ONE_EX]);
    l_one_id: assert (ok[L_ONE_ID]);
    l_done: assert (ok[L_DONE]);
    a_memory: assert (ok[A_MEMORY]);
    a_registers: assert (ok[A_REGISTERS]);
    a_no_hang: assert (ok[A_NO_HANG]);
    a_not_after_halt: assert (ok[A_NOT_AFTER_HALT]);
    a_right_instruction: assert (ok[A_RIGHT_INSTRUCTION]);
    a_flags: assert (ok[A_FLAGS]);
    a_store: assert (ok[A_STORE]);
    a_stored: assert (ok[A_STORED]);
    a_duration: assert (ok[A_DURATION]);
  end
`else
  // The proof: if every property held one cycle ago, the properties in GOALS hold now.
  // Proving them a few at a time is much faster, and run_formal.py checks that every one
  // is in some run. Together with the start after reset, that covers any program of any
  // length.
  logic was_ok = 1'b1;
  always_ff @(posedge clk) was_ok <= &ok;
  // Not clocked: Yosys samples clocked assertions a cycle late, and the assumption would
  // then be about the very cycle being proved
  always_comb begin
    assume (was_ok);
    goal: assert (&(ok | ~GOALS[COUNT-1:0]));
  end

  initial assume (rst);          // power-up reset; later resets can come at any time

  // Each hazard can really happen, so the checks above are not empty
  always_ff @(posedge clk) if (started && !rst && wb_v) begin
    c_stall_jc: cover (op == 4'h7 && m_c && after_arithmetic);
    c_flush:    cover (after_jump && op == 4'h2 && s1[141]);
    c_store:    cover (op == 4'h4 && m_a == 8'h09);
    c_halt:     cover (op == 4'hF && m_out != 8'd0);
  end
`endif
endmodule
