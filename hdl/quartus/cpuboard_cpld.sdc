# 50 MHz internal design clock (20.0 ns period)
create_clock -name clk_50m -period 20.000 [get_ports {clk_50m}]
derive_clock_uncertainty

# Async reset & synchronized processor-link strobes
set_false_path -from [get_ports {rst_n}]
set_false_path -from [get_ports {pl_rd_n pl_wr_n}]
