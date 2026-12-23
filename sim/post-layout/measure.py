#!/usr/bin/env python3
"""The `klt pex --measure-command` harness of T1 item 7 (issue #279).

`klt pex` runs this program TWICE -- first on the schematic DUT it was given
as `--reference-netlist`, then on the netlist it extracted from the layout --
and diffs the two measurement documents into the `delta[]` rows of its
report. The netlist under measurement is the final argument and
`$KLT_PEX_NETLIST`; the side is `$KLT_PEX_SIDE`.

On ONE netlist this program:

1. stages the ratified-row benches of this repo with that netlist as the DUT:
   `sim/gain-gbw-pm` (open-loop DC gain, GBW, phase margin) and the three
   benches of `sim/slew-swing-power` (slew rate, output swing, quiescent
   power). The committed testbench text is used verbatim except for the deck
   construction that `--measure-command` mode leaves to the harness
   (`docs/cli/pex.md`, "What this mode does not loosen"): the two `.include`
   targets, the `Xdut` card's node order (the DUT is instantiated BY NAME --
   the extracted subckt's pins are in the layout's order) and the swing
   bench's `.save` list (`stage_bench`);
2. runs each bench at the ratified rows' binding corners as ONE `klt sim`
   request (`corners.units`: the exact point list, no cross product), on
   whichever backend `klt` selects (`$KLT_PEX_BACKEND` / `$KLT_SIM_BACKEND`;
   the batch fleet on a dispatch worker). It never launches `ngspice` itself.
   The `klt` that submits is the one first on PATH (the sim client, see
   `run_pex.py`), which need not be the klt that drove the extraction;
3. extracts the figures with the benches' own unmodified extraction code and
   judges each against its ratified bound (`spec/target-spec.md` section 2);
4. prints the measurement document on stdout:

       {"corners": [{"corner_id": "...",
                     "measurements": [{"name": ..., "value": ..., "status": ...}]}]}

`status` is the figure's verdict at that corner against the ratified bound
(`pass` / `fail`); a figure that could not be measured is `null` / `error`
with the bench's own reason in `message`. Everything else -- progress, each
request and report, the per-leg `figures.json` -- goes to stderr and to the
work directory (`$KLT_PEX_ARTIFACTS_DIR`).

`run_pex.py` also uses this program for the attribution legs it runs beside
the two `klt pex` sides (a parasitic-free extraction, capacitance-only and
resistance-only variants, and the schematic with every `nf` card split into
explicit fingers): each prints the same document for one netlist.

Usage:
    python3 sim/post-layout/measure.py <netlist>            # the binding corners
    python3 sim/post-layout/measure.py --smoke <netlist>    # the nominal point, local
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(REPO_ROOT / "sim"))
sys.path.insert(0, str(REPO_ROOT / "design"))

import harness  # noqa: E402
from harness import KltError, load_sibling, run_klt_retrying  # noqa: E402

G = load_sibling("gain_gbw_pm_driver", "sim/gain-gbw-pm/run_gain_gbw_pm.py")
S = load_sibling("slew_swing_power_driver", "sim/slew-swing-power/run_slew_swing_power.py")

DUT_CELL = "opamp_two_stage"
Key = tuple[str, float, float]

#: bench id -> (committed testbench, the figure each slew/swing/power bench measures)
BENCHES = {
    "ac": G.TESTBENCH,
    "power": S.TESTBENCH["power"],
    "slew": S.TESTBENCH["slew"],
    "swing": S.TESTBENCH["swing"],
}

#: measurement name -> (label, bench, Metrics attribute, unit). The bounds come
#: from the drivers' own constants (one copy of each ratified bound).
ROWS = {
    "gain_db": ("Open-loop DC gain", "ac", "dc_gain_db", "dB", G.GAIN_MIN_DB, "min"),
    "gbw_hz": ("GBW into CL = 2 pF", "ac", "gbw_hz", "Hz", G.GBW_MIN_HZ, "min"),
    "pm_deg": ("Phase margin", "ac", "pm_deg", "deg", G.PM_MIN_DEG, "min"),
    "slew_vus": ("Slew rate, slower edge", "slew", "slew_vus", "V/us", S.SLEW_MIN_VUS, "min"),
    "swing_v": ("Output swing", "swing", "swing_v", "Vpp", S.SWING_MIN_V, "min"),
    "power_uw": ("Quiescent power", "power", "power_uw", "uW", S.POWER_MAX_UW, "max"),
}


@dataclass(frozen=True)
class Point:
    """One PVT point: the process section, the temperature, the supply (VCM = VDD/2,
    the benches' rule) and the ratified rows whose measured binding corner it is
    (`spec/target-spec.md` section 2, Status column)."""

    process: str
    temp_c: float
    vdd: float
    binds: tuple[str, ...] = ()

    @property
    def key(self) -> Key:
        return (self.process, self.temp_c, self.vdd)

    @property
    def corner_id(self) -> str:
        return f"{self.process}/{self.vdd:.2f}V/{self.temp_c:g}C"

    @property
    def vcm(self) -> float:
        return round(self.vdd / 2, 6)


#: the measured binding corners of the selected records, plus the nominal point
#: every committed record reports (the harness's control against them)
BINDING_POINTS = (
    Point("ss", 125.0, 2.97, ("gain_db", "gbw_hz", "slew_vus", "swing_v")),
    Point("fs", 125.0, 2.97, ("pm_deg",)),
    Point("ff", -40.0, 3.63, ("power_uw",)),
    Point("typical", 27.0, 3.30),
)
NOMINAL_POINT = Point(*G.NOMINAL)

#: the swing bench names the output devices by their schematic instance
OUTPUT_DEVICES = ("xm6", "xm7")

#: batch request fields: wait for fleet capacity instead of failing the submit,
#: and run on a fleet runner older than this client (its skew is reported)
BATCH_BLOCK = {"capacity_wait_s": 600, "runner_version_check": "warn"}


def log(msg: str) -> None:
    """Progress: stderr (captured by `klt pex`) and `<work>/progress.log`."""
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, file=sys.stderr, flush=True)
    prog = os.environ.get("KLT_PEX_ARTIFACTS_DIR")
    if prog:
        Path(prog).mkdir(parents=True, exist_ok=True)
        with open(Path(prog) / "progress.log", "a") as fh:
            fh.write(line + "\n")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def extraction_sha256() -> str:
    """Digest of the code that turns a report into figures (this file, the two
    bench drivers and the shared harness): a checkpoint is reused only by a run
    whose extraction code is the one that produced it."""
    h = hashlib.sha256()
    for mod in (Path(__file__), Path(harness.__file__), Path(G.__file__), Path(S.__file__)):
        h.update(mod.read_bytes())
    return h.hexdigest()


# --------------------------------------------------------------------------
# Netlists
# --------------------------------------------------------------------------

_SUBCKT_RE = re.compile(r"^\.(?:subckt)\s+(\S+)\s*(.*)$", re.IGNORECASE)
_MOS_RE = re.compile(r"^([XM]\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*(.*)$", re.IGNORECASE)
_TERM_RE = re.compile(r"__t\d+$")
_XDUT_RE = re.compile(r"^Xdut[ \t]+(\S+(?:[ \t]+\S+)*)[ \t]+opamp_two_stage[ \t]*$", re.IGNORECASE | re.MULTILINE)
_SAVE_RE = re.compile(r"^\.save\s+\S.*$", re.IGNORECASE | re.MULTILINE)


def logical(text: str) -> list[str]:
    """SPICE logical lines with their original order kept (continuations joined)."""
    return harness.logical_lines(text)


def subckt_interface(text: str) -> tuple[str, list[str]]:
    """(name, pins) of the single `.SUBCKT` a DUT netlist declares."""
    found = []
    for ln in logical(text):
        m = _SUBCKT_RE.match(ln)
        if m:
            found.append((m.group(1), re.split(r"[\s,]+", m.group(2).strip())))
    if len(found) != 1:
        raise ValueError(f"expected exactly one .subckt, found {len(found)}")
    name, pins = found[0]
    pins = [p for p in pins if p]
    if not pins or len(set(pins)) != len(pins):
        raise ValueError(f".subckt {name}: pin list is empty or repeated: {pins}")
    return name, pins


@dataclass(frozen=True)
class Card:
    """A MOS instance card: `name d g s b model params...`."""

    name: str
    nodes: tuple[str, str, str, str]
    model: str
    nf: int

    @property
    def key(self) -> tuple:
        """Model, gate, the drain/source pair (either way round: a finger's drawn
        source and drain are interchangeable) and body -- what links a schematic
        device to its fingers in an extracted netlist."""

        def base(net: str) -> str:
            return _TERM_RE.sub("", net)

        d, g, s, b = self.nodes
        return (self.model.lower(), base(g), frozenset((base(d), base(s))), base(b))


def mos_cards(text: str) -> list[Card]:
    cards = []
    for ln in logical(text):
        if ln.startswith("."):
            continue
        m = _MOS_RE.match(ln)
        if not m or any("=" in tok for tok in m.groups()[1:6]):
            continue
        nf = re.search(r"(?:^|\s)nf=(\d+)(?:\s|$)", m.group(7), re.IGNORECASE)
        cards.append(Card(m.group(1), tuple(m.groups()[1:5]), m.group(6), int(nf.group(1)) if nf else 1))
    return cards


def finger_map(schematic: str, dut: str) -> dict[str, list[Card]]:
    """The DUT cards that realise each schematic MOS card (`schematic` is the
    committed export, wrapper-normalised). Every DUT MOS card belongs to exactly
    one schematic card and every schematic MOS card has at least one."""
    by_key: dict[tuple, list[Card]] = {}
    for c in mos_cards(dut):
        by_key.setdefault(c.key, []).append(c)
    out: dict[str, list[Card]] = {}
    for c in mos_cards(schematic):
        got = by_key.pop(c.key, [])
        if not got:
            raise ValueError(f"{c.name}: no card in the netlist under test has its model and nets")
        out[c.name.lower()] = got
    if by_key:
        other = ", ".join(f"{cs[0].name} ({cs[0].model} {cs[0].nodes})" for cs in by_key.values())
        raise ValueError(f"cards with no counterpart in the schematic: {other}")
    return out


_PARAM_RE = re.compile(r"([A-Za-z_]\w*)=('[^']*'|\S+)")


def split_nf_cards(text: str) -> str:
    """`text` with every `nf=N` MOS card (N > 1) replaced by N single-finger cards
    of `W/N` each, the other parameters kept verbatim.

    The control that separates a multi-finger card from the fingers it stands
    for: the layout extracts one card per finger, and the two are not the same
    device to ngspice for large `nf` (see the post-layout record).
    """
    out = []
    for raw in text.splitlines():
        if raw.strip().startswith("+") and out:
            out[-1] += " " + raw.strip()[1:].strip()
        else:
            out.append(raw.rstrip())
    lines = []
    for ln in out:
        stripped = ln.strip()
        m = _MOS_RE.match(stripped)
        if not m or stripped.startswith(".") or any("=" in tok for tok in m.groups()[1:6]):
            lines.append(ln)
            continue
        if m.group(7).count("'") % 2:
            raise ValueError(f"{m.group(1)}: cannot parse its parameters: {m.group(7)!r}")
        params = _PARAM_RE.findall(m.group(7))
        rebuilt = " ".join(f"{k}={v}" for k, v in params)
        if rebuilt != " ".join(m.group(7).split()):
            raise ValueError(f"{m.group(1)}: cannot parse its parameters: {m.group(7)!r}")
        nf = [int(v) for k, v in params if k.lower() == "nf"]
        n = nf[0] if nf else 1
        if n < 2:
            lines.append(ln)
            continue
        d, g, s, b = m.groups()[1:5]
        per_finger = " ".join(
            f"W=({v})/{n}" if k.lower() == "w" else f"{k}={v}" for k, v in params if k.lower() != "nf")
        for i in range(n):
            lines.append(f"{m.group(1)}_{i} {d} {g} {s} {b} {m.group(6)} {per_finger}")
    return "\n".join(lines) + "\n"


@dataclass
class Dut:
    """The netlist under measurement, as the benches consume it."""

    text: str
    origin: str
    name: str = field(init=False)
    pins: list[str] = field(init=False)
    cards: list[Card] = field(init=False)

    def __post_init__(self) -> None:
        self.name, self.pins = subckt_interface(self.text)
        self.cards = mos_cards(self.text)
        if self.name.lower() != DUT_CELL:
            raise ValueError(f".subckt {self.name} is not {DUT_CELL}")


def load_dut(path: Path) -> Dut:
    """The DUT at `path`. The xschem export of the schematic enters through the
    wrapper normalisation every committed bench applies (`harness.normalize_dut_text`:
    uncomment `**.subckt`/`**.ends`, drop `.end`; nothing else); any other file
    is used as it stands and must declare the `.subckt` itself."""
    raw = path.read_text()
    if re.search(r"^\*\*\.(subckt|ends)\b", raw, re.IGNORECASE | re.MULTILINE):
        text = harness.normalize_dut_text(raw)
        errs = harness.guard_dut_core(text)
        if errs:
            raise ValueError("the schematic export is not the committed design:\n  " + "\n  ".join(errs))
        return Dut(text, "design/netlist/opamp_two_stage.spice, wrapper-normalised")
    return Dut(raw, str(path))


def schematic_pins() -> list[str]:
    """The committed schematic's port list, the order every bench's `Xdut` card uses."""
    return subckt_interface(harness.load_dut_text())[1]


# --------------------------------------------------------------------------
# Deck construction
# --------------------------------------------------------------------------


def reorder_xdut(tb: str, dut: Dut) -> str:
    """Re-order the bench's `Xdut` nodes from the schematic's port order to the
    DUT's own pin order, binding each port by name."""
    found = _XDUT_RE.findall(tb)
    if len(found) != 1:
        raise ValueError(f"expected exactly one `Xdut ... opamp_two_stage` card, found {len(found)}")
    nodes = found[0].split()
    pins = schematic_pins()
    if len(nodes) != len(pins):
        raise ValueError(f"Xdut has {len(nodes)} nodes, the schematic declares {len(pins)} ports")
    if sorted(dut.pins) != sorted(pins):
        raise ValueError(f"the DUT declares ports {dut.pins}, the committed schematic {pins}")
    card = "Xdut " + " ".join(nodes[pins.index(p)] for p in dut.pins) + f" {DUT_CELL}"
    return _XDUT_RE.sub(lambda _m: card, tb)


def output_fingers(dut: Dut) -> dict[str, list[str]]:
    """For each output device the swing bench names: the DUT instances to read
    `vds`/`vdsat` from -- the instance itself, or every finger it is drawn as."""
    names = {c.name.lower() for c in dut.cards}
    fmap = finger_map(harness.load_dut_text(), dut.text)
    out = {}
    for dev in OUTPUT_DEVICES:
        if dev in names:
            out[dev] = [dev]
        else:
            out[dev] = sorted((c.name for c in fmap[dev]), key=lambda n: (len(n), n))
    return out


def swing_save(tb: str, dut: Dut) -> str:
    """The swing bench with its `.save` list naming the DUT's own output-device
    instances (the committed list names `xm6`/`xm7`, the schematic's)."""
    instances = [i for dev in OUTPUT_DEVICES for i in output_fingers(dut)[dev]]
    found = _SAVE_RE.findall(tb)
    if len(found) != 1:
        raise ValueError(f"expected exactly one .save card, found {len(found)}")
    vecs = ["v(vin)", "v(vout)"] + [f"@m.xdut.{i}.m0[{q}]" for i in instances for q in ("vds", "vdsat")]
    return _SAVE_RE.sub(lambda _m: ".save " + " ".join(vecs), tb)


def stage_bench(bench: str, work: Path, dut: Dut) -> Path:
    """Write `work` for one bench: the PDK's `design.ngspice`, the DUT as
    `opamp_two_stage.dut.spice`, and the committed bench with its two `.include`
    targets, its `Xdut` card and (swing) its `.save` list re-pointed. Everything
    else is byte-identical to the committed bench on every leg."""
    pdk = harness.find_pdk()
    tb = BENCHES[bench].read_text()
    errs = harness.guard_testbench_core(tb)
    if errs:
        raise RuntimeError(f"{BENCHES[bench].name} guard failed:\n  " + "\n  ".join(errs))
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdk.design_include, work / "design.ngspice")
    (work / harness.DUT_INCLUDE_NAME).write_text(dut.text)
    tb = tb.replace("'design.ngspice'", f"'{work / 'design.ngspice'}'")
    tb = tb.replace(f"'{harness.DUT_INCLUDE_NAME}'", f"'{work / harness.DUT_INCLUDE_NAME}'")
    tb = reorder_xdut(tb, dut)
    if bench == "swing":
        tb = swing_save(tb, dut)
    path = work / "tb.spice"
    path.write_text(tb)
    return path


