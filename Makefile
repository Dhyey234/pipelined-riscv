# All compiler invocations in the provided flow are capped at two jobs.
VERILATOR ?= verilator
PYTHON ?= python3
RTL := rtl/apex_core.sv rtl/apex_decode.sv rtl/apex_execute.sv
SIM := build/baseline/Vapex_core

.PHONY: all sim lint test
all: test

sim: $(SIM)

$(SIM): $(RTL) sim/main.cpp Makefile
	mkdir -p $(@D)
	+$(VERILATOR) --cc --exe --build -j 2 --trace -Wall --top-module apex_core \
		--Mdir $(abspath $(@D)) $(RTL) $(abspath sim/main.cpp)

lint:
	$(VERILATOR) --lint-only -Wall --top-module apex_core $(RTL)

test: $(SIM)
	$(PYTHON) -m verify.run --sim $(SIM) --baseline --report build/baseline-tests.json --wave build/waves/baseline.vcd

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
