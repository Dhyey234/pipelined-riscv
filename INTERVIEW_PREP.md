# Five-Stage Pipelined RISC-V Processor interview preparation

Draw the five stages from memory. For each stage, name one payload field and one event that may prevent it from advancing. Ground each answer in an instruction sequence, a waveform, or a measured result.

## Pipeline and correctness

### Why are there two forwarding sources?

Write `addi x7,x0,1`, `addi x7,x7,1`, and `addi x8,x7,1` on successive rows. When the third instruction executes, x7 is a candidate from both older instructions. EX/MEM holds the younger result, 2, so x8 becomes 3. The WB result is useful when it is the only matching producer. Reads of x0 bypass both paths.

### Why stall on an immediate RAW dependency after a load?

During the load's MEM stage, the address in EX/MEM is available and the loaded value may still be on its way from memory. Without an interlock a consumer could use the address or a stale register value. Let the load leave EX, keep the dependent in ID, and insert one bubble. After acknowledgement, WB can forward the extended value. The detector must check the store data source, branch operands, and JALR base as well as ALU operands.

### What if WB contains the needed value during a prolonged data stall?

WB commits once and its valid bit clears while MEM, EX, and ID hold. An EX operand captured earlier would become stale again if it relied on a transient WB mux selection. Capture the forwarded operand into the held EX entry on the first stalled edge. A directed test makes a held EX instruction use this value after WB drains.

### Can you flush an outstanding bus request?

Five-Stage Pipelined RISC-V Processor's protocol requires stability until acknowledgement. Flush the younger pipeline entries immediately and redirect the logical fetch PC. Keep the old address on the bus until ready. A response for another address is discarded. The I-cache can retain the returned immutable word even if the pipeline discards it. Explain how this design would change if the fabric provided cancellable transaction IDs.

### How does a precise trap avoid a wrong-path store?

EX detects the fault and invalidates younger ID and EX slots at the advance edge. A faulting memory instruction cannot drive the data port. An older MEM operation may have to finish first and older WB may still commit during that wait. The trap moves to WB in program order, reports the faulting PC once, and has no store or register write. The terminal trap test places a store on each side of EBREAK and checks the external bus records.

### A branch predicted fall-through turns out taken, but its displacement is +4. Should it flush?

Both candidate next PCs are the same. Direction accuracy records a miss, while the next-PC comparison correctly leaves the pipeline alone. This is a useful example when reviewing a dashboard where direction misses and redirects differ.

## Memory and prediction

### Why write-through and no allocation on a D-cache store miss?

Every store reaches backing memory in program order. Only reads fill a line, so there is no dirty bit or eviction writeback path. A resident store merges enabled bytes at acknowledgement. A store to a conflicting tag leaves the resident line intact. The cost is that even a store hit inherits the external write latency. The array workload issues 409 external writes in both the baseline and combined configurations.

### Where can a larger predictor lose to a static rule?

A loop with a backward branch can be predicted taken on its first visit by the static rule. A cold two-bit entry initialized weakly fall-through misses that first taken outcome and typically misses loop exit. Closely indexed branches can also interfere in the untagged table. In the measured pointer-chase loop, the static predictor misses one of 128 branches and the bimodal predictor misses two.

### A load hit returns stale bytes after a store. How do you debug it?

Use a directed sequence `lw`, `sb` at lane 3, `lw` to the same aligned word. Trace the tag hit, lane strobe, shifted data, acknowledgement, and cache line. Repeat with data wait states and watch for early or duplicate updates. Then put a store to a conflicting tag between the loads to test the no-allocation path. Compare external memory changes and each loaded value.

## Verification and physical implementation

### Why compare an interpreter at retirement?

The interpreter and pipeline take different numbers of cycles. Retirement gives them a shared in-order observation point. Match PC, encoding, next PC, destination, register value and store information. Check the separate external write stream so reporting the correct store in WB cannot hide a duplicated or wrong-path bus write. Check terminal trap state too. Shared test encodings can still hide mistakes, so the harness also runs GCC-generated images and independent result signatures.

### What coverage can you claim?

Give the configurations, seeds, workload classes and actual comparison count. Describe the exact directed assertions and memory profiles. Explain that differential testing checks the sampled programs and that the interpreter is another implementation with its own possible bugs. Discuss how independent ISA conformance tests and formal properties such as “x0 never changes” would extend the current evidence.

### Which optimization is the best for this workload?

Ask about the memory model and target first. With three instruction wait cycles, I-cache alone improves cycle count by 2.20× to 3.33× across the three measured programs. With same-cycle backing memory, those cache hits save traffic while providing the same cycle count as the corresponding predictor configuration. Bimodal prediction helps the mixed-branch benchmark. Static can win on predictable loops. Quote the exact comparison and clock estimate before making a throughput claim.

### Where would you look to improve timing?

Start from a reported endpoint pair and inspect the combinational segments and routed delay. The combined run reports an EX register to I-cache distributed RAM path. IF gating depends on recovery and pipeline control, so a small registered queue between the core and backing port could shorten a path at the cost of another state element and possible miss or redirect latency. Measure the revised critical path and rerun the variable-latency differential suite. An out-of-context estimate leaves board, clock I/O and external memory timing for integration.

## Whiteboard exercise

Given 3,280 retired instructions, 17,932 baseline cycles and 5,592 optimized cycles, compute CPI and cycle speedup. The values are 5.47, 1.70 and 3.21×. Suppose an optimization also lowers the estimated clock. Explain what assumptions would be needed to translate cycle speedup into elapsed-time speedup. Identify at least one result that should be stated as a simulated workload result and one that should be stated as an FPGA estimate.
