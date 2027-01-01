#!/usr/bin/env python3
"""Stage B of spec/decision-records/0008 (issue #295): this op-amp into gf180-buck's
real type-III compensation load across the 45-point PVT grid, as ONE `klt sim`
deck-list request on the batch fleet.

    python3 sim/buck-load-gbw-pm/run_stage_b.py --dry-run   # render and validate; nothing is submitted
    python3 sim/buck-load-gbw-pm/run_stage_b.py --smoke     # the nominal point and the passive units, local
    python3 sim/buck-load-gbw-pm/run_stage_b.py --recompute RECORD  # analyse restored evidence, no submission
    python3 sim/buck-load-gbw-pm/run_stage_b.py             # submit, collect, write the record

Scope (DR-0008 section 4 "Stage B", approved by the operator ruling of 2026-12-20
on #295): the existing 45 points (typical/ff/ss/fs/sf x -40/27/125 C x
2.97/3.30/3.63 V, typical passives). The Stage A DC operating-point method is
applied UNCHANGED at every point: each unit is the Stage A deck (the committed
benches composed by `run_stage_a`), re-rendered with the corner's `.lib`
sections, `.temp` and supply, and read back by the Stage A analysis (region
verdict, servo, plateau check, Lfb isolation study, bench fault versus finding).
The four Stage B quantities:

  (1) Gc_real(f) / Gc_ideal(f), magnitude and phase, 10 kHz - 10 MHz;
  (2) Aol(f) into the load and its open-loop crossing of 1/beta;
  (3) the EA output operating-point range (VC_bias and +-0.15 V) and its swing
      into the load;
  (4) the consumer-level PM and GM: Gc_real inserted into the consumer's
      published averaged plant, against C4's criteria (assumed).

Every point, valid or not, is kept and counted; the section 4 stop rules are
applied after collection and reported in the record. This sets no GBW/PM row,
relaxes nothing, and the ratified 10 MHz / 2 pF row is untouched. Evidence is
append-only: a new record id every run; the per-unit bytes go to the artifact
store (issue #271) and the driver refuses to overwrite.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(REPO_ROOT / "sim"))
sys.path.insert(0, str(REPO_ROOT / "design"))

import evidence_store  # noqa: E402
import harness  # noqa: E402
from harness import (  # noqa: E402
    DUT_INCLUDE_NAME,
    KltError,
    Pdk,
    allocate_record_id,
    batch_block,
    claim_run_paths,
    finalize_run_evidence,
    find_pdk,
    fmt_key,
    git_short_sha,
    klt_version,
    load_dut_text,
    ngspice_version,
    point_stem,
    run_klt,
)
from check_dc_op import VDS_MARGIN_V  # noqa: E402

import run_stage_a as A  # noqa: E402

A.configure(1.5)  # Stage B runs Stage A's consumer common-mode case (1.50 V) at every point

mc = harness.load_config_module(REPO_ROOT / "sim" / "gain-gbw-pm" / "measurement_config.py")
CORNERS = list(mc.CORNERS)
TEMPS_C = [float(t) for t in mc.TEMPS_C]
SUPPLIES_V = [float(v) for v in mc.SUPPLIES_V]
PASSIVE_SECTIONS = tuple(mc.PASSIVE_SECTIONS)
MODEL_LIB_REL = mc.MODEL_LIB

TB_SWING = HERE / "testbench" / "tb_swing_load.spice"
CONSUMER_PLANT = HERE / "testbench" / "consumer_buck_avg.spice"
STAGE_A_RECORD = "20261112-230854-c12a109"  # the valid 1.50 V Stage A record (retained nominal trace)
PRECEDENT = REPO_ROOT / "sim" / "gain-gbw-pm" / "corners" / "20261018-060639-afc17a1" / "klt-report.json"

Key = tuple[str, float, float]
NOMINAL: Key = ("typical", 27.0, 3.30)


def expected_keys() -> list[Key]:
    """The existing 45 points in the gain/GBW/PM grid's order (`expected_keys` of its driver)."""
    return [(c, float(t), float(v)) for c in CORNERS for v in SUPPLIES_V for t in TEMPS_C]


# --------------------------------------------------------------------------
# Units: Stage A's runs at one point, plus quantity 3's swing sweep
# --------------------------------------------------------------------------

#: Stage A's three closure-independent region checks (VC_bias and +-0.15 V), nominal first.
REGION_UNITS = tuple(zip(A.VC_OFFSETS, ("region_nom", "region_m015", "region_p015")))
#: Stage A's small-signal bench: the isolation study at VC_bias (LFB_NOMINAL, LFB_ISOLATION,
#: the deliberately inadequate control) and the +-0.15 V runs at the nominal Lfb.
AC_UNITS = (
    (A.LFB_NOMINAL, 0.0, "ac_nom"),
    (A.LFB_ISOLATION[0], 0.0, "ac_lfb1e8"),
    (A.LFB_ISOLATION[1], 0.0, "ac_lfb1e10"),
    (A.LFB_INADEQUATE, 0.0, "ac_lfb1e4"),
    (A.LFB_NOMINAL, A.VC_OFFSETS[1], "ac_vm015"),
    (A.LFB_NOMINAL, A.VC_OFFSETS[2], "ac_vp015"),
)
VC_RUNS = ((0.0, "ac_nom"), (A.VC_OFFSETS[1], "ac_vm015"), (A.VC_OFFSETS[2], "ac_vp015"))
SWING_UNIT, PASSIVE_UNIT, PLANT_UNIT = "swing", "passive_beta_gamma", "consumer_plant"
UNIT_TIMEOUT_S = 60
#: The approved execution (DR-0008 section 4 "Execution"): these are limits, not options.
CAPACITY_WAIT_S = 600.0
MAX_RESUBMITS = 2

AC_LINE = f"ac {A.AC_ARGS[0]} {A.AC_ARGS[1]:g} {A.AC_ARGS[2]:g} {A.AC_ARGS[3]:g}"
AOL_RAW, GC_RAW, SWING_DAT = "aol.raw", "gc.raw", "swing.dat"
SWING_VECTORS = (
    "@m.xdut.xm6.m0[vds]", "@m.xdut.xm6.m0[vdsat]", "@m.xdut.xm6.m0[vgs]", "@m.xdut.xm6.m0[vth]",
    "@m.xdut.xm6.m0[id]", "@m.xdut.xm7.m0[vds]", "@m.xdut.xm7.m0[vdsat]", "@m.xdut.xm7.m0[vgs]",
    "@m.xdut.xm7.m0[vth]", "@m.xdut.xm7.m0[id]",
)
SWING_STEP_V = 0.01


@dataclass(frozen=True)
class Unit:
    id: str
    deck: str
    outputs: tuple[str, ...]
    key: Key | None = None
    lfb: float | None = None
    vc_offset: float = 0.0


# --------------------------------------------------------------------------
# Deck composition (Stage A's `tb_body`, with relative includes and the point's supply)
# --------------------------------------------------------------------------

_VDD_LINE = re.compile(r"^Vdd vdd 0 dc 3\.3[ \t]*$", re.M)
_PARAM_LINE = re.compile(r"^\.param (.+?)[ \t]*$", re.M)


def set_supply(body: str, vdd: float) -> str:
    """The one edit Stage B makes to a Stage A bench body: the fixed 3.3 V supply
    line becomes `{vdd}` and `vdd` joins the (single) `.param` line."""
    body, n = _VDD_LINE.subn("Vdd vdd 0 dc {vdd}", body)
    if n != 1:
        raise RuntimeError(f"expected exactly one 'Vdd vdd 0 dc 3.3' line, found {n}")
    if len(_PARAM_LINE.findall(body)) != 1 or re.search(r"(?<!\w)vdd=", body):
        raise RuntimeError("bench must carry exactly one .param line and no vdd of its own")
    return _PARAM_LINE.sub(lambda m: f".param {m.group(1)} vdd={vdd:g}", body)


def point_body(tb: Path, vdd: float, *, need_dut: bool = True, **params) -> str:
    """`run_stage_a.tb_body` (its guards and `.param` substitution) with the three
    include targets left RELATIVE, so klt stages them beside the deck; the result
    is guarded again after the supply edit."""
    body = set_supply(A.tb_body(tb, Path("."), need_dut=need_dut, **params), vdd)
    errs = A.guard_tb(body, name=tb.name, need_dut=need_dut)
    if errs:
        raise RuntimeError(f"{tb.name} guard failed after the supply edit:\n  " + "\n  ".join(errs))
    return body


def model_lib(pdk_variant: str) -> str:
    """The pinned model library as the fleet runner resolves it (`$PDK_ROOT` on the worker)."""
    return f'"$PDK_ROOT/{pdk_variant}/{MODEL_LIB_REL}"'


def wrap(unit_id: str, body: str, control: list[str], *, lib: str, corner: str, temp_c: float) -> str:
    """A full deck: title, the corner's `.lib` sections, `.temp`, the circuit body and
    the `.control` block (Stage A's `wrap_deck`, with the corner in place of typical/27 C)."""
    return "\n".join([
        f"* gf180-opamp Stage B (issue #295, DR-0008 section 4): {unit_id}",
        *[f".lib {lib} {s}" for s in (corner, *PASSIVE_SECTIONS)],
        f".temp {temp_c:g}", "", body, "", ".control", *control, ".endc", ".end", "",
    ])


def ac_control() -> list[str]:
    """Operating point (Stage A's `op_control`), then two AC sweeps of the same
    bench: 1 V on vinp (Aol, as Stage A) and, after `alter`, 1 V on vbuck with
    vinp quiet (Gc_real = v(vc)/v(vbuck): the compensator with the real amplifier)."""
    return [
        *A.op_control(), AC_LINE, "set filetype=ascii", f"write {AOL_RAW} v(vc) v(vinp) v(fbn) v(vbuck)",
        "alter Vref ac 0", "alter Vbuck ac 1", AC_LINE, f"write {GC_RAW} v(vc) v(vbuck) v(fbn) v(vinp)",
    ]


def swing_control(vdd: float) -> list[str]:
    return [f"dc Vvc 0 {vdd:g} {SWING_STEP_V:g}", "option numdgt=7", f"wrdata {SWING_DAT} v(vc) " + " ".join(SWING_VECTORS)]


def passive_control() -> list[str]:
    """The passive network alone (Stage A's 1/beta run), then the same network driven
    from vbuck with vc quiet: gamma = v(fbn)/v(vbuck), so -gamma/beta is Gc_ideal."""
    return [
        AC_LINE, "set filetype=ascii", "write beta.raw v(vc) v(fbn)",
        "alter Vtest ac 0", "alter Vbuck ac 1", AC_LINE, "write gamma.raw v(vbuck) v(fbn)",
    ]


def point_units(k: Key, pdk_variant: str) -> list[Unit]:
    corner, temp_c, vdd = k
    stem = point_stem(k)
    lib = model_lib(pdk_variant)
    units: list[Unit] = []
    for off, sfx in REGION_UNITS:
        uid = f"{stem}_{sfx}"
        body = point_body(A.TB_REGION, vdd, vcb=A.VC_BIAS_ASSUMED + off, vref=A.CFG["vcm"])
        units.append(Unit(uid, wrap(uid, body, A.op_control(), lib=lib, corner=corner, temp_c=temp_c), (), k, None, off))
    uid = f"{stem}_{SWING_UNIT}"
    body = point_body(TB_SWING, vdd, vcb=A.VC_BIAS_ASSUMED, vref=A.CFG["vcm"])
    units.append(Unit(uid, wrap(uid, body, swing_control(vdd), lib=lib, corner=corner, temp_c=temp_c), (SWING_DAT,), k))
    for lfb, off, sfx in AC_UNITS:
        uid = f"{stem}_{sfx}"
        body = point_body(A.TB_AC, vdd, lfb=lfb, vcb=A.VC_BIAS_ASSUMED + off, vref=A.CFG["vcm"])
        units.append(Unit(uid, wrap(uid, body, ac_control(), lib=lib, corner=corner, temp_c=temp_c), (AOL_RAW, GC_RAW), k, lfb, off))
    return units


def passive_unit(pdk_variant: str) -> Unit:
    body = A.tb_body(A.TB_BETA, Path("."), need_dut=False)
    deck = wrap(PASSIVE_UNIT, body, passive_control(), lib=model_lib(pdk_variant), corner="typical", temp_c=27.0)
    return Unit(PASSIVE_UNIT, deck, ("beta.raw", "gamma.raw"))


