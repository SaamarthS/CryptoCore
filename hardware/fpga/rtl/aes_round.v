// AES-128, one combinational round. Byte zero occupies bits 127:120.
module aes_round(
    input [127:0] data, key,
    input [7:0] rc,
    input inverse, last,
    output [127:0] result, next_key,
    output [7:0] next_rc
);
    `include "aes_tables.vh"

    function [7:0] xtime;
        input [7:0] x;
        begin
            xtime = {x[6:0],1'b0} ^ (x[7] ? 8'h1b : 8'h00);
        end
    endfunction

    // Inverse mixing first adds 4 times the XOR of opposite lanes.
    function [31:0] mix;
        input [31:0] col;
        input inv;
        reg [7:0] a,b,c,d,p,q,t;
        begin
            {a,b,c,d} = col;
            p = xtime(xtime(a ^ c));
            q = xtime(xtime(b ^ d));
            if (inv)
                {a,b,c,d} = col ^ {p,q,p,q};
            t = a ^ b ^ c ^ d;
            mix = {a ^ t ^ xtime(a ^ b), b ^ t ^ xtime(b ^ c),
                   c ^ t ^ xtime(c ^ d), d ^ t ^ xtime(d ^ a)};
        end
    endfunction

    // Unwind the word XOR chain before RotWord in the reverse direction.
    wire [31:0] a = key[127:96], b = key[95:64], c = key[63:32], d = key[31:0];
    wire [31:0] tail = inverse ? d ^ c : d;
    wire [31:0] na = a ^ {sbox(tail[23:16]) ^ rc, sbox(tail[15:8]),
                           sbox(tail[7:0]), sbox(tail[31:24])};
    wire [31:0] nb = b ^ (inverse ? a : na);
    wire [31:0] nc = c ^ (inverse ? b : nb);
    wire [31:0] nd = d ^ (inverse ? c : nc);
    assign next_key = {na,nb,nc,nd};
    assign next_rc = inverse ? ((rc >> 1) ^ (rc[0] ? 8'h8d : 8'h00)) : xtime(rc);

    wire [127:0] shifted, mixed;
    wire [127:0] before_mix = shifted ^ (inverse ? next_key : 128'b0);
    genvar i;
    generate
        for (i = 0; i < 16; i = i+1) begin : rows
            localparam F = (i + 4*(i%4)) % 16;
            localparam R = (i + 16 - 4*(i%4)) % 16;
            assign shifted[127-8*i -: 8] = inverse ?
                inv_sbox(data[127-8*R -: 8]) : sbox(data[127-8*F -: 8]);
        end
        for (i = 0; i < 4; i = i+1) begin : cols
            assign mixed[32*i +: 32] = mix(before_mix[32*i +: 32], inverse);
        end
    endgenerate
    assign result = (last ? before_mix : mixed) ^ (inverse ? 128'b0 : next_key);
endmodule
