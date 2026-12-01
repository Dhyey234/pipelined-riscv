module apex_decode (
    input  logic [31:0] insn,
    output logic [31:0] imm,
    output logic uses_rs1, uses_rs2, writes_rd,
    output logic lhs_pc, rhs_imm,
    output logic [3:0] alu_op,
    output logic load, store, branch, jal, jalr,
    output logic trap,
    output logic [3:0] cause
);
    // Low three bits match funct3 for the integer ALU. Bit 3 selects SUB/SRA.
    logic [6:0] opcode, funct7;
    logic [2:0] funct3;

    always_comb begin
        opcode = insn[6:0];
        funct3 = insn[14:12];
        funct7 = insn[31:25];
        imm = {{20{insn[31]}}, insn[31:20]};
        uses_rs1 = 0;
        uses_rs2 = 0;
        writes_rd = 0;
        lhs_pc = 0;
        rhs_imm = 0;
        alu_op = 0;
        load = 0;
        store = 0;
        branch = 0;
        jal = 0;
        jalr = 0;
        trap = 0;
        cause = 2;

        case (opcode)
            7'h37, 7'h17: begin                         // LUI, AUIPC
                imm = {insn[31:12], 12'b0};
                lhs_pc = opcode == 7'h17;
                rhs_imm = 1;
                writes_rd = 1;
            end
            7'h6f: begin                                // JAL
                imm = {{12{insn[31]}}, insn[19:12], insn[20], insn[30:21], 1'b0};
                jal = 1;
                writes_rd = 1;
            end
            7'h67: begin                                // JALR
                uses_rs1 = 1;
                jalr = 1;
                writes_rd = 1;
                trap = funct3 != 0;
            end
            7'h63: begin                                // Branch
                imm = {{20{insn[31]}}, insn[7], insn[30:25], insn[11:8], 1'b0};
                uses_rs1 = 1;
                uses_rs2 = 1;
                branch = 1;
                trap = funct3 == 2 || funct3 == 3;
            end
            7'h03: begin                                // Load
                uses_rs1 = 1;
                rhs_imm = 1;
                load = 1;
                writes_rd = 1;
                trap = funct3 == 3 || funct3 >= 6;
            end
            7'h23: begin                                // Store
                imm = {{20{insn[31]}}, insn[31:25], insn[11:7]};
                uses_rs1 = 1;
                uses_rs2 = 1;
                rhs_imm = 1;
                store = 1;
                trap = funct3 >= 3;
            end
            7'h13: begin                                // OP-IMM
                uses_rs1 = 1;
                rhs_imm = 1;
                writes_rd = 1;
                alu_op = {1'b0, funct3};
                if (funct3 == 1)
                    trap = funct7 != 0;
                if (funct3 == 5) begin
                    trap = funct7 != 0 && funct7 != 7'h20;
                    alu_op[3] = insn[30];
                end
            end
            7'h33: begin                                // OP
                uses_rs1 = 1;
                uses_rs2 = 1;
                writes_rd = 1;
                alu_op = {insn[30], funct3};
                trap = funct7 != 0 && !(funct7 == 7'h20 && (funct3 == 0 || funct3 == 5));
            end
            7'h0f: trap = funct3 != 0;                   // FENCE family
            7'h73: begin
                trap = 1;
                if (insn == 32'h00000073) cause = 11;    // ECALL
                if (insn == 32'h00100073) cause = 3;     // EBREAK
            end
            default: trap = 1;
        endcase
    end
endmodule
