// Runs programs on the Verilated pipeline. Each line on stdin is
//     <32 hex digits> <cycle limit>
// and gives one JSON object: every instruction that left WB with its results, how often
// each hazard was handled, and the final memory. Every value comes from the RTL.
#include <cstdint>
#include <iostream>
#include <sstream>
#include <string>

#include "Vcpu.h"
#include "Vcpu___024root.h"
#include "verilated.h"

int main() {
    std::string line;
    VerilatedContext context;
    Vcpu cpu(&context);
    auto& r = *cpu.rootp;
    auto edge = [&] {
        cpu.clk = 1; cpu.eval(); context.timeInc(5);
        cpu.clk = 0; cpu.eval(); context.timeInc(5);
    };
    cpu.clk = 0; cpu.rst = 1; cpu.eval();
    while (std::getline(std::cin, line)) {
        std::istringstream in(line);
        std::string hex;
        int limit = 0;
        in >> hex >> limit;
        if (hex.size() != 32 || limit < 1 ||
            hex.find_first_not_of("0123456789abcdef") != std::string::npos) {
            std::cout << "{\"error\":\"expected 32 hex digits and a cycle limit\"}" << std::endl;
            continue;
        }
        cpu.rst = 1; cpu.eval();
        edge();                                    // empty the pipeline first
        for (int i = 0; i < 16; ++i) {
            auto byte = static_cast<uint8_t>(std::stoul(hex.substr(i * 2, 2), nullptr, 16));
            r.cpu__DOT__u_imem__DOT__mem[i] = byte;
            r.cpu__DOT__u_dmem__DOT__mem[i] = byte;
        }
        cpu.eval();
        edge();
        cpu.rst = 0; cpu.eval();

        int cycle = 0, stalls = 0, flushes = 0;
        int aFromMem = 0, aFromWb = 0, ramFromEx = 0, ramFromMem = 0;
        std::cout << "{\"retired\":[";
        const char* comma = "";
        while (!cpu.halted && cycle < limit) {
            const bool usesA = r.cpu__DOT__ex_arith || r.cpu__DOT__ex_store || r.cpu__DOT__ex_out;
            const bool reads = r.cpu__DOT__id_arith || r.cpu__DOT__id_load;
            const unsigned n = r.cpu__DOT__n;
            const bool fromEx = reads && r.cpu__DOT__ex_store && (r.cpu__DOT__ex_value & 15) == n;
            stalls += r.cpu__DOT__stall;
            flushes += r.cpu__DOT__jump;
            aFromMem += usesA && r.cpu__DOT__mem_writes_a;
            aFromWb += usesA && !r.cpu__DOT__mem_writes_a && r.cpu__DOT__wb_writes_a;
            ramFromEx += fromEx;
            ramFromMem += reads && !fromEx && r.cpu__DOT__mem_store && r.cpu__DOT__mem_addr == n;
            const bool valid = r.cpu__DOT__u_checks__DOT__wb_v;
            const unsigned pc = r.cpu__DOT__u_checks__DOT__wb_pc, ir = r.cpu__DOT__u_checks__DOT__wb_ir;
            const unsigned carry = r.cpu__DOT__u_checks__DOT__wb_carry, zero = r.cpu__DOT__u_checks__DOT__wb_zero;
            const bool store = r.cpu__DOT__u_checks__DOT__wb_store;
            const unsigned address = r.cpu__DOT__u_checks__DOT__wb_addr, data = r.cpu__DOT__u_checks__DOT__wb_data;
            edge();
            ++cycle;
            if (!valid) continue;
            std::cout << comma << "{\"cycle\":" << cycle << ",\"pc\":" << pc << ",\"ir\":" << ir
                      << ",\"a\":" << unsigned(r.cpu__DOT__a) << ",\"out\":" << unsigned(cpu.out)
                      << ",\"carry\":" << carry << ",\"zero\":" << zero
                      << ",\"halted\":" << unsigned(cpu.halted) << ",\"store\":";
            if (store) std::cout << '[' << address << ',' << data << ']';
            else std::cout << "null";
            std::cout << '}';
            comma = ",";
        }
        std::cout << "],\"cycles\":" << cycle << ",\"halted\":" << unsigned(cpu.halted)
                  << ",\"events\":{\"stall\":" << stalls << ",\"flush\":" << flushes
                  << ",\"A from MEM\":" << aFromMem << ",\"A from WB\":" << aFromWb
                  << ",\"RAM from EX\":" << ramFromEx << ",\"RAM from MEM\":" << ramFromMem
                  << "},\"ram\":[";
        for (int i = 0; i < 16; ++i)
            std::cout << (i ? "," : "") << unsigned(r.cpu__DOT__u_dmem__DOT__mem[i]);
        std::cout << "]}" << std::endl;
    }
    return 0;
}
