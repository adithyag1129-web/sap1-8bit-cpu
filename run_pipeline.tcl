# run_pipeline.tcl - creates a Vivado project for the pipeline and runs its simulation
#
# In the Vivado Tcl console:   source {C:/sap1/run_pipeline.tcl}

# ---- Settings ----
set part      xc7z020clg484-1   ;# ZedBoard. Change this for another FPGA
set proj_name pipeline_project

# ---- Paths (relative to this script) ----
set here     [file dirname [file normalize [info script]]]
set own      [file join $here rtl_variants pipeline]
set proj_dir [file join $here $proj_name]

set design [list [file join $here sap1_pkg.sv] [file join $here alu.sv] \
                 [file join $own instruction_memory.sv] [file join $own data_memory.sv] \
                 [file join $own cpu.sv]]
set bench  [list [file join $own tb_pipeline.sv]]
foreach f [concat $design $bench] {
    if {![file exists $f]} { error "Cannot find $f" }
}

# ---- Create the project (replaces an older pipeline_project) ----
close_project -quiet
create_project $proj_name $proj_dir -part $part -force

add_files -norecurse -fileset sources_1 $design
add_files -norecurse -fileset sim_1     $bench

set_property top cpu         [get_filesets sources_1]
set_property top tb_pipeline [get_filesets sim_1]
update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

# ---- Simulate until the testbench calls $finish ----
set_property -name {xsim.simulate.runtime} -value {all} -objects [get_filesets sim_1]
launch_simulation

puts "Done. Look for the PASS line above."
