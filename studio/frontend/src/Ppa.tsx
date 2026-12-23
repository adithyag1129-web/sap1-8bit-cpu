import { useEffect, useState } from "react";
import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { call } from "./api";
import { change, MEASURES, overall, percent, worse, type Measure, type Version } from "./compare";

export function MeasureChart({ measure, versions }: { measure: Measure; versions: Version[] }) {
  const rows = versions.map((v) => ({ title: v.title, value: measure.of(v) }));
  return (
    <figure className="panel p-3">
      <figcaption><span className="font-semibold">{measure.title}{measure.unit && ` (${measure.unit})`}</span>
        <span className="block text-[14px] text-quiet">{measure.note}. {measure.higherIsBetter ? "Higher" : "Lower"} is better.</span></figcaption>
      <div className="mt-2" style={{ height: 36 * rows.length + 8 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ left: 0, right: 56, top: 4, bottom: 4 }}>
            <XAxis type="number" domain={[0, "dataMax"]} hide />
            <YAxis type="category" dataKey="title" width={116} axisLine={false} tickLine={false} tick={{ fill: "var(--color-ink)", fontSize: 14 }} />
            <Tooltip cursor={{ fill: "var(--color-raised)" }} formatter={(n) => [`${Number(n).toLocaleString()} ${measure.unit}`.trim(), measure.title]}
              contentStyle={{ background: "var(--color-ground)", border: "1px solid var(--color-line)" }} labelStyle={{ color: "var(--color-ink)" }} itemStyle={{ color: "var(--color-ink)" }} />
            <Bar dataKey="value" fill="var(--color-bus)" barSize={16} radius={[0, 4, 4, 0]} isAnimationActive={false}>
              <LabelList dataKey="value" position="right" fill="var(--color-ink)" fontSize={14} formatter={(n) => Number(n).toLocaleString()} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

export function Ppa() {
  const [versions, setVersions] = useState<Version[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { call<Version[]>("ppa").then(setVersions, (e) => setError(e.message)); }, []);
  const base = versions?.find((v) => v.id === "baseline");

  return (
    <main className="mx-auto max-w-6xl p-6">
      <h1 className="text-2xl font-semibold">Size and speed</h1>
      <p className="mt-1 max-w-[75ch] text-quiet">Read from the Vivado reports saved in this repository. They are routed results for the CPU alone, without pins or the board wrapper. Nothing here was measured on a real board, and power is not reported.</p>
      {error && <p role="alert" className="mt-4 text-fault">{error}</p>}
      {!versions && !error && <p className="mt-6 text-quiet">Reading the reports.</p>}
      {versions?.length === 0 && <p className="mt-6">No reports yet. Create them with: python ppa/run_ppa.py</p>}
      {versions && versions.length > 0 && <>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {MEASURES.map((m) => <MeasureChart key={m.key} measure={m} versions={versions} />)}
        </div>

        <h2 className="mt-10 text-lg font-semibold">Compared with the baseline</h2>
        <div className="mt-2 overflow-x-auto"><table className="w-full min-w-[720px]">
          <thead className="border-b border-line text-left text-quiet"><tr><th className="py-1 font-normal">Version</th>
            {MEASURES.map((m) => <th key={m.key} className="py-1 pl-4 text-right font-normal">{m.title}{m.unit && ` (${m.unit})`}</th>)}</tr></thead>
          <tbody>{versions.map((v) => <tr key={v.id} className="border-b border-line align-top">
            <td className="py-2">{v.title}<span className="block text-[14px] text-quiet">{v.change}</span></td>
            {MEASURES.map((m) => { const c = change(m, v, base); return (
              <td key={m.key} className="py-2 pl-4 text-right font-mono">{m.of(v).toLocaleString()}
                {m.key === "ns" && <span className="block whitespace-nowrap text-[14px] text-quiet">{v.fibonacci.cycles} × {v.fastest.period_ns} ns</span>}
                {c !== null && <span className="block text-[14px] text-quiet">{percent(c)}</span>}</td>); })}
          </tr>)}</tbody></table></div>
        <ul className="mt-4 space-y-1">{versions.filter((v) => v !== base).map((v) => { const list = worse(v, base); return (
          <li key={v.id}><span className="font-semibold">{v.title}:</span> {overall(v, base)}. {list.length ? `Worse in: ${list.join(", ")}` : "Not worse in any of these"}.</li>); })}</ul>
        {versions.some((v) => v.memories > 1) && <p className="mt-3 max-w-[75ch]">The pipeline is not a like-for-like swap. It has two 16-byte memories, one for the program and one for data, where the SAP-1 has one. That is part of why it is faster, and means it cannot run programs that change their own instructions.</p>}
        <p className="mt-3 max-w-[75ch] text-quiet">Place and route varies from run to run, so treat clock differences of a few percent as noise. The fastest clock period that met timing is shown above; all the periods tried are listed below.</p>

        <h2 className="mt-10 text-lg font-semibold">Clock periods tried</h2>
        <div className="mt-2 border-t border-line">{versions.map((v) => (
          <details key={v.id} className="border-b border-line py-2">
            <summary className="cursor-pointer">{v.title}: {v.sweep.filter((s) => s.met).length} of {v.sweep.length} met timing, fastest {v.fastest.period_ns} ns</summary>
            <ul className="mt-2 grid grid-cols-2 gap-x-8 font-mono text-[14px] sm:grid-cols-4">{v.sweep.map((s, i) => (
              <li key={i} className="flex justify-between"><span>{s.period_ns.toFixed(1)} ns</span><span className={s.met ? "text-control" : "text-fault"}>{s.met ? "met" : "missed"} {s.setup_slack_ns.toFixed(3)}</span></li>))}</ul>
            <p className="mt-2 text-[14px] text-quiet">{v.about.tool}, {v.about.part}, commit {v.about.commit}, {new Date(v.about.date).toLocaleDateString()}. {v.about.mode}. Critical warnings: {v.about.critical_warnings}.</p>
          </details>))}</div>
      </>}
    </main>
  );
}
