# run_alu.tcl - creates a Vivado project for the ALU and runs its simulation
# Keep this file in the same folder as alu.sv and tb_alu.sv
#
# In the Vivado Tcl console:   source {C:/sap1/run_alu.tcl}

# ---- Settings ----
set part      xc7z020clg484-1   ;# ZedBoard. Change this for another FPGA
set proj_name alu_project

# ---- Paths (relative to this script) ----
set here     [file dirname [file normalize [info script]]]
set proj_dir [file join $here $proj_name]

foreach f {alu.sv tb_alu.sv} {
    if {![file exists [file join $here $f]]} {
        error "Cannot find $f. Put it in $here"
    }
}

# ---- Create the project (replaces an older alu_project) ----
close_project -quiet
create_project $proj_name $proj_dir -part $part -force

# ---- Add the files ----
add_files -norecurse -fileset sources_1 [list [file join $here alu.sv]]
add_files -norecurse -fileset sim_1     [list [file join $here tb_alu.sv]]

set_property top alu    [get_filesets sources_1]
set_property top tb_alu [get_filesets sim_1]
update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

# ---- Simulate until the testbench calls $finish ----
set_property -name {xsim.simulate.runtime} -value {all} -objects [get_filesets sim_1]
launch_simulation

puts "Done. Look for the PASS line above."