def plan_units(pdk_variant: str, keys: list[Key] | None = None) -> list[Unit]:
    """The whole request in a fixed order: every point's units, then the two PVT-independent ones."""
    units = [u for k in (expected_keys() if keys is None else keys) for u in point_units(k, pdk_variant)]
    return [*units, passive_unit(pdk_variant), plant_unit()]


def build_request(units: list[Unit], pdk_variant: str, args) -> dict:
    req = {
        "backend": args.backend,
        "engine": "ngspice",
        "models": {"pdk": pdk_variant},
        "decks": [{"id": u.id, "deck": f"{u.id}.cir", "outputs": list(u.outputs), "timeout_s": UNIT_TIMEOUT_S}
                  for u in units],
        "options": {"timeout_s": UNIT_TIMEOUT_S},
    }
    block = batch_block(args)
    if block:
        req["batch"] = block
    return req


# --------------------------------------------------------------------------
# The consumer's published averaged plant (read-only; quantity 4)
# --------------------------------------------------------------------------

CONSUMER_REPO = "2AMLogic/gf180-buck"
CONSUMER_SHA = "100ae78656dc7ada9195010a297acdb2d2e77a2b"
CONSUMER_PLANT_REL = "design/averaged/buck_avg.spice"
CONSUMER_PLANT_SHA256 = "1b953b6413df6078408022472a9ba1b7443e9ed64d7c130465b283d5d4ba1eed"
VERBATIM_MARKER = "* ---- verbatim below this line (design/averaged/buck_avg.spice) ----"
PLANT_FIRST, PLANT_LAST = "Vsrc vinp 0 DC {vin}", "Iload vo 0 DC {iload}"
#: The consumer's own averaged-loop-gain record at the same sha: its nominal point
#: (Vin 5 V, L 3.3 uH, Ceff 6 uF, ESR 5 mOhm, 0.25 A), ideal op-amp, Vramp = 1.0 V.
CONSUMER_RECORD_REL = "design/averaged/records/20261203T065018Z-781e1a29003d.json"
CONSUMER_NOMINAL = {"fc_khz": 149.924, "pm_deg": 62.41, "gm_db": 30.0}
#: The ramp the consumer's oscillator actually shows (gf180-buck design/README.md, osc_ramp
#: row at the same sha: 1.18-1.80 V) against the 1.0 V design-to value its averaged plant uses.
RAMP_SIMULATED_VPP = 0.613
#: The VC window that ramp implies for the 1.8 V output (DR-0008 item C3, assumed): the
#: EA output must be able to sit anywhere in it.
VC_WINDOW_V = (1.18, 1.80)
VOUT_V = 1.80
#: C4 (assumed): gf180-buck spec row R13 at the stated sha.
TARGET = {"fc_hz_min": 100e3, "fc_hz_max": 250e3, "pm_deg_min": 45.0, "gm_db_min": 10.0}
TOL_VS_CONSUMER = {"fc_rel": 0.01, "pm_deg": 0.5, "gm_db": 0.3}

_SUFFIX = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}


def spice_num(tok: str) -> float:
    m = re.fullmatch(r"([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)([a-zA-Z]*)", tok)
    if not m:
        raise ValueError(f"not a SPICE number: {tok!r}")
    s = m.group(2).lower()
    if s and s not in _SUFFIX:
        raise ValueError(f"unknown SPICE suffix in {tok!r}")
    return float(m.group(1)) * _SUFFIX.get(s, 1.0)


def parse_params(text: str) -> dict[str, float]:
    """Every `name=value` of a netlist's `.param` lines (lower-cased names)."""
    out: dict[str, float] = {}
    for ln in harness.logical_lines(text):
        if ln.lower().startswith(".param "):
            for tok in ln.split()[1:]:
                name, eq, val = tok.partition("=")
                if eq:
                    out[name.lower()] = spice_num(val)
    return out


def consumer_plant_text() -> str:
    """The consumer's `buck_avg.spice`, verbatim, pinned by sha256; a changed file is a new
    source, not silently followed."""
    text = CONSUMER_PLANT.read_text()
    if VERBATIM_MARKER not in text:
        raise RuntimeError(f"{CONSUMER_PLANT.name} lost its verbatim marker")
    body = text.split(VERBATIM_MARKER + "\n", 1)[1]
    if hashlib.sha256(body.encode()).hexdigest() != CONSUMER_PLANT_SHA256:
        raise RuntimeError(f"{CONSUMER_PLANT.name} no longer matches {CONSUMER_REPO}@{CONSUMER_SHA[:12]} {CONSUMER_PLANT_REL}")
    return body


def plant_body(text: str) -> str:
    """The plant alone, from the consumer's file: every `.param` line and the averaged
    switch + power stage block verbatim; the consumer's compensator and loop break are
    left out. `Vc` drives the modulator input (1 V AC; its DC level is the 1.8 V duty)."""
    lines = text.splitlines()
    try:
        i0, i1 = lines.index(PLANT_FIRST), lines.index(PLANT_LAST)
    except ValueError as exc:
        raise RuntimeError(f"the consumer's plant block ({PLANT_FIRST!r} .. {PLANT_LAST!r}) was not found") from exc
    if i1 <= i0:
        raise RuntimeError("the consumer's plant block is out of order")
    return "\n".join([
        *[ln for ln in lines if ln.startswith(".param ")],
        "",
        "* the consumer's averaged switch and power stage, verbatim (no compensator, no loop break)",
        *lines[i0:i1 + 1],
        "",
        "* stimulus on the modulator input vc; its DC level is the duty of a 1.8 V output",
        f".param vout={VOUT_V:g} duty={{vout/vin}}",
        "Vc vc 0 DC {duty*vramp} AC 1",
    ])


def plant_unit() -> Unit:
    deck = "\n".join([
        f"* gf180-opamp Stage B (issue #295, DR-0008 section 4): {PLANT_UNIT} (PDK-free)",
        plant_body(consumer_plant_text()), "", ".control", AC_LINE, "set filetype=ascii", "write plant.raw v(vo) v(vc)",
        ".endc", ".end", "",
    ])
    return Unit(PLANT_UNIT, deck, ("plant.raw",))


def load_values(inc_text: str) -> dict[str, float]:
    """The consumer network's element values from the load of record (`ea_load`)."""
    out: dict[str, float] = {}
    for ln in harness.logical_lines(inc_text):
        t = ln.split()
        if len(t) == 4 and t[0].lower() in ("rtop", "r3", "c3", "rbot", "r2", "c1", "c2"):
            out[t[0].lower()] = spice_num(t[3])
    return out


def gc_ideal(freq, lv: dict[str, float]) -> np.ndarray:
    """The consumer's ideal-op-amp type-III transfer (compensator.md and its DR 0008
    section 5): Gc = -Zf/Zi, Zi = Rtop || (R3 + 1/(s C3)), Zf = (R2 + 1/(s C1)) || 1/(s C2).
    Rbot sets the DC common mode only."""
    s = 2j * np.pi * np.asarray(freq, float)
    zi = 1 / (1 / lv["rtop"] + 1 / (lv["r3"] + 1 / (s * lv["c3"])))
    zf = 1 / (1 / (lv["r2"] + 1 / (s * lv["c1"])) + s * lv["c2"])
    return -zf / zi


def gvd(freq, p: dict[str, float], vramp: float | None = None) -> np.ndarray:
    """The consumer's averaged plant (compensator.md "Plant"): Gvd = Vin/Vramp * Zc/(Zc+Zs),
    Zc = ESR + s ESL + 1/(s Ceff), Zs = (Rpk + s Lpk) + [(DCR + s L) || 1/(s Cw)]."""
    s = 2j * np.pi * np.asarray(freq, float)
    zc = p["esr"] + s * p["esl"] + 1 / (s * p["ceff"])
    zs = p["rpk"] + s * p["lpk"] + 1 / (1 / (p["dcr"] + s * p["l0"] * p["lfac"]) + s * p["cw"])
    return p["vin"] / (p["vramp"] if vramp is None else vramp) * zc / (zc + zs)


def unwrap_deg(phases) -> list[float]:
    out: list[float] = []
    for ph in phases:
        out.append(float(ph) if not out else out[-1] + (float(ph) - out[-1] + 180.0) % 360.0 - 180.0)
    return out


def loop_metrics(freqs, t) -> dict:
    """Crossover, phase margin and gain margin by the consumer's definitions
    (gf180-buck design/averaged/extract.py `margins()` at the stated sha), so the
    amplifier is read with the consumer's own ruler. `t` is the negative-feedback loop
    gain: fc = highest-frequency downward 0 dB crossing (log-log interpolation); PM =
    180 + unwrapped phase at fc; GM = min over every -180 degree crossing of
    -20 log10 |T| ("none" when the phase never reaches -180 in band)."""
    f = np.asarray(freqs, float)
    mag = np.abs(t)
    ph = unwrap_deg(np.degrees(np.angle(t)))
    fc = pm = None
    n_unity = 0
    for i in range(len(f) - 1):
        m0, m1 = mag[i], mag[i + 1]
        if m0 >= 1.0 > m1:
            n_unity += 1
            w = -math.log(m0) / (math.log(m1) - math.log(m0))
            fc = float(f[i] * (f[i + 1] / f[i]) ** w)
            pm = 180.0 + ph[i] + (ph[i + 1] - ph[i]) * w
    gm = None
    n180 = 0
    for i in range(len(f) - 1):
        a, b = ph[i] + 180.0, ph[i + 1] + 180.0
        if a == 0.0 or a * b < 0.0:
            n180 += 1
            w = 0.0 if a == 0.0 else a / (a - b)
            g = -20.0 * math.log10(math.exp(math.log(mag[i]) * (1 - w) + math.log(mag[i + 1]) * w))
            gm = g if gm is None else min(gm, g)
    return {"fc_hz": fc, "pm_deg": pm, "gm_db": gm, "n_unity": n_unity, "n_180": n180}


def loop_gain(freq, gc, p: dict[str, float], vramp: float | None = None) -> np.ndarray:
    """Quantity 4: the real compensator inserted into the plant. With the consumer's
    series injection, T = -v(vo)/v(b) = -Gc * Gvd."""
    return -np.asarray(gc) * gvd(freq, p, vramp)


def meets_c4(m: dict) -> dict:
    """Which of C4's bounds a loop metric meets (an absent fc / GM meets nothing)."""
    fc_ok = m["fc_hz"] is not None and TARGET["fc_hz_min"] <= m["fc_hz"] <= TARGET["fc_hz_max"]
    return {"fc": bool(fc_ok), "pm": m["pm_deg"] is not None and m["pm_deg"] >= TARGET["pm_deg_min"],
            "gm": m["gm_db"] is not None and m["gm_db"] >= TARGET["gm_db_min"]}


def c4_str(m: dict) -> str:
    c = meets_c4(m)
    return " / ".join("meets" if c[k] else "misses" for k in ("fc", "pm", "gm"))


# --------------------------------------------------------------------------
# Quantity 1 and 3 analysis (pure)
# --------------------------------------------------------------------------

GC_SPOTS_HZ = (1e4, 2e4, 1.5e5, 1e6, 2e6, 1e7)
GC_BAND_HZ = (1e4, 1e7)


def _at(freq, y, f: float) -> float:
    return float(np.interp(math.log10(f), np.log10(freq), y))


def gc_metrics(freq, gc, ideal) -> dict:
    """Gc_real/Gc_ideal in dB and phase at the spot frequencies, and the worst departure
    inside 10 kHz - 10 MHz."""
    ratio = np.asarray(gc) / ideal
    db = 20 * np.log10(np.abs(ratio))
    ph = np.degrees(np.unwrap(np.angle(ratio)))
    spots = {f: (_at(freq, db, f), _at(freq, ph, f)) for f in GC_SPOTS_HZ}
    band = (freq >= GC_BAND_HZ[0]) & (freq <= GC_BAND_HZ[1])
    fb = freq[band]
    i, j = int(np.argmax(np.abs(db[band]))), int(np.argmax(np.abs(ph[band])))
    return {"spots": spots, "worst_db": float(db[band][i]), "worst_db_hz": float(fb[i]),
            "worst_ph": float(ph[band][j]), "worst_ph_hz": float(fb[j])}


@dataclass
class Swing:
    """The forced-VC interval around VC_bias in which both output devices are on and
    saturated with the check_dc_op margin; `note` is empty when measured."""
    lo: float
    hi: float
    n: int
    note: str = ""

    @property
    def valid(self) -> bool:
        return not self.note


