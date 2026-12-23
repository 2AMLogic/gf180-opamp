#!/usr/bin/env python3
"""Nominal DC operating-point smoke check for `design/opamp_two_stage.sch`.

    python3 design/check_dc_op.py            # PASS/FAIL, exit 0/1
    python3 design/check_dc_op.py --deck /tmp/op.spice   # also keep the deck
    python3 design/check_dc_op.py --wnflag   # bin the models by W/nf, not W

This is a *smoke-level* check at one corner (`typical` MOS + `res_typical` +
`mimcap_typical`, 27 C, VDD = 3.3 V), not characterization: it answers "does
the schematic as drawn bias up sensibly and converge", which is issue #17's
acceptance criterion. Full PVT-cornered characterization against
`spec/target-spec.md`'s performance rows is tracker #7 item 5 and needs a
real `sim/<experiment>/` testbench with an append-only record -- explicitly
out of scope here, which is also why this check lives in `design/` and
writes no record.

What it does:

1. Resolves the gf180mcu PDK via the shared `sim/harness.py` module
   (`find_pdk`: GF180_PDK_PATH, then PDK_ROOT+PDK, then ~/.ciel/<variant>, then ~/.volare/<variant>
   -- one master copy shared with the `sim/` runners since issue #30's
   operator ruling, 2026-10-02).
2. Turns `design/netlist/opamp_two_stage.spice` -- the xschem export,
   committed exactly as xschem writes it -- into an includable subcircuit.
   xschem exports a *top-level* schematic with its own port list commented
   out (`**.subckt` / `**.ends`) and a deck-terminating `.end`; uncommenting
   those two lines and dropping `.end` is the only edit made, and it is made
   here rather than in the committed file so that file stays a pure
   regenerated artifact.
3. Wraps it in a unity-gain-buffer testbench (vinn tied to vout, vinp at
   VDD/2, CL = 2 pF per DR-0001, 10 uA into `ibias`). Closing the loop is
   what makes the DC operating point well defined: open loop, a ~97 dB
   two-stage amplifier's output node is pinned by device mismatch, not by
   design.
4. Runs `ngspice -b` and asserts: no simulator error, every MOSFET in
   saturation with margin, the bias mirror delivering its design currents,
   and the closed-loop output sitting at the input common mode.
5. Runs ngspice at its defaults whatever the host keeps in the way of a
   `.spiceinit` (issue #579). ngspice sources that file from its working
   directory, from `$SPICE_USERINIT_DIR` or from `$HOME` before it reads the
   deck, and one holding `set wnflag=1` moves this schematic's output-stage
   current from 62.972 to 60.750 uA: `wnflag` selects the binned model by
   W/nf instead of by the total W, so M7 and M6 leave the bins of the 3 um
   fingers they are drawn with. `run()` therefore starts ngspice with `-n`
   (source no init file) in a scratch working directory, with `HOME`,
   `SPICE_USERINIT_DIR` and `USERPROFILE` pointing at an empty directory.
   `--wnflag` asks for the other setting; it is passed as the `.spiceinit`
   of that scratch working directory, because ngspice reads `wnflag` before
   it parses the deck.
6. Reads back from ngspice the model bin every device evaluates and fails
   unless it matches the binning the printout names: M7 is drawn as 6 x MB1
   and M6 as 12 x M3 with equal fingers, so each pair shares a bin by W/nf
   and sits one bin apart by total W.

Device sizes and the gm/ID derivation behind them: `design/opamp_sizing.md`.
"""

from __future__ import annotations

import argparse
import math
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
NETLIST = HERE / "netlist" / "opamp_two_stage.spice"

sys.path.insert(0, str(HERE.parent / "sim"))

from harness import Pdk, find_pdk, ngspice_version  # noqa: E402

# ---------------------------------------------------------------------------
# Nominal operating conditions (spec/target-spec.md Sec.1; CL per DR-0001)
# ---------------------------------------------------------------------------

VDD = 3.3
VCM = VDD / 2.0
IBIAS = 10e-6
CL = 2e-12
TEMP_C = 27.0
CORNER_SECTIONS = ("typical", "res_typical", "mimcap_typical")

