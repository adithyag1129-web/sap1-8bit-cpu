// Attaches the checks to the pipeline in simulation. The formal flow connects them itself,
// because Yosys cannot read hierarchical names.
bind cpu pipeline_checks u_checks (
  .clk(clk), .rst(rst), .pc(pc), .id_valid(id_valid), .stall(stall), .ir(ir),
  .stopped(stopped), .ex_arith(ex_arith), .ex_sub(ex_sub), .ex_store(ex_store),
  .ex_out(ex_out), .ex_halt(ex_halt), .ex_writes_a(ex_writes_a), .ex_value(ex_value),
  .mem_store(mem_store), .mem_out(mem_out), .mem_halt(mem_halt), .mem_writes_a(mem_writes_a),
  .mem_addr(mem_addr), .mem_value(mem_value),
  .wb_out(wb_out), .wb_halt(wb_halt), .wb_writes_a(wb_writes_a), .wb_value(wb_value),
  .carry_flag(carry_flag), .zero_flag(zero_flag), .a(a), .out(out), .halted(halted),
  .imem({u_imem.mem[15], u_imem.mem[14], u_imem.mem[13], u_imem.mem[12],
         u_imem.mem[11], u_imem.mem[10], u_imem.mem[9],  u_imem.mem[8],
         u_imem.mem[7],  u_imem.mem[6],  u_imem.mem[5],  u_imem.mem[4],
         u_imem.mem[3],  u_imem.mem[2],  u_imem.mem[1],  u_imem.mem[0]}),
  .dmem({u_dmem.mem[15], u_dmem.mem[14], u_dmem.mem[13], u_dmem.mem[12],
         u_dmem.mem[11], u_dmem.mem[10], u_dmem.mem[9],  u_dmem.mem[8],
         u_dmem.mem[7],  u_dmem.mem[6],  u_dmem.mem[5],  u_dmem.mem[4],
         u_dmem.mem[3],  u_dmem.mem[2],  u_dmem.mem[1],  u_dmem.mem[0]})
);