def swing_from_text(text: str, vdd: float, bias: float = A.VC_BIAS_ASSUMED) -> Swing:
    """The swing of one forced-VC sweep. The axis must be the whole requested grid (0 to
    `vdd` in SWING_STEP_V steps): on a partial or gapped one the interval's ends would be
    where the data stops, not where a device leaves saturation."""
    x, ys = A.parse_wrdata(text, 1 + len(SWING_VECTORS))
    vc, v = ys[0], ys[1:]
    if len(x) < 3 or not np.all(np.isfinite(x)) or not all(np.all(np.isfinite(c)) for c in v):
        return Swing(float("nan"), float("nan"), len(x), "non-finite sweep data")
    if not np.allclose(vc, x, atol=1e-6):
        return Swing(float("nan"), float("nan"), len(x), "v(vc) does not follow the forced sweep")
    grid = SWING_STEP_V * np.arange(round(vdd / SWING_STEP_V) + 1)
    if x.shape != grid.shape or not np.allclose(x, grid, rtol=0, atol=1e-6):
        return Swing(float("nan"), float("nan"), len(x),
                     f"incomplete sweep: {len(x)} points over {x[0]:.2f}–{x[-1]:.2f} V, not the {len(grid)} of "
                     f"0–{vdd:.2f} V in {SWING_STEP_V:g} V steps")
    vds6, vdsat6, vgs6, vth6, vds7, vdsat7, vgs7, vth7 = v[0], v[1], v[2], v[3], v[5], v[6], v[7], v[8]
    good = ((np.abs(vgs6) > np.abs(vth6)) & (np.abs(vds6) >= np.abs(vdsat6) + VDS_MARGIN_V)
            & (np.abs(vgs7) > np.abs(vth7)) & (np.abs(vds7) >= np.abs(vdsat7) + VDS_MARGIN_V))
    i = int(np.argmin(np.abs(x - bias)))
    if not good[i]:
        return Swing(float("nan"), float("nan"), len(x), f"the output stage is not on and saturated at VC = {x[i]:.2f} V")
    lo = hi = i
    while lo > 0 and good[lo - 1]:
        lo -= 1
    while hi + 1 < len(x) and good[hi + 1]:
        hi += 1
    return Swing(float(x[lo]), float(x[hi]), len(x))


def window_fits(sw: Swing) -> bool:
    """Whether the consumer's whole VC window (C3, assumed) lies inside the swing."""
    return sw.valid and sw.lo <= VC_WINDOW_V[0] and sw.hi >= VC_WINDOW_V[1]


# --------------------------------------------------------------------------
# Reading the collected units back
# --------------------------------------------------------------------------


def unit_log(d: Path) -> str:
    """A unit's engine log: the merged `unit.log` of the evidence tree, or, straight
    from a klt unit directory, its raw stdout and stderr streams."""
    if (d / "unit.log").exists():
        return (d / "unit.log").read_text()
    return "\n".join((d / n).read_bytes().decode("utf-8", errors="replace") for n in ("stdout.bin", "stderr.bin") if (d / n).exists())


def ac_from_unit(d: Path, ran: bool, name: str, lfb: float, vc: float, beta, freq_beta) -> A.AcRun:
    """`run_stage_a.run_ac`'s result from a collected unit (same log and rawfile shapes)."""
    r = A.ac_op_run(unit_log(d), name, lfb, vc)
    if not ran:
        r.note = r.note or "the unit did not complete"
        return r
    if r.errors:
        return r
    if not (d / AOL_RAW).exists():
        r.note = "no result: no rawfile written"
        return r
    try:
        vec = A.read_raw(d / AOL_RAW, ("v(vc)", "v(vinp)", "v(fbn)"))
    except (OSError, ValueError) as exc:
        r.note = f"unparseable rawfile: {exc}"
        return r
    return A.ac_attach_trace(r, vec, beta, freq_beta)


def trace(d: Path, name: str, vectors: tuple[str, ...], drive: str) -> tuple[np.ndarray | None, dict, str]:
    """(frequency, vectors, note) of a collected AC rawfile; the note is empty only when the
    file parsed and its `drive` vector is a clean 1 V stimulus."""
    if not (d / name).exists():
        return None, {}, f"{name} was not written"
    try:
        vec = A.read_raw(d / name, vectors)
    except (OSError, ValueError) as exc:
        return None, {}, f"unparseable {name}: {exc}"
    if np.max(np.abs(vec[drive])) < 1 - 1e-9 or np.max(np.abs(vec[drive])) > 1 + 1e-9:
        return None, {}, f"{drive} is not the 1 V stimulus in {name}"
    return vec["frequency"].real, vec, ""


def gc_trace(d: Path, freq_aol) -> tuple[np.ndarray | None, str]:
    """Gc_real = v(vc)/v(vbuck) of a collected AC unit, checked against its Aol sweep."""
    f, vec, note = trace(d, GC_RAW, ("v(vc)", "v(vbuck)", "v(vinp)"), "v(vbuck)")
    if note:
        return None, note
    if np.max(np.abs(vec["v(vinp)"])) > 1e-9:
        return None, "vinp is not quiet in the Gc sweep"
    if freq_aol is None or f.shape != freq_aol.shape or not np.allclose(f, freq_aol, rtol=1e-9):
        return None, "the Gc sweep's frequency axis differs from the Aol sweep"
    return vec["v(vc)"] / vec["v(vbuck)"], ""


@dataclass
class Point:
    key: Key
    regions: list[A.RegionRun]
    ac: dict[tuple[float, float], A.AcRun]
    iso_problems: list[str]
    swing: Swing
    gc: dict[float, np.ndarray | None]
    gc_note: dict[float, str]
    failed_units: list[str]
    cls: dict = field(default_factory=dict)

    @property
    def nominal(self) -> A.AcRun:
        return self.ac[(A.LFB_NOMINAL, 0.0)]

    @property
    def valid(self) -> bool:
        return self.cls["kind"] == "valid"


def analyse_point(k: Key, ev: Path, ran: dict[str, bool], freq_b, beta) -> Point:
    """One point from its collected units, classified exactly as Stage A (`classify_runs`)."""
    stem = point_stem(k)

    def d(sfx: str) -> Path:
        return ev / "units" / f"{stem}_{sfx}"

    failed = [s for _, s in REGION_UNITS if not ran.get(d(s).name, False)]
    failed += [s for s in (SWING_UNIT, *(s for _, _, s in AC_UNITS)) if not ran.get(d(s).name, False)]
    regions = []
    for off, sfx in REGION_UNITS:
        vc = A.VC_BIAS_ASSUMED + off
        if sfx not in failed:
            regions.append(A.region_from_log(unit_log(d(sfx)), vc))
        else:  # a log it left behind stays in the evidence but is no verdict, however complete it reads
            errs = A.log_errors(unit_log(d(sfx)))
            regions.append(A.RegionRun(vc, False, errs, {}, {}, False, False,
                                       [f"region unit {d(sfx).name} did not complete", *errs[:2]]))
    ac = {}
    for lfb, off, sfx in AC_UNITS:
        ac[(lfb, off)] = ac_from_unit(d(sfx), ran.get(d(sfx).name, False), d(sfx).name, lfb, A.VC_BIAS_ASSUMED + off, beta, freq_b)
    iso_problems = A.isolation_verdict({lfb: ac[(lfb, 0.0)].result for lfb in (A.LFB_NOMINAL, *A.LFB_ISOLATION, A.LFB_INADEQUATE)})
    cls = A.classify_runs(regions, ac[(A.LFB_NOMINAL, 0.0)], [ac[(A.LFB_NOMINAL, o)] for o in A.VC_OFFSETS[1:]], iso_problems, [])
    sw = Swing(float("nan"), float("nan"), 0, "the swing unit did not produce a sweep")
    if ran.get(d(SWING_UNIT).name, False) and (d(SWING_UNIT) / SWING_DAT).exists():
        try:
            sw = swing_from_text((d(SWING_UNIT) / SWING_DAT).read_text(), k[2])
        except ValueError as exc:
            sw = Swing(float("nan"), float("nan"), 0, f"unparseable sweep: {exc}")
    if not sw.valid:
        cls["faults"].append(f"swing into the load: {sw.note}")
    gc, gc_note = {}, {}
    for off, sfx in VC_RUNS:
        r = ac[(A.LFB_NOMINAL, off)]
        gc[off], gc_note[off] = (None, r.note) if not r.ok_run else gc_trace(d(sfx), r.freq)
        if r.ok_run and gc[off] is None:
            cls["faults"].append(f"Gc sweep at VC_bias {off:+.2f} V: {gc_note[off]}")
    if cls["kind"] == "valid" and cls["faults"]:
        cls["kind"] = "bench-fault"
    return Point(k, regions, ac, iso_problems, sw, gc, gc_note, failed, cls)


def read_passive(ev: Path, ran: dict[str, bool]) -> dict:
    """beta(f) and gamma(f) of the passive network; -gamma/beta must equal Gc_ideal."""
    out = {"freq": None, "beta": None, "gc_ideal_passive": None, "note": ""}
    d = ev / "units" / PASSIVE_UNIT
    if not ran.get(PASSIVE_UNIT, False):
        return {**out, "note": "the passive unit did not complete"}
    fb, vb, note = trace(d, "beta.raw", ("v(vc)", "v(fbn)"), "v(vc)")
    if note:
        return {**out, "note": note}
    fg, vg, note = trace(d, "gamma.raw", ("v(vbuck)", "v(fbn)"), "v(vbuck)")
    if note:
        return {**out, "note": note}
    if fb.shape != fg.shape or not np.allclose(fb, fg, rtol=1e-9):
        return {**out, "note": "the two passive sweeps are on different frequency axes"}
    beta, gamma = vb["v(fbn)"] / vb["v(vc)"], vg["v(fbn)"] / vg["v(vbuck)"]
    return {"freq": fb, "beta": beta, "gc_ideal_passive": -gamma / beta, "note": ""}


def read_plant(ev: Path, ran: dict[str, bool]) -> tuple[np.ndarray | None, np.ndarray | None, str]:
    """The consumer's plant as simulated (PDK-free): Gvd = v(vo)/v(vc)."""
    d = ev / "units" / PLANT_UNIT
    if not ran.get(PLANT_UNIT, False):
        return None, None, "the plant unit did not complete"
    f, vec, note = trace(d, "plant.raw", ("v(vo)", "v(vc)"), "v(vc)")
    if note:
        return None, None, note
    return f, vec["v(vo)"] / vec["v(vc)"], ""


@dataclass
class Run:
    points: list[Point]
    passive: dict
    plant: tuple[np.ndarray, np.ndarray] | None
    plant_note: str
    lv: dict[str, float]
    p: dict[str, float]
    freq: np.ndarray | None
    beta: np.ndarray | None


def analyse(ev: Path, report: dict) -> Run:
    ran = unit_ran(report)
    passive = read_passive(ev, ran)
    points = [analyse_point(k, ev, ran, passive["freq"], passive["beta"]) for k in expected_keys()]
    fp, g, plant_note = read_plant(ev, ran)
    lv = load_values(A.CFG["load"].read_text())
    return Run(points, passive, None if g is None else (fp, g), plant_note, lv, parse_params(consumer_plant_text()),
               passive["freq"], passive["beta"])


def point_loop(pt: Point, run: Run) -> dict:
    """Quantity 4 of one point at its three VC levels with the consumer's published
    plant, and at VC_bias with the ramp its oscillator shows."""
    out = {"pub": {}, "ramp": None}
    if run.freq is None or pt.gc[0.0] is None:
        return out
    for off, _ in VC_RUNS:
        if pt.gc[off] is not None:
            out["pub"][off] = loop_metrics(run.freq, loop_gain(run.freq, pt.gc[off], run.p))
    out["ramp"] = loop_metrics(run.freq, loop_gain(run.freq, pt.gc[0.0], run.p, RAMP_SIMULATED_VPP))
    return out


def loop_summary(run: Run, loops: dict[Key, dict]) -> dict:
    """Worst of the valid points for each loop figure, and how many valid points meet C4."""
    valid = [p for p in run.points if p.valid and p.key in loops and loops[p.key]["pub"].get(0.0)]
    out = {"n_valid": len(valid), "fc_min": None, "fc_max": None, "pm_min": None, "gm_min": None,
           "ramp": {"fc_min": None, "fc_max": None, "pm_min": None, "gm_min": None},
           "c4": {"fc": 0, "pm": 0, "gm": 0, "all": 0}, "c4_ramp": {"fc": 0, "pm": 0, "gm": 0, "all": 0}}
    for scope in ("pub", "ramp"):
        for p in valid:
            m = loops[p.key]["pub"][0.0] if scope == "pub" else loops[p.key]["ramp"]
            tgt = out if scope == "pub" else out["ramp"]
            for name, val, better in (("fc", m["fc_hz"], min), ("fc", m["fc_hz"], max), ("pm", m["pm_deg"], min), ("gm", m["gm_db"], min)):
                if val is None:
                    continue
                key_ = f"{name}_{'max' if better is max else 'min'}"
                if tgt[key_] is None or better(val, tgt[key_][0]) == val:
                    tgt[key_] = (val, fmt_key(p.key))
            c = meets_c4(m)
            acc = out["c4"] if scope == "pub" else out["c4_ramp"]
            for k in ("fc", "pm", "gm"):
                acc[k] += c[k]
            acc["all"] += all(c.values())
    return out


