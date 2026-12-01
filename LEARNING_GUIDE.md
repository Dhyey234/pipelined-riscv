# Learning Five-Stage Pipelined RISC-V Processor

Start with [the pipeline diagram](docs/diagrams/pipeline.svg) and run `make test`. Use the sections in order for a first pass. Return to the waveforms when you can predict what each stage should do at an edge.

## 1. Bits, combinational logic, and clock edges

A bit is 0 or 1. A 32-bit word has 32 positions, numbered 31 through 0. Hexadecimal writes four bits per digit, so eight hex digits describe an entire word. The value `0xffffffff` can mean 4,294,967,295 when unsigned or −1 in two's complement. The bits stay the same. The instruction determines how a comparison interprets them.

A combinational circuit computes an output from its current inputs. A flip-flop captures a value at a clock edge and holds it through the next cycle. In SystemVerilog, `always_comb` describes logic such as selecting an ALU result. `always_ff @(posedge clk)` describes state such as the PC and registers. The `<=` updates in a clocked block take effect together after evaluation. That lets WB capture the old MEM instruction while MEM takes the old EX instruction at the same edge.

**Try it.** Use `rtl/apex_execute.sv` to predict the result of signed and unsigned comparisons between `0xffffffff` and `0x00000001`. Signed less-than gives 1. Unsigned less-than gives 0.

## 2. How a word becomes an instruction

RISC-V defines the architectural contract. For example, `addi x5,x0,7` adds a sign-extended immediate to x0 and writes x5. At the hardware boundary it is the word `0x00700293`.

| Field | Bits | Example |
| --- | --- | --- |
| Opcode | 6:0 | `0x13`, integer immediate |
| Destination | 11:7 | 5 |
| Function | 14:12 | 0, add |
| Source | 19:15 | 0 |
| Immediate | 31:20 | 7 |

`apex_decode.sv` selects controls and reconstructs the immediate. A 12-bit immediate of `0xffd` means −3. The code `{{20{insn[31]}}, insn[31:20]}` copies the top bit 20 more times, producing `0xfffffffd`. The ALU accepts the same 32-bit input shape for register and immediate arithmetic. Branch, jump, and store encodings scatter pieces of the immediate, so the decoder reassembles them by format.

**Try it.** Follow ADDI through `uses_rs1`, `rhs_imm` and `alu_op` in the decoder and the two ALU input muxes in `apex_execute.sv`. Then find the register file write in `apex_core.sv`. Explain why the same write to x0 leaves x0 at zero.

## 3. Make five instructions overlap

