"""HTTP and WebSocket API. Start it with: python -m sap1studio serve

It is meant for one person on their own computer. It has no login, so it answers only
requests addressed to localhost.
"""
from __future__ import annotations

import asyncio
import json
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .assembler import AssemblyFailed, assemble
from .disassembler import disassemble, disassemble_byte, parse_mem
from .isa import INSTRUCTIONS
from .architectures import Unsupported, compare
from .ppa import ReportError, report
from .simulator import CpuState, Simulator, SimulatorError, build
from .verify import verify

MAX_SESSIONS = 8
MAX_RUN = 10_000            # cycles per request; the history must hold all of them
LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
FRONTEND = Path(__file__).resolve().parents[1] / "frontend" / "dist"
EXAMPLES = Path(__file__).resolve().parents[1] / "programs"

Byte = Annotated[int, Field(ge=0, le=255)]
Address = Annotated[int, Field(ge=0, le=15)]
Image = Annotated[list[Byte], Field(min_length=16, max_length=16)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Source(Body):
    source: str = Field(max_length=20_000)


class MachineCode(Body):
    image: Image | None = None
    mem: str | None = Field(None, max_length=20_000)


class Program(Body):
    image: Image


class NewSession(Body):
    image: Image
    name: str = Field("untitled", max_length=100)


class Step(Body):
    unit: Literal["cycle", "instruction"] = "cycle"
    count: int = Field(1, ge=1, le=1000)


class Run(Body):
    max_cycles: int = Field(MAX_RUN, ge=1, le=MAX_RUN)
    breakpoints: set[Address] = set()


class Poke(Body):
    address: Address
    value: Byte


class Waveform(Body):
    image: Image
    max_cycles: int = Field(2_000, ge=1, le=20_000)


class SavedProgram(Body):
    name: str = Field(min_length=1, max_length=100)
    source: str = Field(max_length=20_000)


class LiveCommand(Body):
    action: Literal["run", "pause"]
    breakpoints: set[Address] = set()
    cycles_per_second: float = Field(5, ge=0.5, le=200)


class VerificationRequest(Body):
    programs: int = Field(500, ge=1, le=5_000)
    seed: int = Field(1, ge=0, le=2**31)
    formal: bool = True


class Verification:
    """Runs one verification at a time in the background and keeps the last report."""

    def __init__(self, path: Path):
        self._path, self._lock = path, threading.Lock()
        self.running, self.step, self.error = False, "", None

    def start(self, body: VerificationRequest) -> None:
        with self._lock:
            if self.running:
                raise HTTPException(409, "A verification run is already in progress.")
            self.running, self.step, self.error = True, "Starting", None
        threading.Thread(target=self._work, args=(body,), daemon=True).start()

    def _work(self, body: VerificationRequest) -> None:
        def progress(step: str) -> None:
            self.step = step
        try:
            report = verify(body.programs, body.seed, body.formal, progress=progress)
            self._path.write_text(json.dumps(report), encoding="utf-8")
        except Exception as failure:         # shown to the user; the thread has no caller
            self.error = str(failure)
        finally:
            self.running = False

    def status(self) -> dict:
        report = json.loads(self._path.read_text(encoding="utf-8")) if self._path.exists() else None
        return {"running": self.running, "step": self.step, "error": self.error, "report": report}


class Session:
    """A CPU, plus a lock so that only one request drives it at a time."""

    def __init__(self, image: list[int], name: str):
        self.name = name
        self.image = image
        self.lock = threading.Lock()
        self.sim = Simulator(image, history=MAX_RUN + 1)
        self.restarted()

    def restarted(self) -> None:
        self.outputs: list[int] = []     # the latest MAX_RUN values
        self.output_count = 0            # all values since the reset
        self.recorded = False

    def advance(self, action) -> list[CpuState]:
        """Run action(sim) and return the states it passed through, start included."""
        start = self.sim.state.cycle
        action(self.sim)
        new = [s for s in self.sim.history if s.cycle >= start]
        # The write happens at the edge that ends a cycle, so the last one is pending
        written = [s.bus for s in new[:-1] if "out_load" in s.control]
        self.output_count += len(written)
        self.outputs = (self.outputs + written)[-MAX_RUN:] if written else self.outputs
        return new


class Sessions:
    def __init__(self) -> None:
        self._items: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()

    def create(self, image: list[int], name: str) -> tuple[str, Session]:
        session, key = Session(image, name), uuid.uuid4().hex
        with self._lock:
            self._items[key] = session
            old = self._items.popitem(last=False)[1] if len(self._items) > MAX_SESSIONS else None
        if old:
            with old.lock:
                old.sim.close()
        return key, session

    def get(self, key: str) -> Session:
        with self._lock:
            if key not in self._items:
                raise HTTPException(404, "This simulation no longer exists. Load the program again.")
            self._items.move_to_end(key)
            return self._items[key]

    def remove(self, key: str) -> None:
        with self._lock:
            session = self._items.pop(key, None)
        if session is None:
            raise HTTPException(404, "This simulation no longer exists.")
        with session.lock:
            session.sim.close()

    def close(self) -> None:
        while self._items:
            self._items.popitem()[1].sim.close()


def create_app(database: Path | str | None = None) -> FastAPI:
    from .store import Store

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.store = Store(database)
        app.state.sessions = Sessions()
        app.state.verification = Verification(app.state.store.path.parent / "verification.json")
        yield
        app.state.sessions.close()
        app.state.store.close()

    app = FastAPI(title="SAP-1 Studio", version="0.1.0", lifespan=lifespan,
                  description="Runs programs on the Verilated SAP-1 RTL.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[*LOCAL_HOSTS, "testserver"])

    @app.exception_handler(SimulatorError)
    async def simulator_failed(_: Request, failure: SimulatorError) -> JSONResponse:
        return JSONResponse({"detail": str(failure)}, 500)

    def finish(session: Session) -> None:
        """Store the run once, when the program halts."""
        state = session.sim.state
        if state.halted and not session.recorded:
            session.recorded = True
            app.state.store.add_run(session.name, session.image, session.outputs,
                                    state.cycle, True)

    def reply(session: Session, states: list[CpuState]) -> dict:
        finish(session)
        return {"states": [encode(s) for s in states], "outputs": session.outputs}

    # ---- Toolchain ----
    @app.get("/api/instructions", tags=["toolchain"])
    def instructions() -> list[dict]:
        """The CPU's instruction set."""
        return [asdict(i) for i in INSTRUCTIONS]

    @app.post("/api/assemble", tags=["toolchain"])
    def assemble_source(body: Source) -> dict:
        """Assemble. Errors in the program are a normal answer, not an HTTP error."""
        try:
            program = assemble(body.source)
        except AssemblyFailed as failure:
            return {"ok": False, "errors": [asdict(e) for e in failure.errors]}
        return {"ok": True, "errors": [], "image": program.image, "labels": program.labels,
                "lines": program.lines, "mem": program.to_mem()}

    @app.post("/api/disassemble", tags=["toolchain"])
    def disassemble_code(body: MachineCode) -> dict:
        """Disassemble 16 bytes, or the text of a .mem file."""
        if (body.image is None) == (body.mem is None):
            raise HTTPException(422, "Send either image or mem.")
        try:
            image = body.image if body.image is not None else parse_mem(body.mem)
        except ValueError as failure:
            raise HTTPException(422, str(failure)) from failure
        return {"image": image, "source": disassemble(image),
                "bytes": [asdict(disassemble_byte(b)) for b in image]}

    @app.get("/api/examples", tags=["toolchain"])
    def examples() -> list[dict]:
        return [{"name": p.stem, "source": p.read_text(encoding="utf-8")}
                for p in sorted(EXAMPLES.glob("*.asm"))]

    # ---- Simulation ----
    @app.post("/api/rtl/build", tags=["simulation"])
    def build_rtl() -> dict:
        """Compile the RTL if it changed."""
        build()
        return {"ok": True}

    @app.post("/api/sessions", status_code=201, tags=["simulation"])
    def new_session(body: NewSession) -> dict:
        key, session = app.state.sessions.create(body.image, body.name)
        return {"id": key, **reply(session, [session.sim.state])}

    @app.get("/api/sessions/{key}", tags=["simulation"])
    def get_session(key: str) -> dict:
        """The current state, registers and memory included."""
        session = app.state.sessions.get(key)
        with session.lock:
            return reply(session, [session.sim.state])

    @app.delete("/api/sessions/{key}", status_code=204, tags=["simulation"])
    def delete_session(key: str) -> Response:
        app.state.sessions.remove(key)
        return Response(status_code=204)

    @app.post("/api/sessions/{key}/reset", tags=["simulation"])
    def reset(key: str) -> dict:
        """Reset the CPU. RAM keeps its contents, as in the hardware."""
        session = app.state.sessions.get(key)
        with session.lock:
            state = session.sim.reset()
            session.image = list(state.ram)
            session.restarted()
            return reply(session, [state])

    @app.post("/api/sessions/{key}/step", tags=["simulation"])
    def step(key: str, body: Step) -> dict:
        """Returns every state passed through, starting with the one before the step."""
        def action(sim: Simulator) -> None:
            for _ in range(body.count):
                if sim.state.halted:
                    break
                sim.step() if body.unit == "cycle" else sim.step_instruction()

        session = app.state.sessions.get(key)
        with session.lock:
            return reply(session, session.advance(action))

    @app.post("/api/sessions/{key}/run", tags=["simulation"])
    def run(key: str, body: Run) -> dict:
        """Run to HLT, a breakpoint or the cycle limit. Returns the last 1000 states."""
        session = app.state.sessions.get(key)
        with session.lock:
            states = session.advance(lambda sim: sim.run(body.max_cycles, body.breakpoints))
            return reply(session, states[-1000:])

    @app.post("/api/sessions/{key}/poke", tags=["simulation"])
    def poke(key: str, body: Poke) -> dict:
        """Change one RAM byte. A run changed partway is left out of the history, because
        loading its program again would not give the same result."""
        session = app.state.sessions.get(key)
        with session.lock:
            state = session.sim.poke(body.address, body.value)
            if state.cycle == 0:
                session.image = list(state.ram)
            else:
                session.recorded = True
            return reply(session, [state])

    @app.post("/api/waveform", tags=["simulation"])
    def waveform(body: Waveform) -> Response:
        """Run a program from reset and return its VCD file for GTKWave."""
        with tempfile.TemporaryDirectory() as folder, Simulator(body.image) as sim:
            path = Path(folder) / "run.vcd"
            sim.start_waveform(path)
            sim.run(body.max_cycles)
            sim.stop_waveform()
            return Response(path.read_bytes(), media_type="text/plain", headers={
                "Content-Disposition": 'attachment; filename="sap1.vcd"'})

    @app.websocket("/api/sessions/{key}/live")
    async def live(socket: WebSocket, key: str) -> None:
        """Run at a chosen speed, one message per cycle.

        Send {"action": "run", "breakpoints": [], "cycles_per_second": 5} or
        {"action": "pause"}. Each reply has "state", "running" and "new_outputs", the
        values written by OUT in that cycle. When a run ends, "reason" is halted,
        breakpoint or paused.
        """
        origin = socket.headers.get("origin")
        if origin and urlsplit(origin).hostname not in ("localhost", "127.0.0.1", "::1"):
            await socket.close(1008)
            return
        await socket.accept()
        try:
            session = app.state.sessions.get(key)
        except HTTPException as failure:
            await socket.send_json({"error": failure.detail})
            await socket.close()
            return

        def one_cycle() -> dict:
            with session.lock:
                before = session.output_count
                if not session.sim.state.halted:
                    session.advance(lambda sim: sim.step())
                finish(session)
                new = session.output_count - before
                return {"state": encode(session.sim.state),
                        "new_outputs": session.outputs[-new:] if new else []}

        receiver: asyncio.Task | None = None
        running, command = False, LiveCommand(action="pause")
        try:
            while True:
                receiver = receiver or asyncio.create_task(socket.receive_text())
                if running:
                    began = time.monotonic()
                    message = await run_in_threadpool(one_cycle)
                    state = message["state"]
                    reason = ("halted" if state["halted"] else "breakpoint"
                              if state["state"] == "FETCH1" and state["pc"] in command.breakpoints
                              else None)
                    running = reason is None
                    await socket.send_json({"state": state, "new_outputs": message["new_outputs"],
                                            "running": running, "reason": reason})
                    pause = 1 / command.cycles_per_second - (time.monotonic() - began)
                    await asyncio.wait({receiver}, timeout=max(pause, 0) if running else None)
                else:
                    await asyncio.wait({receiver})
                if receiver.done():
                    text, receiver = receiver.result(), None
                    try:
                        command = LiveCommand.model_validate_json(text)
                    except ValidationError:
                        await socket.send_json({"error": "Unknown command."})
                        continue
                    was_running, running = running, command.action == "run"
                    if was_running and not running:
                        await socket.send_json({"running": False, "reason": "paused"})
        except WebSocketDisconnect:
            pass
        except SimulatorError as failure:
            await socket.send_json({"error": str(failure), "running": False})
            await socket.close()
        finally:
            if receiver and not receiver.done():
                receiver.cancel()

    # ---- Saved work ----
    @app.get("/api/programs", tags=["saved work"])
    def programs() -> list[dict]:
        return app.state.store.programs()

    @app.post("/api/programs", tags=["saved work"])
    def save_program(body: SavedProgram) -> dict:
        """Save a program. One with the same name is replaced."""
        return app.state.store.save_program(body.name, body.source)

    @app.get("/api/programs/{program_id}", tags=["saved work"])
    def program(program_id: int) -> dict:
        found = app.state.store.program(program_id)
        if found is None:
            raise HTTPException(404, "No program with this number.")
        return found

    @app.delete("/api/programs/{program_id}", status_code=204, tags=["saved work"])
    def delete_program(program_id: int) -> Response:
        if not app.state.store.delete_program(program_id):
            raise HTTPException(404, "No program with this number.")
        return Response(status_code=204)

    @app.get("/api/runs", tags=["saved work"])
    def runs() -> list[dict]:
        """The latest programs that ran to HLT."""
        return app.state.store.runs()

    # ---- Verification ----
    @app.get("/api/verification", tags=["verification"])
    def verification() -> dict:
        """The last report, and whether a run is in progress."""
        return app.state.verification.status()

    @app.post("/api/verification", status_code=202, tags=["verification"])
    def start_verification(body: VerificationRequest) -> dict:
        """Start a run in the background."""
        app.state.verification.start(body)
        return app.state.verification.status()

    # ---- Saved Vivado reports ----
    @app.get("/api/ppa", tags=["ppa"])
    def ppa() -> list[dict]:
        """Size and speed of each version, read from the reports in ppa/reports."""
        try:
            return report()
        except ReportError as failure:
            raise HTTPException(500, f"A saved report cannot be read. {failure}") from failure

    @app.post("/api/architectures", tags=["architectures"])
    def architectures(body: Program) -> list[dict]:
        """Run one program on the RTL of every version. The first call compiles them."""
        try:
            return compare(body.image)
        except Unsupported as failure:
            raise HTTPException(422, str(failure)) from failure

    if FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
    return app


def encode(state: CpuState) -> dict:
    return {**asdict(state), "instruction": disassemble_byte(state.ir).text}
