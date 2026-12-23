# ppa.tcl - place and route cpu.sv alone, out of context. Started by run_ppa.py, which
# copies the sources into src and starts this in a separate folder beside it. Synthesis
# deletes .mem files from the folder it runs in, and every later run would then have
# empty memory. Any critical warning stops the search.
#
# Every version of the CPU goes through exactly these steps. The search:
#   1. one run at 10 ns, for comparing size under the same easy constraint
#   2. from 6.5 ns down in steps of 0.5 until two in a row miss timing
#   3. steps of 0.1 around the fastest one that passed: 0.1 slower to 0.7 faster
# Place and route is not steady: a faster clock can pass where a slower one failed. So
# the search looks past a miss, and the result is the fastest run that really met timing.

set part xc7z020clg484-1
set files $argv

proc clean {text} { regsub -all -line {^\| Host .*\n} $text "" }

proc attempt {period} {
    global part results
    # The constraint is read again for every synthesis
    set f [open clock.xdc w]
    puts $f "create_clock -name clk -period $period \[get_ports clk\]"
    puts $f "set_property HD.CLK_SRC BUFGCTRL_X0Y0 \[get_ports clk\]"
    close $f
    synth_design -mode out_of_context -top cpu -part $part
    if {abs([get_property PERIOD [get_clocks clk]] - $period) > 0.0005} {
        error "asked for $period ns, the design has [get_property PERIOD [get_clocks clk]]"
    }
    opt_design
    place_design
    route_design
    if {[get_msg_config -severity {CRITICAL WARNING} -count] > 0} {
        error "critical warning at $period ns: see vivado.log"
    }

    set text  [report_timing_summary -max_paths 1 -return_string]
    set usage [report_utilization -return_string]
    set route [report_route_status -return_string]
    # Worst setup, hold and pulse width, read from the report itself
    if {![regexp {WNS\(ns\).*?\n[ -]+\n\s+(\S+)\s+\S+\s+\S+\s+\S+\s+(\S+)\s+\S+\s+\S+\s+\S+\s+(\S+)\s} \
          $text -> wns whs wpws]} { error "no timing summary" }
    regexp {nets with routing errors\D*(\d+)} $route -> unrouted
    set met [expr {$wns >= 0 && $whs >= 0 && $wpws >= 0 && $unrouted == 0}]
    set name [format "%.1f" $period]
    foreach {kind body} [list timing $text utilization $usage] {
        set f [open "${name}_$kind.rpt" w]; puts $f [clean $body]; close $f
    }
    puts "PPA $name wns=$wns whs=$whs wpws=$wpws unrouted=$unrouted met=$met"
    set f [open sweep.csv a]; puts $f "$name,$wns,$whs,$wpws,$unrouted,$met"; close $f
    close_design
    return $met
}

foreach f $files { set f ../src/$f; if {[file extension $f] eq ".sv"} { read_verilog -sv $f } else { read_mem $f } }
set f [open clock.xdc w]; close $f
read_xdc clock.xdc
set f [open sweep.csv w]; puts $f "period_ns,wns_ns,whs_ns,wpws_ns,routing_errors,met"; close $f

attempt 10.0
set best 0
set misses 0
for {set tenths 65} {$misses < 2} {incr tenths -5} {
    if {[attempt [expr {$tenths / 10.0}]]} { set best $tenths; set misses 0 } else { incr misses }
}
if {$best == 0} { error "6.5 ns did not pass: start the search at a slower clock" }
foreach step {-1 1 2 3 4 6 7} { attempt [expr {($best - $step) / 10.0}] }
puts "PPA DONE"