![The core's five stages](docs/diagrams/pipeline.svg)

IF brings in an instruction, ID decodes and reads registers, EX computes, MEM handles data memory, and WB commits the result. The first independent instruction takes five stages to reach WB. With a new instruction entering each cycle, a full pipeline can still retire one per cycle.

| Cycle | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Instruction A | IF | ID | EX | MEM | WB | | |
| Instruction B | | IF | ID | EX | MEM | WB | |
| Instruction C | | | IF | ID | EX | MEM | WB |

Three instructions reach WB in seven cycles in this example. The full pipeline has a throughput of one result per cycle in its steady state. Fill and drain make the average lower for a short run. A valid bit tells each stage whether its payload may have effects. A bubble occupies a slot with its valid bit clear.

## 4. Forward a result or wait for it

Consider `addi x1,x0,41` followed by `addi x2,x1,1`. When the second instruction reaches EX, the first has computed 41 and is in MEM. The forwarding mux gives the second instruction 41 even though its previously captured register-file value might be zero. It produces 42. If two older instructions write x1, the valid MEM result has precedence over WB because MEM is younger.

A load has different timing. Assume a ready data port and examine `lw x2,0(x20)` followed immediately by `addi x3,x2,1`.

| Cycle | Load | Consumer | Control |
| --- | --- | --- | --- |
| 3 | EX computes address | ID | Detect matching source |
| 4 | MEM reads data | ID held | EX is a bubble |
| 5 | WB has the load value | EX | Forward WB to EX |
| 6 | | MEM | Consumer advances |
| 7 | | WB | Consumer retires |

In `apex_core.sv`, `load_use` checks the in-flight load's destination against only the registers that ID really reads. The interlock holds ID, allowing the load to move. When the data port holds MEM for longer, EX and ID wait too. WB can still drain. The code below captures a forwarded value before that WB slot becomes invalid.

```systemverilog
if (wait_data) begin
    wb.valid <= 0;
    ex.a <= src_a;
    ex.b <= src_b;
end
```

![Measured load-use stall with a delayed load response](evidence/waves/load-use.svg)

In the baseline trace, A marks the interlock at cycle 9 and B marks load acknowledgement at cycle 13. EX becomes invalid after A while ID stays valid. Before B, `wait_data` keeps the pipeline from losing the parked consumer. After B, the load is in WB when the consumer enters EX. The trace's grid uses simulator clock edges and an arbitrary time scale.

**Try it.** In `verify/programs.py`, find the two consecutive writes to x7 in `hazard`. Predict x8, then identify the WB and MEM candidates for its source at the same edge.

## 5. Recover from a bad guess

A branch compares two operands and chooses between PC + 4 and a relative target. A jump also writes PC + 4 to its link register when the destination is nonzero. For example, `jal x1,+12` at `0x100` writes `0x104` to x1 and continues at `0x10c`. JALR forms a target from a register and immediate, then clears bit zero. A target of `0x10d` becomes `0x10c`. If bit one is set afterward, RV32I instruction alignment causes a trap.

The core saves its predicted successor beside the instruction. When EX computes a different successor, it clears the younger stage entries and changes the fetch PC at the same edge. The resolving branch itself proceeds to MEM. An outstanding wrong-path fetch remains on the bus until ready, then the returned word is usable only when its address matches the current PC.

![Measured EX redirect and valid-bit flush](evidence/waves/redirect.svg)

C marks the first taken loop branch in the baseline hazard trace. The next PC becomes `0x24` and both younger slots are invalidated at the edge. Follow `retire_valid` while reading the retire PC, which can carry stale payload bits on invalid cycles.

## 6. Read and write a little-endian word

An address names a byte. The data port returns the aligned word that contains it. Suppose the word at `0x4000` is `0x80ff7f01`.

| Address | Byte |
| --- | --- |
| `0x4000` | `0x01` |
| `0x4001` | `0x7f` |
| `0x4002` | `0xff` |
| `0x4003` | `0x80` |

LB from `0x4003` gives `0xffffff80`. LBU gives `0x00000080`. SH of `0xabcd` at `0x4002` puts `0xabcd0000` on the write-data bus and drives strobes `1100`. The two lower bytes survive, producing `0xabcd7f01`. A halfword at an odd address or a word at an address that is not divisible by four traps before a data request can issue.

In `apex_execute.sv`, walk from the effective address low bits to `store_data` and `store_mask`. In `apex_core.sv`, follow `load_word` to the signed or unsigned value passed into WB.

## 7. Predict from direction and history

The baseline predicts PC + 4. The static variant predicts backward branches taken because loops often branch backward. The 2-bit variant remembers the recent direction at an indexed entry. It predicts taken in the two high states.

| State | Prediction | Outcome fall-through | Outcome taken |
| --- | --- | --- | --- |
| `00` | fall-through | `00` | `01` |
| `01` | fall-through | `00` | `10` |
| `10` | taken | `01` | `11` |
| `11` | taken | `10` | `11` |

Starting at `01`, the outcome sequence T, T, T, N yields two wrong predictions, on the first taken and on exit. After a long taken run, a single exit only weakens the taken prediction. Indexing is cheap and can alias. With 64 entries, PC `0x40` and PC `0x140` both select slot 16. A taken-heavy branch and a fall-through-heavy branch at those addresses can interfere.

**Try it.** Compare `branch_mix` and `pointer_chase` in the exported benchmark. Find a case where the static direction rule beats the bimodal table. Check the branch count before comparing accuracy percentages.

## 8. Cache a recently used word

![The direct-mapped cache](docs/diagrams/cache.svg)

A cache entry stores a valid bit, address tag and data. The index selects one entry and the tag tells whether it stores this address. With 32 lines, `0x4004` and `0x4084` both select index 1 but have tags `0x80` and `0x81`. Load the first, then load the second, then load the first again. All three miss in a cold cache because they overwrite the same entry. Loading the first twice in a row instead produces one miss and one hit.

Read misses fill on acknowledgement. An acknowledged store changes backing memory and merges bytes into an existing cache entry if its tag matches. A store to a different tag passes through while preserving the resident line. The cache never returns a dirty word that still needs writing out.

**Try it.** Follow the `write_mask` expression in `apex_word_cache.sv`. Starting with `0x80ff7f01`, work out the masked merge for the halfword store from the previous section. Run `make test CONFIG=combined` to test compiled workloads with caches enabled.

## 9. Verify the implementation and read the measurements

The interpreter in `verify/model.py` advances one instruction at a time using its own registers, byte memory and PC. It has no knowledge of forwarding, predictor state or pipeline slots. For a load, it reads bytes at the architectural address. The RTL uses an aligned transfer and a byte selector. Their different methods make the comparison more valuable.

`verify/run.py` compares PC, instruction, next PC, destination, value and any store for every WB event. It also compares external write strobes and values, checks terminal traps and reconstructs expected D-cache loads from the interpreter's addresses. Tests include wrong-path stores, illegal encodings, subword lanes, dependent loads, random streams with reproducible seeds, and C programs compiled with `-march=rv32i`.

CPI is cycles divided by retired instructions. At 1,200 cycles and 1,000 retired instructions, CPI is 1.2. For the same image, cutting 900 cycles to 600 gives a 1.5× cycle speedup. Time also depends on the clock period. The routed clock estimate comes from the longest constrained internal path. At 40 MHz, one period is 25 ns. A 26 ns path needs about 38.5 MHz or less in that timing model. Compare cycle count, mapped logic, and clock together when deciding whether an optimization is worthwhile.

**Practice interview.** If forwarding works for ALU operations but fails only on `lw; sw` with memory stalls, which operands and valid bits would you trace? If an I-cache reduces requests by 98% with a same-cycle memory model, why might the cycle count stay flat? Work through [the interview prompts](INTERVIEW_PREP.md) after attempting both.
