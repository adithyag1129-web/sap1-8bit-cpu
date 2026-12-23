// Attaches the checks to cpu.sv in simulation. The formal flow connects them itself,
// because Yosys cannot read hierarchical names.
bind cpu cpu_checks u_checks (
  .clk(clk), .rst(rst), .state(u_control.state), .bus_sel(bus_sel), .data(data),
  .pc(pc), .mar(mar), .ram_addr(mar), .ram_q(ram_q), .ir(ir), .a(a), .out(out), .carry_flag(carry_flag),
  .zero_flag(zero_flag), .halted(halted), .mar_load(mar_load), .ir_load(ir_load),
  .pc_load(pc_load), .a_load(a_load), .b_load(b_load),
  .out_load(out_load), .ram_we(ram_we)
);
