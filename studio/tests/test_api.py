import shutil
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
if shutil.which("verilator") is None:
    pytest.skip("Verilator is not installed", allow_module_level=True)

from fastapi.testclient import TestClient

from sap1studio.api import MAX_SESSIONS, create_app
from sap1studio.assembler import assemble

FIB = (Path(__file__).resolve().parents[1] / "programs" / "fibonacci.asm").read_text()
FIBONACCI = [0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233]


@pytest.fixture
def api(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        yield client


def start(api, source, name="test"):
    image = assemble(source).image
    reply = api.post("/api/sessions", json={"image": image, "name": name})
    assert reply.status_code == 201
    return f"/api/sessions/{reply.json()['id']}"


def test_assemble_and_disassemble(api):
    good = api.post("/api/assemble", json={"source": FIB}).json()
    assert good["ok"] and good["labels"]["loop"] == 3 and good["lines"]["0"] == 3
    back = api.post("/api/disassemble", json={"mem": good["mem"]}).json()
    assert back["image"] == good["image"] and back["bytes"][0]["text"] == "LDI 1"
    bad = api.post("/api/assemble", json={"source": "NOP\nFOO"}).json()
    assert bad == {"ok": False, "errors": [{"line": 2, "message": "unknown instruction 'FOO'"}]}


@pytest.mark.parametrize("path, body", [
    ("disassemble", {}), ("disassemble", {"mem": "ZZ"}), ("disassemble", {"image": [1]}),
    ("sessions", {"image": [256] * 16}), ("sessions", {"image": [0] * 16, "extra": 1}),
])
def test_bad_requests(api, path, body):
    assert api.post(f"/api/{path}", json=body).status_code == 422


def test_run_records_history_once(api):
    url = start(api, FIB, "fib")
    done = api.post(f"{url}/run", json={}).json()
    assert done["outputs"] == FIBONACCI and done["states"][-1]["halted"]
    assert len(done["states"]) == 277
    api.post(f"{url}/run", json={})
    api.post(f"{url}/step", json={})
    runs = api.get("/api/runs").json()
    assert [(r["name"], r["cycles"], r["outputs"]) for r in runs] == [("fib", 276, FIBONACCI)]


def test_outputs_do_not_depend_on_how_the_program_is_run(api):
    for body in ({"unit": "cycle"}, {"unit": "instruction"}, {"unit": "cycle", "count": 7}):
        url = start(api, FIB)
        for _ in range(400):
            reply = api.post(f"{url}/step", json=body).json()
            if reply["states"][-1]["halted"]:
                break
        assert reply["outputs"] == FIBONACCI


def test_no_output_is_lost_in_the_longest_run(api):
    url = start(api, "x: OUT\nJMP x")
    assert len(api.post(f"{url}/run", json={}).json()["outputs"]) == 1667   # one per 6 cycles
    assert api.post(f"{url}/run", json={"max_cycles": 10_001}).status_code == 422


def test_step_states_are_continuous(api):
    url = start(api, FIB)
    one = api.post(f"{url}/step", json={"unit": "instruction"}).json()["states"]
    assert [s["cycle"] for s in one] == [0, 1, 2, 3]
    assert one[2]["instruction"] == "LDI 1"


def test_breakpoint_poke_and_reset(api):
    url = start(api, "LDA 15\nOUT\nHLT")
    assert api.post(f"{url}/run", json={"breakpoints": [1]}).json()["states"][-1]["pc"] == 1
    assert api.post(f"{url}/poke", json={"address": 15, "value": 9}).json()["states"][0]["ram"][15] == 9
    fresh = api.post(f"{url}/reset").json()
    assert fresh["states"][0]["cycle"] == 0 and fresh["outputs"] == []
    assert api.post(f"{url}/run", json={}).json()["outputs"] == [9]
    assert api.post(f"{url}/poke", json={"address": 16, "value": 0}).status_code == 422


def test_history_can_always_be_reproduced(api):
    url = start(api, "LDA 15\nOUT\nHLT")
    api.post(f"{url}/poke", json={"address": 15, "value": 7})       # before the first cycle
    api.post(f"{url}/run", json={})
    assert api.get("/api/runs").json()[0]["image"][15] == 7
    api.post(f"{url}/reset")
    api.post(f"{url}/step", json={})
    api.post(f"{url}/poke", json={"address": 15, "value": 8})       # partway
    assert api.post(f"{url}/run", json={}).json()["outputs"] == [8]
    assert len(api.get("/api/runs").json()) == 1


def test_sessions_end(api):
    url = start(api, "HLT")
    assert api.delete(url).status_code == 204
    assert api.get(url).status_code == 404 and api.delete(url).status_code == 404
    first = start(api, "HLT")
    for _ in range(MAX_SESSIONS):
        start(api, "HLT")
    assert api.get(first).status_code == 404


def test_waveform(api):
    reply = api.post("/api/waveform", json={"image": assemble(FIB).image})
    assert reply.status_code == 200 and "$enddefinitions" in reply.text


def test_saved_programs(api):
    first = api.post("/api/programs", json={"name": "a", "source": "HLT"}).json()
    again = api.post("/api/programs", json={"name": "a", "source": "NOP"}).json()
    assert again["id"] == first["id"] and len(api.get("/api/programs").json()) == 1
    assert api.get(f"/api/programs/{first['id']}").json()["source"] == "NOP"
    assert api.delete(f"/api/programs/{first['id']}").status_code == 204
    assert api.get(f"/api/programs/{first['id']}").status_code == 404


def test_live_run_streams_every_cycle(api):
    url = start(api, "LDI 3\nOUT\nHLT")
    with api.websocket_connect(f"{url}/live") as live:
        live.send_json({"action": "run", "cycles_per_second": 200})
        messages = [live.receive_json()]
        while messages[-1]["running"]:
            messages.append(live.receive_json())
    assert [m["state"]["cycle"] for m in messages] == list(range(1, 10))
    assert messages[-1]["reason"] == "halted" and [m["new_outputs"] for m in messages if m["new_outputs"]] == [[3]]
    assert api.get(url).json()["outputs"] == [3]
    assert api.get("/api/runs").json()[0]["cycles"] == 9


def test_live_pause_breakpoint_and_bad_command(api):
    url = start(api, "x: NOP\nJMP x")
    with api.websocket_connect(f"{url}/live") as live:
        live.send_json({"action": "run", "cycles_per_second": 200, "breakpoints": [1]})
        while (message := live.receive_json())["running"]:
            pass
        assert message["reason"] == "breakpoint" and message["state"]["pc"] == 1
        live.send_json({"action": "run", "cycles_per_second": 200})
        live.receive_json()
        live.send_json({"action": "pause"})
        while (message := live.receive_json())["running"]:
            pass
        assert message["reason"] == "paused"
        live.send_json({"action": "explode"})
        assert "error" in live.receive_json()


def test_other_hosts_and_origins_are_refused(api):
    assert api.get("/api/runs", headers={"host": "evil.example"}).status_code == 400
    url = start(api, "HLT")
    with pytest.raises(Exception):
        with api.websocket_connect(f"{url}/live", headers={"origin": "http://evil.example"}):
            pass


def test_verification_runs_in_the_background(api):
    assert api.get("/api/verification").json()["report"] is None
    body = {"programs": 5, "formal": False}
    assert api.post("/api/verification", json=body).status_code == 202
    assert api.post("/api/verification", json=body).status_code == 409
    for _ in range(600):
        status = api.get("/api/verification").json()
        if not status["running"]:
            break
        time.sleep(0.5)
    assert status["error"] is None and status["report"]["passed"]
    assert len(status["report"]["testbenches"]) == 8
