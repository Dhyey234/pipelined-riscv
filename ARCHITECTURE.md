# Five-Stage Pipelined RISC-V Processor architecture

![Five-stage pipeline showing the forward datapath, bypasses, memory ports and EX recovery](docs/diagrams/pipeline.svg)

## Stage boundaries

| Stage | Work and state handed off |
| --- | --- |
| IF | Issue an aligned word read at the current fetch PC. Predict a successor from the returned instruction. Save the PC, instruction, predicted successor, and predicted direction in IF/ID. |
| ID | Decode immediate layouts, source use, ALU function and legality. Read the register file with a same-edge WB bypass. Carry operand values, register IDs and control to ID/EX. |
| EX | Select the newest available source values. Compute ALU results, effective addresses, byte lanes, branch outcomes, links and fault status. Compare actual and predicted next PC. |
| MEM | Hold a load or store until the port acknowledges it. Extract a byte or halfword and extend the sign when required. Pass control-only and ALU instructions through. |
| WB | Write a nonzero destination, record retirement, or report the terminal trap. Store data already reached the port during MEM, so the WB store record is observational. |

The stage registers carry valid bits. Reset, bubbles and redirects clear these bits. Payload bits are ignored when a stage is invalid. The register file has asynchronous reads and synchronous writes, with x0 bypassed on every read.

## Hazards and recovery

For each EX source, the operand mux first matches a valid non-load writer in EX/MEM, then a valid writer in MEM/WB, then the stored ID read. The x0 check comes first. Both operands use this path, including branch comparisons, store data and JALR targets.

An immediate dependent on a load in EX cannot use its result in the next cycle's EX. The interlock keeps IF and ID in place, sends the load to MEM and writes an invalid ID/EX entry. When that load reaches WB, the dependent can receive the result through forwarding. Decode's source-use flags prevent a false dependency on immediate fields.

| Priority when controls overlap | Result on the next rising edge |
| --- | --- |
| Reset | Clear validity, register state, counters and input transaction tracking. |
| Data port holds MEM | Let WB drain once. Hold MEM, EX and ID. Latch currently forwarded EX operands so the WB value survives the hold. |
| EX trap or redirect | Move the EX instruction to MEM. Clear ID and EX validity and discard a saved fetch response. For a redirect, load the resolved target. For a trap, stop new fetches. |
| Load-use interlock | Advance EX and hold ID. Insert a bubble in EX. |
| Normal | Advance stages. A missing IF response inserts a bubble in ID and does not prevent older instructions from advancing. |

In a full pipeline with single-cycle memory, a redirect discards the younger ID instruction and loses an IF slot, costing two cycles. Slower memory changes the observed penalty. A request presented externally must remain stable until ready, so an older outstanding IF read can outlive a redirect. The core compares the response address with the current fetch PC before accepting it. A response for the current PC that arrives while IF is held can occupy the one-word saved response slot. An older response with the same address as the new PC is usable because instruction memory is immutable.

## Branch prediction

The baseline always chooses PC + 4. Static prediction uses the sign of the B displacement. The bimodal predictor indexes an untagged two-bit state table with low word-address bits from the branch PC. It resets to weakly fall-through and increments on taken or decrements on fall-through until saturation. Training occurs when a nonfaulting conditional branch leaves EX. An occupied MEM stage holds EX and postpones training. Two branches mapping to the same slot can change each other's predictions. An aligned JAL target is available from the fetched word. JALR depends on an operand and is resolved in EX. Unaligned targets are suppressed at fetch and handled precisely by EX if actually taken.

## Split memory

![Direct-mapped word cache showing the tag check and load/store paths](docs/diagrams/cache.svg)

Each port can bypass the cache. Enabled caches use one 32-bit word per line. With 32 lines, address bits [6:2] select the line and [31:7] carry the tag. A read hit can complete in the request cycle. A miss exposes an ordinary blocking read on the external port. The returning word both supplies the CPU response and fills the cache. A store waits for backing memory even when resident. It updates only the strobed lanes of a resident word after acknowledgement. A store miss preserves any resident word with the same index.

The caches favor simple correctness and deterministic traffic accounting. The combinational tag check and data select feed the pipeline immediately. This structure can consume fabric LUTs and registers instead of synchronous block RAM and can lengthen the address-to-response path. One-word lines capture temporal reuse while every cold word needs a separate transaction.

## Verification and synthesis boundaries

The C++ harness checks stable requests, separate byte memories and terminal drain. The Python interpreter executes one architectural instruction at a time. It compares the complete ordered retirement stream and the independent external writes. The verification matrix also checks D-cache occupancy-derived counts, directed I-cache reuse, exact static direction misses and a directed dynamic counter sequence. It uses a reproducible image and wait seed for each run.

Yosys elaborates the same apex_core top used in simulation. nextpnr evaluates it out of context. The backing memories, FPGA pads, board clock path and instrumenting logic beyond the core's existing observation ports are excluded from the routed design. The exposed 32-bit counters and retirement outputs are retained in each comparison. See [portfolio measurements](PORTFOLIO.md) for the target, clock estimates and scope.
