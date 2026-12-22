# run_register.tcl - creates a Vivado project for the register and simulates it
# Keep this file in the same folder as register.sv and tb_register.sv
#
# From a terminal in this folder:
#   C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_register.tcl

# ---- Settings ----
set part      xc7z020clg484-1   ;# ZedBoard. Change this for another FPGA
set proj_name register_project

# ---- Paths (relative to this script) ----
set here     [file dirname [file normalize [info script]]]
set proj_dir [file join $here $proj_name]

foreach f {register.sv tb_register.sv} {
    if {![file exists [file join $here $f]]} {
        error "Cannot find $f. Put it in $here"
    }
}

# ---- Create the project (replaces an older register_project) ----
close_project -quiet
create_project $proj_name $proj_dir -part $part -force

# ---- Add the files ----
add_files -norecurse -fileset sources_1 [list [file join $here register.sv]]
add_files -norecurse -fileset sim_1     [list [file join $here tb_register.sv]]

set_property top register    [get_filesets sources_1]
set_property top tb_register [get_filesets sim_1]
update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

# ---- Simulate until the testbench calls $finish ----
set_property -name {xsim.simulate.runtime} -value {all} -objects [get_filesets sim_1]
launch_simulation

puts "Done. Look for the PASS or FAILED line above."
