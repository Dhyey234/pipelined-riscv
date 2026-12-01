# All compiler invocations in the provided flow are capped at two jobs.
VERILATOR ?= verilator
PYTHON ?= python3
RTL := rtl/apex_core.sv rtl/apex_decode.sv rtl/apex_execute.sv rtl/apex_predict.sv rtl/apex_word_cache.sv
CONFIG ?= baseline
CONFIGS := $(shell $(PYTHON) -c 'import json; print(*json.load(open("scripts/configs.json")))')
PARAMS = $(shell $(PYTHON) -c 'import json; print(*(f"-G{k}={v}" for k,v in json.load(open("scripts/configs.json"))["$(CONFIG)"].items()))')
SIM := build/$(CONFIG)/Vapex_core

.NOTPARALLEL:
.SECONDARY:

.PHONY: all sim lint test verify
all: test

sim: $(SIM)

$(SIM): $(RTL) sim/main.cpp Makefile scripts/configs.json
	mkdir -p $(@D)
	+$(VERILATOR) --cc --exe --build -j 2 --trace -Wall --top-module apex_core $(PARAMS) \
		--Mdir $(abspath $(@D)) $(RTL) $(abspath sim/main.cpp)

lint:
	$(VERILATOR) --lint-only -Wall --top-module apex_core $(PARAMS) $(RTL)

test: $(SIM)
	$(PYTHON) -m verify.run --sim $(SIM) --config $(CONFIG) --report build/$(CONFIG)-tests.json --wave build/waves/$(CONFIG).vcd

verify:
	+set -e; for name in $(CONFIGS); do $(MAKE) lint test CONFIG=$$name; done

CROSS ?= riscv64-unknown-elf-
WORKLOAD_NAMES := branch_mix array_reuse pointer_chase
WORKLOAD_BINS := $(addprefix build/workloads/,$(addsuffix .bin,$(WORKLOAD_NAMES)))
CFLAGS_RV := -march=rv32i -mabi=ilp32 -O2 -ffreestanding -nostdlib -nostartfiles \
	-msmall-data-limit=0 -fno-if-conversion -fno-if-conversion2 -fno-pie \
	-Wl,--no-relax,--build-id=none,-T,workloads/link.ld

.PHONY: workloads
workloads: $(WORKLOAD_BINS)
test: $(WORKLOAD_BINS)

build/workloads/%.elf: workloads/%.c workloads/start.S workloads/link.ld
	mkdir -p $(@D)
	$(CROSS)gcc $(CFLAGS_RV) workloads/start.S $< -o $@
	$(CROSS)objdump -d $@ > $(@:.elf=.dis)

build/workloads/%.bin: build/workloads/%.elf
	$(CROSS)objcopy -O binary $< $@

YOSYS ?= yosys
NEXTPNR ?= nextpnr-ecp5

.PHONY: bench fpga
bench: workloads
	+set -e; for name in $(CONFIGS); do $(MAKE) sim CONFIG=$$name; done
	$(PYTHON) -m scripts.benchmark --verilator $(VERILATOR) --compiler $(CROSS)gcc

fpga:
	$(PYTHON) -m scripts.fpga --yosys $(YOSYS) --nextpnr $(NEXTPNR)

DOT ?= dot
DIAGRAMS := docs/diagrams/pipeline.svg docs/diagrams/cache.svg

.PHONY: diagrams waves export
diagrams: $(DIAGRAMS)

docs/diagrams/%.svg: docs/diagrams/%.dot
	$(DOT) -Tsvg $< -o $@

waves:
	+$(MAKE) test CONFIG=baseline
	$(PYTHON) -m scripts.wave

export:
	$(PYTHON) -m scripts.export
