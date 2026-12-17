`timescale 1ns/1ps
// Each line in vectors.hex is mode, plaintext, key and return-path fault.
module panel_tb;
    reg clk, reset, start, flip;
    reg [1:0] mode;
    reg [127:0] data_in, key_in;
    wire [127:0] state, ciphertext, recovered;
    wire [7:0] lfsr_state;
    wire [9:0] phase;
    wire busy, decrypt, done, match, error, invalid;
    cryptocore dut(clk,reset,start,flip,mode,data_in,key_in,
                   state,ciphertext,recovered,lfsr_state,phase,
                   busy,decrypt,done,match,error,invalid);
    integer fd, cycle;
    task tick;
        begin
            #5 clk = 1;
            #5 clk = 0;
        end
    endtask
    initial begin
        if ($test$plusargs("waves")) begin
            $dumpfile("panel.vcd");
            $dumpvars(0,panel_tb);
        end
        clk = 0;
        start = 0;
        reset = 0;
        fd = $fopen("vectors.hex","r");
        if (!fd) $finish;
        while ($fscanf(fd,"%h %h %h %h",mode,data_in,key_in,flip) == 4) begin
            #1 reset = 1;
            #1;
            if ({state,ciphertext,recovered,phase,busy,decrypt,done,match,error,invalid} !== 0)
                $display("RESET FAILURE");
            reset = 0;
            start = 0;
            tick;
            if ({phase,busy,done,state} !== 0) $display("IDLE FAILURE");
            start = 1;
            for (cycle=1; cycle<=24; cycle=cycle+1) begin
                tick;
                $display("%h %h %h %h %h %b", state,ciphertext,recovered,lfsr_state,
                         phase,{busy,decrypt,done,match,error,invalid});
                // Change external operands after acceptance. Keep START high.
                if (cycle == 1 && busy) begin
                    mode = 3;
                    data_in = ~data_in;
                    key_in = ~key_in;
                end
            end
        end
        $finish;
    end
endmodule
