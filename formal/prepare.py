"""Makes copies of the RTL that Yosys can read. The originals are never changed.

Yosys does not support "import" in a module header, so the copies spell out the package
name (BUS_PC becomes sap1_pkg::BUS_PC). With checks=True the copy of cpu.sv also gets an
instance of cpu_checks, control_unit gets one extra output so it can see the state, and
ram.sv loses its starting contents so that the proof covers every program.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RTL = ("sap1_pkg.sv", "alu.sv", "register.sv", "program_counter.sv", "ram.sv", "bus.sv",
       "control_unit.sv", "cpu.sv")


def qualify(text: str, package: str) -> str:
    names = ["bus_sel_t", *re.findall(r"\b(BUS_\w+|OP_\w+)\s*=", package)]
    text, found = re.subn(r"\n\s*import\s+sap1_pkg::\*;", "\n", text)
    if not found:
        return text
    pattern = r"//.*|(?<!::)\b(" + "|".join(names) + r")\b"
    return re.sub(pattern, lambda m: f"sap1_pkg::{m[1]}" if m[1] else m[0], text)


def _once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one '{old}'")
    return text.replace(old, new)


def sources_of(variant: str = "baseline") -> list[Path]:
    """The RTL of one version: files in its folder replace the baseline files."""
    own = ROOT / "rtl_variants" / variant
    if variant != "baseline" and not own.is_dir():
        raise ValueError(f"no version called {variant}")
    return [own / name if variant != "baseline" and (own / name).exists() else ROOT / name
            for name in RTL]


def bind_of(variant: str = "baseline") -> Path:
    folder = "formal" if variant == "baseline" else f"rtl_variants/{variant}"
    return ROOT / folder / "cpu_checks_bind.sv"


def prepare(folder: Path, sources: list[Path] | None = None, checks: bool = False,
            variant: str = "baseline") -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    sources = sources or sources_of(variant)
    package = (ROOT / "sap1_pkg.sv").read_text(encoding="utf-8")
    for source in sources:
        text = source.read_text(encoding="utf-8")
        if source.name != "sap1_pkg.sv":
            text = qualify(text, package)
        if checks and source.name == "control_unit.sv":
            text = _once(text, "output logic       zero_flag\n",
                         "output logic       zero_flag,\n  output logic [2:0] f_state\n")
            text = _once(text, "logic   flags_load;", "logic   flags_load;\n  assign f_state = state;")
        if checks and source.name == "ram.sv":
            # Without starting contents the solver tries every possible program
            text, found = re.subn(r"  initial begin.*?\n  end\n", "", text, flags=re.S)
            if found != 1:
                raise ValueError("expected one initial block in ram.sv")
            extra = (ROOT / "formal" / "ram_checks.svh").read_text(encoding="utf-8")
            text = _once(text, "\nendmodule", "\n\n" + extra + "endmodule")
        if checks and source.name == "cpu.sv":
            text = _once(text, ".zero_flag(zero_flag)\n  );",
                         ".zero_flag(zero_flag), .f_state(f_state)\n  );")
            bind = bind_of(variant).read_text(encoding="utf-8")
            instance = _once(bind[bind.index("bind cpu ") + 9:], "u_control.state", "f_state")
            text = _once(text, "\nendmodule", "\n\n  " + instance + "endmodule")
            text = _once(text, "program_counter u_pc", "logic [2:0] f_state;\n  program_counter u_pc")
        (folder / source.name).write_text(text, encoding="utf-8", newline="\n")
    if checks:
        shutil.copy(ROOT / "formal" / "cpu_checks.sv", folder)
    shutil.copy(ROOT / "fibonacci.mem", folder)
    return [s.name for s in sources] + (["cpu_checks.sv"] if checks else [])
