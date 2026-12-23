import type { ReactNode } from "react";
import type { CpuState } from "./api";
import { bin, hex } from "./explain";

const BUS_LEFT = 367, BUS_RIGHT = 393, W = 210, LEFT = 40, RIGHT = 510;

/** The SAP-1 datapath. A wire lights up only when the RTL drives or loads it this cycle. */
export function Datapath({ s }: { s: CpuState }) {
  const from = (name: string) => s.bus_source === name;
  const on = (signal: string) => s.control.includes(signal);
  const active = s.bus_source !== "NONE";

  const wire = (d: string, tip: string, lit: boolean, key: string) => (
    <g key={lit ? `${key}-${s.cycle}` : key}>
      <path d={d} className={lit ? "wire wire-on" : "wire"} />
      <polygon points={tip} fill={lit ? "var(--color-bus)" : "var(--color-line)"} />
    </g>
  );
  // Horizontal wire between a block and the bus, pointing into the block or into the bus
  const link = (side: "left" | "right", y: number, into: "block" | "bus", lit: boolean, key: string) => {
    const block = side === "left" ? LEFT + W : RIGHT;
    const bus = side === "left" ? BUS_LEFT : BUS_RIGHT;
    const [a, b] = into === "block" ? [bus, block] : [block, bus];
    const back = b > a ? -10 : 10;
    return wire(`M${a} ${y}H${b + back}`, `${b},${y} ${b + back},${y - 6} ${b + back},${y + 6}`, lit, key);
  };
  const down = (x: number, y1: number, y2: number, key: string) => {
    const back = y2 > y1 ? -9 : 9;
    return wire(`M${x} ${y1}V${y2 + back}`, `${x},${y2} ${x - 5},${y2 + back} ${x + 5},${y2 + back}`, false, key);
  };

  const block = (x: number, y: number, name: string, value: string, detail: ReactNode, lit: boolean, h = 72) => (
    <g key={name}>
      <rect x={x} y={y} width={W} height={h} rx={3} fill="var(--color-raised)"
        stroke={lit ? "var(--color-bus)" : "var(--color-line)"} strokeWidth={lit ? 3 : 1.5} />
      <text x={x + 12} y={y + 22} fill="var(--color-quiet)" fontSize={14}>{name}</text>
      <text x={x + 12} y={y + 54} fill="var(--color-ink)" fontSize={26} fontFamily="var(--font-mono)" fontWeight={600}>{value}</text>
      <text x={x + W - 12} y={y + 53} fill="var(--color-quiet)" fontSize={14} fontFamily="var(--font-mono)" textAnchor="end">{detail}</text>
    </g>
  );

  const label = `Cycle ${s.cycle}, ${s.state}. Bus ${active ? `carries ${hex(s.bus)} from ${s.bus_source}` : "idle"}. ` +
    `Active control signals: ${s.control.join(", ") || "none"}.`;

  return (
    <svg viewBox="0 0 760 580" role="img" aria-label={label} className="h-full w-full">
      <rect x={BUS_LEFT} y={16} width={BUS_RIGHT - BUS_LEFT} height={520} rx={2}
        fill={active ? "var(--color-bus)" : "var(--color-line)"} />
      <text x={380} y={567} textAnchor="middle" fill="var(--color-quiet)" fontSize={14}>8-bit bus</text>
      <rect x={336} y={462} width={88} height={52} rx={3} fill="var(--color-ground)"
        stroke={active ? "var(--color-bus)" : "var(--color-line)"} strokeWidth={2.5} />
      <text x={380} y={497} textAnchor="middle" fontSize={27} fontWeight={600} fontFamily="var(--font-mono)"
        fill={active ? "var(--color-bus)" : "var(--color-quiet)"}>{active ? hex(s.bus) : "––"}</text>

      {link("left", 40, "bus", from("PC"), "pc-out")}
      {link("left", 68, "block", on("pc_load"), "pc-in")}
      {link("left", 152, "block", on("mar_load"), "mar-in")}
      {link("left", 238, "bus", from("RAM"), "ram-out")}
      {link("left", 266, "block", on("ram_we"), "ram-in")}
      {link("left", 336, "block", on("ir_load"), "ir-in")}
      {link("left", 364, "bus", from("IR"), "ir-out")}
      {link("right", 40, "bus", from("A"), "a-out")}
      {link("right", 68, "block", on("a_load"), "a-in")}
      {link("right", 176, "bus", from("ALU"), "alu-out")}
      {link("right", 300, "block", on("b_load"), "b-in")}
      {link("right", 414, "block", on("out_load"), "out-in")}
      {down(145, 188, 214, "mar-ram")}
      {down(145, 386, 414, "ir-control")}
      {down(615, 88, 132, "a-alu")}
      {down(615, 264, 224, "b-alu")}
      {wire("M720 178H744V552H145V549", "145,540 140,549 150,549", false, "flags")}

      {block(LEFT, 16, "Program counter", hex(s.pc, 1), on("pc_inc") ? "+1" : bin(s.pc, 4), from("PC") || on("pc_load") || on("pc_inc"))}
      {block(LEFT, 116, "Address register", hex(s.mar, 1), bin(s.mar, 4), on("mar_load"))}
      {block(LEFT, 216, `RAM, address ${s.mar}`, hex(s.ram[s.mar] ?? 0), bin(s.ram[s.mar] ?? 0), from("RAM") || on("ram_we"))}
      {block(LEFT, 314, "Instruction register", hex(s.ir), s.instruction, from("IR") || on("ir_load"))}
      {block(RIGHT, 16, "A register", hex(s.a), bin(s.a), from("A") || on("a_load"))}
      {block(RIGHT, 134, `ALU, ${on("sub") ? "A − B" : "A + B"}`, hex(s.alu_result), `carry ${+s.alu_carry} zero ${+s.alu_zero}`, from("ALU"), 88)}
      {block(RIGHT, 264, "B register", hex(s.b), bin(s.b), on("b_load"))}
      {block(RIGHT, 378, "Output register", hex(s.out), String(s.out), on("out_load"))}

      <g>
        <rect x={LEFT} y={416} width={W} height={122} rx={3} fill="var(--color-raised)"
          stroke={s.control.length ? "var(--color-control)" : "var(--color-line)"} strokeWidth={1.5} />
        <text x={LEFT + 12} y={438} fill="var(--color-quiet)" fontSize={14}>Control unit</text>
        <text x={LEFT + 12} y={465} fill="var(--color-ink)" fontSize={20} fontWeight={600} fontFamily="var(--font-mono)">{s.state}</text>
        <text x={LEFT + 12} y={492} fill="var(--color-control)" fontSize={14} fontFamily="var(--font-mono)">{s.control.join(" ") || "no signals"}</text>
        <text x={LEFT + 12} y={522} fill="var(--color-ink)" fontSize={14}>Carry flag {+s.carry}</text>
        <text x={LEFT + 112} y={522} fill="var(--color-ink)" fontSize={14}>Zero flag {+s.zero}</text>
      </g>
    </svg>
  );
}
