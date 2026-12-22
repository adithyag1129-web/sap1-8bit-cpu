# run_impl.tcl - synthesizes, places and routes fpga_top, then checks it
# Stops before the bitstream. Results go in the fpga_impl folder.
#
# From a terminal in this folder:
#   C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_impl.tcl

set part xc7z020clg484-1   ;# ZedBoard
set here [file dirname [file normalize [info script]]]
set dir  [file join $here fpga_impl]
file mkdir $dir

foreach f {sap1_pkg.sv alu.sv register.sv program_counter.sv ram.sv
           bus.sv control_unit.sv cpu.sv fpga_top.sv} {
    read_verilog -sv [list [file join $here $f]]
}
read_mem [list [file join $here fibonacci.mem]]
read_xdc [list [file join $here fpga_top.xdc]]

# Work inside the output folder: synthesis deletes .mem files from the current
# folder when it finishes, which would remove the original fibonacci.mem.
cd $dir
synth_design -top fpga_top -part $part
opt_design
place_design
route_design

write_checkpoint -force [file join $dir fpga_top_routed.dcp]
report_timing_summary -file [file join $dir timing.rpt]
report_utilization    -file [file join $dir utilization.rpt]
report_io             -file [file join $dir io.rpt]
report_drc            -file [file join $dir drc.rpt]
report_methodology    -file [file join $dir methodology.rpt]
puts [report_route_status -return_string]

set latches [get_cells -quiet -hierarchical -filter {REF_NAME =~ LD*}]
set setup   [get_property SLACK [get_timing_paths -setup]]
set hold    [get_property SLACK [get_timing_paths -hold]]
puts "IMPL RESULT: setup_slack=$setup ns hold_slack=$hold ns latches=[llength $latches]\
 critical_warnings=[get_msg_config -count -severity {CRITICAL WARNING}]"
