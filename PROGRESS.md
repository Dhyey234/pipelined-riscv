# Five-Stage Pipelined RISC-V Processor progress

| Milestone | Evidence |
| --- | --- |
| Repository inspection | The repository had an unborn master branch and no tracked or working files. |
| Baseline RTL and verification | Commit `0882e69` implements and verifies the five-stage baseline before prediction and caches. The original gate passed 138 runs and 43,005 retirement comparisons. |
| Predictor and cache integration | Commit `c70af8c` adds two enabled predictor modes and independent configurable caches. |
| Final functional verification | Strict lint and 147 differential runs passed for each of seven configurations. The 1,029 runs checked 302,337 retired instructions, external stores, terminal traps and the configured counters. |
| Benchmark sweep | Three compiled C programs across two memory profiles and seven configurations produced 42 verified rows. |
| FPGA estimate | All seven configurations synthesized and routed on the ECP5 target. Six met the 40 MHz target. Combined estimated Fmax was 39.35 MHz. |
| Evidence and learning materials | Pipeline and cache diagrams, annotated Verilator waveforms, raw trace, JSON exports, learning guide and interview questions are included. |

Validated in Ubuntu WSL using Verilator 5.032, RISC-V GCC 14.2.0, Yosys 0.52 and nextpnr 0.9. The tested no-root setup is in `scripts/bootstrap-wsl.sh`. No physical FPGA was available. FPGA synthesis and routing are core-only estimates. The functional evidence comes from the project's differential suite rather than an external conformance test or formal proof.

See [portfolio results](PORTFOLIO.md) and [specification limits](SPEC.md).

The v0.1.0 preparation check rebuilt the baseline simulator and workload images with freshly unpacked Ubuntu tool packages. It passed 147 runs across 49 programs and 43,191 retirement comparisons. The full seven-configuration results remain the archived evidence above.
