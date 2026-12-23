// Runs the Verilated cpu.sv and talks to Python: one command per line on stdin,
// one JSON object per line on stdout.
//
//   load <32 hex digits>   hold reset, write all 16 bytes, release reset
//   reset                  one reset cycle; RAM keeps its contents, as in hardware
//   step <n>               run n clock cycles and return the state after each one
//   poke <addr> <byte>     write one RAM byte (decimal)
//   state                  current state
//   wave <file>            start a VCD file;  wave  (no file) closes it
//   quit
//
// A state is sampled with the clock low. Registers hold their current values, and the
// control signals, bus and ALU show what is about to happen at the next rising edge.
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <memory>
#include <sstream>
#include <string>

#include "Vcpu.h"
#include "Vcpu___024root.h"
#include "verilated.h"
#include "verilated_vcd_c.h"

namespace {

class Simulator {
public:
    Simulator() : cpu_(&context_) {
        context_.traceEverOn(true);
        cpu_.clk = 0;
        cpu_.rst = 1;
        cpu_.eval();
        reset();
    }
    ~Simulator() { closeWave(); }

    void clock() {
        cpu_.clk = 1;
        settle();
        cpu_.clk = 0;
        settle();
        ++cycle_;
    }

    void reset() {
        cpu_.rst = 1;
        settle();
        clock();
        cpu_.rst = 0;
        settle(0);
        cycle_ = 0;
    }

    void poke(unsigned address, unsigned value) {
        root().cpu__DOT__u_ram__DOT__mem[address & 15] = static_cast<uint8_t>(value);
        settle(0);
    }

    bool openWave(const std::string& path) {
        closeWave();
        wave_ = std::make_unique<VerilatedVcdC>();
        cpu_.trace(wave_.get(), 99);
        wave_->open(path.c_str());
        if (!wave_->isOpen()) {
            wave_.reset();
            return false;
        }
        wave_->dump(context_.time());
        return true;
    }

    void closeWave() {
        if (wave_) wave_->close();
        wave_.reset();
    }

    void print(std::ostream& out) {
        auto& r = root();
        auto field = [&](const char* name, unsigned value) {
            out << '"' << name << "\":" << value << ',';
        };
        out << '{';
        out << "\"cycle\":" << cycle_ << ',';
        field("state", r.cpu__DOT__u_control__DOT__state);
        field("pc", r.cpu__DOT__pc);
        field("mar", r.cpu__DOT__mar);
        field("ir", r.cpu__DOT__ir);
        field("a", r.cpu__DOT__a);
        field("b", r.cpu__DOT__b);
        field("out", cpu_.out);
        field("carry", r.cpu__DOT__carry_flag);
        field("zero", r.cpu__DOT__zero_flag);
        field("halted", cpu_.halted);
        field("bus", r.cpu__DOT__data);
        field("bus_sel", r.cpu__DOT__bus_sel);
        field("alu_result", r.cpu__DOT__alu_result);
        field("alu_carry", r.cpu__DOT__alu_carry);
        field("alu_zero", r.cpu__DOT__alu_zero);
        field("mar_load", r.cpu__DOT__mar_load);
        field("ir_load", r.cpu__DOT__ir_load);
        field("pc_inc", r.cpu__DOT__pc_inc);
        field("pc_load", r.cpu__DOT__pc_load);
        field("a_load", r.cpu__DOT__a_load);
#ifdef SAP1_NO_B                  // rtl_variants without a B register
        field("b_load", 0);
#else
        field("b_load", r.cpu__DOT__b_load);
#endif
        field("out_load", r.cpu__DOT__out_load);
        field("ram_we", r.cpu__DOT__ram_we);
        field("sub", r.cpu__DOT__sub);
        out << "\"ram\":[";
        for (int i = 0; i < 16; ++i)
            out << (i ? "," : "") << unsigned(r.cpu__DOT__u_ram__DOT__mem[i]);
        out << "]}";
    }

private:
    Vcpu___024root& root() { return *cpu_.rootp; }

    // Evaluate the design, then record it and move time on
    void settle(int time = 5) {
        cpu_.eval();
        if (time) context_.timeInc(time);
        if (wave_ && time) wave_->dump(context_.time());
    }

    VerilatedContext context_;
    Vcpu cpu_;
    std::unique_ptr<VerilatedVcdC> wave_;
    uint64_t cycle_ = 0;
};

void fail(const std::string& message) {
    std::cout << "{\"error\":\"" << message << "\"}" << std::endl;
}

}  // namespace

int main() {
    Simulator sim;
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream in(line);
        std::string command;
        in >> command;
        if (command == "quit") break;

        if (command == "load") {
            std::string hex;
            in >> hex;
            if (hex.size() != 32 ||
                hex.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos) {
                fail("load needs 32 hex digits");
                continue;
            }
            for (int i = 0; i < 16; ++i)
                sim.poke(i, std::stoul(hex.substr(i * 2, 2), nullptr, 16));
            sim.reset();
        } else if (command == "reset") {
            sim.reset();
        } else if (command == "poke") {
            unsigned address = 16, value = 256;
            in >> address >> value;
            if (!in || address > 15 || value > 255) {
                fail("poke needs an address 0-15 and a byte 0-255");
                continue;
            }
            sim.poke(address, value);
        } else if (command == "step") {
            int count = 0;
            in >> count;
            if (!in || count < 1 || count > 100000) {
                fail("step needs a count from 1 to 100000");
                continue;
            }
            std::cout << "{\"states\":[";
            for (int i = 0; i < count; ++i) {
                sim.clock();
                if (i) std::cout << ',';
                sim.print(std::cout);
            }
            std::cout << "]}" << std::endl;
            continue;
        } else if (command == "wave") {
            std::string path;
            std::getline(in >> std::ws, path);
            if (path.empty()) {
                sim.closeWave();
            } else if (!sim.openWave(path)) {
                fail("cannot write the waveform file");
                continue;
            }
        } else if (command != "state") {
            fail("unknown command");
            continue;
        }
        sim.print(std::cout);
        std::cout << std::endl;
    }
    return 0;
}
