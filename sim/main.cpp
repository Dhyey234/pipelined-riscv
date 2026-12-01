#include "Vapex_core.h"
#include "verilated.h"
#include "verilated_vcd_c.h"

#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

constexpr unsigned memory_size = 65536;

struct Request {
    uint32_t address = 0;
    uint32_t data = 0;
    unsigned mask = 0;

    bool operator==(const Request& other) const {
        // Write data is a don't-care for a read.
        return address == other.address && mask == other.mask && (!mask || data == other.data);
    }
};

struct Memory {
    std::array<uint8_t, memory_size> bytes{};
    Request pending{};
    unsigned latency, jitter, remaining = 0;
    uint32_t rng;
    bool busy = false;

    Memory(unsigned base, unsigned spread, uint32_t seed)
        : latency(base), jitter(spread), rng(seed) {}

    bool response(bool request, const Request& fields) {
        if (busy && (!request || !(pending == fields)))
            throw std::runtime_error("request changed before acknowledgement");
        if (!request)
            return false;
        if (!busy) {
            if (fields.address % 4)
                throw std::runtime_error("unaligned external bus address");
            pending = fields;
            rng = rng * 1664525u + 1013904223u;
            remaining = latency + (rng >> 16) % (jitter + 1);
            busy = true;
        }
        return remaining == 0;
    }

    uint32_t read() const {
        // Unmapped instruction reads yield an illegal encoding. Speculation is allowed.
        if (pending.address >= bytes.size())
            return 0;
        uint32_t value = 0;
        for (unsigned lane = 0; lane < 4; ++lane)
            value |= uint32_t(bytes[pending.address + lane]) << (8 * lane);
        return value;
    }

    void edge(bool ready) {
        if (!busy)
            return;
        if (!ready) {
            --remaining;
            return;
        }
        if (pending.mask && pending.address >= bytes.size())
            throw std::runtime_error("store outside test memory");
        for (unsigned lane = 0; lane < 4; ++lane)
            if (pending.mask & (1u << lane))
                bytes[pending.address + lane] = uint8_t(pending.data >> (8 * lane));
        busy = false;
    }
};

int simulate(int argc, char** argv) {
    if (argc < 7 || argc > 8)
        throw std::runtime_error("usage: simulator image i_wait d_wait jitter seed cycle_limit [wave.vcd]");
    const auto number = [argv](int index) { return std::stoul(argv[index]); };
    std::ifstream source(argv[1], std::ios::binary);
    if (!source)
        throw std::runtime_error("could not open memory image");
    const std::vector<char> image{std::istreambuf_iterator<char>(source), {}};
    if (image.size() > memory_size)
        throw std::runtime_error("image too large");

    Memory instruction(number(2), number(4), number(5));
    Memory data(number(3), number(4), number(5) ^ 0x93c7e21u);
    for (unsigned index = 0; index < image.size(); ++index)
        instruction.bytes[index] = data.bytes[index] = uint8_t(image[index]);

    auto context = std::make_unique<VerilatedContext>();
    context->threads(1);
    context->traceEverOn(argc == 8);
    auto core = std::make_unique<Vapex_core>(context.get());
    auto trace = std::make_unique<VerilatedVcdC>();
    if (argc == 8) {
        core->trace(trace.get(), 8);
        trace->open(argv[7]);
    }
    auto tick = [&](bool level) {
        core->clk = level;
        core->eval();
        if (trace->isOpen())
            trace->dump(context->time());
        context->timeInc(5);
    };
    core->reset = 1;
    core->i_ready = core->d_ready = 0;
    core->i_rdata = core->d_rdata = 0;
    tick(false);
    tick(true);
    core->reset = 0;
    const auto cycle_limit = number(6);
    const auto drain_cycles = number(2) + number(4) + 6;
    bool trapped = false;
    unsigned drain = 0;
    for (unsigned cycle = 1; cycle <= cycle_limit; ++cycle) {
        core->clk = 0;
        core->i_ready = core->d_ready = 0;
        core->eval();
        const Request dr{core->d_addr, core->d_wdata, core->d_wstrb};
        const bool d_ack = data.response(core->d_req, dr);
        core->d_ready = d_ack;
        core->d_rdata = d_ack ? data.read() : 0;
        core->eval();
        const Request ir{core->i_addr, 0, 0};
        const bool i_ack = instruction.response(core->i_req, ir);
        core->i_ready = i_ack;
        core->i_rdata = i_ack ? instruction.read() : 0;
        tick(false);

        if (i_ack && (!core->i_req || core->i_addr != ir.address))
            throw std::runtime_error("instruction address changed with ready");
        if (d_ack && (!core->d_req ||
            !(Request{core->d_addr, core->d_wdata, core->d_wstrb} == dr)))
            throw std::runtime_error("data fields changed with ready");
        if (d_ack && dr.mask) {
            unsigned data_mask = 0;
            for (unsigned lane = 0; lane < 4; ++lane)
                if (dr.mask & (1u << lane))
                    data_mask |= 0xffu << (lane * 8);
            std::cout << "S " << dr.address << ' ' << dr.mask << ' ' << (dr.data & data_mask) << '\n';
        }
        if (core->retire_valid) {
            if (trapped)
                throw std::runtime_error("retirement after trap");
            unsigned data_mask = 0;
            for (unsigned lane = 0; lane < 4; ++lane)
                if (core->retire_store_mask & (1u << lane))
                    data_mask |= 0xffu << (lane * 8);
            std::cout << "R " << core->retire_pc << ' ' << core->retire_insn << ' '
                      << core->retire_next_pc << ' ' << unsigned(core->retire_rd) << ' '
                      << (core->retire_rd ? core->retire_value : 0) << ' '
                      << (data_mask ? core->retire_store_addr : 0) << ' '
                      << unsigned(core->retire_store_mask) << ' '
                      << (core->retire_store_data & data_mask) << '\n';
        }
        if (core->trap_valid) {
            if (trapped)
                throw std::runtime_error("second terminal trap");
            std::cout << "T " << core->retire_pc << ' ' << core->retire_insn << ' '
                      << unsigned(core->trap_cause) << '\n';
            trapped = true;
        }
        tick(true);
        instruction.edge(i_ack);
        data.edge(d_ack);
        if (trapped && !core->halted)
            throw std::runtime_error("core did not halt after trap");
        if (trapped && ++drain == drain_cycles) {
            if (instruction.busy || data.busy || core->i_req || core->d_req)
                throw std::runtime_error("outstanding bus activity after terminal drain");
            std::cout << "C " << core->cycles << ' ' << core->retired << ' ' << core->stall_cycles
                      << ' ' << core->load_stalls << ' ' << core->memory_stalls << ' '
                      << core->fetch_stalls << ' ' << core->branches << ' ' << core->branch_misses
                      << ' ' << core->redirects << ' ' << core->i_hits << ' ' << core->i_misses << ' '
                      << core->d_hits << ' ' << core->d_misses << ' ' << core->i_bus_reads << ' '
                      << core->d_bus_reads << ' ' << core->d_bus_writes << '\n';
            core->final();
            if (trace->isOpen())
                trace->close();
            return 0;
        }
    }
    throw std::runtime_error("cycle limit exceeded");
}

int main(int argc, char** argv) {
    try {
        return simulate(argc, argv);
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
