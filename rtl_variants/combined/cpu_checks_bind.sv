// Attaches formal/cpu_checks.sv to this version of cpu.sv
bind cpu cpu_checks #(.NO_B(1'b1), .DIRECT_FETCH(1'b1)) u_checks (
  .clk(clk), .rst(rst), .state(u_control.state), .bus_sel(bus_sel), .data(data),
  .pc(pc), .mar(mar), .ram_addr(ram_addr), .ram_q(ram_q), .ir(ir), .a(a), .out(out),
  .carry_flag(carry_flag), .zero_flag(zero_flag), .halted(halted), .mar_load(mar_load),
  .ir_load(ir_load), .pc_load(pc_load), .a_load(a_load), .b_load(1'b0),
  .out_load(out_load), .ram_we(ram_we)
);
