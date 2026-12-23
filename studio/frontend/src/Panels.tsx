import { useEffect, useRef, useState } from "react";
import type { CpuState } from "./api";
import { bin, explain, hex, instructionAddress } from "./explain";

export function Registers({ s, before }: { s: CpuState; before: CpuState | undefined }) {
  const rows: [string, number, number, number | undefined][] = [
    ["Program counter", s.pc, 4, before?.pc], ["Address", s.mar, 4, before?.mar],
    ["Instruction", s.ir, 8, before?.ir], ["A", s.a, 8, before?.a],
    ["B", s.b, 8, before?.b], ["Output", s.out, 8, before?.out],
  ];
  return (
    <section className="panel">
      <h2 className="panel-title">Registers</h2>
      <table className="w-full">
        <thead className="sr-only"><tr><th>Name</th><th>Hex</th><th>Binary</th><th>Decimal</th></tr></thead>
        <tbody className="font-mono text-[14px]">
          {rows.map(([name, value, bits, old]) => (
            <tr key={name} className={old !== undefined && old !== value ? "text-bus" : ""}>
              <th scope="row" className="px-3 py-1 text-left font-sans font-normal">{name}</th>
              <td>{hex(value, bits / 4)}</td><td>{bin(value, bits)}</td><td className="pr-3 text-right">{value}</td>
            </tr>
          ))}
          <tr><th scope="row" className="px-3 pb-2 pt-1 text-left font-sans font-normal">Flags</th>
            <td colSpan={3} className="font-sans">carry {+s.carry}, zero {+s.zero}</td></tr>
        </tbody>
      </table>
    </section>
  );
}

export function Memory({ s, bytes, locked, onPoke }: {
  s: CpuState; bytes: string[]; locked: boolean; onPoke: (address: number, value: number) => void;
}) {
  const [editing, setEditing] = useState<{ address: number; text: string } | null>(null);
  const current = instructionAddress(s);
  const save = () => {
    if (editing && /^[0-9a-f]{1,2}$/i.test(editing.text)) {
      const value = parseInt(editing.text, 16);
      if (value !== s.ram[editing.address]) onPoke(editing.address, value);
    }
    setEditing(null);
  };
  return (
    <section className="panel">
      <h2 className="panel-title">Memory</h2>
      <p className="px-3 pt-2 text-[14px] text-quiet">Select a byte to change it. Hex, then Enter.</p>
      <table className="mb-2 w-full font-mono text-[14px]">
        <thead className="sr-only"><tr><th>Address</th><th>Hex</th><th>Binary</th><th>As an instruction</th></tr></thead>
        <tbody>
          {s.ram.map((byte, address) => (
            <tr key={address} className={address === current ? "bg-bus/25" : address === s.mar ? "bg-raised" : ""}>
              <th scope="row" className="py-0.5 pl-3 text-left font-normal text-quiet">{hex(address, 1)}</th>
              <td>{editing?.address === address
                ? <input autoFocus value={editing.text} maxLength={2} aria-label={`New value for address ${address}, in hex`}
                    onChange={(e) => setEditing({ address, text: e.target.value })} onBlur={save}
                    onKeyDown={(e) => { if (e.key === "Enter") save(); if (e.key === "Escape") setEditing(null); }}
                    className="w-8 bg-ground text-bus" />
                : <button disabled={locked} onClick={() => setEditing({ address, text: hex(byte) })}
                    aria-label={`Address ${address}, value ${hex(byte)}. Change`} className="w-8 text-left hover:text-bus">{hex(byte)}</button>}</td>
              <td className="text-quiet">{bin(byte)}</td><td className="pr-2">{bytes[address]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function Trace({ trace }: { trace: CpuState[] }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight; }, [trace]);
  return (
    <section className="panel flex min-h-52 flex-1 flex-col">
      <h2 className="panel-title">Execution trace</h2>
      <div ref={box} tabIndex={0} aria-label="Execution trace, scrollable" className="h-0 min-h-40 flex-1 overflow-auto">
        <table className="w-full text-[14px]">
          <thead className="sticky top-0 bg-raised text-left text-quiet">
            <tr>{["Cycle", "State", "Instruction", "At the next clock edge", "A", "B", "C Z"].map((h) =>
              <th key={h} className="whitespace-nowrap px-3 py-1 font-normal">{h}</th>)}</tr>
          </thead>
          <tbody>
            {trace.slice(-200).map((s, i, all) => (
              <tr key={s.cycle} className={i === all.length - 1 ? "bg-bus/25" : s.state === "FETCH1" ? "border-t border-line" : ""}>
                <td className="px-3 font-mono">{s.cycle}</td><td className="px-3 font-mono">{s.state}</td>
                <td className="whitespace-nowrap px-3 font-mono">{s.state.startsWith("FETCH") ? "" : s.instruction}</td>
                <td className="px-3 py-0.5">{explain(s)}</td>
                <td className="px-3 font-mono">{hex(s.a)}</td><td className="px-3 font-mono">{hex(s.b)}</td>
                <td className="whitespace-nowrap px-3 font-mono">{+s.carry} {+s.zero}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
