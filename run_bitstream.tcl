# run_bitstream.tcl - makes the bitstream from the design routed by run_impl.tcl
# It does not program a board. Run run_impl.tcl first after any change.
#
# From a terminal in this folder:
#   C:\Xilinx\Vivado\2020.2\bin\vivado.bat -mode batch -source run_bitstream.tcl

set here [file dirname [file normalize [info script]]]
set dir  [file join $here fpga_impl]
set dcp  [file join $dir fpga_top_routed.dcp]
if {![file exists $dcp]} { error "Cannot find $dcp. Run run_impl.tcl first" }

cd $dir
open_checkpoint $dcp
puts "BUTTON VOLTAGE: [get_property IOSTANDARD [get_ports btn_reset]]"
write_bitstream -force [file join $dir fpga_top.bit]
puts "BITSTREAM: [file join $dir fpga_top.bit]"
