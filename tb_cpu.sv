// Self-checking testbench:
//  1. small programs for every instruction, with hand-worked answers
//  2. random programs, compared with a simple model after every instruction
//  3. the Fibonacci program, preloaded from fibonacci.mem
`timescale 1ns/1ps
module tb_cpu;
  typedef logic [7:0] image_t [0:15];

  logic       clk, rst, rst_fib;
  logic [7:0] out, fib_out;
  logic       halted, fib_halted;
  integer     errors, tests;

  cpu #(.INIT_FILE("")) dut (.clk(clk), .rst(rst), .out(out), .halted(halted));
  cpu fib (.clk(clk), .rst(rst_fib), .out(fib_out), .halted(fib_halted));

  initial clk = 1'b0;
  always #5 clk = ~clk;

  // ---- Model: what each instruction should do, one instruction at a time ----
  logic [7:0] m_mem [0:15];
  logic [7:0] m_a, m_out;
  logic [3:0] m_pc;
  logic       m_c, m_z, m_halt;
  integer     m_cycles;

  task model_step;
    logic [7:0] ins, v;
    integer     r;
    begin
      ins  = m_mem[m_pc];
      v    = m_mem[ins[3:0]];
      m_pc = m_pc + 4'd1;
      m_cycles = 3;
      case (ins[7:4])
        4'h1: begin m_a = v; m_cycles = 4; end
        4'h2: begin r = m_a + v; m_c = (r > 255); m_a = r[7:0]; m_z = (m_a == 0); m_cycles = 5; end
        4'h3: begin r = m_a - v; m_c = (r >= 0);  m_a = r[7:0]; m_z = (m_a == 0); m_cycles = 5; end
        4'h4: begin m_mem[ins[3:0]] = m_a; m_cycles = 4; end
        4'h5: m_a = {4'h0, ins[3:0]};
        4'h6: m_pc = ins[3:0];
        4'h7: if (m_c) m_pc = ins[3:0];
        4'h8: if (m_z) m_pc = ins[3:0];
        4'hE: m_out = m_a;
        4'hF: m_halt = 1'b1;
        default: ;
      endcase
    end
  endtask

  task check(input string what, input integer got, input integer want);
    begin
      tests++;
      if (got !== want) begin
        errors++;
        if (errors <= 10)
          $display("  mismatch at %0t (%s): got %0d, expected %0d", $time, what, got, want);
      end
    end
  endtask

  task compare(input string what);
    begin
      check({what, " A"},      dut.a, m_a);
      check({what, " PC"},     dut.pc, m_pc);
      check({what, " OUT"},    out, m_out);
      check({what, " carry"},  dut.carry_flag, m_c);
      check({what, " zero"},   dut.zero_flag, m_z);
      check({what, " halted"}, halted, m_halt);
      for (int i = 0; i < 16; i++) check({what, " RAM"}, dut.u_ram.mem[i], m_mem[i]);
    end
  endtask

  // Load a program while the CPU is in reset
  task start(input image_t prog);
    begin
      @(negedge clk); rst = 1'b1;
      @(posedge clk); #1;
      for (int i = 0; i < 16; i++) begin dut.u_ram.mem[i] = prog[i]; m_mem[i] = prog[i]; end
      m_a = 0; m_out = 0; m_pc = 0; m_c = 0; m_z = 0; m_halt = 0;
      @(negedge clk); rst = 1'b0;
      #1;
    end
  endtask

  // Run both side by side until HLT or the instruction limit
  task run(input string name, input image_t prog, input integer limit);
    integer n;
    begin
      start(prog);
      n = 0;
      while (!m_halt && n < limit) begin
        model_step;
        repeat (m_cycles) @(posedge clk);
        #1;
        // The CPU must be starting a new fetch, or halted: checks cycle counts too
        check({name, " cycle count"}, halted || (dut.mar_load && dut.bus_sel == 3'd1), 1);
        compare(name);
        n++;
      end
      if (m_halt) begin              // must stay stopped
        repeat (10) @(posedge clk);
        #1 compare({name, " after HLT"});
      end
    end
  endtask

  // Run a small program and also check A, PC, carry and zero against fixed answers
  task directed(input string name, input image_t prog, input integer a,
                input integer pc, input integer c, input integer z);
    integer old;
    begin
      old = errors;
      run(name, prog, 50);
      check({name, " final A"},      dut.a, a);
      check({name, " final PC"},     dut.pc, pc);
      check({name, " final carry"},  dut.carry_flag, c);
      check({name, " final zero"},   dut.zero_flag, z);
      check({name, " final halted"}, halted, 1);
      $display("%-18s A=%3d PC=%2d carry=%b zero=%b OUT=%3d  %s", name, dut.a, dut.pc,
               dut.carry_flag, dut.zero_flag, out, (errors == old) ? "ok" : "WRONG");
    end
  endtask

  // ---- Fibonacci: record every OUT ----
  integer fib_count;
  integer fib_got [0:31];
  integer fib_want [0:13] = '{0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233};

  always @(posedge clk)
    if (!rst_fib && fib.out_load) begin
      #1;
      if (fib_count < 32) fib_got[fib_count] = fib_out;
      fib_count++;
    end

  image_t p;
  integer waited;

  initial begin
    errors = 0; tests = 0; fib_count = 0;
    rst = 1'b1; rst_fib = 1'b1;

    // Unlisted addresses are 0. PC ends one past the HLT.   A  PC  C  Z
    p = '{0:8'h00, 1:8'hF0, default:8'h00};                               directed("NOP",             p,   0, 2, 0, 0);
    p = '{0:8'h1E, 1:8'hF0, 14:8'h5A, default:8'h00};                     directed("LDA",             p,  90, 2, 0, 0);
    p = '{0:8'h1E, 1:8'h2F, 2:8'hF0, 14:8'd20,  15:8'd30,  default:8'h00}; directed("ADD 20+30",      p,  50, 3, 0, 0);
    p = '{0:8'h1E, 1:8'h2F, 2:8'hF0, 14:8'd200, 15:8'd100, default:8'h00}; directed("ADD 200+100",    p,  44, 3, 1, 0);
    p = '{0:8'h1E, 1:8'h2F, 2:8'hF0, 14:8'd255, 15:8'd1,   default:8'h00}; directed("ADD 255+1",      p,   0, 3, 1, 1);
    p = '{0:8'h1E, 1:8'h3F, 2:8'hF0, 14:8'd5,   15:8'd3,   default:8'h00}; directed("SUB 5-3",        p,   2, 3, 1, 0);
    p = '{0:8'h1E, 1:8'h3F, 2:8'hF0, 14:8'd3,   15:8'd5,   default:8'h00}; directed("SUB 3-5",        p, 254, 3, 0, 0);
    p = '{0:8'h1E, 1:8'h3F, 2:8'hF0, 14:8'd7,   15:8'd7,   default:8'h00}; directed("SUB 7-7",        p,   0, 3, 1, 1);
    p = '{0:8'h59, 1:8'h4E, 2:8'hF0, default:8'h00};                      directed("STA",             p,   9, 3, 0, 0);
    check("STA stored", dut.u_ram.mem[14], 9);
    p = '{0:8'h1E, 1:8'h5F, 2:8'hF0, 14:8'hFF, default:8'h00};            directed("LDI",             p,  15, 3, 0, 0);
    p = '{0:8'h63, 1:8'h51, 2:8'hF0, 3:8'h57, 4:8'hF0, default:8'h00};    directed("JMP",             p,   7, 5, 0, 0);
    // ADD sets the flags, then LDI (which must not touch them), then the jump
    p = '{0:8'h1E, 1:8'h2F, 2:8'h51, 3:8'h76, 4:8'h52, 5:8'hF0, 6:8'h53, 7:8'hF0,
          14:8'd200, 15:8'd100, default:8'h00};                           directed("JC taken",        p,   3, 8, 1, 0);
    p[14] = 8'd20;                                                        directed("JC not taken",    p,   2, 6, 0, 0);
    p[3] = 8'h86; p[14] = 8'd0; p[15] = 8'd0;                             directed("JZ taken",        p,   3, 8, 0, 1);
    p[14] = 8'd1;                                                         directed("JZ not taken",    p,   2, 6, 0, 0);
    p = '{0:8'h56, 1:8'hE0, 2:8'h51, 3:8'hF0, default:8'h00};             directed("OUT",             p,   1, 4, 0, 0);
    check("OUT value", out, 6);
    p = '{0:8'h54, 1:8'hF0, 2:8'h59, default:8'h00};                      directed("HLT",             p,   4, 2, 0, 0);
    p = '{0:8'h54, 1:8'h9F, 2:8'hAF, 3:8'hBF, 4:8'hCF, 5:8'hDF, 6:8'hF0,
          default:8'h00};                                                 directed("unused 9-D = NOP", p,  4, 7, 0, 0);

    for (int n = 0; n < 300; n++) begin
      for (int i = 0; i < 16; i++) p[i] = $urandom;
      run("random", p, 60);
    end
    $display("300 random programs compared with the model");

    // Fibonacci
    @(negedge clk); rst_fib = 1'b0;
    waited = 0;
    while (!fib_halted && waited < 2000) begin @(posedge clk); #2; waited++; end
    repeat (20) @(posedge clk);
    #2;
    $write("Fibonacci OUT:");
    for (int i = 0; i < fib_count && i < 32; i++) $write(" %0d", fib_got[i]);
    $display("  halted=%b after %0d cycles", fib_halted, waited);
    check("Fibonacci halted", fib_halted, 1);
    check("Fibonacci count", fib_count, 14);
    for (int i = 0; i < 14; i++) check("Fibonacci value", fib_got[i], fib_want[i]);

    if (errors == 0) $display("PASS: all %0d tests correct", tests);
    else             $display("FAILED: %0d of %0d tests", errors, tests);
    $finish;
  end
endmodule
