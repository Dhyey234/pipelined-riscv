# ApexRV specification

## Execution environment

ApexRV is a single-hart, in-order implementation of the RV32I integer instruction semantics in a bare-metal execution environment. Reset starts at a four-byte-aligned `RESET_PC` (default zero) and clears the register file and counters. The address space is 32-bit and little-endian. Instructions are four bytes. Source and destination register zero always read as zero and discard writes.

| Instruction family | Supported operations |
| --- | --- |
| Upper immediate | LUI, AUIPC |
| Integer register | ADD, SUB, SLL, SLT, SLTU, XOR, SRL, SRA, OR, AND |
| Integer immediate | ADDI, SLTI, SLTIU, XORI, ORI, ANDI, SLLI, SRLI, SRAI |
| Conditional transfers | BEQ, BNE, BLT, BGE, BLTU, BGEU |
| Unconditional transfers | JAL, JALR, including link and JALR bit-zero clearing |
| Data memory | LB, LH, LW, LBU, LHU, SB, SH, SW |
| Ordering | FENCE and FENCE.TSO, satisfied by the blocking, ordered data port |
| Environment calls | ECALL and EBREAK report terminal traps |

An illegal encoding, misaligned taken transfer, or misaligned data access raises a terminal trap. Older instructions complete first and a faulting instruction has no register or data-memory side effects. Cause values are 0 (instruction address alignment), 2 (illegal instruction), 3 (EBREAK), 4 (load alignment), 6 (store alignment), and 11 (ECALL, platform convention). The trap reports the offending instruction and its PC for one cycle. The core then stays halted until reset. Instruction and data bus faults, interrupts, CSRs, privileged modes, trap vectors, virtual memory, self-modifying code, and ISA extensions including Zifencei are outside the implementation. Data behind a cache must remain private and cacheable.

## Memory and retirement interfaces

Each split memory port completes a transfer on a rising edge with request and ready high. Address and write fields stay stable while a request is pending. Reads return a 32-bit aligned word on the completion edge. The data port carries aligned addresses, four little-endian write strobes and lane-positioned write data. A slave can return ready in the request cycle or delay it by any number of cycles. Reset cancels outstanding requests, so the external slave must share the reset contract. Store acknowledgement means the strobed bytes are globally visible to later accesses on that port. Instruction reads can be speculative and must be side-effect-free.

Retirement signals describe the instruction in WB immediately before a rising edge. A normal instruction reports its PC, encoding, next PC, optional register update, and optional store transaction. A trap reports its matching PC and encoding with its cause and leaves `retire_valid` low. Payloads are meaningful only under their corresponding valid signals. While blocked, MEM can complete at most one transaction and WB may still drain.

## Architecture and counters

The five stages are IF, ID, EX, MEM and WB. EX resolves control transfers. A load-use interlock inserts one bubble when the next instruction consumes the load and the data port is ready. Forwarding carries the youngest available value into EX. Counter snapshots are wired outputs. CPI is cycles divided by retired instructions. All counters wrap modulo 2^32 and clear on reset.

Source for instruction semantics and field encodings [RISC-V Unprivileged ISA, RV32I 2.1](https://docs.riscv.org/reference/isa/unpriv/rv32.html).
