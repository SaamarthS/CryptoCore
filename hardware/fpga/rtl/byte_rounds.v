// Combinational steps. The shared controller supplies the registers.
module lfsr_step(input [7:0] data, seed, output [7:0] result, next_seed);
    assign next_seed = {^(seed & 8'h1d), seed[7:1]};
    assign result = {data[0] ^ seed[0], data[7:1]};
endmodule

module spn_round(input [7:0] data, key, input inverse, last, output [7:0] result);
    // Nibble zero selects the least significant four bits of each table.
    function [3:0] lookup;
        input [3:0] addr;
        input inv;
        reg [63:0] lut;
        begin
            lut = inv ? 64'ha970364bd21c8fe5 : 64'h21748fe3da09b65c;
            lookup = lut[4*addr +: 4];
        end
    endfunction
    wire [7:0] k1 = {key[6:0],key[7]};
    wire [7:0] k2 = {key[5:0],key[7:6]};
    wire [7:0] x = last ? data : data ^ (inverse ? k2 : key);
    wire [7:0] s = {lookup(x[7:4],inverse),lookup(x[3:0],inverse)};
    wire [7:0] perm = {s[7],s[3],s[6],s[2],s[5],s[1],s[4],s[0]};
    wire [7:0] u = s ^ k1;
    wire [7:0] unperm = {u[7],u[5],u[3],u[1],u[6],u[4],u[2],u[0]};
    assign result = last ? s ^ (inverse ? key : k2)
                         : (inverse ? unperm : perm ^ k1);
endmodule
