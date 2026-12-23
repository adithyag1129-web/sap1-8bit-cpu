import { useEffect, useState, type Dispatch, type SetStateAction } from "react";
import { call, download, type Assembled, type SavedProgram } from "./api";
import { Datapath } from "./Datapath";
import { Editor } from "./Editor";
import { explain, instructionAddress } from "./explain";
import { Memory, Registers, Trace } from "./Panels";
import type { Simulation } from "./useSimulation";

const SPEEDS = [1, 2, 5, 10, 25, 100];

export type Draft = { name: string; source: string };

export function Workbench({ sim, draft, setDraft }: {
  sim: Simulation; draft: Draft; setDraft: Dispatch<SetStateAction<Draft>>;
}) {
  const [result, setResult] = useState<Assembled | null>(null);
  const [loaded, setLoaded] = useState<Assembled & { source: string } | null>(null);
  const [breakpoints, setBreakpoints] = useState(new Set<number>());
  const [speed, setSpeed] = useState(5);
  const [examples, setExamples] = useState<Draft[]>([]);
  const [saved, setSaved] = useState<SavedProgram[]>([]);
  const [bytes, setBytes] = useState<string[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const { state } = sim;
  const fail = (e: Error) => setMessage(e.message);

  useEffect(() => {
    call<Draft[]>("examples").then((list) => {
      setExamples(list);
      const first = list.find((e) => e.name === "fibonacci") ?? list[0];
      if (first) setDraft((now) => (now.source || now.name ? now : first));
    }, fail);
    call<SavedProgram[]>("programs").then(setSaved, fail);
  }, []);

  // Assemble shortly after typing stops; ignore answers to older text
  useEffect(() => {
    let current = true;
    setResult(null);
    const timer = setTimeout(() => call<Assembled>("assemble", { source: draft.source })
      .then((r) => current && setResult(r), (e) => current && fail(e)), 250);
    return () => { current = false; clearTimeout(timer); };
  }, [draft.source]);

  const ram = state?.ram.join();
  useEffect(() => {
    if (!state) return;
    let current = true;
    call<{ bytes: { text: string }[] }>("disassemble", { image: state.ram })
      .then((r) => current && setBytes(r.bytes.map((b) => b.text)), fail);
    return () => { current = false; };
  }, [ram]);

  const load = async () => {
    if (!result?.image) return;
    setMessage(null);
    if (await sim.load(result.image, draft.name || "untitled"))
      setLoaded({ ...result, source: draft.source });
  };
  const save = async () => {
    try {
      await call("programs", draft);
      setSaved(await call<SavedProgram[]>("programs"));
      setMessage(`Saved ${draft.name}.`);
    } catch (e) { fail(e as Error); }
  };
  const open = async (choice: string) => {
    const [kind, key] = choice.split(":");
    try {
      const found = kind === "example" ? examples.find((e) => e.name === key)
        : await call<Draft>(`programs/${key}`);
      if (found) { setDraft({ name: found.name, source: found.source }); setBreakpoints(new Set()); }
    } catch (e) { fail(e as Error); }
  };
  const toggle = (address: number) => setBreakpoints((old) => {
    const next = new Set(old);
    if (!next.delete(address)) next.add(address);
    return next;
  });

  const edited = loaded !== null && loaded.source !== draft.source;
  const line = state && loaded && !edited ? loaded.lines?.[instructionAddress(state)] ?? null : null;
  const idle = !state || sim.busy || sim.running;
  const stopped = idle || state.halted;
  const stops = [...breakpoints];

  return (
    <div className="grid gap-3 p-3 lg:min-h-[calc(100vh-57px)] lg:grid-cols-[340px_minmax(0,1fr)] xl:grid-cols-[350px_minmax(0,1fr)_330px]">
      <section className="panel flex min-h-0 flex-col" aria-label="Program">
        <div className="flex flex-wrap gap-2 border-b border-line p-3">
          <select className="field w-full" value="" aria-label="Open a program" onChange={(e) => open(e.target.value)}>
            <option value="" disabled>Open a program</option>
            <optgroup label="Examples">{examples.map((e) => <option key={e.name} value={`example:${e.name}`}>{e.name}</option>)}</optgroup>
            {saved.length > 0 && <optgroup label="Saved">{saved.map((p) => <option key={p.id} value={`saved:${p.id}`}>{p.name}</option>)}</optgroup>}
          </select>
          <input className="field min-w-0 flex-1" value={draft.name} aria-label="Program name" maxLength={100}
            onChange={(e) => setDraft({ ...draft, name: e.target.value })} />
          <button className="btn" onClick={save} disabled={!draft.name.trim()}>Save</button>
        </div>
        <Editor source={draft.source} onChange={(source) => setDraft({ ...draft, source })} result={result}
          breakpoints={breakpoints} onBreakpoint={toggle} currentLine={line} />
        <div className="flex flex-wrap items-center gap-2 border-t border-line p-3">
          <button className="btn-main" onClick={load} disabled={!result?.ok || sim.busy}>Load into CPU</button>
          <button className="btn" disabled={!result?.mem} onClick={() => download(`${draft.name || "program"}.mem`, result?.mem ?? "")}>Download .mem</button>
          {edited && <p className="w-full text-[14px] text-bus">Edited since it was loaded. Load it again to run the changes.</p>}
          {message && <p role="status" className="w-full text-[14px] text-quiet">{message}</p>}
        </div>
      </section>

      <div className="flex min-w-0 flex-col gap-3">
        <section className="panel" aria-label="CPU">
          <div className="flex flex-wrap items-center gap-2 border-b border-line p-3">
            {sim.running ? <button className="btn-main w-20" onClick={sim.pause}>Pause</button>
              : <button className="btn-main w-20" disabled={stopped} onClick={() => sim.play(stops, speed)}>
                  {state && state.cycle > 0 && !state.halted ? "Resume" : "Run"}</button>}
            <button className="btn" disabled={stopped} onClick={() => sim.step("cycle")}>Step cycle</button>
            <button className="btn" disabled={stopped} onClick={() => sim.step("instruction")}>Step instruction</button>
            <button className="btn" disabled={stopped} onClick={() => sim.finish(stops)}>Run to end</button>
            <button className="btn" disabled={idle} onClick={sim.reset}>Reset</button>
            <label className="ml-auto flex items-center gap-2 text-[14px] text-quiet">Speed
              <select className="field" value={speed} disabled={sim.running} onChange={(e) => setSpeed(Number(e.target.value))}>
                {SPEEDS.map((v) => <option key={v} value={v}>{v} cycles/s</option>)}
              </select>
            </label>
          </div>
          {state ? <>
            <p className="flex flex-wrap gap-x-4 px-3 pt-3">
              <span className="font-mono text-quiet">Cycle {state.cycle}</span>
              <span>{explain(state)}</span>
            </p>
            <div className="mx-auto max-w-[800px] p-2"><Datapath s={state} /></div>
            <p className="border-t border-line px-3 py-2">Output so far: <span className="font-mono text-bus">{sim.outputs.length > 200 && "… "}{sim.outputs.slice(-200).join(" ") || "nothing yet"}</span></p>
          </> : <p className="px-6 py-24 text-center text-quiet">Load the program to see it run on the CPU, one clock cycle at a time.</p>}
          {(sim.error || sim.note) && <p role="alert" className={`border-t border-line px-3 py-2 ${sim.error ? "text-fault" : "text-bus"}`}>{sim.error ?? sim.note}</p>}
        </section>
        {state && <Trace trace={sim.trace} />}
      </div>

      {state && <div className="flex flex-col gap-3 lg:col-span-2 lg:grid lg:grid-cols-2 xl:col-span-1 xl:flex">
        <Registers s={state} before={sim.trace.at(-2)} />
        <Memory s={state} bytes={bytes} locked={idle} onPoke={sim.poke} />
        <button className="btn self-start" onClick={() =>
          call<string>("waveform", { image: loaded?.image }).then((t) => download(`${draft.name || "run"}.vcd`, t), fail)}>
          Download waveform (.vcd)</button>
      </div>}
    </div>
  );
}
