import { useMemo, useRef } from "react";
import type { Assembled } from "./api";
import { hex } from "./explain";

const LINE = 24;

export function Editor(props: {
  source: string; onChange: (text: string) => void; result: Assembled | null;
  breakpoints: Set<number>; onBreakpoint: (address: number) => void; currentLine: number | null;
}) {
  const { source, result, breakpoints, currentLine } = props;
  const gutter = useRef<HTMLDivElement>(null);
  const marks = useRef<HTMLDivElement>(null);
  const count = source.split("\n").length;

  const byLine = useMemo(() => {
    const map = new Map<number, number[]>();
    for (const [address, line] of Object.entries(result?.lines ?? {}))
      map.set(line, [...(map.get(line) ?? []), Number(address)]);
    return map;
  }, [result]);
  const faulty = new Set(result?.errors.map((e) => e.line));

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-60 flex-1 overflow-hidden bg-ground font-mono text-[14px]">
        <div ref={gutter} className="w-24 shrink-0 overflow-hidden border-r border-line py-2 text-quiet">
          {Array.from({ length: count }, (_, i) => {
            const address = byLine.get(i + 1)?.[0];
            const stop = address !== undefined && breakpoints.has(address);
            return (
              <div key={i} style={{ height: LINE }} className="flex items-center">
                {address === undefined ? <span className="w-full pr-2 text-right opacity-60">{i + 1}</span> : (
                  <button onClick={() => props.onBreakpoint(address)} aria-pressed={stop}
                    aria-label={`Breakpoint at address ${address}`} title="Set or clear a breakpoint"
                    className="flex h-full w-full items-center gap-2 pl-2 hover:text-ink">
                    <span className={`size-2.5 rounded-full border ${stop ? "border-fault bg-fault" : "border-line"}`} />
                    <span>{hex(address, 1)}</span><span className="text-ink">{hex(result?.image?.[address] ?? 0)}</span>
                  </button>
                )}
              </div>
            );
          })}
        </div>
        <div className="relative min-w-0 flex-1">
          <div ref={marks} aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden py-2">
            {Array.from({ length: count }, (_, i) => (
              <div key={i} style={{ height: LINE }} className={
                faulty.has(i + 1) ? "bg-fault/20" : currentLine === i + 1 ? "bg-bus/25" : ""} />
            ))}
          </div>
          <textarea value={source} onChange={(e) => props.onChange(e.target.value)} spellCheck={false} wrap="off"
            aria-label="Assembly program" style={{ lineHeight: `${LINE}px` }}
            onScroll={(e) => {
              for (const other of [gutter, marks]) if (other.current) other.current.scrollTop = e.currentTarget.scrollTop;
            }}
            className="absolute inset-0 h-full w-full resize-none bg-transparent px-3 py-2 text-ink focus-visible:outline-offset-[-2px]" />
        </div>
      </div>
      <div role="status" className="max-h-28 overflow-auto border-t border-line px-3 py-2 text-[14px]">
        {!result ? <span className="text-quiet">Checking the program</span>
          : result.ok ? <span className="text-quiet">Assembles to {Object.keys(result.lines ?? {}).length} of 16 bytes</span>
          : result.errors.map((e, i) => <p key={i} className="text-fault">Line {e.line}: {e.message}</p>)}
      </div>
    </div>
  );
}
