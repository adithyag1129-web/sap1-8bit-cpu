"""The saved Vivado reports: readable, complete, and made from the RTL in this commit."""
import json
import shutil
import sys

import pytest

from sap1studio.assembler import assemble
from sap1studio.ppa import REPORTS, ReportError, load, report
from sap1studio.simulator import ROOT, Simulator
from sap1studio.variants import VARIANTS

sys.path.insert(0, str(ROOT / "ppa"))
from run_ppa import fingerprint, inputs  # noqa: E402

FIBONACCI = [0, 1, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233]


def test_every_version_has_reports():
    assert [v["id"] for v in report()] == list(VARIANTS)


@pytest.mark.parametrize("version", VARIANTS)
def test_reports_were_made_from_the_current_rtl_and_script(version):
    about = load(REPORTS / version)["about"]
    assert about["source_sha256"] == fingerprint(inputs(version)), "run ppa/run_ppa.py again"
    assert about["script_sha256"] == fingerprint([ROOT / "ppa" / "ppa.tcl"])


def test_all_versions_used_the_same_settings():
    versions = report()
    for key in ("tool", "part", "mode", "script_sha256"):
        assert len({v["about"][key] for v in versions}) == 1
    assert {v["same_clock"]["period_ns"] for v in versions} == {10.0}
    for v in versions:
        assert v["same_clock"]["met"] and v["fastest"]["met"]
        assert v["same_clock"]["latches"] == 0 and v["about"]["critical_warnings"] == 0


@pytest.mark.skipif(shutil.which("verilator") is None, reason="Verilator is not installed")
@pytest.mark.parametrize("version", VARIANTS)
def test_saved_cycle_counts_match_the_rtl(version):
    saved = load(REPORTS / version)["fibonacci"]
    source = (ROOT / "studio" / "programs" / "fibonacci.asm").read_text(encoding="utf-8")
    with Simulator(assemble(source).image, variant=version) as sim:
        assert sim.run().cycle == saved["cycles"]
    assert saved["outputs"] == FIBONACCI


@pytest.fixture
def copy(tmp_path):
    return shutil.copytree(REPORTS / "baseline", tmp_path / "baseline")


def test_a_report_that_misses_timing_is_refused(copy):
    """A 'fastest' run that failed must never be shown as a result."""
    path = copy / "fastest_timing.rpt"
    slack = load(copy)["fastest"]["setup_slack_ns"]
    path.write_text(path.read_text().replace(f"{slack:.3f}", "-0.100"))
    with pytest.raises(ReportError, match="does not meet timing"):
        load(copy)


def test_missing_numbers_are_errors_not_guesses(copy):
    path = copy / "same_clock_utilization.rpt"
    path.write_text(path.read_text().replace("Slice LUTs", "Slice"))
    with pytest.raises(ReportError, match="LUT count"):
        load(copy)


def test_the_fastest_report_must_match_the_sweep(copy):
    with (copy / "sweep.csv").open("a") as file:
        file.write("1.0,0.1,0.1,0.1,0,1\n")
    with pytest.raises(ReportError, match="not the fastest"):
        load(copy)


def test_the_api_returns_the_reports(tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from sap1studio.api import create_app
    with TestClient(create_app(tmp_path / "test.db")) as client:
        assert client.get("/api/ppa").json() == json.loads(json.dumps(report()))
