import { expect, test } from "vitest";
import type { CpuState } from "./api";
import { bin, explain, hex, instructionAddress } from "./explain";

const base: CpuState = {
  cycle: 0, state: "FETCH1", pc: 1, mar: 14, ir: 0, a: 0, b: 0, out: 0, carry: false, zero: false,
  halted: false, bus: 0x2f, bus_source: "NONE", alu_result: 0, alu_carry: false, alu_zero: false,
  control: [], ram: Array(16).fill(0), instruction: "NOP",
};
const s = (part: Partial<CpuState>) => ({ ...base, ...part });

test("numbers", () => {
  expect(hex(10)).toBe("0A");
  expect(bin(5, 4)).toBe("0101");
});

test("transfers name the source, value and target", () => {
  expect(explain(s({ bus_source: "RAM", control: ["ir_load", "pc_inc"] })))
    .toBe("Instruction register takes 2F from the RAM; the program counter goes up by 1");
  expect(explain(s({ bus_source: "A", control: ["ram_we"] })))
    .toBe("RAM address 14 takes 2F from the A register");
});

test("cycles without a transfer", () => {
  expect(explain(s({ state: "EXEC1", bus_source: "IR", instruction: "JC 5" }))).toMatch(/not taken/);
  expect(explain(s({ state: "EXEC1", instruction: "HLT" }))).toBe("The CPU halts");
  expect(explain(s({ state: "EXEC1" }))).toBe("Nothing changes");
  expect(explain(s({ halted: true, state: "HALT" }))).toMatch(/^Halted/);
});

test("the current instruction is behind the PC after fetch, and wraps", () => {
  expect(instructionAddress(s({ state: "FETCH2", pc: 3 }))).toBe(3);
  expect(instructionAddress(s({ state: "EXEC1", pc: 3 }))).toBe(2);
  expect(instructionAddress(s({ state: "EXEC2", pc: 0 }))).toBe(15);
});
