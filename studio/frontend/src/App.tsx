import { useState } from "react";
import { Architectures } from "./Architectures";
import { History } from "./History";
import { Ppa } from "./Ppa";
import { Verification } from "./Verification";
import { useSimulation } from "./useSimulation";
import { Workbench, type Draft } from "./Workbench";

const TABS = ["Workbench", "Verification", "PPA", "Architectures", "Run history"] as const;

export function App() {
  const [tab, setTab] = useState<(typeof TABS)[number]>("Workbench");
  const [draft, setDraft] = useState<Draft>({ name: "", source: "" });
  const sim = useSimulation();
  return (
    <>
      <header className="flex flex-wrap items-center gap-x-6 border-b border-line bg-panel px-4">
        <span className="py-4 text-lg font-semibold leading-6">SAP-1 Studio</span>
        <nav className="flex flex-wrap gap-1">
          {TABS.map((t) => (
            <button key={t} onClick={() => setTab(t)} aria-current={t === tab ? "page" : undefined}
              className={`border-b-3 px-3 py-4 leading-6 ${t === tab ? "border-bus text-ink" : "border-transparent text-quiet hover:text-ink"}`}>{t}</button>
          ))}
        </nav>
      </header>
      {/* Kept mounted, so changing tabs does not lose the loaded program */}
      <div hidden={tab !== "Workbench"}><Workbench sim={sim} draft={draft} setDraft={setDraft} /></div>
      {tab === "Verification" && <Verification />}
      {tab === "PPA" && <Ppa />}
      {tab === "Architectures" && <Architectures />}
      {tab === "Run history" && <History onOpen={(name, source) => { setDraft({ name, source }); setTab("Workbench"); }} />}
    </>
  );
}