# --------------------------------------------------------------------------
# Request execution
# --------------------------------------------------------------------------


def write_plan(work: Path, units: list[Unit], pdk: Pdk, args) -> dict:
    """Stage every deck beside the request (klt resolves a deck's relative includes
    against the request's directory); returns the request."""
    A.stage(work, pdk)
    for u in units:
        (work / f"{u.id}.cir").write_text(u.deck)
    return build_request(units, pdk.variant, args)


def dry_run(work: Path, req: dict, args) -> dict:
    req_path = work / "stage-b.request.json"
    req_path.write_text(json.dumps(req, indent=1))
    proc = subprocess.run(["klt", "sim", str(req_path), "--backend", args.backend, "--dry-run", "--format", "json"],
                          capture_output=True, text=True, check=False)
    try:
        rep = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise KltError(f"klt sim --dry-run produced no JSON (exit {proc.returncode}): {proc.stderr[-800:]}") from exc
    if proc.returncode != 0 or rep.get("status") != "valid":
        raise KltError(f"klt sim --dry-run refused the request (exit {proc.returncode}): {json.dumps(rep)[:800]}")
    return rep


def submit(req: dict, work: Path, outdir: Path, args, env: dict | None = None) -> dict:
    """`harness.run_klt` on the batch backend, re-submitting (at most
    `--batch-submit-retries` times, never over MAX_RESUBMITS: DR-0008 section 4 "Execution") only
    when the fleet refused the launch for capacity, so nothing ran. Any other failure, or
    exhausting the retries, is reported; the backend is never changed."""
    for attempt in range(args.batch_submit_retries + 1):
        try:
            return run_klt(req, outdir, args.backend, work, env=env)
        except KltError as exc:
            if attempt < args.batch_submit_retries and any(t in str(exc) for t in harness._TRANSIENT_SUBMIT):
                print(f"  batch submit refused ({attempt + 1}/{args.batch_submit_retries + 1}); retrying in "
                      f"{args.batch_retry_wait_s:g} s: {str(exc)[-160:]}", flush=True)
                time.sleep(args.batch_retry_wait_s)
                continue
            raise
    raise AssertionError("unreachable")


def reuse_collected(collected: Path, work: Path, req: dict, units: list[Unit]) -> tuple[dict, dict]:
    """`--collected`: the report of a run this driver already collected, after checking it
    against the plan re-rendered into `work`: the request it was submitted with is this
    one, and every collected deck and its staged includes match byte for byte.
    Returns the report and what the directory's own file times say about the run."""
    out = collected / "out"
    req_path, report_path = collected / "out.request.json", out / "report.json"
    if not req_path.exists() or not report_path.exists() or not out.is_dir():
        raise KltError(f"{collected} is not a kept work directory of this driver (no out.request.json, out/report.json)")
    if json.loads(req_path.read_text()) != req:
        raise KltError("the collected run was requested differently from the plan this driver renders now")
    report = json.loads(report_path.read_text())
    if report.get("mode") != "decks" or report.get("unit_count") != len(units):
        raise KltError("the collected report is not the deck-list report of this plan")

    def check_input(path: Path, expected: bytes) -> None:
        if not path.is_file() or path.read_bytes() != expected:
            raise KltError(f"collected input {path.relative_to(collected)} is missing or differs from the rendered plan")

    # deck_sha256 covers the .include directives, not the files beside the
    # request or the copies klt placed beside each deck on the worker.
    includes = {name: (work / name).read_bytes()
                for name in (DUT_INCLUDE_NAME, "consumer_load.inc", "design.ngspice")}
    for name, data in includes.items():
        check_input(collected / name, data)
    for u in units:
        directory = out / u.id
        check_input(directory / f"{u.id}.cir", u.deck.encode())
        for name in re.findall(r"^\s*\.include\s+['\"]?([^'\"\s]+)", u.deck, re.I | re.M):
            if name not in includes:
                raise KltError(f"unexpected include {name} in {u.id}")
            check_input(directory / name, includes[name])
    report.setdefault("_exit_code", 0)
    t_req = datetime.fromtimestamp(req_path.stat().st_mtime, tz=timezone.utc)
    t_rep = datetime.fromtimestamp(report_path.stat().st_mtime, tz=timezone.utc)
    return report, {"requested_at": t_req, "collected_at": t_rep, "wall_s": (t_rep - t_req).total_seconds()}


def collect_evidence(outdir: Path, units: list[Unit], ev: Path) -> int:
    """Copy what each unit produced (its log and declared outputs) into the run's
    evidence tree; nothing else from the unit directory is kept. Returns the unit count."""
    n = 0
    for u in units:
        src = outdir / u.id
        if not src.is_dir():
            continue
        n += 1
        dst = ev / "units" / u.id
        dst.mkdir(parents=True)
        if any((src / name).exists() for name in ("stdout.bin", "stderr.bin")):
            (dst / "unit.log").write_text(unit_log(src))
        for name in u.outputs:
            if (src / name).exists():
                shutil.copyfile(src / name, dst / name)
    return n


def unit_ran(report: dict) -> dict[str, bool]:
    """unit id -> exited 0 within its timeout, with every declared output present."""
    return {u["id"]: u.get("status") == "pass" and not u.get("missing_outputs") for u in report.get("units", [])}


def sanitise_report(report: dict, *dirs: Path) -> dict:
    """The klt report without the client's `_` keys, any host path of this run, or the
    engine binaries' absolute paths (their basenames stay)."""
    text = json.dumps({k: v for k, v in report.items() if not k.startswith("_")})
    for p in {str(d) for w in dirs for d in (w, w.resolve())}:
        text = text.replace(json.dumps(p)[1:-1], "<work>")
    rep = json.loads(text)

    def base(node) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("ngspice_binary", "client_ngspice_binary") and isinstance(v, str):
                    node[k] = os.path.basename(v)
                else:
                    base(v)
        elif isinstance(node, list):
            for v in node:
                base(v)

    base(rep)
    return rep


# --------------------------------------------------------------------------
# Pre-submit estimate (DR-0008 section 4 "Cost") and the stop rules
# --------------------------------------------------------------------------


def _iso(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


WORKERS_ASSUMED = 2  # a deck list runs on the worker's own pool, not the corner runner's: assume a quarter of its cores


def estimate(n_units: int, precedent: dict | None = None) -> dict:
    """Wall-time estimate made at execution from the existing 45-point `.ac` bench's
    committed klt report: per-unit runtime (its corners' mean, x1.5 because a Stage B
    unit runs an operating point and two AC sweeps), on WORKERS_ASSUMED workers of the
    same instance, plus its launch and collection overheads. The Spot price is not
    recorded in this repo, so the estimate is in instance-seconds."""
    d = precedent or json.loads(PRECEDENT.read_text())
    rem = d["environment"]["remote"]
    rt = [c["runtime_s"] for c in d["corners"] if c.get("runtime_s") is not None]
    unit_s = 1.5 * float(np.mean(rt))
    launch_s = (_iso(rem["client_launched_at"]) - _iso(rem["client_submitted_at"])).total_seconds()
    collect_s = (_iso(rem["client_collected_at"]) - _iso(rem["client_status_terminal_at"])).total_seconds()
    return {"precedent": PRECEDENT.relative_to(REPO_ROOT).as_posix(), "precedent_units": len(rt),
            "precedent_unit_mean_s": float(np.mean(rt)), "precedent_elapsed_s": rem["elapsed_seconds"],
            "precedent_cores": int(rem["physical_cores"]), "unit_s": unit_s, "units": n_units, "workers": WORKERS_ASSUMED,
            "launch_s": launch_s, "collect_s": collect_s,
            "estimate_s": launch_s + n_units * unit_s / WORKERS_ASSUMED + collect_s,
            "instance_type": rem["instance_type"], "spot": rem["spot"]}


def stop_rules(run: Run, report: dict, est: dict, wall: float | None, checks: list[tuple[str, bool, str]]) -> list[str]:
    """DR-0008 section 4 "Stop rules", evaluated after collection: an invalid point, a
    failed integrity check, wall time over twice the estimate, a refused runner gate."""
    hits = []
    bad = [p for p in run.points if not p.valid]
    if bad:
        kinds: dict[str, int] = {}
        for p in bad:
            kinds[p.cls["kind"]] = kinds.get(p.cls["kind"], 0) + 1
        hits.append(f"{len(bad)} of {len(run.points)} points invalid ("
                    + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())) + "): "
                    + "; ".join(f"{fmt_key(p.key)} {p.cls['kind']}" for p in bad))
    failed = [c for c in checks if not c[1]]
    if failed:
        hits.append("integrity check failed: " + "; ".join(f"{name}: {why}" for name, _ok, why in failed))
    if wall is not None and wall > 2 * est["estimate_s"]:
        hits.append(f"wall time {wall:.0f} s exceeds 2 x the {est['estimate_s']:.0f} s estimate")
    rem = harness.remote_of(report)
    if rem and rem.get("runner_compatibility") not in (None, "match"):
        hits.append(f"the fleet runner gate did not pass (runner_compatibility {rem.get('runner_compatibility')})")
    return hits


def route(hits: list[str], run: Run) -> list[str]:
    """DR-0008 section 5, mechanically, from the stop-rule outcome."""
    if not hits:
        return ["No stop rule was hit: every point valid, every integrity check passed. Section 5 item 5: no row "
                "is opened by this record. The later record (section 7) derives the load-specific row mechanically "
                "from these tables (the amplifier-side quantity C4 needs, at the worst of the 45 points, with its "
                "margin policy stated there): item 2 if the loop's need is met as is, item 3 (the re-size and the "
                "ratified rows it re-opens) if it is not. The consumer's verdict is that record's to state; this "
                "one only reports."]
    out = ["Stage B stop rule (section 4): the run is stopped and reported here, every point kept and counted. "
           "No row is opened and the consumer's verdict stays `unknown` (section 5 item 5)."]
    findings = [p for p in run.points if p.cls["kind"] == "finding"]
    if findings:
        out.append("Section 5 item 3 (finding: invalid operating region at VCM = 1.5 V) at "
                   + "; ".join(f"{fmt_key(p.key)} ({'; '.join(p.regions[0].reasons)})" for p in findings)
                   + ". The later record names the re-size and which ratified rows it re-opens; a consumer-side "
                   "common-mode change is equally valid and is the consumer's decision (item 4). Nothing edits the table.")
    faults = [p for p in run.points if p.cls["kind"] == "bench-fault"]
    if faults:
        out.append("Bench fault, not a finding (section 4), at " + ", ".join(fmt_key(p.key) for p in faults)
                   + ": fix the bench and re-run under the same approval; nothing is routed into section 5.")
    out.extend(h for h in hits if h.startswith(("integrity", "wall time", "the fleet runner")))
    return out


# --------------------------------------------------------------------------
# Integrity checks (the section 4 "integrity check" stop rule)
# --------------------------------------------------------------------------

def sources_stamp(path: Path) -> str:
    """The `sources-sha256` digest of a PDK `SOURCES` file by klt's own scheme (CRLF to
    LF, stripped, each line right-stripped before hashing), so a trailing-newline
    difference between two installs is not read as a revision difference."""
    text = path.read_bytes().decode("utf-8", "replace")
    return hashlib.sha256("\n".join(ln.rstrip() for ln in text.replace("\r\n", "\n").strip().split("\n")).encode()).hexdigest()


TOL_STAGE_A_TRACE = 1e-4  # |dAol/Aol| over the whole sweep, fleet nominal vs the retained Stage A trace
TOL_PASSIVE_IDEAL = 1e-6  # |(-gamma/beta) / Gc_ideal - 1|
TOL_PLANT = 1e-4  # |Gvd_simulated / Gvd_analytic - 1|


