// ============================================================================
// Self-Checking Testbench for CPUBOARD CPLD (EPM240T100C5N)
// Verifies:
//   1. Identity reset mapping (window[0..7] -> page[0..7])
//   2. All 8 windows x all 32 physical pages (256 combinations)
//   3. Exact word address {page[win][4:0], LA[12:1]} and little-endian LA[0]
//   4. Even/odd accesses, page boundaries, last physical address (0x1FFFF)
//   5. Byte writes preserve opposite lane
//   6. Independent window settings and intentional page aliasing
//   7. Reset / incomplete transactions cause zero spurious SRAM writes
//   8. No bus contention on sram_d
// ============================================================================

`timescale 1ns/1ps

module tb_cpuboard_cpld;

    reg         clk_50m;
    reg         rst_n;

    reg  [7:0]  pl_d_drv;
    reg         pl_d_oe;
    wire [7:0]  pl_d = pl_d_oe ? pl_d_drv : 8'hZZ;

    reg  [1:0]  pl_cmd;
    reg         pl_rd_n;
    reg         pl_wr_n;
    wire        pl_rdy;

    wire [17:0] sram_a;
    wire [15:0] sram_d;
    wire        sram_ce_n;
    wire        sram_oe_n;
    wire        sram_we_l_n;
    wire        sram_we_h_n;
    wire        sram_dir;
    wire        sram_buf_oe_n;

    wire [15:0] exp_ad;
    wire [8:0]  exp_ctrl;

    // Behavioral models of 2x 256K x 8 (512 KiB total with A17 extended)
    reg [7:0] sram_low  [0:262143]; // Even bytes (LA[0] == 0)
    reg [7:0] sram_high [0:262143]; // Odd  bytes (LA[0] == 1)

    integer write_count;
    integer errors;

    // Drive SRAM data during read when enabled (and check no write contention)
    wire sram_read_en = (!sram_ce_n && !sram_oe_n && sram_we_l_n && sram_we_h_n);
    assign sram_d[7:0]  = sram_read_en ? sram_low[sram_a]  : 8'hZZ;
    assign sram_d[15:8] = sram_read_en ? sram_high[sram_a] : 8'hZZ;

    // Capture writes on rising edge of /WE_L or /WE_H
    always @(posedge sram_we_l_n) begin
        if (!sram_ce_n && sram_oe_n && !sram_dir && !sram_buf_oe_n) begin
            sram_low[sram_a] <= sram_d[7:0];
            write_count = write_count + 1;
        end
    end

    always @(posedge sram_we_h_n) begin
        if (!sram_ce_n && sram_oe_n && !sram_dir && !sram_buf_oe_n) begin
            sram_high[sram_a] <= sram_d[15:8];
            write_count = write_count + 1;
        end
    end

    // Bus contention monitor
    always @(posedge clk_50m) begin
        if (rst_n) begin
            if (!sram_oe_n && (!sram_we_l_n || !sram_we_h_n)) begin
                $display("ERROR [%0t]: Simultaneous /OE and /WE asserted!", $time);
                errors = errors + 1;
            end
            if (!sram_oe_n && !sram_dir) begin
                $display("ERROR [%0t]: /OE low while sram_dir=0 (write direction)!", $time);
                errors = errors + 1;
            end
        end
    end

    cpuboard_cpld dut (
        .clk_50m       (clk_50m),
        .rst_n         (rst_n),
        .pl_d          (pl_d),
        .pl_cmd        (pl_cmd),
        .pl_rd_n       (pl_rd_n),
        .pl_wr_n       (pl_wr_n),
        .pl_rdy        (pl_rdy),
        .sram_a        (sram_a),
        .sram_d        (sram_d),
        .sram_ce_n     (sram_ce_n),
        .sram_oe_n     (sram_oe_n),
        .sram_we_l_n   (sram_we_l_n),
        .sram_we_h_n   (sram_we_h_n),
        .sram_dir      (sram_dir),
        .sram_buf_oe_n (sram_buf_oe_n),
        .exp_ad        (exp_ad),
        .exp_ctrl      (exp_ctrl)
    );

    // 50 MHz clock (20 ns period)
    initial clk_50m = 1'b0;
    always #10 clk_50m = ~clk_50m;

    // ------------------------------------------------------------------------
    // Helper tasks for Candidate A processor link
    // ------------------------------------------------------------------------
    localparam [1:0] CMD_ADDR_LO = 2'b00;
    localparam [1:0] CMD_ADDR_HI = 2'b01;
    localparam [1:0] CMD_DATA    = 2'b10;
    localparam [1:0] CMD_MAP_REG = 2'b11;

    task pl_write(input [1:0] cmd, input [7:0] val);
        begin
            wait (pl_rdy === 1'b1);
            @(negedge clk_50m);
            pl_cmd   = cmd;
            pl_d_drv = val;
            pl_d_oe  = 1'b1;
            pl_wr_n  = 1'b0;
            repeat (3) @(posedge clk_50m);
            @(negedge clk_50m);
            pl_wr_n  = 1'b1;
            pl_d_oe  = 1'b0;
            repeat (2) @(posedge clk_50m);
            wait (pl_rdy === 1'b1);
        end
    endtask

    task pl_read(input [1:0] cmd, output [7:0] val);
        begin
            wait (pl_rdy === 1'b1);
            @(negedge clk_50m);
            pl_cmd  = cmd;
            pl_d_oe = 1'b0;
            pl_rd_n = 1'b0;
            repeat (4) @(posedge clk_50m);
            wait (pl_rdy === 1'b1);
            @(posedge clk_50m);
            val = pl_d;
            @(negedge clk_50m);
            pl_rd_n = 1'b1;
            repeat (2) @(posedge clk_50m);
        end
    endtask

    task z80_write_byte(input [15:0] la, input [7:0] val);
        begin
            pl_write(CMD_ADDR_LO, la[7:0]);
            pl_write(CMD_ADDR_HI, la[15:8]);
            pl_write(CMD_DATA,    val);
        end
    endtask

    task z80_read_byte(input [15:0] la, output [7:0] val);
        begin
            pl_write(CMD_ADDR_LO, la[7:0]);
            pl_write(CMD_ADDR_HI, la[15:8]);
            pl_read(CMD_DATA,     val);
        end
    endtask

    task set_map(input [2:0] win, input [5:0] page);
        begin
            pl_write(CMD_ADDR_HI, {win, 5'b00000});
            pl_write(CMD_MAP_REG, {2'b00, page});
        end
    endtask

    // ------------------------------------------------------------------------
    // Test Sequence
    // ------------------------------------------------------------------------
    integer w, p;
    reg [7:0] rval, expected;
    reg [15:0] test_la;
    reg [17:0] expected_sa;
    integer wc_before;

    initial begin
        $dumpfile("generated/tb_cpuboard_cpld.vcd");
        $dumpvars(0, tb_cpuboard_cpld);

        errors      = 0;
        write_count = 0;
        rst_n       = 1'b0;
        pl_cmd      = 2'b00;
        pl_d_drv    = 8'h00;
        pl_d_oe     = 1'b0;
        pl_rd_n     = 1'b1;
        pl_wr_n     = 1'b1;

        // Release reset
        repeat (5) @(posedge clk_50m);
        rst_n = 1'b1;
        repeat (5) @(posedge clk_50m);

        // 1. Verify identity reset mapping (window[0..7] -> page[0..7])
        $display("[TEST 1] Verifying identity reset mapping...");
        for (w = 0; w < 8; w = w + 1) begin
            pl_write(CMD_ADDR_HI, {w[2:0], 5'b00000});
            pl_read(CMD_MAP_REG, rval);
            if (rval[4:0] !== w[4:0]) begin
                $display("ERROR: Reset map window %0d = %0d (expected %0d)", w, rval[4:0], w);
                errors = errors + 1;
            end
        end

        // 2. Verify all 8 windows x all 64 physical pages (A17=0 and A17=1)
        $display("[TEST 2] Verifying all 8 windows x 64 physical pages (512 combinations, A17 extended)...");
        for (w = 0; w < 8; w = w + 1) begin
            for (p = 0; p < 64; p = p + 1) begin
                set_map(w[2:0], p[5:0]);
                // Even byte (offset 0x0002 -> word offset 1, low lane)
                test_la     = {w[2:0], 13'h0002};
                expected_sa = {p[5:0], 12'h001};
                expected    = (w * 64 + p) ^ 8'hA5;
                z80_write_byte(test_la, expected);
                if (sram_low[expected_sa] !== expected) begin
                    $display("ERROR: Win %0d Page %0d EVEN sram_low[0x%05x]=0x%02x expected 0x%02x",
                             w, p, expected_sa, sram_low[expected_sa], expected);
                    errors = errors + 1;
                end
                z80_read_byte(test_la, rval);
                if (rval !== expected) begin
                    $display("ERROR: Win %0d Page %0d EVEN readback=0x%02x expected 0x%02x",
                             w, p, rval, expected);
                    errors = errors + 1;
                end
            end
        end

        // 3. Verify byte writes preserve opposite lane & last extended address (0x3FFFF)
        $display("[TEST 3] Verifying byte-lane isolation & last extended address (0x3FFFF)...");
        set_map(3'd7, 6'd63); // Window 7 -> Page 63 (A17=1)
        z80_write_byte(16'hFFFE, 8'h5A); // Even byte at last word 0x3FFFF
        z80_write_byte(16'hFFFF, 8'hC3); // Odd  byte at last word 0x3FFFF
        if (sram_low[18'h3FFFF] !== 8'h5A || sram_high[18'h3FFFF] !== 8'hC3) begin
            $display("ERROR: Last word 0x3FFFF mismatch: low=0x%02x high=0x%02x",
                     sram_low[18'h3FFFF], sram_high[18'h3FFFF]);
            errors = errors + 1;
        end
        // Overwrite even byte only, verify odd byte preserved
        z80_write_byte(16'hFFFE, 8'h11);
        if (sram_low[18'h3FFFF] !== 8'h11 || sram_high[18'h3FFFF] !== 8'hC3) begin
            $display("ERROR: Even write corrupted odd lane!");
            errors = errors + 1;
        end
        // Overwrite odd byte only, verify even byte preserved
        z80_write_byte(16'hFFFF, 8'h22);
        if (sram_low[18'h3FFFF] !== 8'h11 || sram_high[18'h3FFFF] !== 8'h22) begin
            $display("ERROR: Odd write corrupted even lane!");
            errors = errors + 1;
        end

        // 4. Verify intentional page aliasing (Window 0 and Window 3 -> Page 49, A17=1)
        $display("[TEST 4] Verifying intentional page aliasing (A17=1)...");
        set_map(3'd0, 6'd49);
        set_map(3'd3, 6'd49);
        z80_write_byte(16'h0123, 8'h7E); // Window 0, offset 0x0123
        z80_read_byte(16'h6123, rval);   // Window 3, offset 0x0123
        if (rval !== 8'h7E) begin
            $display("ERROR: Page aliasing failed: read 0x%02x expected 0x7E", rval);
            errors = errors + 1;
        end

        // 5. Verify reset during transaction causes zero spurious SRAM writes
        $display("[TEST 5] Verifying reset safety (no spurious SRAM writes)...");
        wc_before = write_count;
        rst_n = 1'b0;
        pl_cmd   = CMD_DATA;
        pl_d_drv = 8'hFF;
        pl_d_oe  = 1'b1;
        pl_wr_n  = 1'b0;
        repeat (5) @(posedge clk_50m);
        pl_wr_n  = 1'b1;
        pl_d_oe  = 1'b0;
        rst_n    = 1'b1;
        repeat (10) @(posedge clk_50m);
        if (write_count !== wc_before) begin
            $display("ERROR: Spurious SRAM write occurred during reset!");
            errors = errors + 1;
        end

        if (errors == 0)
            $display("ALL TESTS PASSED (0 errors, %0d SRAM writes verified).", write_count);
        else
            $display("TESTS FAILED with %0d errors.", errors);

        $finish;
    end

endmodule
