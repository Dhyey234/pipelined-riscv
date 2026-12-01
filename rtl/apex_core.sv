module apex_core #(
    parameter [31:0] RESET_PC = 32'h0,
    parameter integer PREDICTOR = 0,
    parameter integer BHT_BITS = 6,
    parameter integer ICACHE_BITS = 0,
    parameter integer DCACHE_BITS = 0
) (
    input  logic clk, reset,
    output logic i_req,
    output logic [31:0] i_addr,
    input  logic i_ready,
    input  logic [31:0] i_rdata,
    output logic d_req,
    output logic [31:0] d_addr, d_wdata,
    output logic [3:0] d_wstrb,
    input  logic d_ready,
    input  logic [31:0] d_rdata,
    output logic retire_valid, trap_valid, halted,
    output logic [31:0] retire_pc, retire_insn, retire_next_pc,
    output logic [4:0] retire_rd,
    output logic [31:0] retire_value, retire_store_addr, retire_store_data,
    output logic [3:0] retire_store_mask, trap_cause,
    output logic [31:0] cycles, retired, stall_cycles, load_stalls, memory_stalls,
    output logic [31:0] fetch_stalls, branches, branch_misses, redirects,
    output logic [31:0] i_hits, i_misses, d_hits, d_misses,
    output logic [31:0] i_bus_reads, d_bus_reads, d_bus_writes
);
    typedef struct packed {
        logic valid;
        logic [31:0] pc, insn, predicted_pc;
        logic predicted_taken;
    } decode_stage_t;
    typedef struct packed {
        logic valid;
        logic [31:0] pc, insn, a, b, imm, predicted_pc;
        logic predicted_taken;
        logic [4:0] rs1, rs2;
        logic writes_rd, lhs_pc, rhs_imm;
        logic [3:0] alu_op;
        logic load, store, branch, jal, jalr, trap;
        logic [3:0] cause;
    } execute_stage_t;
    typedef struct packed {
        logic valid;
        logic [31:0] pc, insn, next_pc, result, store_data;
        logic [3:0] store_mask, cause;
        logic writes_rd, trap, branch, branch_miss, redirected;
    } memory_stage_t;

    logic [31:0] pc, pending_addr, saved_insn;
    logic pending, saved, stop_fetch;
    logic [31:0] regs [0:31];
    decode_stage_t id;
    execute_stage_t ex, decoded;
    memory_stage_t mem, wb;

    logic use_rs1, use_rs2;
    logic [4:0] id_rs1, id_rs2, mem_rd, wb_rd, ex_rd;
    logic [31:0] src_a, src_b, exec_result, exec_next_pc, exec_store_data;
    logic [3:0] exec_store_mask, exec_cause;
    logic exec_trap, exec_branch_taken, mem_load;
    logic [15:0] load_word;
    logic [31:0] load_result;
    logic wait_data, load_use, redirect, trap_ex, allow_fetch, fetch_fire;
    logic fetch_req, fetch_ready, data_req, data_ready;
    logic [31:0] fetch_data, data_read, fetched_insn, predicted_pc;
    logic predicted_taken, train, i_hit, i_miss, d_hit, d_miss;

    apex_word_cache #(.INDEX_BITS(ICACHE_BITS)) instruction_cache (
        .clk, .reset, .cpu_req(fetch_req), .address(i_addr), .write_data(32'd0),
        .write_strobe(4'd0), .cpu_ready(fetch_ready), .cpu_read_data(fetch_data),
        .memory_req(i_req), .memory_ready(i_ready), .memory_read_data(i_rdata),
        .read_hit(i_hit), .read_miss(i_miss)
    );

    apex_word_cache #(.INDEX_BITS(DCACHE_BITS)) data_cache (
        .clk, .reset, .cpu_req(data_req), .address(d_addr), .write_data(d_wdata),
        .write_strobe(d_wstrb), .cpu_ready(data_ready), .cpu_read_data(data_read),
        .memory_req(d_req), .memory_ready(d_ready), .memory_read_data(d_rdata),
        .read_hit(d_hit), .read_miss(d_miss)
    );

    assign fetched_insn = saved ? saved_insn : fetch_data;
    assign train = ex.valid && ex.branch && !exec_trap && !wait_data;
    apex_predict #(.MODE(PREDICTOR), .INDEX_BITS(BHT_BITS)) predictor (
        .clk, .reset, .fetch_pc(pc), .fetch_insn(fetched_insn),
        .predicted_pc, .predicted_taken, .train,
        .branch_pc(ex.pc), .branch_taken(exec_branch_taken)
    );

    apex_decode decoder (
        .insn(id.insn), .imm(decoded.imm),
        .uses_rs1(use_rs1), .uses_rs2(use_rs2), .writes_rd(decoded.writes_rd),
        .lhs_pc(decoded.lhs_pc), .rhs_imm(decoded.rhs_imm), .alu_op(decoded.alu_op),
        .load(decoded.load), .store(decoded.store), .branch(decoded.branch),
        .jal(decoded.jal), .jalr(decoded.jalr),
        .trap(decoded.trap), .cause(decoded.cause)
    );

    assign id_rs1 = use_rs1 ? id.insn[19:15] : 5'd0;
    assign id_rs2 = use_rs2 ? id.insn[24:20] : 5'd0;
    assign ex_rd = ex.insn[11:7];
    assign mem_rd = mem.insn[11:7];
    assign wb_rd = wb.insn[11:7];
    assign decoded.valid = id.valid;
    assign decoded.pc = id.pc;
    assign decoded.insn = id.insn;
    assign decoded.predicted_pc = id.predicted_pc;
    assign decoded.predicted_taken = id.predicted_taken;
    assign decoded.rs1 = id_rs1;
    assign decoded.rs2 = id_rs2;
    // A WB write and ID read can occur at the same edge.
    assign decoded.a = id_rs1 == 0 ? 32'd0 :
                       (retire_rd == id_rs1 ? wb.result : regs[id_rs1]);
    assign decoded.b = id_rs2 == 0 ? 32'd0 :
                       (retire_rd == id_rs2 ? wb.result : regs[id_rs2]);

    function automatic [31:0] forward_operand(input [4:0] rs, input [31:0] captured);
        if (rs == 0)
            forward_operand = 0;
        else if (mem.valid && !mem.trap && mem.writes_rd && !mem_load && mem_rd == rs)
            forward_operand = mem.result;
        else if (retire_rd == rs)
            forward_operand = wb.result;
        else
            forward_operand = captured;
    endfunction

    assign src_a = forward_operand(ex.rs1, ex.a);
    assign src_b = forward_operand(ex.rs2, ex.b);
    apex_execute execute (
        .pc(ex.pc), .rs1_value(src_a), .rs2_value(src_b), .imm(ex.imm),
        .lhs_pc(ex.lhs_pc), .rhs_imm(ex.rhs_imm), .alu_op(ex.alu_op),
        .funct3(ex.insn[14:12]), .load(ex.load), .store(ex.store),
        .branch(ex.branch), .jal(ex.jal), .jalr(ex.jalr),
        .decode_trap(ex.trap), .decode_cause(ex.cause),
        .result(exec_result), .next_pc(exec_next_pc), .store_data(exec_store_data),
        .store_mask(exec_store_mask), .trap(exec_trap), .cause(exec_cause), .branch_taken(exec_branch_taken)
    );

    assign data_req = !reset && mem.valid && !mem.trap && (mem_load || |mem.store_mask);
    assign d_addr = {mem.result[31:2], 2'b00};
    assign d_wdata = mem.store_data;
    assign d_wstrb = data_req ? mem.store_mask : 4'd0;
    assign wait_data = data_req && !data_ready;
    assign load_word = 16'(data_read >> {mem.result[1:0], 3'b000});
    always_comb begin
        case (mem.insn[14:12])
            0: load_result = {{24{load_word[7]}}, load_word[7:0]};
            1: load_result = {{16{load_word[15]}}, load_word[15:0]};
            4: load_result = {24'b0, load_word[7:0]};
            5: load_result = {16'b0, load_word[15:0]};
            default: load_result = data_read;
        endcase
    end

    assign retire_valid = !reset && wb.valid && !wb.trap;
    assign trap_valid = !reset && wb.valid && wb.trap;
    assign retire_pc = wb.pc;
    assign retire_insn = wb.insn;
    assign retire_next_pc = wb.next_pc;
    assign retire_rd = retire_valid && wb.writes_rd ? wb_rd : 5'd0;
    assign retire_value = wb.result;
    assign retire_store_addr = {wb.result[31:2], 2'b00};
    assign retire_store_data = wb.store_data;
    assign retire_store_mask = retire_valid ? wb.store_mask : 4'd0;
    assign trap_cause = wb.cause;

    assign load_use = ex.valid && ex.load && ex_rd != 0 && id.valid &&
                      (ex_rd == id_rs1 || ex_rd == id_rs2);
    assign trap_ex = ex.valid && exec_trap;
    assign redirect = ex.valid && !exec_trap && exec_next_pc != ex.predicted_pc;
    assign allow_fetch = !reset && !stop_fetch && !wait_data &&
                         !trap_ex && !redirect && !load_use;
    assign i_addr = pending ? pending_addr : pc;
    assign fetch_req = !reset && (pending || (allow_fetch && !saved));
    assign fetch_fire = allow_fetch && (saved || (fetch_req && fetch_ready && i_addr == pc));

    always_ff @(posedge clk) begin
        if (reset) begin
            pc <= RESET_PC;
            pending <= 0;
            saved <= 0;
            stop_fetch <= 0;
            halted <= 0;
            id.valid <= 0;
            ex.valid <= 0;
            mem.valid <= 0;
            wb.valid <= 0;
            for (integer r = 1; r < 32; r = r + 1)
                regs[r] <= 0;
            cycles <= 0;
            retired <= 0;
            stall_cycles <= 0;
            load_stalls <= 0;
            memory_stalls <= 0;
            fetch_stalls <= 0;
            branches <= 0;
            branch_misses <= 0;
            redirects <= 0;
            i_hits <= 0;
            i_misses <= 0;
            d_hits <= 0;
            d_misses <= 0;
            i_bus_reads <= 0;
            d_bus_reads <= 0;
            d_bus_writes <= 0;
        end else begin
            if (fetch_req) begin
                pending <= !fetch_ready;
                pending_addr <= i_addr;
            end
            if (fetch_req && fetch_ready && i_addr == pc && !allow_fetch && !stop_fetch) begin
                saved <= 1;
                saved_insn <= fetch_data;
            end

            if (!halted) begin
                cycles <= cycles + 1;
                if (i_hit) i_hits <= i_hits + 1;
                if (i_miss) i_misses <= i_misses + 1;
                if (d_hit) d_hits <= d_hits + 1;
                if (d_miss) d_misses <= d_misses + 1;
                if (i_req && i_ready) i_bus_reads <= i_bus_reads + 1;
                if (d_req && d_ready) begin
                    if (|d_wstrb)
                        d_bus_writes <= d_bus_writes + 1;
                    else
                        d_bus_reads <= d_bus_reads + 1;
                end
            end
            if (trap_valid)
                halted <= 1;
            if (retire_valid) begin
                retired <= retired + 1;
                if (retire_rd != 0)
                    regs[retire_rd] <= wb.result;
                if (wb.branch)
                    branches <= branches + 1;
                if (wb.branch_miss)
                    branch_misses <= branch_misses + 1;
                if (wb.redirected)
                    redirects <= redirects + 1;
            end
            if (!stop_fetch) begin
                if (wait_data) begin
                    memory_stalls <= memory_stalls + 1;
                    stall_cycles <= stall_cycles + 1;
                end else if (!trap_ex && !redirect && load_use) begin
                    load_stalls <= load_stalls + 1;
                    stall_cycles <= stall_cycles + 1;
                end else if (allow_fetch && !fetch_fire) begin
                    fetch_stalls <= fetch_stalls + 1;
                    stall_cycles <= stall_cycles + 1;
                end
            end

            if (wait_data) begin
                // WB drains during a data wait. Preserve its forwarded operand.
                wb.valid <= 0;
                ex.a <= src_a;
                ex.b <= src_b;
            end else begin
                wb <= mem;
                wb.result <= mem_load ? load_result : mem.result;
                mem.valid <= ex.valid;
                mem.pc <= ex.pc;
                mem.insn <= ex.insn;
                mem.next_pc <= exec_next_pc;
                mem.result <= exec_result;
                mem.store_data <= exec_store_data;
                mem.store_mask <= ex.store && !exec_trap ? exec_store_mask : 4'd0;
                mem.cause <= exec_cause;
                mem.writes_rd <= ex.writes_rd;
                mem_load <= ex.load;
                mem.trap <= exec_trap;
                mem.branch <= ex.branch;
                mem.branch_miss <= ex.branch && exec_branch_taken != ex.predicted_taken;
                mem.redirected <= redirect;

                if (trap_ex || redirect) begin
                    id.valid <= 0;
                    ex.valid <= 0;
                    saved <= 0;
                    if (trap_ex)
                        stop_fetch <= 1;
                    else
                        pc <= exec_next_pc;
                end else if (load_use) begin
                    ex.valid <= 0;
                end else begin
                    ex <= decoded;
                    id.valid <= fetch_fire;
                    if (fetch_fire) begin
                        id.pc <= pc;
                        id.insn <= fetched_insn;
                        id.predicted_pc <= predicted_pc;
                        id.predicted_taken <= predicted_taken;
                        pc <= predicted_pc;
                        saved <= 0;
                    end
                end
            end
        end
    end
endmodule
