# Five-Stage Pipelined RISC-V Processor portfolio

Five-Stage Pipelined RISC-V Processor is a five-stage RV32I core built and verified in SystemVerilog. Its selectable predictor and split caches make individual microarchitecture changes measurable. The project uses a Python architectural interpreter, a Verilator bus and retirement checker, and an open ECP5 mapping and routing flow.

## Evidence

| Artifact | What to inspect |
| --- | --- |
| [Architecture diagrams](ARCHITECTURE.md) | Stage boundaries, forwarding, recovery and cache paths |
| [Load-use waveform](evidence/waves/load-use.svg) and [redirect waveform](evidence/waves/redirect.svg) | Interlock, memory acknowledgement and wrong-path flush |
| [Verification](evidence/verification.json) | Seven configurations, 1,029 runs and 302,337 retirement comparisons |
| [Benchmark data](evidence/benchmarks.json) | All 42 measurements with binary hashes, signatures, CPI, stalls, prediction and traffic |
| [FPGA data](evidence/fpga.json) | Mapped cells, routed utilization, Fmax and critical path endpoints |
| [JSON index](evidence/portfolio.json) | Artifact map and source fingerprints |

The baseline passed 138 runs before prediction or cache RTL was added. The final matrix passed 147 runs per configuration. Each matrix entry exercised 22 directed programs, 24 reproducible random streams and three compiled C workloads across three memory profiles. No architectural differences or unmatched external writes survived the checker. The test count is evidence for the sampled programs. Measurements do not include a formal proof or an external conformance suite.

## Measured cycle and memory results

The same compiled binary was used for every configuration of a workload. Each simulation began cold. The table uses backing memory that waits three instruction-port cycles and five data-port cycles before acknowledging each request. It includes pipeline fill and the terminal trap edge. CPI excludes the terminal trap from retired instruction count.

| Workload | Retired | Baseline cycles / CPI | Combined cycles / CPI | Cycle speedup | Combined I$ hit | Combined D$ load hit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Mixed branches | 2,802 | 13,452 / 4.80 | 3,155 / 1.13 | 4.26× | 98.70% | — |
| Array reuse | 3,280 | 17,932 / 5.47 | 5,592 / 1.70 | 3.21× | 98.94% | 93.75% |
| Pointer chase | 1,164 | 5,696 / 4.89 | 1,326 / 1.14 | 4.30× | 98.03% | 87.50% |

On array reuse, the combined configuration reduces instruction backing reads from 3,690 to 35 and data backing reads from 384 to 24. The 409 external writes remain because the cache writes through. Stall cycles fall from 14,240 to 2,266. With same-cycle backing memory, the combined and prediction-only configurations have identical cycle counts for all three workloads. The caches still reduce traffic.

The compact configuration uses eight entries in each cache and eight branch counters. It records zero D-cache hits on both array reuse and pointer chase. Its I-cache still helps the two loops, but the larger mixed-branch footprint drives its I-cache miss count to 2,565, compared with 38 in the combined configuration.

## Prediction tradeoffs

Direction accuracy includes only retired conditional branches. Both enabled predictors also predict aligned direct jumps, so the cycle comparison includes their effects. JALR still resolves in EX.

| Workload | Conditional branches | Baseline always fall-through | Static backward taken | Bimodal |
| --- | ---: | ---: | ---: | ---: |
| Mixed branches | 564 | 19.50% | 51.06% | 79.79% |
| Array reuse | 424 | 4.25% | 95.75% | 95.05% |
| Pointer chase | 128 | 0.78% | 99.22% | 98.44% |

Mixed branches benefit from history. The other two workloads include backward loops that static prediction can handle immediately. The two-bit table starts weakly fall-through and must learn the first taken iteration.

## ECP5 area and timing

Yosys mapped the full observation-enabled core and ran `check -assert`. nextpnr placed and routed each configuration on LFE5U-25F, CABGA381, speed grade 6, at a 40 MHz target and seed 1. Out-of-context routing excludes device I/O and global clock routing. The measured clock numbers are estimates for internal FPGA paths. Area is FPGA resource usage. [nextpnr ECP5 options](https://github.com/YosysHQ/nextpnr/blob/main/ecp5/main.cc).

| Configuration | Yosys LUT4 | Yosys FF | Distributed RAM cells | Routed COMB | Fmax estimate | 40 MHz |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Baseline | 4,610 | 2,136 | 0 | 5,298 | 44.74 MHz | met |
| Static | 4,508 | 2,139 | 0 | 5,194 | 45.74 MHz | met |
| Dynamic | 5,156 | 2,280 | 0 | 5,876 | 40.25 MHz | met |
| I-cache | 5,109 | 2,264 | 56 | 6,247 | 45.63 MHz | met |
| D-cache | 5,024 | 2,268 | 30 | 6,006 | 44.55 MHz | met |
| Combined | 5,696 | 2,518 | 86 | 7,098 | 39.35 MHz | missed |
| Compact | 4,900 | 2,311 | 30 | 5,946 | 42.69 MHz | met |

The combined design uses 34.0% more routed combinational sites than baseline and has a 12.0% lower estimated Fmax. The reported internal path runs from an EX register to an I-cache RAM cell. The clock estimate comes from one placement seed. The cycle measurements hold the memory model in cycles, so a board-level throughput claim would require memory and clock measurements in the integrated system.

## Scope of the project

The processor has no privileged environment or physical board validation. It uses blocking, one-word cache lines and a small untagged direction table. C workloads are compact kernels, with no operating system, full application runtime, or standardized performance suite. The results establish repeatable tradeoffs for this design and these workloads.

A useful design-review walkthrough is the measured load-use bubble. Start at the load and consumer in the directed test, show the held pipeline and later acknowledgement in the waveform, then point to the WB forwarding mux and differential assertion that protect the result.
