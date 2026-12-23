import { useCallback, useEffect, useRef, useState } from "react";
import { call, type CpuState, type Reply } from "./api";

const TRACE_LIMIT = 1000;

/** One simulated CPU on the backend, and everything it has done since its last reset. */
export function useSimulation() {
  const [id, setId] = useState<string | null>(null);
  const [trace, setTrace] = useState<CpuState[]>([]);
  const [outputs, setOutputs] = useState<number[]>([]);
  const [running, setRunning] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const socket = useRef<WebSocket | null>(null);

  const disconnect = useCallback(() => {
    if (socket.current) socket.current.onclose = socket.current.onopen = null;
    socket.current?.close();
    socket.current = null;
    setRunning(false);
  }, []);
  useEffect(() => disconnect, [disconnect]);

  /** Returns whether the work succeeded. */
  const attempt = async (work: () => Promise<void>): Promise<boolean> => {
    setBusy(true);
    setError(null);
    setNote(null);
    try { await work(); return true; }
    catch (e) { setError((e as Error).message); return false; }
    finally { setBusy(false); }
  };
  const restart = (reply: Reply) => { setTrace(reply.states); setOutputs(reply.outputs); };
  const extend = (reply: Reply) => {       // the first state repeats the last one shown
    setTrace((old) => [...old.slice(0, -1), ...reply.states].slice(-TRACE_LIMIT));
    setOutputs(reply.outputs);
  };

  return {
    id, trace, outputs, running, busy, error, note, state: trace.at(-1) ?? null,

    load: (image: number[], name: string) => attempt(async () => {
      disconnect();
      const reply = await call<Reply & { id: string }>("sessions", { image, name });
      if (id) call(`sessions/${id}`, undefined, "DELETE").catch(() => {});
      setId(reply.id);
      restart(reply);
    }),
    reset: () => attempt(async () => restart(await call<Reply>(`sessions/${id}/reset`, {}))),
    step: (unit: "cycle" | "instruction") => attempt(async () =>
      extend(await call<Reply>(`sessions/${id}/step`, { unit }))),
    finish: (breakpoints: number[]) => attempt(async () => {
      const reply = await call<Reply>(`sessions/${id}/run`, { breakpoints });
      extend(reply);
      const last = reply.states.at(-1);
      if (last && !last.halted) {
        setNote(last.state === "FETCH1" && breakpoints.includes(last.pc)
          ? `Stopped at the breakpoint on address ${last.pc}.`
          : "Stopped after 10,000 cycles without reaching HLT.");
      }
    }),
    poke: (address: number, value: number) => attempt(async () =>
      extend(await call<Reply>(`sessions/${id}/poke`, { address, value }))),

    play: (breakpoints: number[], cyclesPerSecond: number) => {
      setError(null);
      setNote(null);
      const command = JSON.stringify({ action: "run", breakpoints, cycles_per_second: cyclesPerSecond });
      if (socket.current?.readyState === WebSocket.OPEN) {
        socket.current.send(command);
        setRunning(true);
        return;
      }
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      const live = new WebSocket(`${scheme}://${location.host}/api/sessions/${id}/live`);
      socket.current = live;
      setRunning(true);
      live.onopen = () => live.send(command);
      live.onmessage = (event) => {
        const m = JSON.parse(event.data);
        if (m.error) { setError(m.error); setRunning(false); return; }
        if (m.state) setTrace((old) => [...old, m.state as CpuState].slice(-TRACE_LIMIT));
        if (m.new_outputs?.length) setOutputs((old) => [...old, ...m.new_outputs].slice(-10_000));
        setRunning(m.running);
        if (m.reason === "breakpoint") setNote(`Stopped at the breakpoint on address ${m.state.pc}.`);
      };
      live.onclose = () => {
        socket.current = null;
        setRunning(false);
        setError("The live connection closed. Load the program again.");
      };
    },
    pause: () => {
      if (socket.current?.readyState === WebSocket.OPEN)
        socket.current.send(JSON.stringify({ action: "pause" }));
      else disconnect();       // still connecting: the run command was never sent
    },
  };
}
export type Simulation = ReturnType<typeof useSimulation>;
