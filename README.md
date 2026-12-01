# Five-Stage Pipelined RISC-V Processor

Five-Stage Pipelined RISC-V Processor is a synthesizable five-stage RV32I processor with selectable branch prediction and independent instruction and data caches. The same core is exercised by an architectural differential checker and mapped to a Lattice ECP5 for estimated area and timing.

![Five-stage RISC-V pipeline](docs/diagrams/pipeline.svg)

The pipeline forwards operands and stalls on hazards or memory waits. A retirement trace and external writes allow the reference interpreter to compare architectural behavior even when a cache or predictor changes internal timing. [Pipeline and memory system](ARCHITECTURE.md)

## Archived results

| Check | Result and scope |
| --- | --- |
| Differential verification | 1,029 runs across seven configurations and 302,337 retired-instruction comparisons |
| `array_reuse` simulation | 17,932 baseline cycles and 5,592 combined cycles with modeled 3/5-cycle I/D response waits |
| ECP5 out-of-context route | 39.35 MHz estimated for the combined configuration under a 40 MHz target |

The cycle comparison uses the same compiled workload. The FPGA estimate describes one routed core and does not establish board frequency or end-to-end application time. [Verification](evidence/verification.json) · [Workload data](evidence/benchmarks.json) · [FPGA reports](evidence/fpga.json)

## Quick start

On Ubuntu 26.04 x86-64 or WSL, the baseline smoke test uses GNU Make, Python 3.10+, a host C++ compiler, Verilator and the bare-metal RISC-V GCC and binutils toolchain. It regenerates the baseline simulator and runnable images. Record the compiler and Verilator versions when comparing results with the archive.

```bash
sudo apt-get install make g++ python3 verilator gcc-riscv64-unknown-elf \
  binutils-riscv64-unknown-elf
make lint test
```

## Full verification and FPGA reproduction

Install Yosys with ECP5 support, nextpnr-ecp5 with its chip database, and Graphviz for the optional stages.

```bash
sudo apt-get install yosys nextpnr-ecp5 graphviz
```

For Ubuntu with the corresponding apt packages available, a no-root setup downloads and unpacks the tools under `build/tools`. Run the commands from the repository root in Bash. The bootstrap can relocate the chip database lookup in the extracted router copy for releases with a fixed system path.

```bash
bash scripts/bootstrap-wsl.sh
source build/tools/env.sh
```

```bash
make test                            # baseline lint is available via make lint
make verify                          # strict lint and differential tests for all configurations
make bench                           # same workload image for every configuration
make fpga                            # Yosys and nextpnr area and timing
make diagrams                        # regenerate Graphviz SVGs
make export                          # package measured JSON and waveform evidence
```

Run `make verify bench fpga diagrams export` to rebuild the evidence. The Makefile serializes the configuration loop and limits Verilator compilation to two jobs. Simulators use one runtime thread. nextpnr uses up to two workers. The shipped snapshots are in [evidence](evidence/portfolio.json). Rebuilt snapshots are under `build/portfolio-export/`.

Use `make test CONFIG=combined` to test one named configuration. Available configurations are `baseline`, `static`, `dynamic`, `icache`, `dcache`, `combined` and `compact`. Their parameters are in [configs.json](scripts/configs.json). `CROSS`, `VERILATOR`, `YOSYS`, `NEXTPNR` and `DOT` can override tool locations or the cross-compiler prefix.

## Inspect a program or waveform

The compiler produces RV32I ELFs, disassembly and flat 64 KiB-addressed test images. To run an image directly, pass instruction wait, data wait, jitter, seed and a cycle limit. The driver emits ordered `R` retirement events, observable `S` stores, a terminal `T` trap and a `C` counter snapshot.

```bash
make test
build/baseline/Vapex_core build/workloads/branch_mix.bin 3 5 0 1 100000 build/example.vcd
gzip -dc evidence/waves/hazard.vcd.gz > build/hazard.vcd
gtkwave build/hazard.vcd             # optional viewer
```

## Project map

| Read | What it covers |
| --- | --- |
| [SPEC.md](SPEC.md) | ISA behavior, traps, memory contract, parameters and counters |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Pipeline, forwarding, recovery, prediction and caches |
| [LEARNING_GUIDE.md](LEARNING_GUIDE.md) | A guided build-up from flip-flops to the measured processor |
| [INTERVIEW_PREP.md](INTERVIEW_PREP.md) | Design, debug, verification and FPGA interview questions |
| [PORTFOLIO.md](PORTFOLIO.md) | Measured tradeoffs and evidence |
| [PROGRESS.md](PROGRESS.md) | Milestones and limitations |
| [AGENTS.md](AGENTS.md) | Repository development workflow |
| [LICENSE](LICENSE), [notices](THIRD_PARTY_NOTICES.md), [release notes](CHANGELOG.md) | License and release scope |

Five-Stage Pipelined RISC-V Processor uses a bare-metal terminal trap interface. Privileged execution, interrupts, CSRs, compressed instructions, multiplication and division, atomics, instruction-cache coherence, and misaligned data emulation are outside its hardware scope. FPGA results are out-of-context estimates for the core. The project has no board integration or hardware measurements.
