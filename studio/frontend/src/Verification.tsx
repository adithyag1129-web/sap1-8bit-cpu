import { useEffect, useState } from "react";
import { call } from "./api";
import { hex } from "./explain";

type Report = {
  started: string; commit: string; passed: boolean; seconds: number; formal_error: string | null;
  simulation: {
    directed: number; random: number; stopped_early: boolean; seed: number; checks: Record<string, number>;
    failures: { image: number[]; instruction: number; address: number; what: string; expected: unknown; got: unknown }[];
    coverage: { name: string; covered: number; total: number; bins: Record<string, number> }[];
  };
  testbenches: { name: string; passed: boolean; text: string }[];
  formal: { task: string; meaning: string; passed: boolean; failed: string[]; seconds: number }[];
};
type Status = { running: boolean; step: string; error: string | null; report: Report | null };

const Verdict = ({ ok }: { ok: boolean }) =>
  <span className={`font-semibold ${ok ? "text-control" : "text-fault"}`}>{ok ? "Pass" : "Fail"}</span>;

export function Verification() {
  const [status, setStatus] = useState<Status | null>(null);
  const [programs, setPrograms] = useState(500);
  const [seed, setSeed] = useState(1);
  const [formal, setFormal] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const refresh = () => call<Status>("verification").then((s) => { setStatus(s); setError(null); }, (e) => setError(e.message));

  useEffect(() => { refresh(); }, []);
  useEffect(() => {
    if (!status?.running) return;
    const timer = setInterval(refresh, 700);
    return () => clearInterval(timer);
  }, [status?.running]);

  const start = () => call<Status>("verification", { programs, seed, formal })
    .then((s) => { setStatus(s); setError(null); }, (e) => setError(e.message));
  const report = status?.report;
  const sim = report?.simulation;
  const valid = Number.isInteger(programs) && programs >= 1 && programs <= 5000 && Number.isInteger(seed) && seed >= 0;

  return (
    <main className="mx-auto max-w-6xl p-6">
      <h1 className="text-2xl font-semibold">Verification</h1>
      <p className="mt-1 max-w-[75ch] text-quiet">Tests this repository's RTL against a separate model of the instruction set, then runs the original testbenches and the formal proofs.</p>
      <div className="mt-5 flex flex-wrap items-end gap-3">
        <label className="grid gap-1 text-[14px] text-quiet">Random programs
          <input type="number" min={1} max={5000} value={programs} onChange={(e) => setPrograms(e.target.valueAsNumber)} className="field w-32" /></label>
        <label className="grid gap-1 text-[14px] text-quiet">Seed
          <input type="number" min={0} value={seed} onChange={(e) => setSeed(e.target.valueAsNumber)} className="field w-28" /></label>
        <label className="flex items-center gap-2 py-2"><input type="checkbox" checked={formal} onChange={(e) => setFormal(e.target.checked)} className="size-4 accent-bus" />Formal proofs</label>
        <button className="btn-main" disabled={!status || status.running || !valid} onClick={start}>Run verification</button>
        <p role="status" className="py-2 text-bus">{status?.running && status.step}</p>
      </div>
      {(error || status?.error) && <p role="alert" className="mt-4 text-fault">{error ?? `The run did not finish: ${status?.error}`}</p>}
      {status && !report && !status.running && <p className="mt-10">No report yet. Run the verification to create one.</p>}

      {report && sim && <>
        <p className="mt-6 border-y border-line py-3">
          <Verdict ok={report.passed} /> in {report.seconds} s on {new Date(report.started).toLocaleString()}, commit <span className="font-mono">{report.commit}</span>
        </p>
        <div className="mt-6 grid gap-x-10 gap-y-8 lg:grid-cols-2">
          <section>
            <h2 className="text-lg font-semibold">Comparison with the model</h2>
            <p className="mt-1 text-quiet">{sim.directed + sim.random} programs, {sim.random} of them random (seed {sim.seed}).{sim.stopped_early && " Stopped early after 20 failures."}</p>
            <table className="mt-3 w-full">
              <thead className="border-b border-line text-left text-quiet"><tr><th className="py-1 font-normal">Compared</th><th className="py-1 text-right font-normal">Checks</th></tr></thead>
              <tbody>{Object.entries(sim.checks).map(([name, n]) => <tr key={name} className="border-b border-line">
                <td className="py-1.5">{name}</td><td className="py-1.5 text-right font-mono">{n.toLocaleString()}</td></tr>)}</tbody>
            </table>
            {sim.failures.length === 0 ? <p className="mt-3">No mismatches.</p> : <ul className="mt-3 space-y-2 text-fault">
              {sim.failures.map((f, i) => <li key={i}>Instruction {f.instruction}, address {f.address}: {f.what} should be {String(f.expected)}, was {String(f.got)}.
                <span className="block break-all font-mono text-[14px]">{f.image.map((b) => hex(b)).join(" ")}</span></li>)}</ul>}
          </section>
          <section>
            <h2 className="text-lg font-semibold">Functional coverage</h2>
            <p className="mt-1 text-quiet">Situations the programs reached, read from RTL signals.</p>
            <div className="mt-3 border-t border-line">{sim.coverage.map((g) => (
              <details key={g.name} className="border-b border-line py-1.5">
                <summary className="flex cursor-pointer items-center gap-3">
                  <span className="flex-1">{g.name}</span>
                  <span aria-hidden className="h-2 w-28 bg-raised"><span className={`block h-full ${g.covered === g.total ? "bg-control" : "bg-fault"}`} style={{ width: `${(100 * g.covered) / g.total}%` }} /></span>
                  <span className="w-14 text-right font-mono">{g.covered}/{g.total}</span>
                </summary>
                <ul className="mt-2 grid grid-cols-2 gap-x-6 pb-2 text-[14px] sm:grid-cols-3">{Object.entries(g.bins).map(([bin, n]) =>
                  <li key={bin} className={`flex justify-between ${n ? "" : "text-fault"}`}>{bin}<span className="font-mono">{n.toLocaleString()}</span></li>)}</ul>
              </details>))}</div>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Formal proofs</h2>
            {report.formal_error && <p className="mt-2 text-fault">Not run. {report.formal_error}</p>}
            {!report.formal_error && !report.formal.length && <p className="mt-2 text-quiet">Skipped in this run.</p>}
            <ul className="mt-2">{report.formal.map((f) => <li key={f.task} className="flex gap-4 border-b border-line py-2">
              <span className="w-10 shrink-0"><Verdict ok={f.passed} /></span>
              <span className="flex-1">{f.meaning}{f.failed.length > 0 && <span className="block text-fault">Failed: {f.failed.join(", ")}</span>}</span>
              <span className="font-mono text-quiet">{f.seconds} s</span></li>)}</ul>
          </section>
          <section>
            <h2 className="text-lg font-semibold">Original testbenches</h2>
            <ul className="mt-2">{report.testbenches.map((t) => <li key={t.name} className="flex gap-4 border-b border-line py-2">
              <span className="w-10 shrink-0"><Verdict ok={t.passed} /></span><span className="w-40 shrink-0 font-mono text-[14px]">{t.name}</span>
              <span className="min-w-0 break-words text-quiet">{t.text.replace(/^PASS: /, "")}</span></li>)}</ul>
          </section>
        </div>
      </>}
    </main>
  );
}