def make_request(bench: str, netlist: Path, points: tuple[Point, ...]) -> dict:
    """One `klt sim` request: the bench's own request with `corners.units` naming
    exactly `points` (each with the benches' typical passive sections)."""
    pdk = harness.find_pdk()
    proc, temp, vdd = NOMINAL_POINT.process, NOMINAL_POINT.temp_c, NOMINAL_POINT.vdd
    if bench == "ac":
        req = G.ac_request(netlist, pdk, [proc], [temp], [vdd])
    else:
        req = S.make_request(bench, netlist, pdk, [proc], [temp], [vdd])
    req["corners"] = {
        "units": [
            {
                "process": {"name": p.process, "sections": [p.process, *G.PASSIVE_SECTIONS]},
                "temperature_c": p.temp_c,
                "supply_v": {"vdd": p.vdd, "vcm": p.vcm},
            }
            for p in points
        ]
    }
    req["batch"] = dict(BATCH_BLOCK)
    return req


# --------------------------------------------------------------------------
# Analysis: the benches' own extraction, plus the fingered output devices
# --------------------------------------------------------------------------


def worst_finger_vectors(vec: dict[str, np.ndarray], fingers: list[str], dev: str) -> None:
    """Add the `vds`/`vdsat` vectors the shared swing extraction reads for output
    device `dev`: at every sweep point, those of its finger with the smallest
    saturation margin (a device whose fingers are separate instances has left
    saturation when its first finger has)."""

    def stack(q: str) -> np.ndarray:
        return np.stack([vec[f"v(@m.xdut.{f.lower()}.m0[{q}])"] for f in fingers])

    vds, vdsat = stack("vds"), stack("vdsat")
    worst = np.argmin(np.abs(vds) - np.abs(vdsat), axis=0)
    cols = np.arange(vds.shape[1])
    vec[f"v(@m.xdut.{dev}.m0[vds])"] = vds[worst, cols]
    vec[f"v(@m.xdut.{dev}.m0[vdsat])"] = vdsat[worst, cols]