def integrity(run: Run, report: dict, units: list[Unit], pdk: Pdk, *, local: bool = False) -> list[tuple[str, bool, str]]:
    """Every integrity check as (name, passed, detail). Only `--smoke` passes `local`: a full
    result must name the batch job it came from, or the worker checks would be skipped."""
    checks: list[tuple[str, bool, str]] = []
    got = {u["id"]: u.get("deck_sha256") for u in report.get("units", [])}
    bad = [u.id for u in units if got.get(u.id) != hashlib.sha256(u.deck.encode()).hexdigest()]
    checks.append(("deck identity", not bad, "every unit ran the rendered deck bytes (deck_sha256)"
                   if not bad else f"{len(bad)} units ran other bytes, e.g. {bad[:3]}"))
    ids = {u["id"] for u in report.get("units", [])}
    want = {u.id for u in units}
    incomplete = sorted(uid for uid, ok in unit_ran(report).items() if not ok)
    checks.append(("unit accounting", ids == want and not incomplete,
                   f"missing {sorted(want - ids)[:3]}, unexpected {sorted(ids - want)[:3]}" if ids != want else
                   f"{len(incomplete)} of {len(want)} units did not complete, e.g. {incomplete[:3]}" if incomplete else
                   f"{len(want)} units requested, {len(ids)} reported, every one completed"))
    rem = harness.remote_of(report)
    if local:
        checks.append(("worker PDK stamp", True, "n/a: the local smoke test"))
    elif report.get("backend") != "batch" or not rem.get("job_id"):
        checks.append(("batch provenance", False, f"the report names no batch job (backend {report.get('backend')}, job id "
                       f"{rem.get('job_id')}), so the worker's PDK and runner are unverified"))
    else:
        wk = rem.get("worker_environment") or {}
        wp = wk.get("pdk") or {}
        stamp, token = wp.get("stamp_sha256"), re.search(r"open_pdks\s+(\S+)", wp.get("stamp_text") or "")
        want_stamp, compared = sources_stamp(pdk.path / "SOURCES"), (wk.get("pdk_stamp_comparison") or {}).get("status")
        ok = (stamp == want_stamp and token is not None and token.group(1) == harness.PINNED_PDK_REV
              and compared in (None, "match"))
        checks.append(("worker PDK stamp", ok,
                       f"the worker's SOURCES stamp `{str(stamp)[:12]}` equals the client's pinned tree's, token "
                       f"`{harness.PINNED_PDK_REV[:9]}` (klt's comparison: {compared})"
                       if ok else f"worker SOURCES stamp {stamp} / token {token and token.group(1)} vs the pinned tree's "
                       f"{want_stamp} / {harness.PINNED_PDK_REV} (klt's comparison: {compared})"))
        checks.append(("runner gate", rem.get("runner_compatibility") == "match",
                       f"runner {rem.get('runner_klt_version')} vs client {rem.get('client_klt_version')}: "
                       f"{rem.get('runner_compatibility')}"))
    nom = next((p for p in run.points if p.key == NOMINAL), None)
    ref = HERE / "corners" / STAGE_A_RECORD / "ac_nominal.dat"
    if nom is None or not nom.nominal.ok_run or not ref.exists():
        checks.append(("Stage A nominal trace", False, "the nominal Aol trace or the Stage A record is missing"))
    else:
        d = np.loadtxt(ref)
        rel = float(np.max(np.abs(nom.nominal.aol / (d[:, 1] + 1j * d[:, 2]) - 1)))
        checks.append(("Stage A nominal trace", rel <= TOL_STAGE_A_TRACE,
                       f"fleet nominal Aol vs the retained Stage A trace {STAGE_A_RECORD}: max |dAol/Aol| = {rel:.1e} (tolerance {TOL_STAGE_A_TRACE:g})"
                       if rel <= TOL_STAGE_A_TRACE else f"fleet nominal Aol departs from the Stage A trace by {rel:.1e}"))
    if run.freq is None or run.passive["gc_ideal_passive"] is None:
        checks.append(("passive Gc_ideal", False, run.passive["note"]))
    else:
        err = float(np.max(np.abs(run.passive["gc_ideal_passive"] / gc_ideal(run.freq, run.lv) - 1)))
        checks.append(("passive Gc_ideal", err <= TOL_PASSIVE_IDEAL,
                       f"-gamma/beta of the passive run vs the analytic -Zf/Zi: max relative error {err:.1e}"
                       if err <= TOL_PASSIVE_IDEAL else f"the passive run departs from -Zf/Zi by {err:.1e}"))
    if run.plant is None:
        checks.append(("plant model", False, run.plant_note))
        checks.append(("consumer's published loop", False, "no simulated plant"))
    else:
        fp, gs = run.plant
        err = float(np.max(np.abs(gs / gvd(fp, run.p) - 1)))
        checks.append(("plant model", err <= TOL_PLANT,
                       f"the consumer's plant simulated vs its closed form: max relative error {err:.1e}"
                       if err <= TOL_PLANT else f"the simulated plant departs from the closed form by {err:.1e}"))
        m = loop_metrics(fp, -gc_ideal(fp, run.lv) * gs)
        ok = (m["fc_hz"] is not None and abs(m["fc_hz"] / 1e3 / CONSUMER_NOMINAL["fc_khz"] - 1) <= TOL_VS_CONSUMER["fc_rel"]
              and abs(m["pm_deg"] - CONSUMER_NOMINAL["pm_deg"]) <= TOL_VS_CONSUMER["pm_deg"]
              and m["gm_db"] is not None and abs(m["gm_db"] - CONSUMER_NOMINAL["gm_db"]) <= TOL_VS_CONSUMER["gm_db"])
        checks.append(("consumer's published loop", ok,
                       f"ideal op-amp in the plant: fc {m['fc_hz'] / 1e3 if m['fc_hz'] else float('nan'):.3f} kHz, PM "
                       f"{m['pm_deg']:.2f} deg, GM {m['gm_db'] if m['gm_db'] is not None else float('nan'):.2f} dB vs the "
                       f"consumer's record {CONSUMER_NOMINAL['fc_khz']} kHz / {CONSUMER_NOMINAL['pm_deg']} deg / "
                       f"{CONSUMER_NOMINAL['gm_db']} dB" if ok else
                       f"the insertion chain does not reproduce the consumer's published nominal point: {m}"))
    return checks


# --------------------------------------------------------------------------
# Record, snapshot, plots
# --------------------------------------------------------------------------


def n(x, fmt: str = ".2f") -> str:
    """`format(x, fmt)`, or an em dash for an absent or non-finite value."""
    return "—" if x is None or not math.isfinite(x) else format(x, fmt)


def extreme(e: tuple[float, str] | None, fmt: str, unit: str, *, where: bool = True) -> str:
    """A `loop_summary` extremum, with the point it occurs at; "unavailable" when no valid
    point has the figure (a loop that never reaches -180 degrees has no gain margin)."""
    if e is None:
        return "unavailable"
    return f"{e[0]:{fmt}}{unit}" + (f" ({e[1]})" if where else "")


def fc_range(s: dict) -> str:
    """The crossover range of a `loop_summary` scope, or "unavailable"."""
    return f"{s['fc_min'][0] / 1e3:.3g}–{s['fc_max'][0] / 1e3:.3g} kHz" if s["fc_min"] else "unavailable"


def khz(x) -> str:
    """A frequency in Stage A's spelling, or "none"."""
    return "none" if x is None or not math.isfinite(x) else A.fmt_hz(x)


@dataclass(frozen=True)
class Replay:
    source: str
    pdk_line: str
    manifest: str
    objects: int


