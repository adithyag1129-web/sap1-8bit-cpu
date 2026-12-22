# run_bus.tcl - creates a Vivado project for bus and simulates it
# Keep this file in the same folder as the files listed below
#
# From a terminal in this folder:
#   C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_bus.tcl

# ---- Settings ----
set part         xc7z020clg484-1   ;# ZedBoard. Change this for another FPGA
set proj_name    bus_project
set design_files {sap1_pkg.sv bus.sv}
set sim_files    {tb_bus.sv}

# ---- Paths (relative to this script) ----
set here     [file dirname [file normalize [info script]]]
set proj_dir [file join $here $proj_name]

foreach f [concat $design_files $sim_files] {
    if {![file exists [file join $here $f]]} {
        error "Cannot find $f. Put it in $here"
    }
}

# ---- Create the project (replaces an older bus_project) ----
close_project -quiet
create_project $proj_name $proj_dir -part $part -force

# ---- Add the files ----
foreach f $design_files { add_files -norecurse -fileset sources_1 [list [file join $here $f]] }
foreach f $sim_files    { add_files -norecurse -fileset sim_1     [list [file join $here $f]] }

set_property top bus    [get_filesets sources_1]
set_property top tb_bus [get_filesets sim_1]
update_compile_order -fileset sources_1
update_compile_order -fileset sim_1

# ---- Simulate until the testbench calls $finish ----
set_property -name {xsim.simulate.runtime} -value {all} -objects [get_filesets sim_1]
launch_simulation

puts "Done. Look for the PASS or FAILED line above."