def analyse(bench: str, report: dict, want: list[Key], dut: Dut):
    """(figures per point, artifacts per point, problems) of one bench's report,
    through the bench's own `analyse_*`; for a DUT whose output devices are
    separate finger instances the swing extraction is repeated on the per-device
    vectors `worst_finger_vectors` builds."""
    if bench == "ac":
        return G.analyse_ac_report(report, want)
    results, arts, problems = S.analyse_report(bench, report, want)
    fingers = output_fingers(dut) if bench == "swing" else {}
    if any(len(v) > 1 for v in fingers.values()):
        seen = harness.index_corners(report, want, [])
        for k in want:
            raw = ((seen.get(k) or {}).get("artifacts") or {}).get("raw")
            if not raw or not Path(raw).is_file():
                continue
            vec = harness.parse_ascii_real_raw(Path(raw).read_text())
            for dev, inst in fingers.items():
                if len(inst) > 1:
                    worst_finger_vectors(vec, inst, dev)
            c = seen[k]
            vcm = float(c["supply_v"].get("vcm", k[2] / 2))
            m = S.extract_swing(vec, vcm)
            if m.valid:
                problems += S.crosscheck(
                    bench, k, {x["name"]: x.get("value") for x in c.get("measurements", [])}, vec, m)
            results[k] = m
            arts.setdefault(k, {})["raw"] = raw
    return results, arts, problems


