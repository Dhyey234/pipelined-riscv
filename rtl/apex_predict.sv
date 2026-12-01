module apex_predict #(
    parameter integer MODE = 0,
    parameter integer INDEX_BITS = 6
) (
    input  logic clk, reset,
    input  logic [31:0] fetch_pc, fetch_insn,
    output logic [31:0] predicted_pc,
    output logic predicted_taken,
    input  logic train,
    input  logic [31:0] branch_pc,
    input  logic branch_taken
);
    generate
        if (MODE == 0) begin : sequential_only
            wire unused_predictor_inputs = &{clk, reset, fetch_insn, train, branch_pc, branch_taken};
            assign predicted_pc = fetch_pc + 32'd4;
            assign predicted_taken = 0;
        end else begin : direct_prediction
            logic conditional, direct_jump, direction;
            logic [31:0] branch_offset, jump_offset;

            assign conditional = fetch_insn[6:0] == 7'h63;
            assign direct_jump = fetch_insn[6:0] == 7'h6f;
            assign branch_offset = {{20{fetch_insn[31]}}, fetch_insn[7],
                                    fetch_insn[30:25], fetch_insn[11:8], 1'b0};
            assign jump_offset = {{12{fetch_insn[31]}}, fetch_insn[19:12],
                                  fetch_insn[20], fetch_insn[30:21], 1'b0};

            if (MODE == 1) begin : static_direction
                wire unused_training = &{clk, reset, train, branch_pc, branch_taken};
                assign direction = fetch_insn[31];       // Backward taken, forward not taken.
            end else begin : bimodal
                localparam integer ENTRIES = 1 << INDEX_BITS;
                logic [1:0] table_state [0:ENTRIES-1];
                logic [INDEX_BITS-1:0] read_index, write_index;
                logic [1:0] old_state;

                wire unused_branch_pc_bits = &{branch_pc[31:INDEX_BITS+2], branch_pc[1:0]};
                assign read_index = fetch_pc[INDEX_BITS+1:2];
                assign write_index = branch_pc[INDEX_BITS+1:2];
                assign direction = table_state[read_index][1];
                assign old_state = table_state[write_index];

                always_ff @(posedge clk) begin
                    if (reset) begin
                        for (integer entry = 0; entry < ENTRIES; entry = entry + 1)
                            table_state[entry] <= 2'b01;
                    end else if (train) begin
                        if (branch_taken && old_state != 2'b11)
                            table_state[write_index] <= old_state + 2'd1;
                        if (!branch_taken && old_state != 2'b00)
                            table_state[write_index] <= old_state - 2'd1;
                    end
                end
            end

            // An unresolved transfer must never issue an unaligned fetch.
            assign predicted_taken = conditional && direction && !branch_offset[1];
            assign predicted_pc = fetch_pc + (direct_jump && !jump_offset[1] ? jump_offset :
                                              predicted_taken ? branch_offset : 32'd4);
        end
    endgenerate
endmodule
