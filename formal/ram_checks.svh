  // Placed inside the copy of ram.sv. For any address the solver picks, the RAM holds
  // and returns the last value written there.
  (* anyconst *) logic [3:0] f_watched;
  logic       f_known = 1'b0;
  logic [7:0] f_value;
  always @(posedge clk) begin
    if (we && addr == f_watched) begin f_known <= 1'b1; f_value <= d; end
    if (f_known) a_ram_holds: assert (mem[f_watched] == f_value);
    if (f_known && addr == f_watched) a_ram_reads: assert (q == f_value);
  end