def build_record(*, record: str, stamp: datetime, sha: str, pdk: Pdk, units: list[Unit], report: dict, backend: str,
                 run: Run, est: dict, wall: float | None, checks: list[tuple[str, bool, str]], hits: list[str],
                 argv: list[str], n_collected: int, provenance: dict | None = None, replay: Replay | None = None) -> str:
    L: list[str] = []
    a = L.append
    rem = harness.remote_of(report)
    freq, lv, p = run.freq, run.lv, run.p
    ideal = gc_ideal(freq, lv) if freq is not None else None
    loops = {pt.key: point_loop(pt, run) for pt in run.points}
    summ = loop_summary(run, loops) if freq is not None else None
    valid = [pt for pt in run.points if pt.valid]
    statuses: dict[str, int] = {}
    for u in report.get("units", []):
        statuses[u.get("status", "?")] = statuses.get(u.get("status", "?"), 0) + 1
    wk = ((rem.get("worker_environment") or {}) if rem else {})
    a(f"# Stage B record `{record}`: this op-amp into gf180-buck's compensation load, 45-point PVT")
    a("")
    a(f"- **Date**: {stamp:%Y-%m-%d %H:%M:%S} UTC")
    a("- **Issue / decision record**: #295; `spec/decision-records/0008-buck-compensation-load-gbw-pm-row.md` §4 Stage B")
    if replay:
        a(f"- **Supersedes** [`{replay.source}`]({replay.source}.md). Analysis commit `{sha}` regenerated all tables "
          "from the original job. No new simulation ran. The original record documents the submission and collection.")
        a(f"- **Original inputs** in [the verified snapshot](../netlist-snapshots/{replay.source}.spice) "
          "include the request, benches, DUT and nominal decks.")
    else:
        a(f"- **Repo commit**: `{sha}` (working tree at run time; `netlist-snapshots/{record}.spice` holds the request, "
          "the benches and the rendered decks)")
    a("- **Approval** (DR-0008 §4 \"Approval gate\"): operator ruling of 2026-12-20 on #295 (attended `/fleet:decide` "
      "round `20261220-r46`, `r46-m16`): *Stage B, the 45-point PVT batch under DR-0008 §4, is approved at its "
      "pre-submit estimate.* Its three citations: DR-0008's PR #307; the C1–C4 status (all `assumed`, below); the "
      "pre-submit estimate (below).")
    a(f"- **Grid**: {len(run.points)} points: {', '.join(CORNERS)} × {'/'.join(f'{t:g}' for t in TEMPS_C)} °C × "
      f"{'/'.join(f'{v:g}' for v in SUPPLIES_V)} V, typical passives (`{'`, `'.join(PASSIVE_SECTIONS)}`); ibias 10 µA ideal; "
      f"VREF = FBN = {A.CFG['vcm']:g} V, Rbot = {A.CFG['rbot']}, VC_bias = {A.VC_BIAS_ASSUMED:.2f} V (assumed) and ±0.15 V")
    a(f"- **Execution**: ONE `klt sim` deck-list request ({len(units)} units: 10 per point + the passive 1/β run + the "
      f"consumer's plant), backend `{backend}`, `batch.capacity_wait_s` = {CAPACITY_WAIT_S:g} s; collected {n_collected} unit trees; unit statuses "
      + ", ".join(f"{k} {v}" for k, v in sorted(statuses.items()))
      + (f"; job id `{rem.get('job_id')}`, {'Spot ' if rem.get('spot') else 'on-demand '}{rem.get('instance_type')}, "
         f"runner klt `{rem.get('runner_klt_version')}` vs client `{rem.get('client_klt_version')}` "
         f"(compatibility `{rem.get('runner_compatibility')}`), job elapsed {rem.get('elapsed_seconds')} s on "
         f"{rem.get('physical_cores')} cores with a pool of {(report.get('environment') or {}).get('max_workers', '?')}"
         if rem else "; no batch job named in the report"))
    banner = ((wk.get("simulator") or {}).get("version_banner") or "").splitlines()
    if replay:
        a(replay.pdk_line)
    else:
        a(f"- **PDK**: {pdk.variant} (open_pdks {pdk.version} via {pdk.source} on the client; the worker's own tree through "
          f"`$PDK_ROOT`, its SOURCES stamp checked below); **ngspice**: client {ngspice_version()}; worker engine version "
          f"`{(report.get('environment') or {}).get('engine_version', '?')}`"
          + (f", banner \"{banner[1].lstrip('* ').strip()}\"" if len(banner) > 1 else ""))
    a(f"- **Consumer load of record**: {A.CFG['load_note']}")
    a(f"- **Consumer plant of record**: `{CONSUMER_REPO}` `{CONSUMER_PLANT_REL}` at `{CONSUMER_SHA}` (sha256 "
      f"`{CONSUMER_PLANT_SHA256[:16]}…`, the consumer's own `deck_sha256` in `{CONSUMER_RECORD_REL}`), verbatim in "
      f"`testbench/consumer_buck_avg.spice`; its P-T nominal point (Vin {p.get('vin'):g} V, L {p.get('l0') * 1e6:g} µH, "
      f"Ceff {p.get('ceff') * 1e6:g} µF, ESR {p.get('esr') * 1e3:g} mΩ, {p.get('iload'):g} A), Vramp = {p.get('vramp'):g} V p-p (design-to)")
    a(f"- **Command**: `python3 sim/buck-load-gbw-pm/run_stage_b.py {' '.join(argv)}`".rstrip())
    if provenance:
        a(f"- **Written from a collected run** (`--collected`): the job above was requested at "
          f"{provenance['requested_at']:%Y-%m-%d %H:%M:%S} UTC and its report collected at "
          f"{provenance['collected_at']:%Y-%m-%d %H:%M:%S} UTC (the two file times of the kept directory). This record "
          "re-reads the report and unit trees after checking the request, decks and staged includes against the "
          f"rendered plan. No new simulation ran. Why: {provenance['note']}")
    a("")
    a("> Every number below is a **simulated output, pre-layout, ideal consumer passives**. It sets **no GBW/PM row**, "
      "relaxes nothing, and the ratified 10 MHz / 2 pF row is untouched. Nothing here is measured hardware.")
    a("")
    a("## Verdict of this run")
    a("")
    kinds: dict[str, int] = {}
    for pt in run.points:
        kinds[pt.cls["kind"]] = kinds.get(pt.cls["kind"], 0) + 1
    a(f"**{len(valid)} of {len(run.points)} points valid** ("
      + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) + "); "
      + ("no stop rule was hit." if not hits else "STOP RULE (DR-0008 §4): " + "; ".join(hits)))
    a("")
    a("**Routing (DR-0008 §5, mechanical):**")
    a("")
    for r in route(hits, run):
        a(f"- {r}")
    a("")
    a("## C1–C4 status (DR-0008 §3)")
    a("")
    a("| # | Item | Status in this record |")
    a("|---|---|---|")
    a(f"| C1 | EA supply is the 3.3 V control rail with the ±10 % band | assumed: the band is this run's supply axis "
      f"({'/'.join(f'{v:g}' for v in SUPPLIES_V)} V) |")
    a(f"| C2 | EA reference/feedback node at the stated common mode in every mode incl. start-up | assumed: VREF = FBN = "
      f"{A.CFG['vcm']:g} V at every point ({A.CFG['c2_src']}); the start-up sweep is Stage A's DC-only answer (record "
      f"`{STAGE_A_RECORD}`) |")
    a(f"| C3 | PWM-comparator input capacitance on VC and the VC swing/bias needed | assumed: VC_bias = {A.VC_BIAS_ASSUMED:.2f} V "
      f"(±0.15 V); comparator input approximated by the consumer's XCPM1 gate; the VC window {VC_WINDOW_V[0]:g}–{VC_WINDOW_V[1]:g} V "
      "from the 0.613 V p-p simulated ramp |")
    a(f"| C4 | R13 PM ≥ {TARGET['pm_deg_min']:g}°, GM ≥ {TARGET['gm_db_min']:g} dB, fc {TARGET['fc_hz_min'] / 1e3:g}–"
      f"{TARGET['fc_hz_max'] / 1e3:g} kHz as the grading criteria | assumed: quantity 4 is REPORTED against them (a "
      "comparison, not a verdict); no row is derived here |")
    a("")
    a("## Pre-submit estimate and the wall time observed (DR-0008 §4 \"Cost\")")
    a("")
    timing = (f"reported by `{replay.source}`" if replay else
              "file times of the kept directory" if provenance else "measured by the driver")
    a(f"Made at execution from the existing 45-point `.ac` bench's committed klt report `{est['precedent']}`: "
      f"{est['precedent_units']} units, mean {est['precedent_unit_mean_s']:.2f} s per unit, job elapsed "
      f"{est['precedent_elapsed_s']} s on {est['precedent_cores']} physical cores. Estimate = launch overhead {est['launch_s']:.0f} s + "
      f"{est['units']} units × {est['unit_s']:.2f} s (the precedent's mean × 1.5: a Stage B unit runs an operating point "
      f"and two AC sweeps) ÷ {est['workers']} workers (a deck list runs on the worker's own pool, assumed a quarter of the "
      f"cores) + collection {est['collect_s']:.0f} s = **{est['estimate_s']:.0f} s**. "
      f"Observed: " + (f"{wall:.0f} s from request to collection ({timing})" if wall is not None else "n/a")
      + (f", job elapsed {rem.get('elapsed_seconds')} s on {rem.get('instance_type')}" if rem else "")
      + ". The estimate uses the precedent's instance type "
      f"({est['instance_type']}). The Spot price is not recorded in this repo.")
    a("")
    a("## Method (Stage A, unchanged, at every point)")
    a("")
    a("Each point runs ten units, every one a Stage A deck from `run_stage_a.py` with only the corner's `.lib` sections, "
      "`.temp` and supply changed: the closure-independent region check at VC_bias − 0.15 / VC_bias / + 0.15 V; the "
      "DC-closed / AC-open small-signal bench (`Lfb` + `Vset` servo) at VC_bias with Lfb ∈ {1e8, 1e9, 1e10} H and the "
      "deliberately inadequate 1e4 H, and at VC_bias ± 0.15 V with Lfb = 1e9 H; and one sweep of the forced EA output "
      "into the load. The analysis is Stage A's own (`region_from_log`, `small_signal`, `isolation_verdict`, "
      "`classify_runs`): a point is a **finding** only when its region check shows XM1/XM2/XM5 off or out of saturation, "
      "a **bench fault** when the servo, plateau or isolation study fails or a unit did not run, else **valid**. Each AC "
      "unit takes a second sweep with the 1 V stimulus moved from `vinp` to `vbuck`: Gc_real(f) = v(vc)/v(vbuck) is the "
      "consumer's compensator with the real amplifier in it. 1/β(f) and γ(f) come from the passive network alone "
      "(Gc_ideal = −γ/β = −Zf/Zi), and the consumer's averaged plant is simulated from its own file, PDK-free.")
    a("")
    a("## 1. Point validity")
    a("")
    a("| point | kind | XM1/XM2/XM5 | tail (µA) | servo: fbn / vc (V) | plateau | isolation | fault or finding |")
    a("|---|---|---|---|---|---|---|---|")
    for pt in run.points:
        r0, nom = pt.regions[0], pt.nominal
        pair = ("sat" if r0.valid else ("—" if not r0.measured else "NOT VALID")) if r0.measured else "no verdict"
        tail = n(r0.ops["xm5"].id_a * 1e6, ".2f") if "xm5" in r0.ops else "—"
        servo = (f"{n(nom.nodes.get('v(fbn)'), '.4f')} / {n(nom.nodes.get('v(vc)'), '.4f')}" if nom.ok_run
                 else ("not converged" if nom.errors else nom.note or "no result"))
        pl = ("pass" if nom.result["plateau"]["ok"] else "REJECTED") if nom.result else "—"
        a(f"| {fmt_key(pt.key)} | {pt.cls['kind']} | {pair} | {tail} | {servo} | {pl} | "
          f"{'ok' if not pt.iso_problems else '; '.join(pt.iso_problems)} | "
          + ("; ".join(pt.cls["faults"] + r0.reasons) if pt.cls["faults"] or r0.reasons else "") + " |")
    a("")
    if valid:
        tails = [pt.regions[0].nodes["v(xdut.tail)"] for pt in valid]
        a(f"Tail node over the valid points: {min(tails):.4f}–{max(tails):.4f} V. The inadequate Lfb = {A.LFB_INADEQUATE:g} H "
          f"was rejected by the plateau check at {sum(1 for pt in run.points if pt.ac[(A.LFB_INADEQUATE, 0.0)].result and not pt.ac[(A.LFB_INADEQUATE, 0.0)].result['plateau']['ok'])} of {len(run.points)} points.")
        a("")
    a("## 2. Quantity 2: Aol into the load and its open-loop crossing of 1/β")
    a("")
    a("Aol = v(vc)/(v(vinp) − v(fbn)) with Lfb = 1e9 H at VC_bias; T = Aol·β; the crossing is the first downward |T| = 1 "
      "point; loop margin = 180° + unwrapped phase(T) there. Reported, not judged. Rows of an invalid point are not a "
      "basis for anything (§1 says why).")
    a("")
    a("| point | kind | Aol DC (dB) | Aol 0 dB (MHz) | first downward \\|T\\| = 1 | loop phase (°) | 180° + phase (°) | Aol − 1/β at 150 kHz (dB) |")
    a("|---|---|---|---|---|---|---|---|")
    for pt in run.points:
        r = pt.nominal.result
        if not r:
            a(f"| {fmt_key(pt.key)} | {pt.cls['kind']} | — | — | — | — | — | — |")
            continue
        x = next((c for c in r["crossings"] if c["direction"] == "down"), None)
        s150 = next((s for s in r["spots"] if abs(s["f_hz"] - 1.5e5) < 1), {})
        a(f"| {fmt_key(pt.key)} | {pt.cls['kind']} | {r['plateau'].get('dc_db', float('nan')):.2f} | "
          + (", ".join(f"{f * 1e-6:.3f}" for f, _ in r["aol_unity"]) or "none") + " | "
          + (f"{khz(x['f_hz'])}, phase {x['phase_deg']:.1f}°" if x else "none") + " | "
          + (n(x["phase_deg"], ".1f") if x else "—") + " | " + (n(x["margin_deg"], ".1f") if x else "—")
          + f" | {s150.get('t_db', float('nan')):.2f} |")
    a("")
    a("## 3. Quantity 1: Gc_real / Gc_ideal, 10 kHz – 10 MHz")
    a("")
    a("Gc_ideal = −Zf/Zi is the consumer's ideal-op-amp type-III transfer from the load of record's values; Gc_real is "
      "the simulated v(vc)/v(vbuck) with VREF quiet. Δ|Gc| = 20 log|Gc_real/Gc_ideal|; ∠ is the phase of the ratio "
      "(negative: lag). The worst columns scan the whole 10 kHz – 10 MHz band.")
    a("")
    a("| point | kind | Δ\\|Gc\\| at 150 kHz (dB) | ∠ at 150 kHz (°) | Δ\\|Gc\\| at 1 MHz (dB) | ∠ at 1 MHz (°) | worst \\|Δ\\|Gc\\|\\| (dB at f) | worst \\|∠\\| (° at f) |")
    a("|---|---|---|---|---|---|---|---|")
    gms = {}
    for pt in run.points:
        if pt.gc[0.0] is None or ideal is None:
            a(f"| {fmt_key(pt.key)} | {pt.cls['kind']} | — | — | — | — | — | — |")
            continue
        g = gc_metrics(freq, pt.gc[0.0], ideal)
        gms[pt.key] = g
        (d150, p150), (d1m, p1m) = g["spots"][1.5e5], g["spots"][1e6]
        a(f"| {fmt_key(pt.key)} | {pt.cls['kind']} | {d150:+.2f} | {p150:+.1f} | {d1m:+.2f} | {p1m:+.1f} | "
          f"{abs(g['worst_db']):.2f} at {khz(g['worst_db_hz'])} | {abs(g['worst_ph']):.1f} at {khz(g['worst_ph_hz'])} |")
    a("")
    if valid and ideal is not None:
        worst_mag = max((abs(gms[pt.key]["spots"][1.5e5][0]), fmt_key(pt.key)) for pt in valid if pt.key in gms)
        worst_ph = max((abs(gms[pt.key]["spots"][1.5e5][1]), fmt_key(pt.key)) for pt in valid if pt.key in gms)
        a(f"Over the {len(valid)} valid points at the consumer's 150 kHz crossover target: |Δ|Gc|| ≤ {worst_mag[0]:.2f} dB "
          f"(worst {worst_mag[1]}), |∠| ≤ {worst_ph[0]:.1f}° (worst {worst_ph[1]}).")
        a("")
    if NOMINAL in gms:
        gcn = next(pt for pt in run.points if pt.key == NOMINAL).gc[0.0]
        real_db = 20 * np.log10(np.abs(gcn))
        ideal_db = 20 * np.log10(np.abs(ideal))
        a(f"Nominal point ({fmt_key(NOMINAL)}). Both tables interpolate dB and unwrapped phase against log frequency.")
        a("")
        a("| f | Gc_real (dB) | Gc_ideal (dB) | ratio (dB) | ratio phase (°) |")
        a("|---|---|---|---|---|")
        for f, (db, phase) in gms[NOMINAL]["spots"].items():
            a(f"| {khz(f)} | {_at(freq, real_db, f):.2f} | {_at(freq, ideal_db, f):.2f} | {db:+.2f} | {phase:+.1f} |")
        a("")
    a("## 4. Quantity 3: EA output operating-point range and swing into the load")
    a("")
    a(f"Range: the region check at VC_bias ± 0.15 V (all three levels valid?) and the servo'd operating point at VC_bias. "
      f"Swing: the forced-VC interval around VC_bias in which XM6 and XM7 are on and saturated with the check_dc_op margin "
      f"({VDS_MARGIN_V * 1e3:g} mV), to the {SWING_STEP_V:g} V sweep step, with the consumer's network and comparator gate "
      f"attached (AC-blocked at DC). `window`: that interval contains the consumer's {VC_WINDOW_V[0]:g}–{VC_WINDOW_V[1]:g} V VC "
      "window (C3, assumed).")
    a("")
    a("| point | kind | n1 (V) | VC levels valid | M6 margin (mV) | M7 margin (mV) | swing lo (V) | swing hi (V) | swing (V) | window |")
    a("|---|---|---|---|---|---|---|---|---|---|")
    for pt in run.points:
        r0, sw = pt.regions[0], pt.swing
        ops = r0.ops
        m6 = n((ops["xm6"].vds - ops["xm6"].vdsat) * 1e3, ".0f") if "xm6" in ops and math.isfinite(ops["xm6"].vds) else "—"
        m7 = n((ops["xm7"].vds - ops["xm7"].vdsat) * 1e3, ".0f") if "xm7" in ops and math.isfinite(ops["xm7"].vds) else "—"
        a(f"| {fmt_key(pt.key)} | {pt.cls['kind']} | {n(r0.nodes.get('v(xdut.n1)'), '.3f')} | "
          f"{sum(r.valid for r in pt.regions)} of {len(pt.regions)} | {m6} | {m7} | "
          + (f"{sw.lo:.2f} | {sw.hi:.2f} | {sw.hi - sw.lo:.2f} | {'yes' if window_fits(sw) else 'NO'} |"
             if sw.valid else f"— | — | — | {sw.note} |"))
    a("")
    fits = [pt for pt in valid if window_fits(pt.swing)]
    if valid:
        a(f"The VC window fits at {len(fits)} of {len(valid)} valid points" + (
            f"; it does not at {', '.join(fmt_key(pt.key) for pt in valid if not window_fits(pt.swing))}."
            if len(fits) < len(valid) else "."))
        a("")
    a("## 5. Quantity 4: the consumer-level loop gain, Gc_real inserted into the published plant")
    a("")
    a("T = −Gc_real·Gvd with the consumer's averaged plant at its P-T nominal point and Vramp = 1.0 V (as published); "
      "fc, PM and GM by the consumer's own definitions (its `extract.py`). \"C4\" compares each figure with R13's bounds "
      "(assumed); the ±0.15 V columns repeat PM and GM at the other two VC levels. An invalid point keeps its row for "
      "completeness and is left out of the summary line. \"Ramp 0.613 V\" is the same loop "
      f"with the modulator gain the consumer's simulated ramp implies ({RAMP_SIMULATED_VPP:g} V p-p, its `design/README.md` "
      "osc_ramp row) instead of the 1.0 V design-to value: a sensitivity on the consumer's own number, not a second result.")
    a("")
    a("| point | kind | fc (kHz) | PM (°) | GM (dB) | C4 fc / PM / GM | PM at −0.15 / +0.15 V | GM at −0.15 / +0.15 V | ramp 0.613 V: fc / PM / GM |")
    a("|---|---|---|---|---|---|---|---|---|")
    for pt in run.points:
        lp = loops[pt.key]
        m = lp["pub"].get(0.0)
        if m is None:
            a(f"| {fmt_key(pt.key)} | {pt.cls['kind']} | — | — | — | — | — | — | — |")
            continue
        lo, hi = lp["pub"].get(A.VC_OFFSETS[1]), lp["pub"].get(A.VC_OFFSETS[2])
        pmr = f"{n(lo['pm_deg'], '.2f') if lo else '—'} / {n(hi['pm_deg'], '.2f') if hi else '—'}"
        gmr = f"{n(lo['gm_db'], '.2f') if lo and lo['gm_db'] is not None else 'none'} / {n(hi['gm_db'], '.2f') if hi and hi['gm_db'] is not None else 'none'}"
        rm = lp["ramp"]
        a(f"| {fmt_key(pt.key)} | {pt.cls['kind']} | {n(m['fc_hz'] / 1e3, '.4g') if m['fc_hz'] else 'none'} | {n(m['pm_deg'])} | "
          f"{n(m['gm_db']) if m['gm_db'] is not None else 'none'} | {c4_str(m)} | {pmr} | {gmr} | "
          f"{khz(rm['fc_hz'])} / {n(rm['pm_deg'])}° / {n(rm['gm_db']) if rm['gm_db'] is not None else 'none'} dB |")
    a("")
    if summ and summ["n_valid"]:
        c = summ["c4"]
        fc = fc_range(summ)
        if summ["fc_min"]:
            fc += f" (min {summ['fc_min'][1]}, max {summ['fc_max'][1]})"
        a(f"Over the {summ['n_valid']} valid points, published plant: fc {fc}; PM min "
          f"{extreme(summ['pm_min'], '.2f', '°')}; GM min {extreme(summ['gm_min'], '.2f', ' dB')}. "
          f"Figures meeting C4: fc {c['fc']}/{summ['n_valid']}, PM {c['pm']}/{summ['n_valid']}, GM {c['gm']}/{summ['n_valid']}; "
          f"all three together {c['all']}/{summ['n_valid']}.")
        r = summ["ramp"]
        cr = summ["c4_ramp"]
        a("")
        a(f"Same points, ramp {RAMP_SIMULATED_VPP:g} V p-p: fc {fc_range(r)}; "
          f"PM min {extreme(r['pm_min'], '.2f', '°')}; GM min {extreme(r['gm_min'], '.2f', ' dB')}. Figures meeting "
          f"C4: fc {cr['fc']}/{summ['n_valid']}, PM {cr['pm']}/{summ['n_valid']}, GM {cr['gm']}/{summ['n_valid']}; all three "
          f"{cr['all']}/{summ['n_valid']}.")
        a("")
    a("## Integrity checks")
    a("")
    a("| check | result | detail |")
    a("|---|---|---|")
    for name, ok, why in checks:
        why = why.replace("|", r"\|")
        a(f"| {name} | {'pass' if ok else 'FAILED'} | {why} |")
    a("")
    a("## Limits of this record")
    a("")
    a("- Consumer passives are ideal and typical; the PWM-comparator input is an approximation (C3 assumed); the "
      "amplifier's input capacitance on `FBN` is inside Aol and Gc_real but in neither passive run.")
    a(f"- The plant is the consumer's averaged model at ONE operating point (its nominal) with a 1.0 V p-p ramp; the "
      f"{RAMP_SIMULATED_VPP:g} V column only rescales the modulator gain. Switching, comparator delay and the ramp "
      "generator's own dynamics are not modelled (DR-0008 §4 Stage C).")
    a("- No GBW or PM number is proposed and no row is opened; any row is derived from these tables by the later record "
      "per DR-0008 §5, with its margin policy stated there.")
    a("- The per-unit logs and rawfiles are stored in the artifact store (manifest below); the numbers above are "
      "re-derived from them by `run_stage_b.py`.")
    a("")
    if replay:
        a("## Stored evidence")
        a("")
        a(f"All {replay.objects} restored files matched the names, sizes and SHA-256 digests in "
          f"[`{replay.manifest}`](../../../{replay.manifest}). The [object list]({replay.source}.md#stored-evidence) "
          "and plots remain under the original run ID.")
    return "\n".join(L) + "\n"