#: Saturation margin demanded of every MOSFET: |Vds| - |Vdsat|.
VDS_MARGIN_V = 0.05

#: What the printout calls the two ways ngspice can select a binned MOS model.
BINNING_W = "total W (ngspice defaults: no init file sourced, wnflag unset)"
BINNING_WNF = "W/nf (`set wnflag=1`, sourced by ngspice as the .spiceinit of its working directory)"

#: (device, its instance, the device it mirrors, that device's name): drawn
#: with equal fingers, so each pair evaluates one model bin by W/nf and sits
#: one bin apart by total W.
BINNING_PAIRS = (
    ("M7", "xm7", "xmb1", "MB1"),
    ("M6", "xm6", "xm3", "M3"),
)

#: Directories ngspice searches for an init file, other than its working
#: directory and the deck's own directory.
INIT_FILE_DIRS = ("HOME", "SPICE_USERINIT_DIR", "USERPROFILE")


# ---------------------------------------------------------------------------
# The amplifier's devices, as instantiated inside the subcircuit
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Dev:
    inst: str  # instance name inside the subckt (lower-cased by ngspice)
    role: str
    wl: str  # W/L in um, as drawn


DEVICES = (
    Dev("xm1", "input pair (vinn)", "3.6/1"),
    Dev("xm2", "input pair (vinp)", "3.6/1"),
    Dev("xm3", "mirror load, diode", "6/1"),
    Dev("xm4", "mirror load, output", "6/1"),
    Dev("xm5", "tail current source", "6/2"),
    Dev("xm6", "stage-2 CS gain dev", "72/1"),
    Dev("xm7", "stage-2 current sink", "36/2"),
    Dev("xmb1", "bias mirror diode", "6/2"),
)

PARAMS = ("id", "vgs", "vds", "vth", "vdsat", "gm", "gds")
#: (display name, ngspice vector). `n1`/`n2`/`tail`/`nz` are internal to the
#: subcircuit, so they are reached through the `xdut.` instance path.
NODES = (
    ("vout", "v(vout)"),
    ("ibias", "v(ibias)"),
    ("n1", "v(xdut.n1)"),
    ("n2", "v(xdut.n2)"),
    ("tail", "v(xdut.tail)"),
    ("nz", "v(xdut.nz)"),
)


def subckt_from_export(text: str) -> str:
    """Uncomment xschem's top-cell wrapper and drop the deck-owning `.end`."""
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if re.match(r"^\*\*\.(subckt|ends)\b", stripped, re.IGNORECASE):
            out.append(stripped[2:])
            continue
        if re.match(r"^\.end\s*$", stripped, re.IGNORECASE):
            continue
        out.append(line)
    body = "\n".join(out)
    if not re.search(r"^\.subckt\s+opamp_two_stage\b", body, re.IGNORECASE | re.MULTILINE):
        raise SystemExit(
            f"{NETLIST}: no `.subckt opamp_two_stage` found after uncommenting.\n"
            "Regenerate it:\n"
            "  xschem -n -x -q --rcfile design/xschemrc -o design/netlist "
            "design/opamp_two_stage.sch"
        )
    return body


