import { useEffect, useState } from "react";
import { call, type RunRecord } from "./api";

export function History({ onOpen }: { onOpen: (name: string, source: string) => void }) {
  const [runs, setRuns] = useState<RunRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { call<RunRecord[]>("runs").then(setRuns, (e) => setError(e.message)); }, []);
  const open = async (run: RunRecord) => {
    try {
      const { source } = await call<{ source: string }>("disassemble", { image: run.image });
      onOpen(run.name, source);
    } catch (e) { setError((e as Error).message); }
  };
  return (
    <main className="mx-auto max-w-5xl p-6">
      <h1 className="text-2xl font-semibold">Run history</h1>
      <p className="mt-1 text-quiet">Programs that ran to HLT on the simulated RTL. Runs with memory changed partway are not listed.</p>
      {error && <p role="alert" className="mt-4 text-fault">{error}</p>}
      {runs?.length === 0 && <p className="mt-8">No runs yet. Load a program in the workbench and run it to HLT.</p>}
      {!!runs?.length && <div className="mt-6 overflow-x-auto"><table className="w-full">
        <thead className="border-b border-line text-left text-quiet"><tr>
          {["Program", "Finished", "Cycles", "Output", ""].map((h) => <th key={h} className="py-2 pr-4 font-normal">{h}</th>)}</tr></thead>
        <tbody>{runs.map((r) => (
          <tr key={r.id} className="border-b border-line align-top">
            <td className="py-2 pr-4">{r.name}</td><td className="whitespace-nowrap py-2 pr-4">{new Date(r.finished).toLocaleString()}</td>
            <td className="py-2 pr-4 font-mono">{r.cycles}</td>
            <td className="max-w-md break-words py-2 pr-4 font-mono text-[14px]">{r.outputs.slice(0, 40).join(" ")}{r.outputs.length > 40 && " …"}</td>
            <td className="py-2"><button className="btn whitespace-nowrap" onClick={() => open(r)}>Open code</button></td>
          </tr>))}</tbody>
      </table></div>}
    </main>
  );
}
