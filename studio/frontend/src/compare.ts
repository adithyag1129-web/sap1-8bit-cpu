export type Point = {
  period_ns: number; mhz: number; setup_slack_ns: number; hold_slack_ns: number; met: boolean;
  luts: number; memory_luts: number; flip_flops: number; latches: number;
};
export type Version = {
  id: string; title: string; change: string; memories: number;
  about: { commit: string; tool: string; part: string; mode: string; date: string; critical_warnings: number };
  same_clock: Point; fastest: Point;
  sweep: { period_ns: number; setup_slack_ns: number; met: boolean }[];
  fibonacci: { cycles: number; instructions: number; cpi: number; ns: number; commit: string };
};

/** One program on one version, measured on the RTL. */
export type ProgramRun = { id: string; title: string; cycles: number; instructions: number; cpi: number; outputs: number[] };
/** Nanoseconds at the version's highest clock. */
export const runTime = (run: { cycles: number }, v: Version) => Math.round(run.cycles * v.fastest.period_ns * 10) / 10;

export type Measure = { key: string; title: string; unit: string; note: string; higherIsBetter: boolean; of: (v: Version) => number };
export const MEASURES: Measure[] = [
  { key: "luts", title: "LUTs", unit: "", note: "Routed with a 10 ns clock", higherIsBetter: false, of: (v) => v.same_clock.luts },
  { key: "ffs", title: "Flip-flops", unit: "", note: "Routed with a 10 ns clock", higherIsBetter: false, of: (v) => v.same_clock.flip_flops },
  { key: "mhz", title: "Highest clock", unit: "MHz", note: "Fastest run that met timing", higherIsBetter: true, of: (v) => v.fastest.mhz },
  { key: "cycles", title: "Fibonacci cycles", unit: "", note: "Counted on the RTL in Verilator", higherIsBetter: false, of: (v) => v.fibonacci.cycles },
  { key: "cpi", title: "Cycles per instruction", unit: "", note: "Average over the Fibonacci program", higherIsBetter: false, of: (v) => v.fibonacci.cpi },
  { key: "ns", title: "Fibonacci run time", unit: "ns", note: "Cycles at the highest clock", higherIsBetter: false, of: (v) => v.fibonacci.ns },
];

/** Change from the baseline in percent, or null when there is none to compare with. */
export function change(m: Measure, v: Version, base: Version | undefined): number | null {
  if (!base || base.id === v.id) return null;
  return (100 * (m.of(v) - m.of(base))) / m.of(base);
}

export const percent = (n: number) => (Math.abs(n) < 0.05 ? "same" : `${n > 0 ? "+" : "−"}${Math.abs(n).toFixed(1)}%`);

/** The measures a version makes worse than the baseline, in words. */
export function worse(v: Version, base: Version | undefined): string[] {
  return MEASURES.flatMap((m) => {
    const c = change(m, v, base);
    return c !== null && Math.abs(c) >= 0.05 && c > 0 !== m.higherIsBetter ? [`${m.title} ${percent(c)}`] : [];
  });
}

/** Total run time against the baseline, in plain words. */
export function overall(v: Version, base: Version | undefined): string {
  const c = base && base.id !== v.id ? (100 * (v.fibonacci.ns - base.fibonacci.ns)) / base.fibonacci.ns : 0;
  return Math.abs(c) < 0.05 ? "as fast as the baseline" : `${Math.abs(c).toFixed(1)}% ${c > 0 ? "slower" : "faster"} overall than the baseline`;
}
