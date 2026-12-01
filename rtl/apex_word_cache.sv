module apex_word_cache #(
    parameter integer INDEX_BITS = 0
) (
    input  logic clk, reset,
    input  logic cpu_req,
    input  logic [31:0] address, write_data,
    input  logic [3:0] write_strobe,
    output logic cpu_ready,
    output logic [31:0] cpu_read_data,
    output logic memory_req,
    input  logic memory_ready,
    input  logic [31:0] memory_read_data,
    output logic read_hit, read_miss
);
    generate
        if (INDEX_BITS == 0) begin : bypass
            wire unused_cache_inputs = &{clk, reset, address, write_data, write_strobe};
            assign memory_req = cpu_req;
            assign cpu_ready = memory_ready;
            assign cpu_read_data = memory_read_data;
            assign read_hit = 0;
            assign read_miss = 0;
        end else begin : direct_mapped
            localparam integer LINES = 1 << INDEX_BITS;
            localparam integer TAG_BITS = 30 - INDEX_BITS;
            logic [LINES-1:0] valid;
            logic [TAG_BITS-1:0] tags [0:LINES-1];
            logic [31:0] words [0:LINES-1];
            logic [INDEX_BITS-1:0] index;
            logic [TAG_BITS-1:0] tag;
            logic hit, store;
            logic [31:0] write_mask;

            wire unused_address_low_bits = &address[1:0];
            assign index = address[INDEX_BITS+1:2];
            assign tag = address[31:INDEX_BITS+2];
            assign hit = valid[index] && tags[index] == tag;
            assign store = |write_strobe;
            assign memory_req = cpu_req && (store || !hit);
            assign cpu_ready = cpu_req && ((!store && hit) || memory_ready);
            assign cpu_read_data = hit ? words[index] : memory_read_data;
            assign read_hit = cpu_req && !store && hit;
            assign read_miss = memory_req && !store && memory_ready;
            assign write_mask = {{8{write_strobe[3]}}, {8{write_strobe[2]}},
                                 {8{write_strobe[1]}}, {8{write_strobe[0]}}};

            always_ff @(posedge clk) begin
                if (reset) begin
                    valid <= '0;
                end else if (read_miss) begin
                    valid[index] <= 1;
                    tags[index] <= tag;
                    words[index] <= memory_read_data;
                end else if (memory_req && memory_ready && store && hit) begin
                    // Merge only after the external write completes. A store miss leaves the line alone.
                    words[index] <= (words[index] & ~write_mask) | (write_data & write_mask);
                end
            end
        end
    endgenerate
endmodule
