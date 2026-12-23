import type { CpuState } from "./api";

export const hex = (value: number, digits = 2) =>
  value.toString(16).toUpperCase().padStart(digits, "0");
export const bin = (value: number, digits = 8) => value.toString(2).padStart(digits, "0");

const NAMES: Record<string, string> = {
  PC: "program counter", RAM: "RAM", IR: "instruction operand", A: "A register", ALU: "ALU result",
};
const LOADS: Record<string, string> = {
  mar_load: "Address register", ir_load: "Instruction register", pc_load: "Program counter",
  a_load: "A register", b_load: "B register", out_load: "Output register",
};

/** Address of the instruction being executed. The PC moves on at the end of FETCH2. */
export const instructionAddress = (s: CpuState) =>
  s.state === "FETCH1" || s.state === "FETCH2" ? s.pc : (s.pc + 15) % 16;

/** What the next clock edge will do, taken from the RTL's bus source and control signals. */
export function explain(s: CpuState): string {
  if (s.halted) return "Halted. Reset to run again.";
  const targets = s.control.flatMap((c) =>
    c === "ram_we" ? [`RAM address ${s.mar}`] : LOADS[c] ? [LOADS[c]] : []);
  if (targets.length && s.bus_source !== "NONE") {
    const extra = s.control.includes("pc_inc") ? "; the program counter goes up by 1" : "";
    return `${targets.join(" and ")} takes ${hex(s.bus)} from the ${NAMES[s.bus_source]}${extra}`;
  }
  if (s.instruction === "HLT") return "The CPU halts";
  if (s.bus_source === "IR") return "Jump not taken, because its flag is 0";
  return "Nothing changes";
}