def compose_deck(pdk: Pdk) -> str:
    dut = subckt_from_export(NETLIST.read_text())
    accessors = [f"@m.xdut.{d.inst}.m0[{p}]" for d in DEVICES for p in PARAMS]
    lines = [
        "* gf180-opamp: nominal DC operating-point smoke check (design/check_dc_op.py)",
        f".include '{pdk.design_include}'",
    ]
    lines += [f".lib '{pdk.model_lib}' {section}" for section in CORNER_SECTIONS]
    lines += [
        f".temp {TEMP_C:g}",
        "",
        dut,
        "",
        "* ---- unity-gain buffer testbench (vinn tied to vout) ----",
        f"Vdd vdd 0 dc {VDD:g}",
        f"Vcm vinp 0 dc {VCM:g}",
        f"Ibias vdd ibias dc {IBIAS:g}",
        "Xdut vdd 0 vinp vout vout ibias opamp_two_stage",
        f"CL vout 0 {CL:g}",
        "",
        ".control",
        "op",
        "print " + " ".join(vec for _, vec in NODES),
        "print i(Vdd)",
    ]
    lines += [f"print {a}" for a in accessors]
    lines += [f"show m.xdut.{d.inst}.m0 : m" for d in DEVICES]
    lines += [".endc", ".end", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Run + parse
# ---------------------------------------------------------------------------

VALUE_RE = re.compile(r"^\s*(\S+)\s*=\s*([-+0-9.eE]+)\s*$")
SHOW_DEV_RE = re.compile(r"^\s*device\s+m\.xdut\.(\w+)\.m0\s*$", re.IGNORECASE)
SHOW_MODEL_RE = re.compile(r"^\s*model\s+(\S+)")
ERROR_RE = re.compile(
    r"(^|\W)(error|fatal|singular matrix|no convergence|doAnalyses: TRAN|aborted)",
    re.IGNORECASE,
)


def parse_values(log: str) -> dict[str, float]:
    """Every `name = number` line of the log, keyed by the lower-cased name."""
    values: dict[str, float] = {}
    for line in log.splitlines():
        m = VALUE_RE.match(line)
        if m:
            try:
                values[m.group(1).lower()] = float(m.group(2))
            except ValueError:
                pass
    return values


def parse_models(log: str) -> dict[str, str]:
    """Model bin per device instance, from the `show ... : m` lines of `compose_deck`.

    ngspice prints each `show` as a `device` row followed by a `model` row
    naming the binned model the instance evaluated.
    """
    models: dict[str, str] = {}
    inst: str | None = None
    for line in log.splitlines():
        m = SHOW_DEV_RE.match(line)
        if m:
            inst = m.group(1).lower()
            continue
        m = SHOW_MODEL_RE.match(line)
        if m and inst is not None:
            models[inst] = m.group(1)
            inst = None
    return models


def run(deck: str, keep: Path | None = None, wnflag: bool = False) -> tuple[str, dict[str, float], dict[str, str]]:
    """Run the deck in batch mode; return the log, its printed values and the model bins.

    `wnflag=False` runs at ngspice defaults: `-n` skips every init file, and
    the working directory and each directory of `INIT_FILE_DIRS` handed to
    ngspice are scratch directories, so nothing the host keeps there reaches
    the deck. `wnflag=True` is the same run without `-n`, with `set wnflag=1`
    as the `.spiceinit` of that working directory; every other directory
    ngspice searches for an init file is an empty scratch directory, so that
    file is the one it sources.
    """
    with tempfile.TemporaryDirectory(prefix="opamp-dcop-") as scratch:
        root = Path(scratch)
        deckfile = root / "dc_op.spice"
        deckfile.write_text(deck)
        if keep is not None:
            keep.write_text(deck)
        workdir = root / "ngspice"
        workdir.mkdir()
        empty = root / "no-init-file"
        empty.mkdir()
        if wnflag:
            (workdir / ".spiceinit").write_text("set wnflag=1\n")
        env = dict(os.environ)
        env.update({var: str(empty) for var in INIT_FILE_DIRS})
        cmd = ["ngspice"] + ([] if wnflag else ["-n"]) + ["-b", str(deckfile)]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=workdir,
            env=env,
            timeout=180,
            check=False,
        )
    log = proc.stdout + proc.stderr
    return log, parse_values(log), parse_models(log)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--deck", type=Path, help="also write the composed deck here")
    ap.add_argument(
        "--wnflag",
        action="store_true",
        help="bin the MOS models by W/nf (`set wnflag=1`) instead of by the total W",
    )
    args = ap.parse_args()

    if not NETLIST.is_file():
        raise SystemExit(
            f"{NETLIST} not found. Regenerate it:\n"
            "  xschem -n -x -q --rcfile design/xschemrc -o design/netlist "
            "design/opamp_two_stage.sch"
        )

    pdk = find_pdk()
    deck = compose_deck(pdk)
    log, v, models = run(deck, args.deck, wnflag=args.wnflag)
    mode = "W/nf" if args.wnflag else "total W"

    print("gf180-opamp -- nominal DC operating point (design/opamp_two_stage.sch)")
    print(f"  PDK       : {pdk.variant} (open_pdks {pdk.version}, via {pdk.source})")
    print(f"  ngspice   : {ngspice_version()}")
    print(f"  binning   : {BINNING_WNF if args.wnflag else BINNING_W}")
    print(f"  corner    : {' + '.join(CORNER_SECTIONS)}, T = {TEMP_C:g} C")
    print(
        f"  bias      : VDD = {VDD:g} V, VCM = {VCM:g} V, IBIAS = {IBIAS * 1e6:g} uA, "
        f"CL = {CL * 1e12:g} pF"
    )
    print("  config    : unity-gain buffer (vinn tied to vout)")
    print()

    failures: list[str] = []
    notes: list[str] = []

    sim_errors = [ln for ln in log.splitlines() if ERROR_RE.search(ln)]
    if sim_errors:
        failures.append("ngspice reported error/convergence lines: " + "; ".join(sim_errors[:3]))

    missing = [name for name, vec in NODES if vec not in v]
    if missing:
        failures.append(f"no operating point returned for node(s): {', '.join(missing)}")
        print(log[-3000:])
        print("\nFAIL")
        return 1

    print("node voltages")
    for name, vec in NODES:
        print(f"  v({name:<6s}) = {v[vec]:8.4f} V")
    print()

    print("device operating points")
    header = (
        f"  {'dev':<5s} {'role':<22s} {'W/L':>8s} {'ID(uA)':>8s} {'|Vgs|':>7s} "
        f"{'|Vth|':>7s} {'|Vov|':>7s} {'|Vds|':>7s} {'|Vdsat|':>8s} {'gm(uS)':>8s} "
        f"{'gm/gds':>7s}  region"
    )
    print(header)
    for d in DEVICES:
        def p(name: str, inst: str = d.inst) -> float:
            return v.get(f"@m.xdut.{inst}.m0[{name}]", float("nan"))

        idv, vgs, vds = abs(p("id")), abs(p("vgs")), abs(p("vds"))
        vth, vdsat, gm, gds = abs(p("vth")), abs(p("vdsat")), abs(p("gm")), abs(p("gds"))
        vov = vgs - vth
        sat = vds >= vdsat + VDS_MARGIN_V
        on = vgs > vth
        region = "sat" if sat and on else ("triode" if on else "off")
        print(
            f"  {d.inst.upper()[1:]:<5s} {d.role:<22s} {d.wl:>8s} {idv * 1e6:8.3f} "
            f"{vgs:7.4f} {vth:7.4f} {vov:7.4f} {vds:7.4f} {vdsat:8.4f} "
            f"{gm * 1e6:8.2f} {gm / gds if gds else float('nan'):7.1f}  {region}"
        )
        if not on:
            failures.append(f"{d.inst.upper()[1:]} is off (|Vgs| {vgs:.3f} <= |Vth| {vth:.3f})")
        elif not sat:
            failures.append(
                f"{d.inst.upper()[1:]} is not saturated with margin "
                f"(|Vds| {vds:.3f} < |Vdsat| {vdsat:.3f} + {VDS_MARGIN_V:g})"
            )
    print()

    print(f"model bin per device, read back from ngspice (binning by {mode})")
    cells = [f"{d.inst.upper()[1:]:<4s} {models.get(d.inst, 'not read back'):<13s}" for d in DEVICES]
    for i in range(0, len(cells), 4):
        print("  " + "".join(cells[i : i + 4]).rstrip())
    print()

    unread = [d.inst.upper()[1:] for d in DEVICES if d.inst not in models]
    if unread:
        failures.append("model bin not read back from ngspice for " + ", ".join(unread))
    else:
        for name, wide, mirror, mirror_name in BINNING_PAIRS:
            if (models[wide] == models[mirror]) != args.wnflag:
                if args.wnflag:
                    failures.append(
                        f"--wnflag did not reach ngspice: {name} evaluates {models[wide]}, "
                        f"not the {models[mirror]} of {mirror_name}"
                    )
                else:
                    failures.append(
                        f"ngspice did not bin by total W: {name} evaluates the model of "
                        f"{mirror_name} ({models[wide]})"
                    )

    # Predicted small-signal figures from the operating point (no AC run --
    # these are the same gm/gds products design/opamp_sizing.md predicts from
    # the gm/ID record, recomputed here from the actual bias for comparison).
    def gp(inst: str, name: str) -> float:
        return abs(v.get(f"@m.xdut.{inst}.m0[{name}]", float("nan")))

    a1 = gp("xm2", "gm") / (gp("xm2", "gds") + gp("xm4", "gds"))
    a2 = gp("xm6", "gm") / (gp("xm6", "gds") + gp("xm7", "gds"))

    print("derived from this operating point (not an AC measurement)")
    print(f"  stage-1 gain gm2/(gds2+gds4) = {a1:8.1f} ({20 * math.log10(a1):.1f} dB)")
    print(f"  stage-2 gain gm6/(gds6+gds7) = {a2:8.1f} ({20 * math.log10(a2):.1f} dB)")
    print(f"  two-stage product            = {a1 * a2:8.0f} ({20 * math.log10(a1 * a2):.1f} dB)")
    print(f"  gm6/gm1 (RHP-zero ratio)     = {gp('xm6', 'gm') / gp('xm2', 'gm'):8.2f}")
    print()

    # Bias / closed-loop sanity.
    itail = abs(v.get("@m.xdut.xm5.m0[id]", float("nan")))
    iout = abs(v.get("@m.xdut.xm7.m0[id]", float("nan")))
    ivdd = abs(v.get("i(vdd)", float("nan")))
    for label, got, want, tol in (
        ("tail current", itail, 10e-6, 0.20),
        ("output-stage current", iout, 60e-6, 0.20),
    ):
        if not abs(got - want) <= tol * want:
            failures.append(
                f"{label} {got * 1e6:.2f} uA is more than {tol * 100:g}% off "
                f"its {want * 1e6:g} uA design target"
            )
    vout_err = v["v(vout)"] - VCM
    if abs(vout_err) > 0.05:
        failures.append(
            f"closed-loop output {v['v(vout)']:.4f} V is {vout_err * 1e3:+.1f} mV from "
            f"VCM {VCM:g} V (> 50 mV systematic offset)"
        )
    notes.append(f"total supply current {ivdd * 1e6:.2f} uA -> {ivdd * VDD * 1e6:.1f} uW")
    notes.append(f"closed-loop output offset {vout_err * 1e3:+.2f} mV")

    print("checks")
    print(f"  [{'ok' if not sim_errors else 'FAIL'}] ngspice reported no error/convergence lines")
    print(
        f"  [{'ok' if all('saturated' not in f and 'is off' not in f for f in failures) else 'FAIL'}]"
        " every MOSFET on and saturated with "
        f"|Vds| >= |Vdsat| + {VDS_MARGIN_V * 1e3:g} mV"
    )
    print(
        f"  [{'ok' if all('current' not in f for f in failures) else 'FAIL'}]"
        " bias mirror within 20% of its 10 uA / 60 uA design currents"
    )
    print(
        f"  [{'ok' if all('systematic offset' not in f for f in failures) else 'FAIL'}]"
        " closed-loop output within 50 mV of the input common mode"
    )
    print(
        f"  [{'ok' if all('did not' not in f and 'not read back' not in f for f in failures) else 'FAIL'}]"
        f" binning by {mode} reached ngspice: "
        + "; ".join(
            f"{name} vs {mirror_name} {models.get(wide, '?')} / {models.get(mirror, '?')}"
            for name, wide, mirror, mirror_name in BINNING_PAIRS
        )
    )
    for n in notes:
        print(f"  [--] {n}")
    print()

    if failures:
        for f in failures:
            print(f"FAILURE: {f}")
        print("\nFAIL")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
