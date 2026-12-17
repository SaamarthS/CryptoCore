// Standalone panel transaction. Reset clears DONE and arms a new run.
// Byte modes use the low byte. AES lane zero is the most significant byte.
module cryptocore(
    input clk, reset, start, flip,
    input [1:0] mode,
    input [127:0] data_in, key_in,
    output reg [127:0] state, ciphertext,
    output [127:0] recovered,
    output [7:0] lfsr_state,
    output [9:0] phase,
    output busy, decrypt, done, match, error, invalid
);
    localparam LFSR=2'd0, SPN=2'd1, AES=2'd2, IDLE=2'd3;
    localparam WAITING=3'd0, FORWARD=3'd1, RELOAD=3'd2, RETURNING=3'd3, HOLD=3'd4;
    reg [2:0] stage;
    reg [1:0] algorithm;
    reg [3:0] step;
    reg [127:0] original, round_key;
    reg [7:0] seed, rc;
    wire [3:0] limit = algorithm == AES ? 4'd9 : algorithm == SPN ? 4'd1 : 4'd7;
    wire last = step == limit;
    wire processing = stage == FORWARD || stage == RETURNING;
    assign busy = processing || (stage == RELOAD && algorithm != LFSR);
    assign decrypt = stage == RETURNING;
    assign done = stage == HOLD;
    assign recovered = done ? state : 128'd0;
    assign match = done && state == original;
    assign error = done && state != original;
    assign invalid = !reset && stage == WAITING && mode == LFSR && key_in[7:0] == 0;
    assign phase = processing ? (10'b1 << step) : 10'b0;
    assign lfsr_state = algorithm == LFSR ? seed : 8'd0;

    wire [7:0] serial_out, next_seed, spn_out, next_rc;
    wire [127:0] aes_out, next_key;
    lfsr_step serial(state[7:0], seed, serial_out, next_seed);
    spn_round spn(state[7:0], round_key[7:0], decrypt, last, spn_out);
    aes_round aes(state, round_key, rc, decrypt, last, aes_out, next_key, next_rc);
    wire [127:0] updated = algorithm == AES ? aes_out :
                          {120'b0, algorithm == SPN ? spn_out : serial_out};
    wire [127:0] fault = algorithm == AES ? {7'd0,flip,120'd0} : {127'd0,flip};

    always @(posedge clk or posedge reset) begin
        if (reset) begin
            stage <= WAITING;
            algorithm <= IDLE;
            original <= 0;
            round_key <= 0;
            state <= 0;
            ciphertext <= 0;
            seed <= 0;
            rc <= 0;
            step <= 0;
        end else begin
            case (stage)
                WAITING: if (start && mode != IDLE && !invalid) begin
                    algorithm <= mode;
                    original <= mode == AES ? data_in : {120'b0,data_in[7:0]};
                    round_key <= mode == AES ? key_in : {120'b0,key_in[7:0]};
                    state <= mode == AES ? data_in ^ key_in : {120'b0,data_in[7:0]};
                    seed <= key_in[7:0];
                    rc <= 8'h01;
                    stage <= FORWARD;
                end
                FORWARD, RETURNING: begin
                    state <= updated;
                    if (algorithm == AES) begin
                        round_key <= next_key;
                        rc <= next_rc;
                    end
                    if (algorithm == LFSR)
                        seed <= next_seed;
                    if (last) begin
                        step <= 0;
                        stage <= decrypt ? HOLD : RELOAD;
                        if (!decrypt && algorithm != LFSR)
                            ciphertext <= updated;
                    end else
                        step <= step + 1'b1;
                end
                RELOAD: begin
                    // Keep the transmitted value intact. Only the return bus is faulted.
                    if (algorithm == LFSR)
                        ciphertext <= state;
                    state <= state ^ fault ^ (algorithm == AES ? round_key : 128'd0);
                    seed <= round_key[7:0];
                    rc <= 8'h36;
                    stage <= RETURNING;
                end
                HOLD: stage <= HOLD;
                default: stage <= WAITING;
            endcase
        end
    end
endmodule
