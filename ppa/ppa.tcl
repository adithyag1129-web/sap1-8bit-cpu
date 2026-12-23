# ppa.tcl - place and route cpu.sv alone, out of context. Started by run_ppa.py, which
# copies the sources into an empty folder first: synthesis deletes .mem files there.
#
# Every version of the CPU goes through exactly these steps. The search:
#   1. one run at 10 ns, for comparing size under the same easy constraint
#   2. every period from 7.0 to 3.0 ns in steps of 0.5
#   3. steps of 0.1 around the fastest one that passed: from 0.4 slower to 0.9 faster
# Place and route is not steady: a faster clock can pass where a slower one failed. So
# every period is tried, and the result is the fastest run that really met timing.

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

    set text  [report_timing_summary -max_paths 1 -return_string]
    set usage [report_utilization -return_string]
    set route [report_route_status -return_string]
    # Worst setup, hold and pulse width, read from the report itself
    if {![regexp {WNS\(ns\).*?\n[ -]+\n\s+(\S+)\s+\S+\s+\S+\s+\S+\s+(\S+)\s+\S+\s+\S+\s+\S+\s+(\S+)} \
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

foreach f $files { if {[file extension $f] eq ".sv"} { read_verilog -sv $f } else { read_mem $f } }
set f [open clock.xdc w]; close $f
read_xdc clock.xdc
set f [open sweep.csv w]; puts $f "period_ns,wns_ns,whs_ns,wpws_ns,routing_errors,met"; close $f

attempt 10.0
set best 0
foreach p {7.0 6.5 6.0 5.5 5.0 4.5 4.0 3.5 3.0} { if {[attempt $p]} { set best $p } }
if {$best == 0} { error "7.0 ns did not pass: widen the search" }
if {$best == 3.0} { error "3.0 ns passed: widen the search" }
foreach step {-4 -3 -2 -1 1 2 3 4 6 7 8 9} { attempt [format "%.1f" [expr {$best - $step * 0.1}]] }
puts "PPA DONE"
