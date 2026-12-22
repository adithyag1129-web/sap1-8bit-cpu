# run_synth.tcl - synthesizes cpu.sv and reports latches and critical warnings
# Synthesis only: no implementation, no bitstream.
#
# From a terminal in this folder:
#   C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_synth.tcl

set part         xc7z020clg484-1   ;# ZedBoard. Change this for another FPGA
set proj_name    cpu_synth_project
set design_files {sap1_pkg.sv alu.sv register.sv program_counter.sv ram.sv
                  bus.sv control_unit.sv cpu.sv fibonacci.mem}

set here     [file dirname [file normalize [info script]]]
set proj_dir [file join $here $proj_name]

close_project -quiet
create_project $proj_name $proj_dir -part $part -force
foreach f $design_files { add_files -norecurse [list [file join $here $f]] }
set_property top cpu [current_fileset]
update_compile_order -fileset sources_1

# Work inside the output folder: synthesis deletes .mem files from the current
# folder when it finishes, which would remove the original fibonacci.mem.
cd $proj_dir
synth_design -top cpu -part $part

set latches  [get_cells -quiet -hierarchical -filter {REF_NAME =~ LD*}]
set critical [get_msg_config -count -severity {CRITICAL WARNING}]
set warnings [get_msg_config -count -severity {WARNING}]

report_utilization -file [file join $proj_dir cpu_utilization.rpt]
puts [report_utilization -return_string]
puts "SYNTH RESULT: latches=[llength $latches] critical_warnings=$critical warnings=$warnings"
foreach c $latches { puts "  latch: $c" }