def build_snapshot(record: str, req: dict, units: list[Unit]) -> str:
    parts = [f"* Stage B snapshot {record} (issue #295): everything needed to reproduce the request", "",
             "*==== klt sim request (decks and includes relative to this directory; the batch block as submitted) ====",
             json.dumps(req, indent=1),
             f"*==== {A.CFG['load'].name} (staged as consumer_load.inc) ====", A.CFG["load"].read_text()]
    for tb in (A.TB_REGION, A.TB_AC, A.TB_BETA, TB_SWING):
        parts += [f"*==== {tb.name} ====", tb.read_text()]
    parts += [f"*==== {CONSUMER_PLANT.name} ====", CONSUMER_PLANT.read_text(),
              "*==== DUT (committed export through subckt_from_export) ====", load_dut_text()]
    for u in units:
        if u.key in (None, NOMINAL):
            parts += [f"*==== rendered deck {u.id}.cir (what the engine ran; `$PDK_ROOT` is the worker's) ====",
                      *("* | " + ln for ln in u.deck.splitlines())]
    return "\n".join(parts) + "\n"


def plots(out: Path, run: Run) -> list[str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    if run.freq is None:
        return []
    out.mkdir(parents=True, exist_ok=True)
    names = []
    for name, title, fun, ylabel in (
        ("loop_gain", "Consumer-level loop gain, Gc_real in the published plant, 45 points",
         lambda pt: loop_gain(run.freq, pt.gc[0.0], run.p), "T (dB)"),
        ("gc_ratio", "Gc_real / Gc_ideal, 45 points", lambda pt: pt.gc[0.0] / gc_ideal(run.freq, run.lv), "ratio (dB)"),
    ):
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
        for pt in run.points:
            if pt.gc[0.0] is None:
                continue
            h = fun(pt)
            ax1.semilogx(run.freq, 20 * np.log10(np.abs(h)), lw=0.6, color="k" if pt.valid else "r", alpha=0.6)
            ax2.semilogx(run.freq, unwrap_deg(np.degrees(np.angle(h))), lw=0.6, color="k" if pt.valid else "r", alpha=0.6)
        if name == "loop_gain":
            ax1.axhline(0, color="b", lw=0.5)
            ax2.axhline(-180, color="b", lw=0.5)
            ax1.set_xlim(1e3, 1e8)
        ax1.set_ylabel(ylabel)
        ax2.set_ylabel("phase (deg)")
        ax2.set_xlabel("Hz")
        ax1.set_title(title + " (black: valid point, red: invalid)")
        ax1.grid(True, which="both", alpha=0.3)
        ax2.grid(True, which="both", alpha=0.3)
        fig.savefig(out / f"{name}.png", dpi=110, bbox_inches="tight")
        plt.close(fig)
        names.append(f"{name}.png")
    return names


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def recompute(source: str, pdk: Pdk, units: list[Unit], req: dict, est: dict) -> Path:
    """Re-analyse a restored batch run. Only the new Markdown record is written.

    The stored report has deck hashes but no client wall time or client ngspice
    banner. Carry those fields over from the record for the same job.
    """
    manifest = evidence_store.manifest_path(REPO_ROOT, HERE.name, source)
    ev = REPO_ROOT / "sim" / "build" / f"{HERE.name}-{source}"
    prefix = f"sim/{HERE.name}/corners/{source}"
    doc = json.loads(manifest.read_text())
    entries = doc.get("entries") if isinstance(doc, dict) else None
    if (not isinstance(entries, list) or not entries or doc.get("schema_version") != 1
            or any(evidence_store.entry_problem(e) for e in entries)):
        raise ValueError(f"invalid evidence manifest {manifest.name}")
    expected = {e["name"]: (e["sha256"], e["size"]) for e in entries}
    actual = {name: evidence_store.sha256_file(path) for path, name in evidence_store.stage_files(ev, prefix)}
    if len(expected) != len(entries) or actual != expected:
        raise ValueError(f"restored evidence in {ev} differs from {manifest.name}")

    snapshot = HERE / "netlist-snapshots" / f"{source}.spice"
    if snapshot.read_bytes() != build_snapshot(source, req, units).encode():
        raise ValueError("the request, DUT or benches differ from the original snapshot")
    report = json.loads((ev / "klt-report.json").read_text())
    if (report.get("mode") != "decks" or report.get("backend") != req["backend"]
            or report.get("unit_count") != len(units) or len(report.get("units", [])) != len(units)):
        raise ValueError("the stored report does not match the deck-list request")
    job = harness.remote_of(report).get("job_id")
    old = (HERE / "records" / f"{source}.md").read_text()
    pdk_line = next((ln for ln in old.splitlines() if ln.startswith("- **PDK**: ")), "")
    elapsed = re.search(r"Observed: (\d+) s from request to collection", old)
    if not job or f"job id `{job}`" not in old or pdk.version not in pdk_line or not elapsed:
        raise ValueError("cannot establish the original job, PDK and wall time")
    wall = float(elapsed.group(1))
    run = analyse(ev, report)
    checks = integrity(run, report, units, pdk)
    hits = stop_rules(run, report, est, wall, checks)
    if hits:
        raise ValueError("STOP RULE: " + "; ".join(hits))

    record, stamp = allocate_record_id(REPO_ROOT)
    md = build_record(
        record=record, stamp=stamp, sha=git_short_sha(REPO_ROOT), pdk=pdk, units=units, report=report,
        backend=report["backend"], run=run, est=est, wall=wall, checks=checks, hits=hits,
        argv=["--recompute", source], n_collected=sum((ev / "units" / u.id).is_dir() for u in units),
        replay=Replay(source, pdk_line, manifest.relative_to(REPO_ROOT).as_posix(), len(entries)))
    out = HERE / "records" / f"{record}.md"
    with out.open("x") as f:
        f.write(md)
    return out


def summary_lines(pt: Point, run: Run) -> list[str]:
    """What `--smoke` prints for the nominal point."""
    out = [f"  point {fmt_key(pt.key)}: {pt.cls['kind']}" + (f" ({'; '.join(pt.cls['faults'])})" if pt.cls["faults"] else "")]
    r0 = pt.regions[0]
    out.append(f"  region check (XM1/XM2/XM5): {'valid' if r0.valid else 'NOT VALID' if r0.measured else 'no verdict'}"
               + (f"; tail {r0.nodes['v(xdut.tail)']:.4f} V" if math.isfinite(r0.nodes.get("v(xdut.tail)", float("nan"))) else ""))
    if pt.nominal.result:
        r = pt.nominal.result
        x = next((c for c in r["crossings"] if c["direction"] == "down"), None)
        out.append(f"  Aol DC {r['plateau'].get('dc_db', float('nan')):.2f} dB; first downward |T| = 1 at "
                   f"{khz(x['f_hz']) if x else 'none'} (180 deg + phase = {n(x['margin_deg'], '.1f') if x else 'n/a'}); "
                   f"plateau {'pass' if r['plateau']['ok'] else 'REJECTED'}; isolation "
                   f"{'ok' if not pt.iso_problems else '; '.join(pt.iso_problems)}")
    if pt.gc[0.0] is not None and run.freq is not None:
        g = gc_metrics(run.freq, pt.gc[0.0], gc_ideal(run.freq, run.lv))
        (d150, p150), (d1m, p1m) = g["spots"][1.5e5], g["spots"][1e6]
        out.append(f"  Gc_real/Gc_ideal: {d150:+.2f} dB, {p150:+.1f} deg at 150 kHz; {d1m:+.2f} dB, {p1m:+.1f} deg at 1 MHz")
        m = point_loop(pt, run)
        if m["pub"].get(0.0):
            mm, rm = m["pub"][0.0], m["ramp"]
            out.append(f"  consumer-level loop (published plant): fc {khz(mm['fc_hz'])}, PM {n(mm['pm_deg'])} deg, "
                       f"GM {n(mm['gm_db']) if mm['gm_db'] is not None else 'none'} dB; C4 {c4_str(mm)}; "
                       f"ramp {RAMP_SIMULATED_VPP:g} V: fc {khz(rm['fc_hz'])}, PM {n(rm['pm_deg'])} deg, "
                       f"GM {n(rm['gm_db']) if rm['gm_db'] is not None else 'none'} dB")
    sw = pt.swing
    out.append("  swing into the load: " + (f"{sw.lo:.2f}–{sw.hi:.2f} V ({sw.hi - sw.lo:.2f} V), window "
                                             f"{'fits' if window_fits(sw) else 'does NOT fit'}" if sw.valid else sw.note))
    return out


def smoke(pdk: Pdk, args) -> int:
    """`--smoke`: the nominal point's ten units and the two PVT-independent ones, LOCAL
    (one corner), read back and checked like a fleet run. Writes no record."""
    args.backend = "local"
    units = plan_units(pdk.variant, [NOMINAL])
    print(f"smoke test: {fmt_key(NOMINAL)} only, local, PDK={pdk.path}")
    with harness.work_dir(args, "buck-stage-b-smoke-") as scratch:
        work = Path(scratch)
        req = write_plan(work, units, pdk, args)
        try:
            report = run_klt(req, work / "out", "local", work, env={**os.environ, "PDK_ROOT": str(pdk.path.parent)})
        except KltError as exc:
            print(f"SMOKE TEST FAILED: {exc}")
            return 1
        ev = work / "evidence"
        collect_evidence(work / "out", units, ev)
        run = analyse(ev, report)
        checks = integrity(run, report, units, pdk, local=True)
        pt = next(p for p in run.points if p.key == NOMINAL)
        for line in summary_lines(pt, run):
            print(line)
        for name, ok, why in checks:
            print(f"  check {name}: {'pass' if ok else 'FAILED'} ({why})")
        bad = [name for name, ok, _ in checks if not ok]
        if not pt.valid or bad:
            print(f"SMOKE TEST FAILED: {pt.cls['kind']}; failed checks: {bad}")
            return 1
    print("smoke test OK (nominal point valid and every integrity check passed; it records evidence, it judges nothing)")
    return 0


def shown_argv(argv: list[str], collected: Path | None, note: str) -> list[str]:
    """The command line as a record prints it: a kept work directory is named, not
    pathed, and a `--collected-note` is not repeated (the record carries its text)."""
    shown = [a.replace(str(collected), collected.name) for a in argv] if collected is not None else list(argv)
    if note and "--collected-note" in shown:
        shown[shown.index("--collected-note") + 1] = "<text: see Written from a collected run>"
    return shown


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="render the request and validate it with `klt sim --dry-run`; nothing runs")
    ap.add_argument("--smoke", action="store_true", help="the nominal point and the passive units only, local, no record")
    ap.add_argument("--keep-work", type=Path, default=None,
                    help="use this (new) directory as the work dir and keep it: decks, request, collected units "
                         "(never committed)")
    ap.add_argument("--collected", type=Path, metavar="DIR", default=None,
                    help="write the record from a run this driver already collected, the `--keep-work` directory of an "
                         "earlier invocation (its request, the klt report and the unit trees), instead of submitting. "
                         "The driver checks every deck and its staged includes against the rendered plan first")
    ap.add_argument("--collected-note", metavar="TEXT", default="",
                    help="with --collected: why no new job was submitted (recorded verbatim in the record)")
    ap.add_argument("--recompute", metavar="RECORD",
                    help="write a superseding record from the original manifest's files restored to "
                         "sim/build/buck-load-gbw-pm-RECORD (offline, no simulation or upload)")
    ap.add_argument("--batch-runner-version-check", choices=["enforce", "warn"], default=None,
                    help="forward batch.runner_version_check (default: klt's own `enforce`)")
    ap.add_argument("--batch-submit-retries", type=int, default=MAX_RESUBMITS, choices=range(MAX_RESUBMITS + 1),
                    help="re-submit up to N times when the batch submit is refused for fleet capacity (DR-0008: at "
                         "most two full re-submits; never changes backend)")
    ap.add_argument("--batch-retry-wait-s", type=float, default=120.0, help="seconds between capacity re-submits")
    ap.set_defaults(backend="batch", batch_capacity_wait_s=CAPACITY_WAIT_S)  # fixed; `smoke()` alone runs locally
    args = ap.parse_args(argv)
    if args.smoke and args.dry_run:
        ap.error("--smoke and --dry-run are exclusive")
    if bool(args.collected) != bool(args.collected_note):
        ap.error("--collected and --collected-note go together")
    if args.collected and (args.smoke or args.dry_run):
        ap.error("--collected cannot be combined with --smoke or --dry-run")
    if args.recompute is not None and (args.smoke or args.dry_run or args.collected or args.keep_work):
        ap.error("--recompute cannot be combined with --smoke, --dry-run, --collected or --keep-work")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    A.configure(1.5)
    pdk = find_pdk()
    if args.smoke:
        return smoke(pdk, args)
    units = plan_units(pdk.variant)
    est = estimate(len(units))
    if args.recompute is not None:
        try:
            out = recompute(args.recompute, pdk, units, build_request(units, pdk.variant, args), est)
        except (OSError, ValueError, evidence_store.StoreError) as exc:
            print(f"ERROR: cannot recompute from {args.recompute}; NO RECORD WRITTEN.\n{exc}", file=sys.stderr)
            return 2
        print(f"record: {out}")
        return 0
    if args.dry_run:
        with harness.work_dir(args, "buck-stage-b-dry-") as scratch:
            rep = dry_run(Path(scratch), write_plan(Path(scratch), units, pdk, args), args)
        print(f"dry run: {rep.get('status')}, {rep.get('unit_count')} units, backend {rep.get('backend')}; "
              f"estimate {est['estimate_s']:.0f} s on a {est['instance_type']}")
        return 0

    record, stamp = allocate_record_id(REPO_ROOT)
    paths = claim_run_paths(HERE, record)  # fails closed: no broker, no store, no run
    print(f"record {record}: {len(units)} units ({len(units) - 2} on {len(expected_keys())} points), PDK={pdk.path} "
          f"(open_pdks {pdk.version}), klt {klt_version()}; pre-submit estimate {est['estimate_s']:.0f} s")
    with harness.work_dir(args, "buck-stage-b-") as scratch:
        work = Path(scratch)
        req = write_plan(work, units, pdk, args)
        outdir, provenance = work / "out", None
        if args.collected is not None:
            try:
                report, provenance = reuse_collected(args.collected.resolve(), work, req, units)
                provenance["note"] = args.collected_note
                outdir, wall = args.collected.resolve() / "out", provenance["wall_s"]
            except KltError as exc:
                print(f"ERROR: the collected run cannot be recorded; NO RECORD WRITTEN.\n{exc}", file=sys.stderr)
                return 2
            print(f"  re-reading the collected run in {args.collected} (job {harness.remote_of(report).get('job_id')})",
                  flush=True)
        else:
            print(f"  submitting the {len(units)}-unit deck-list request ({args.backend})...", flush=True)
            t0 = time.time()
            try:
                report = submit(req, work, work / "out", args)
            except KltError as exc:
                print(f"ERROR: the Stage B request could not be run; NO RECORD WRITTEN.\n{str(exc)[-800:]}",
                      file=sys.stderr)
                return 2
            wall = time.time() - t0
        ev = paths["corners"]
        ev.mkdir(parents=True, exist_ok=False)
        n_collected = collect_evidence(outdir, units, ev)
        if n_collected == 0:  # nothing ran: a refused or failed job, reported, never a record
            shutil.rmtree(ev)
            diag = "; ".join(f"{u['id']}: {u.get('status')} " + "; ".join(
                f"{d_.get('code')}: {str(d_.get('message', ''))[:160]}" for d_ in u.get("diagnostics", []))
                for u in report.get("units", [])[:2])
            print(f"ERROR: no unit came back from the job; NO RECORD WRITTEN. {diag or json.dumps(report)[:800]}",
                  file=sys.stderr)
            return 2
        (ev / "klt-report.json").write_text(json.dumps(sanitise_report(report, work, args.collected or work), indent=1))
        run = analyse(ev, report)
        checks = integrity(run, report, units, pdk)
        hits = stop_rules(run, report, est, wall, checks)
        paths["snapshot"].write_text(build_snapshot(record, req, units))
        plots(paths["plots"], run)
        paths["record"].write_text(build_record(
            record=record, stamp=stamp, sha=git_short_sha(REPO_ROOT), pdk=pdk, units=units, report=report, run=run,
            est=est, wall=wall, checks=checks, hits=hits,
            argv=shown_argv(sys.argv[1:], args.collected, args.collected_note), n_collected=n_collected,
            backend=args.backend, provenance=provenance))
        finalize_run_evidence(paths)
    print(f"record: {paths['record'].relative_to(REPO_ROOT) if paths['record'].is_relative_to(REPO_ROOT) else paths['record']}")
    valid = sum(pt.valid for pt in run.points)
    print(f"points: {valid} of {len(run.points)} valid; integrity checks failed: {[c[0] for c in checks if not c[1]]}; "
          f"wall {n(wall, '.0f')} s vs estimate {est['estimate_s']:.0f} s")
    if run.freq is not None:
        summ = loop_summary(run, {pt.key: point_loop(pt, run) for pt in run.points})
        if summ["n_valid"]:
            print(f"consumer-level loop over {summ['n_valid']} valid points (published plant): fc "
                  f"{fc_range(summ)}, PM min {extreme(summ['pm_min'], '.2f', ' deg', where=False)}, "
                  f"GM min {extreme(summ['gm_min'], '.2f', ' dB', where=False)}; "
                  f"C4 all three at {summ['c4']['all']}/{summ['n_valid']}")
    for h in hits:
        print(f"STOP RULE: {h}")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
