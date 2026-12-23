export type CpuState = {
  cycle: number; state: "FETCH1" | "FETCH2" | "EXEC1" | "EXEC2" | "EXEC3" | "HALT";
  pc: number; mar: number; ir: number; a: number; b: number; out: number;
  carry: boolean; zero: boolean; halted: boolean;
  bus: number; bus_source: "NONE" | "PC" | "RAM" | "IR" | "A" | "ALU";
  alu_result: number; alu_carry: boolean; alu_zero: boolean;
  control: string[]; ram: number[]; instruction: string;
};
export type Assembled = {
  ok: boolean; errors: { line: number; message: string }[];
  image?: number[]; labels?: Record<string, number>; lines?: Record<string, number>; mem?: string;
};
export type Reply = { states: CpuState[]; outputs: number[] };
export type SavedProgram = { id: number; name: string; updated: string; source?: string };
export type RunRecord = {
  id: number; name: string; outputs: number[]; cycles: number; finished: string; image: number[];
};

export async function call<T>(path: string, body?: unknown, method?: string): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(`/api/${path}`, {
      method: method ?? (body === undefined ? "GET" : "POST"),
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("The backend is not answering. Start it with: python -m sap1studio serve");
  }
  if (reply.status === 204) return undefined as T;
  if (!reply.ok) {
    const detail = await reply.json().then((j) => j.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : `The request failed (${reply.status}).`);
  }
  return reply.headers.get("content-type")?.includes("json")
    ? reply.json() : (reply.text() as Promise<T>);
}

export function download(name: string, text: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
  link.download = name;
  link.click();
  URL.revokeObjectURL(link.href);
}