def figure_fields(bench: str, m) -> dict:
    """The scalar/vector-free fields of one figure's `Metrics`, as JSON."""
    out = {}
    for name in ("valid", "reason", "dc_gain_db", "gbw_hz", "pm_deg", "phase_at_gbw_deg",
                 "plateau_spread_db", "plateau_phase_deg", "n_crossings", "power_uw", "idd_ua",
                 "vout_v", "slew_vus", "slew_rise_vus", "slew_fall_vus", "vlo_v", "vhi_v",
                 "swing_v", "vout_hi_v", "vout_lo_v", "mid_gain", "edge_hi", "edge_lo"):
        if hasattr(m, name):
            v = getattr(m, name)
            if isinstance(v, float) and not np.isfinite(v):
                v = None
            out[name] = v
    if getattr(m, "sens", None):
        out["sens"] = {str(k): (None if not np.isfinite(v) else v) for k, v in m.sens.items()}
    return out


# --------------------------------------------------------------------------
# One leg: every bench on one netlist
# --------------------------------------------------------------------------


def judge(name: str, value: float | None) -> str:
    _, _, _, _, bound, direction = ROWS[name]
    if value is None:
        return "error"
    return "pass" if (value >= bound if direction == "min" else value <= bound) else "fail"


def document(points: tuple[Point, ...], figures: dict[Key, dict[str, dict]]) -> dict:
    """The measurement document `klt pex` diffs: one corner per point, one
    measurement per ratified row, `status` judged against the ratified bound."""
    corners = []
    for p in points:
        got = figures.get(p.key, {})
        meas = []
        for name, (label, bench, attr, _unit, _bound, _dir) in ROWS.items():
            m = got.get(bench, {})
            value = m.get(attr) if m.get("valid") else None
            row = {"name": name, "value": value, "status": judge(name, value)}
            if value is None:
                row["message"] = f"{label}: {m.get('reason') or 'not measured'}"
            meas.append(row)
        corners.append({"corner_id": p.corner_id, "measurements": meas})
    return {"corners": corners}


