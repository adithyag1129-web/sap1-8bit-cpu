"""One program on every version, through the API."""
import shutil

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from sap1studio.api import create_app  # noqa: E402
from sap1studio.assembler import assemble  # noqa: E402
from sap1studio.ppa import VERSIONS  # noqa: E402
from sap1studio.simulator import ROOT  # noqa: E402

pytestmark = pytest.mark.skipif(shutil.which("verilator") is None,
                                reason="Verilator is not installed")


@pytest.fixture
def run(tmp_path):
    with TestClient(create_app(tmp_path / "test.db")) as client:
        yield lambda source: client.post("/api/architectures",
                                         json={"image": assemble(source).image})


def test_every_version_gives_the_same_output(run):
    source = (ROOT / "studio" / "programs" / "countdown.asm").read_text(encoding="utf-8")
    rows = run(source).json()
    assert [r["id"] for r in rows] == list(VERSIONS)
    assert all(r["outputs"] == [5, 4, 3, 2, 1, 0] for r in rows)
    assert len({r["instructions"] for r in rows}) == 1
    # LDA, 5 x (OUT SUB JZ), 4 x JMP, OUT, HLT = 22 instructions; every JZ waits for SUB
    assert rows[0]["instructions"] == 22
    assert rows[0]["cycles"] == 4 + 5 * (3 + 5 + 3) + 4 * 3 + 3 + 3
    assert rows[-1]["cycles"] == 4 + 22 + 5 + 5


def test_programs_that_cannot_be_compared_are_refused(run):
    reply = run("LDI 1\nSTA 3\nNOP\nNOP\nHLT")
    assert reply.status_code == 422 and "stored itself" in reply.json()["detail"]
    reply = run("JMP 0")
    assert reply.status_code == 422 and "did not reach HLT" in reply.json()["detail"]
