import { useEffect, useState } from "react";
import { call, type Assembled } from "./api";
import { runTime, type ProgramRun, type Version } from "./compare";

type Example = { name: string; source: string };

// Facts about each design. Cycle counts are the ones its tests check on the RTL.
const DESIGNS: { id: string; how: string; cycles: [string, string, string]; hazards: string; memory: string }[] = [
  { id: "baseline", how: "One instruction at a time over one shared bus", cycles: ["3", "4", "5"], hazards: "None", memory: "One, shared" },
  { id: "no_b", how: "The same, but RAM feeds the ALU without a stop in B", cycles: ["3", "4", "4"], hazards: "None", memory: "One, shared" },
  { id: "direct_fetch", how: "The same, but fetch skips the address register", cycles: ["2", "3", "4"], hazards: "None", memory: "One, shared" },
  { id: "combined", how: "Both changes together", cycles: ["2", "3", "3"], hazards: "None", memory: "One, shared" },
  { id: "pipeline", how: "IF, ID, EX, MEM and WB work on up to five instructions at once", cycles: ["1*", "1", "1*"], hazards: "Forwarding, stalls and flushes", memory: "Two, program and data" },
];
const cell = "py-2 pl-4 align-top";

export function Architectures() {
  const [examples, setExamples] = useState<Example[]>([]);
  const [chosen, setChosen] = useState("");
  const [rows, setRows] = useState<ProgramRun[] | null>(null);
  const [versions, setVersions] = useState<Version[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    call<Example[]>("examples").then((list) => { setExamples(list); setChosen(list.find((e) => e.name === "fibonacci")?.name ?? list[0]?.name ?? ""); }, (e) => setError(e.message));
    call<Version[]>("ppa").then(setVersions, (e) => setError(e.message));
  }, []);

  const run = async () => {
    setBusy(true); setError(null); setRows(null);
    try {
      const built = await call<Assembled>("assemble", { source: examples.find((e) => e.name === chosen)?.source ?? "" });
      if (!built.image) throw new Error(built.errors[0]?.message ?? "The program has errors.");
      setRows(await call<ProgramRun[]>("architectures", { image: built.image }));
    } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const same = rows?.every((r) => r.outputs.join() === rows[0]!.outputs.join());

  return (
    <main className="mx-auto max-w-6xl p-6">
      <h1 className="text-2xl font-semibold">Five ways to build the same CPU</h1>
      <p className="mt-1 max-w-[75ch] text-quiet">All five run the same 11 instructions with the same results. They differ in how many clock cycles they need and what hardware that takes.</p>

      <h2 className="mt-8 text-lg font-semibold">How they work</h2>
      <div className="mt-2 overflow-x-auto"><table className="w-full min-w-[820px]">
        <thead className="border-b border-line text-left text-quiet"><tr>
          <th className="py-1 font-normal">Version</th><th className="py-1 pl-4 font-normal">How it runs a program</th>
          {["Short", "LDA, STA", "ADD, SUB"].map((h) => <th key={h} className="py-1 pl-4 text-right font-normal">{h}</th>)}
          <th className="py-1 pl-4 font-normal">Hazard handling</th><th className="py-1 pl-4 font-normal">16-byte memories</th></tr></thead>
        <tbody>{DESIGNS.map((d) => <tr key={d.id} className="border-b border-line">
          <td className="py-2 align-top font-semibold">{versions.find((v) => v.id === d.id)?.title ?? d.id}</td><td className={cell}>{d.how}</td>
          {d.cycles.map((c, i) => <td key={i} className={`${cell} text-right font-mono`}>{c}</td>)}
          <td className={cell}>{d.hazards}</td><td className={cell}>{d.memory}</td></tr>)}</tbody></table></div>
      <p className="mt-2 max-w-[75ch] text-[14px] text-quiet">The middle columns are clock cycles per instruction. Short means NOP, LDI, OUT, HLT and the jumps. *In the pipeline, a taken jump costs one cycle more, and so does JC or JZ right behind ADD or SUB. A program also needs four cycles to fill the pipeline.</p>

      <h2 className="mt-10 text-lg font-semibold">Run a program on all of them</h2>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1"><span className="text-quiet">Program</span>
          <select value={chosen} onChange={(e) => { setChosen(e.target.value); setRows(null); }} className="field">
            {examples.map((e) => <option key={e.name}>{e.name}</option>)}</select></label>
        <button className="btn" disabled={busy || !chosen} onClick={run}>{busy ? "Running" : "Run on all five"}</button>
        {busy && <span className="py-2 text-quiet">The first run compiles every version, which takes a minute or two.</span>}
      </div>
      {error && <p role="alert" className="mt-4 text-fault">{error}</p>}
      {rows && <>
        <div className="mt-4 overflow-x-auto"><table className="w-full min-w-[720px]">
          <thead className="border-b border-line text-left text-quiet"><tr><th className="py-1 font-normal">Version</th>
            {["Clock cycles", "Instructions", "Cycles per instruction", "Highest clock (MHz)", "Run time (ns)"].map((h) => <th key={h} className="py-1 pl-4 text-right font-normal">{h}</th>)}</tr></thead>
          <tbody>{rows.map((r) => { const v = versions.find((x) => x.id === r.id); return <tr key={r.id} className="border-b border-line">
            <td className="py-2">{r.title}</td>
            {[r.cycles, r.instructions, r.cpi.toFixed(2), v?.fastest.mhz ?? "no report", v ? runTime(r, v).toLocaleString() : "no report"].map((x, i) => <td key={i} className={`${cell} text-right font-mono`}>{x}</td>)}
          </tr>; })}</tbody></table></div>
        <p className={`mt-3 ${same ? "" : "text-fault"}`}>{same ? "All five gave the same output:" : "The outputs differ. This is a bug. The baseline gave:"} <span className="font-mono">{rows[0]!.outputs.join(" ") || "nothing"}</span></p>
        <p className="mt-2 max-w-[75ch] text-[14px] text-quiet">Cycles, instructions and output come from the Verilated RTL just now. The clock comes from the saved Vivado reports, and run time is cycles at that clock. Not tested on a real board.</p>
      </>}

      <h2 className="mt-10 text-lg font-semibold">What the pipeline gives up</h2>
      <p className="mt-1 max-w-[75ch]">The first four share one memory between program and data, so a program can change its own instructions. The pipeline reads a program byte and a data byte in the same cycle. It needs two memories for that, and a program that changes itself does not work on it.</p>
    </main>
  );
}