def measure(dut: Dut, points: tuple[Point, ...], work: Path, backend: str | None, *,
            retries: int = 2, wait_s: float = 120.0) -> dict:
    """Run every bench on `dut` at `points`; return the leg record (the figures
    per point and bench, the document, and where each request ran).

    Each bench is checkpointed under `work/<bench>/result.json`: a re-run whose
    request and netlist hash the same reuses it and submits nothing, so a leg
    cut off on the fleet is finished rather than paid for twice.
    """
    work = work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    figures: dict[Key, dict[str, dict]] = {}
    jobs: dict[str, dict] = {}
    for bench in BENCHES:
        bdir = work / bench
        bdir.mkdir(parents=True, exist_ok=True)
        tb = stage_bench(bench, bdir, dut)
        req = make_request(bench, tb, points)
        want = [p.key for p in points]
        identity = {"request_sha256": sha256_text(json.dumps(req, sort_keys=True)),
                    "netlist_sha256": sha256_text(dut.text),
                    "extraction_sha256": extraction_sha256()}
        cp = bdir / "result.json"
        if cp.is_file():
            cached = json.loads(cp.read_text())
            if all(cached.get(k) == v for k, v in identity.items()) and cached.get("problems") == []:
                log(f"  {bench}: reusing the finished request")
                results, problems = cached["figures"], []
                jobs[bench] = cached["job"]
                for p in points:
                    figures.setdefault(p.key, {})[bench] = results[p.corner_id]["figures"]
                continue
        log(f"  {bench}: submitting ({len(want)} points, backend {backend or 'klt default'})")
        t0 = time.time()
        try:
            report = run_klt_retrying(req, bdir / "out", backend, bdir, retries=retries, wait_s=wait_s)
        except KltError as exc:
            log(f"  {bench}: klt sim failed: {exc}")
            problems = [f"{bench}: klt sim failed: {exc}"]
            results, arts = {}, {}
            report = None
        else:
            results, arts, problems = analyse(bench, report, want, dut)
        remote = harness.remote_of(report) if report else {}
        jobs[bench] = {
            "wall_s": round(time.time() - t0, 1),
            "backend": remote.get("provider", "local"),
            "job_id": remote.get("job_id"),
            "runner_klt_version": remote.get("runner_klt_version"),
            "client_klt_version": remote.get("client_klt_version"),
            "runner_compatibility": remote.get("runner_compatibility"),
            "instance_type": remote.get("instance_type"),
            "simulator": ((remote.get("worker_environment") or {}).get("simulator") or {}).get("version_banner", "").splitlines()[1:2],
            "models_staged": ((remote.get("worker_environment") or {}).get("pdk") or {}).get("models_staged"),
            "engine": (report.get("environment") or {}).get("engine_version") if report else None,
            "problems": problems,
        }
        if report is not None:
            (bdir / "klt-report.json").write_text(json.dumps(harness.sanitise_report(report), indent=1))
            save_traces(bench, bdir, results, arts, report)
        out = {p.corner_id: {"key": list(p.key), "figures": figure_fields(bench, results[p.key]) if p.key in results else {"valid": False, "reason": "not simulated"}}
               for p in points}
        for p in points:
            figures.setdefault(p.key, {})[bench] = out[p.corner_id]["figures"]
        if problems:
            log(f"  {bench}: {len(problems)} problem(s)")
            for pr in problems:
                log(f"    - {pr}")
        cp.write_text(json.dumps(dict(identity, job=jobs[bench], figures=out, problems=problems), indent=1))
    return {"origin": dut.origin, "dut_text_sha256": sha256_text(dut.text),
            "sim_client_klt": harness.klt_version(), "pins": dut.pins, "points": [{"corner_id": p.corner_id, "key": list(p.key), "binds": list(p.binds)} for p in points],
            "figures": {p.corner_id: figures[p.key] for p in points if p.key in figures}, "jobs": jobs,
            "document": document(points, figures)}


