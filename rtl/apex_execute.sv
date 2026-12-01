module apex_execute (
    input  logic [31:0] pc, rs1_value, rs2_value, imm,
    input  logic lhs_pc, rhs_imm,
    input  logic [3:0] alu_op,
    input  logic [2:0] funct3,
    input  logic load, store, branch, jal, jalr,
    input  logic decode_trap,
    input  logic [3:0] decode_cause,
    output logic [31:0] result, next_pc, store_data,
    output logic [3:0] store_mask,
    output logic trap, branch_taken,
    output logic [3:0] cause
);
    logic [31:0] a, b, alu_result;
    logic taken;

    always_comb begin
        a = lhs_pc ? pc : rs1_value;
        b = rhs_imm ? imm : rs2_value;
        case (alu_op)
            4'h0: alu_result = a + b;
            4'h8: alu_result = a - b;
            4'h1: alu_result = a << b[4:0];
            4'h2: alu_result = {31'b0, $signed(a) < $signed(b)};
            4'h3: alu_result = {31'b0, a < b};
            4'h4: alu_result = a ^ b;
            4'h5: alu_result = a >> b[4:0];
            4'hd: alu_result = $signed(a) >>> b[4:0];
            4'h6: alu_result = a | b;
            4'h7: alu_result = a & b;
            default: alu_result = 0;
        endcase

        case (funct3)
            3'b000: taken = rs1_value == rs2_value;
            3'b001: taken = rs1_value != rs2_value;
            3'b100: taken = $signed(rs1_value) < $signed(rs2_value);
            3'b101: taken = $signed(rs1_value) >= $signed(rs2_value);
            3'b110: taken = rs1_value < rs2_value;
            3'b111: taken = rs1_value >= rs2_value;
            default: taken = 0;
        endcase

        branch_taken = branch && taken;
        next_pc = pc + 32'd4;
        if (jal || branch_taken)
            next_pc = pc + imm;
        if (jalr)
            next_pc = (rs1_value + imm) & 32'hfffffffe;

        result = (jal || jalr) ? pc + 32'd4 : alu_result;
        store_data = rs2_value << {alu_result[1:0], 3'b000};
        case (funct3[1:0])
            0: store_mask = 4'b0001 << alu_result[1:0];
            1: store_mask = 4'b0011 << alu_result[1:0];
            default: store_mask = 4'b1111;
        endcase

        trap = decode_trap;
        cause = decode_cause;
        if (!decode_trap) begin
            if (next_pc[1:0] != 0) begin
                trap = 1;
                cause = 0;
            end else if ((load || store) &&
                         ((funct3[1:0] == 1 && alu_result[0]) ||
                          (funct3[1:0] == 2 && alu_result[1:0] != 0))) begin
                trap = 1;
                cause = store ? 4'd6 : 4'd4;
            end
        end
    end
endmodule