def save_traces(bench: str, bdir: Path, results: dict, arts: dict, report: dict) -> None:
    """Keep, under `<bench>/out`'s own corner directories, the per-point trace in
    the committed experiments' own `.dat` formats (full precision, re-derivable)."""
    for k, m in results.items():
        c = next((c for c in report.get("corners", []) if G.point_key(c) == k), None)
        if c is None:
            continue
        d = Path(c["artifacts"]["raw"]).parent if (c.get("artifacts") or {}).get("raw") else None
        if d is None:
            continue
        if bench == "ac" and m.valid:
            a = arts[k]
            np.savetxt(d / "trace.dat", np.column_stack([a["freq"], a["h"].real, a["h"].imag, a["vdiff"].real, a["vdiff"].imag]),
                       header="freq_hz re(vout/vdiff) im(vout/vdiff) re(vdiff) im(vdiff)")
        elif bench != "ac":
            vcm = float(c["supply_v"].get("vcm", k[2] / 2))
            S.save_point_data(bench, m, d / "trace.dat", vcm=vcm)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("netlist", type=Path, help="the DUT netlist to measure (the final argument klt pex appends)")
    ap.add_argument("--smoke", action="store_true", help="the nominal point only")
    ap.add_argument("--backend", help="klt sim backend (default: $KLT_PEX_BACKEND, else $KLT_SIM_BACKEND, else klt's own)")
    ap.add_argument("--work", type=Path, help="work directory (default: $KLT_PEX_ARTIFACTS_DIR, else a temporary one)")
    args = ap.parse_args(argv)

    points = (NOMINAL_POINT,) if args.smoke else BINDING_POINTS
    backend = (args.backend or ("local" if args.smoke else None) or os.environ.get("KLT_PEX_BACKEND")
               or os.environ.get("KLT_SIM_BACKEND") or None)
    side = os.environ.get("KLT_PEX_SIDE", "adhoc")
    work = args.work or (Path(os.environ["KLT_PEX_ARTIFACTS_DIR"]) if os.environ.get("KLT_PEX_ARTIFACTS_DIR") else None)
    if work is None:
        import tempfile

        work = Path(tempfile.mkdtemp(prefix=f"post-layout-{side}-"))
    if os.environ.get("KLT_PEX_NETLIST") and Path(os.environ["KLT_PEX_NETLIST"]).resolve() != args.netlist.resolve():
        log(f"warning: $KLT_PEX_NETLIST disagrees with the argument; measuring the argument")
    log(f"[{side}] {args.netlist} -> {work}")
    document = sys.stdout
    sys.stdout = sys.stderr
    try:
        leg = measure(load_dut(args.netlist), points, work, backend)
        leg["netlist_sha256"] = hashlib.sha256(args.netlist.read_bytes()).hexdigest()
        (work / "figures.json").write_text(json.dumps(leg, indent=1))
        bad = [f"{b}: {p}" for b, j in leg["jobs"].items() for p in j["problems"]]
        for c in leg["document"]["corners"]:
            log(f"[{side}] {c['corner_id']}: " + "  ".join(
                f"{m['name']}={m['value']:.6g}" if m["value"] is not None else f"{m['name']}=INVALID"
                for m in c["measurements"]))
        if bad:
            log(f"[{side}] INCOMPLETE: {len(bad)} problem(s); figures.json keeps what was measured")
            return 2
    finally:
        sys.stdout = document
    print(json.dumps(leg["document"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
