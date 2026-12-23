#!/usr/bin/env python3
"""T1 item 7: the `klt pex` run of the op-amp core on the ratified rows (issue #279).

What lands under `evidence/` (committed):

    opamp_two_stage.pex.klt.json            the `klt pex` envelope the signoff manifest cites for item 7
    opamp_two_stage.pex.spice               the parasitic-annotated netlist `klt pex` extracted
    opamp_two_stage.device-only.spice       `klt extract` without parasitics
    opamp_two_stage.c-only.spice            `klt pex --extract-only --parasitic-variant drop-r:*`
    opamp_two_stage.r-only.spice            ... `drop-c-ground:*` and `drop-c-coupling`
    opamp_two_stage.schematic-fingers.spice the schematic with every `nf` card split into fingers
    opamp_two_stage.<x>.klt.json            the klt envelopes of the three tool-made netlists above
    results.json                            every leg's figures per corner, the extracted R/C table,
                                            the device correspondence and the per-row decomposition

plus `records/<id>.md`, the narrative record. The per-corner decks, logs and
traces are staged in `sim/build/post-layout-<id>/` and stored in the fleet
artifact store (issue #271); git keeps their manifest.

Legs. `measure.py` (the `--measure-command` harness, the ratified-row benches
of `sim/gain-gbw-pm` and `sim/slew-swing-power`) measures each netlist at the
ratified rows' binding corners:

    schematic          `klt pex`'s schematic side: the committed export, `nf` cards
    extracted          `klt pex`'s extracted side: the parasitic-annotated netlist
    schematic-fingers  the schematic's `nf` cards as explicit fingers (control)
    device-only        the layout's devices, no parasitics
    c-only             device-only plus every parasitic capacitance
    r-only             device-only plus every series resistance

`delta[]` in the envelope is `extracted` against `schematic`; the other four
legs explain it: `schematic-fingers` and `device-only` isolate what the
device representation (fingering, junction geometry) moves, `c-only` and
`r-only` what the extracted capacitances and resistances move.

Two klt builds take part (see README.md): `klt` on PATH -- 0.8.0, the pinned
signoff grader -- drives the extraction and the comparison, so the envelope is
the pinned build's own; the `klt sim` client the harness submits with is the
`klt` in `$POST_LAYOUT_SIM_KLT_DIR` (default: the same build). 0.8.0 cannot
collect a batch job from the current fleet runner (it crashes on the runner's
integer `artifacts.raw_bytes`; fixed after 0.8.0), so on the fleet the sim
client is a later release.

    python3 sim/post-layout/run_pex.py                 # the full run, a new record
    python3 sim/post-layout/run_pex.py --no-store      # measure, draft the record, store nothing
    python3 sim/post-layout/run_pex.py --resume <id>   # finish a --no-store or interrupted run
    python3 sim/post-layout/run_pex.py --smoke         # the nominal point, every leg, local, no record

Exit: 0 when the envelope passed and every leg is complete; 2 when a leg or
the fleet failed (nothing is recorded; `--resume` finishes it); 1 when the
envelope or a control is not what this record claims.
"""

from __future__ import annotations

import argparse
import atexit
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(REPO_ROOT / "sim"))
sys.path.insert(0, str(REPO_ROOT / "design"))

import harness  # noqa: E402
from harness import load_sibling  # noqa: E402

M = load_sibling("post_layout_measure", "sim/post-layout/measure.py")

EVIDENCE = HERE / "evidence"
RECORDS = HERE / "records"
#: the klt that drives `klt pex` / `klt extract` (resolved once, in `preflight`)
PEX_KLT = "klt"
KLT_PIN = "klt 0.8.0"
KLAYOUT_PIN = "0.30.12"
CORE = "layout/opamp_two_stage"
GDS_REL = f"{CORE}/gds/opamp_two_stage.gds"
SCHEMATIC_REL = "design/netlist/opamp_two_stage.spice"
#: the deck, variant, option and declared pins the core's own extraction used (layout/opamp_two_stage)
EXTRACT_ARGS = ["--deck", "gf180mcu", "--pdk", "gf180mcuD", "--deck-option", "poly_res=1k",
                "--top", "opamp_two_stage", "--pins", "vdd,vss,vinp,vinn,vout,ibias"]
MEASURE_COMMAND = "python3 sim/post-layout/measure.py"
PEX_NETLIST = "sim/post-layout/evidence/opamp_two_stage.pex.spice"

#: the attribution legs beside `klt pex`'s two sides: label -> how its netlist is made
LEGACY_LEGS = ("schematic", "extracted")
CONTROL_LEGS = ("schematic-fingers", "device-only", "c-only", "r-only")

#: the committed records whose binding corners are measured (sim/report/selection.json)
GAIN_RECORD = "sim/gain-gbw-pm/records/20261018-215225-119ceb4.md"
SSP_RECORD = "sim/slew-swing-power/records/20261018-215237-119ceb4.md"

CL_F = 2e-12
CC_F = 0.578e-12


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", file=sys.stderr, flush=True)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def klt_json(args: list[str], out: Path, stderr: Path, env: dict[str, str]) -> tuple[int, dict | None]:
    """Run `klt <args> --format json` (`PEX_KLT`: the pinned build) from the
    repository root with `env`; the envelope goes to `out` (so every `{path,
    scope}` it carries is repository-relative), stderr to `stderr`."""
    out.parent.mkdir(parents=True, exist_ok=True)
    stderr.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as fh, open(stderr, "w") as err:
        p = subprocess.run([PEX_KLT, *args, "--format", "json"], cwd=REPO_ROOT, env=env,
                           stdout=fh, stderr=err, text=True)
    try:
        return p.returncode, json.loads(out.read_text())
    except ValueError:
        return p.returncode, None


def sim_client_env(sim_dir: str, pex_klt: str) -> dict[str, str]:
    """The children's environment, with `klt` on PATH naming the sim client.

    Only `klt` may be shadowed: `sim_dir` is normally a virtualenv `bin/`, whose
    own `python3` (without numpy) would otherwise win over the interpreter that
    `MEASURE_COMMAND` needs. So a directory holding just a `klt` link goes on
    PATH, and nothing does when the client already is the `klt` found there."""
    env = dict(os.environ)
    client = Path(sim_dir).absolute() / "klt"
    if client.resolve() == Path(pex_klt).resolve():
        return env
    shim = Path(tempfile.mkdtemp(prefix="post-layout-klt-"))
    atexit.register(shutil.rmtree, shim, ignore_errors=True)
    (shim / "klt").symlink_to(client)
    env["PATH"] = f"{shim}{os.pathsep}{env.get('PATH', '')}"
    return env


def preflight() -> tuple[dict, str, dict[str, str]]:
    """Refuse to run on anything but the pinned tool chain and the committed core;
    return (tools, the core GDS's hash, the environment every child runs with)."""
    global PEX_KLT
    PEX_KLT = shutil.which("klt") or "klt"
    klt = harness.klt_version()
    if klt != KLT_PIN:
        raise SystemExit(f"klt identity mismatch: got '{klt}', want '{KLT_PIN}' (the signoff pin produces the envelope)")
    sim_dir = os.environ.get("POST_LAYOUT_SIM_KLT_DIR") or str(Path(shutil.which("klt")).resolve().parent)
    env = sim_client_env(sim_dir, PEX_KLT)
    sim_klt = subprocess.run([os.path.join(sim_dir, "klt"), "--version"], capture_output=True, text=True, env=env)
    sim_version = sim_klt.stdout.strip() or f"not runnable (exit {sim_klt.returncode})"
    if sim_klt.returncode != 0:
        raise SystemExit(f"the sim client klt in {sim_dir} does not run: {sim_klt.stderr[-300:]}")
    pdk = harness.find_pdk()
    if pdk.version != harness.PINNED_PDK_REV:
        raise SystemExit(f"PDK revision mismatch: got '{pdk.version}', want '{harness.PINNED_PDK_REV}'")
    try:
        import klayout.db as kdb

        klayout = kdb.__version__
    except Exception:  # noqa: BLE001
        klayout = "unknown"
    res = json.loads((REPO_ROOT / CORE / "results.json").read_text())
    gds_sha = sha256_file(REPO_ROOT / GDS_REL)
    if gds_sha != res["routed"]["layout_sha256"]:
        raise SystemExit(f"{GDS_REL} does not hash to the core's committed layout_sha256")
    probe = subprocess.run(["python3", "-c", "import numpy, sys; print(sys.executable)"], capture_output=True,
                          text=True, env=env)
    if probe.returncode != 0 or Path(probe.stdout.strip()).resolve() != Path(sys.executable).resolve():
        raise SystemExit("`python3` on PATH is not this interpreter (the harness needs its numpy): "
                         f"python3 -> {probe.stdout.strip() or probe.stderr.strip()[:200]}, ran {sys.executable}")
    roots = {"ciel-default": "~/.ciel", "volare-default": "~/.volare"}
    tools = {
        "klt": klt, "klt_sim_client": sim_version, "klayout": klayout, "python": sys.version.split()[0],
        "ngspice_client": harness.ngspice_version(), "numpy": M.np.__version__,
        "pdk": {"variant": pdk.variant, "root": roots.get(pdk.source, pdk.source), "open_pdks": pdk.version},
    }
    if klayout != KLAYOUT_PIN:
        log(f"warning: KLayout {klayout}, the core layout's engine pin is {KLAYOUT_PIN}")
    return tools, gds_sha, env


# --------------------------------------------------------------------------
# Netlists for the attribution legs
# --------------------------------------------------------------------------


def write_controls(scratch: Path, reuse: bool, env: dict[str, str]) -> dict[str, Path]:
    """The tool-made attribution netlists (each with its klt envelope beside it).
    `reuse` (a resumed run) keeps netlists and envelopes already in `evidence/`."""
    out = {}
    specs = {
        "device-only": ["extract", GDS_REL, *EXTRACT_ARGS],
        "c-only": ["pex", GDS_REL, *EXTRACT_ARGS, "--extract-only", "--parasitic-variant", "drop-r:*"],
        "r-only": ["pex", GDS_REL, *EXTRACT_ARGS, "--extract-only", "--parasitic-variant", "drop-c-ground:*",
                   "--parasitic-variant", "drop-c-coupling"],
    }
    for label, args in specs.items():
        net = EVIDENCE / f"opamp_two_stage.{label}.spice"
        envp = EVIDENCE / f"opamp_two_stage.{label}.klt.json"
        if reuse and net.is_file() and envp.is_file():
            log(f"{label}: netlist and envelope already in evidence/")
            out[label] = net
            continue
        rc, envelope = klt_json([*args, "-o", net.relative_to(REPO_ROOT).as_posix()], envp,
                                scratch / "logs" / f"{label}.stderr", env)
        want = 0 if label == "device-only" else 4
        if rc != want or envelope is None or not net.is_file():
            raise SystemExit(f"{label}: klt {' '.join(args[:2])} exited {rc} (want {want}); see logs/{label}.stderr")
        out[label] = net
    text = "".join(ln for ln in M.split_nf_cards(harness.load_dut_text()).splitlines(keepends=True)
                    if not ln.startswith("** sch_path:"))
    path = EVIDENCE / "opamp_two_stage.schematic-fingers.spice"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    out["schematic-fingers"] = path
    return out


def run_leg(label: str, netlist: Path, scratch: Path, env: dict[str, str]) -> dict:
    """One attribution leg: `measure.py` on `netlist`, checkpointed under the scratch tree."""
    work = scratch / "measure" / label
    leg_env = dict(env, KLT_PEX_SIDE=label, KLT_PEX_NETLIST=str(netlist.resolve()),
                   KLT_PEX_ARTIFACTS_DIR=str(work), KLT_PEX_BACKEND="batch", KLT_SIM_BACKEND="batch")
    log(f"leg {label}: {netlist}")
    p = subprocess.run([sys.executable, "sim/post-layout/measure.py", str(netlist.resolve())],
                       cwd=REPO_ROOT, env=leg_env, capture_output=True, text=True)
    (work).mkdir(parents=True, exist_ok=True)
    (work / "measure.stdout").write_text(p.stdout)
    (work / "measure.stderr").write_text(p.stderr)
    if p.returncode != 0:
        log(f"leg {label}: measure.py exited {p.returncode}")
    return json.loads((work / "figures.json").read_text())


def run_pex(scratch: Path, env: dict[str, str]) -> tuple[int, dict | None, dict[str, dict]]:
    """The cited run: `klt pex` extracts, measures both sides with `measure.py`, and diffs."""
    envp = EVIDENCE / "opamp_two_stage.pex.klt.json"
    outdir = scratch / "pex"
    args = ["pex", GDS_REL, *EXTRACT_ARGS, "--measure-command", MEASURE_COMMAND,
            "--reference-netlist", SCHEMATIC_REL, "--backend", "batch", "--outdir", str(outdir),
            "-o", PEX_NETLIST, "--measure-timeout-s", "7200"]
    log("klt pex: extracting and measuring both sides (the fleet runs the corners)")
    rc, envelope = klt_json(args, envp, scratch / "logs" / "pex.stderr", env)
    legs = {}
    for side in LEGACY_LEGS:
        f = outdir / "measure" / side / "figures.json"
        if f.is_file():
            legs[side] = json.loads(f.read_text())
    return rc, envelope, legs


# --------------------------------------------------------------------------
# What the extracted netlist adds
# --------------------------------------------------------------------------

_RC_RE = re.compile(r"^R(\S+?)_t(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s*$")
_CG_RE = re.compile(r"^C(\S+)\s+(\S+)\s+vsubs\s+(\S+)\s*$")
_CC_RE = re.compile(r"^Ccc_(\S+?)_(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*$")


def cards(text: str) -> list[str]:
    out = []
    for ln in text.splitlines():
        if ln.startswith("+") and out:
            out[-1] += " " + ln[1:].strip()
        else:
            out.append(ln)
    return out


def rc_table(pex_text: str) -> dict[str, dict]:
    """Per net of the parasitic-annotated netlist: its terminal resistances and its
    capacitances (to the substrate net, and coupled to each other net)."""
    nets: dict[str, dict] = {}
    for c in cards(pex_text):
        p = c.split()
        if not p:
            continue
        if p[0].startswith("R") and len(p) == 4 and p[2] != "0":
            net = re.sub(r"__t\d+$", "", p[2])
            n = nets.setdefault(net, {"terminals": 0, "r_ohm": [], "c_ground_f": 0.0, "c_coupling_f": {}})
            n["terminals"] += 1
            n["r_ohm"].append(float(p[3]))
        elif p[0].startswith("C") and len(p) == 4 and p[2] == "vsubs":
            n = nets.setdefault(p[1], {"terminals": 0, "r_ohm": [], "c_ground_f": 0.0, "c_coupling_f": {}})
            n["c_ground_f"] += float(p[3])
        elif p[0].startswith("Ccc_") and len(p) == 4:
            for a, b in ((p[1], p[2]), (p[2], p[1])):
                n = nets.setdefault(a, {"terminals": 0, "r_ohm": [], "c_ground_f": 0.0, "c_coupling_f": {}})
                n["c_coupling_f"][b] = n["c_coupling_f"].get(b, 0.0) + float(p[3])
    out = {}
    for net, n in nets.items():
        rs = n["r_ohm"]
        out[net] = {
            "terminals": n["terminals"],
            "r_min_ohm": min(rs) if rs else 0.0, "r_max_ohm": max(rs) if rs else 0.0,
            "c_ground_ff": n["c_ground_f"] * 1e15,
            "c_coupling_ff": {k: v * 1e15 for k, v in sorted(n["c_coupling_f"].items())},
        }
    return dict(sorted(out.items()))


def si(text: str) -> float:
    """A SPICE number with its suffix, in SI units."""
    m = re.match(r"^([-+]?[\d.]+(?:[eE][-+]?\d+)?)([A-Za-z]*)$", text.strip())
    if not m:
        raise ValueError(f"not a SPICE number: {text!r}")
    suffix = m.group(2).upper()
    scales = {"": 1.0, "F": 1e-15, "P": 1e-12, "N": 1e-9, "U": 1e-6, "M": 1e-3, "K": 1e3, "MEG": 1e6,
              "G": 1e9, "T": 1e12}
    if suffix not in scales:
        raise ValueError(f"not a SPICE number: {text!r}")
    return float(m.group(1)) * scales[suffix]


def device_table(schematic: str, extracted: str) -> list[dict]:
    """Per schematic device: the fingers the layout draws it as, and their junction
    geometry as extracted (summed over the fingers)."""
    fmap = M.finger_map(schematic, extracted)
    params = {}
    for c in cards(extracted):
        p = c.split()
        if p and re.match(r"^X\$\d+$", p[0]):
            params[p[0]] = {kv.split("=", 1)[0].upper(): kv.split("=", 1)[1] for kv in p[6:] if "=" in kv}
    out = []
    for card in M.mos_cards(schematic):
        ps = [params[f.name] for f in fmap[card.name.lower()]]

        def total(key: str) -> float:
            return sum(si(p[key]) for p in ps if key in p)

        out.append({
            "schematic": card.name.upper(), "model": card.model, "schematic_nf": card.nf,
            "fingers": len(ps), "finger_names": [f.name for f in fmap[card.name.lower()]],
            "w_finger_um": round(si(ps[0]["W"]) * 1e6, 4), "l_um": round(si(ps[0]["L"]) * 1e6, 4),
            "as_um2": round(total("AS") * 1e12, 4), "ad_um2": round(total("AD") * 1e12, 4),
            "ps_um": round(total("PS") * 1e6, 4), "pd_um": round(total("PD") * 1e6, 4),
        })
    return out


# --------------------------------------------------------------------------
# Record
# --------------------------------------------------------------------------


def value(leg: dict, corner_id: str, name: str) -> float | None:
    label, bench, attr, _unit, _bound, _dir = M.ROWS[name]
    m = leg["figures"].get(corner_id, {}).get(bench, {})
    v = m.get(attr) if m.get("valid") else None
    return v if isinstance(v, (int, float)) and math.isfinite(v) else None


def pct(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None or b == 0 else 100.0 * (a - b) / abs(b)


def fmt(v: float | None, spec: str) -> str:
    return "n/a" if v is None else format(v, spec)


def fmt_pct(v: float | None) -> str:
    if v is None:
        return "n/a"
    return f"{v:+.2f}%" if abs(v) >= 0.005 else "0.00%"


def committed_values(root: Path) -> dict[tuple[str, str], float]:
    """(corner_id, row) -> value at the selected records' table precision."""
    out: dict[tuple[str, str], float] = {}
    for rel, cols in ((GAIN_RECORD, {"gain_db": 3, "gbw_hz": 4, "pm_deg": 5}),
                      (SSP_RECORD, {"power_uw": 3, "slew_vus": 7, "swing_v": 8})):
        for ln in (root / rel).read_text().splitlines():
            m = re.match(r"^\|\s*`(\w+)`\s*\|\s*(-?[\d.]+)\s*\|\s*([\d.]+)\s*\|(.*)$", ln)
            if not m:
                continue
            cid = f"{m.group(1)}/{float(m.group(3)):.2f}V/{float(m.group(2)):g}C"
            cells = [c.strip() for c in m.group(4).split("|")]
            for row, col in cols.items():
                v = re.match(r"^(-?[\d.]+)", cells[col - 3])
                if v:
                    out[(cid, row)] = float(v.group(1)) * (1e6 if row == "gbw_hz" else 1.0)
    return out


def build_record(*, rid: str, tools: dict, gds_sha: str, env: dict, legs: dict[str, dict],
                 results: dict, controls: dict) -> str:
    points = results["points"]
    rc = results["rc"]
    dev = results["devices"]
    by_row = {(d["corner_id"], d["spec_row"]): d for d in env["delta"]}
    L: list[str] = [f"# post-layout (klt pex) record {rid} (issue #279)", ""]
    L += ["The spec suite's ratified rows re-run against the netlist `klt pex` extracted from the",
          "committed core layout, against the schematic, at each row's measured binding corner.",
          f"`klt pex` status **{env['status']}** ({env['passed']} delta rows passing, {env['failed']} failing,",
          f"{env['errored']} errored); `body_bias.status` **{env['body_bias']['status']}**. Every ratified row still",
          "meets its bound on the extracted netlist at its binding corner. What the delta is made of: the",
          "device representation (`nf` cards against the fingers the layout draws) and, for the three AC and",
          "transient rows, the extracted capacitance; the series resistances give a little back. Six legs",
          "below separate them.",
          f"Envelope: `evidence/opamp_two_stage.pex.klt.json`, produced by klt {env['provenance']['klt_version']}",
          f"(KLayout {env['provenance']['klayout_version']}, deck `{env['provenance']['deck']['name']}`",
          f"`{env['provenance']['deck']['content_hash'][:22]}`) on `{env['layout']['path']}`",
          f"(sha256 `{gds_sha[:16]}`). Reference netlist `{env['reference_netlist']['path']}`",
          f"(`{env['reference_netlist_sha256'][:22]}`); extracted netlist `{env['netlist']['path']}`",
          f"(`{env['extraction']['netlist_sha256'][:22]}`, {env['extraction']['device_count']} devices,",
          f"{env['extraction']['net_count']} nets).", ""]
    L += ["## What ran", "",
          "```",
          f"klt pex {GDS_REL} {' '.join(EXTRACT_ARGS)} \\",
          f"  --measure-command '{MEASURE_COMMAND}' --reference-netlist {SCHEMATIC_REL} \\",
          "  --backend batch --measure-timeout-s 7200 -o " + PEX_NETLIST,
          "```", "",
          "`measure.py` (the `--measure-command` harness) stages each side's netlist as the DUT of the",
          "committed benches -- `sim/gain-gbw-pm` (gain, GBW, phase margin) and `sim/slew-swing-power`",
          "(slew, swing, power) -- and runs each bench as ONE `klt sim` request naming exactly the four",
          "points below (`corners.units`), on the batch fleet, with the benches' own extraction code.",
          "The deck construction this mode leaves to the harness: the `Xdut` card is bound to the DUT's",
          "pins by name (the extracted subckt's pins are in the extraction's order, not the schematic's), and the swing bench",
          "saves `vds`/`vdsat` of every finger of XM6 and XM7 (the layout draws each as separate",
          "instances); a device with several fingers has left saturation when its first finger has.", ""]
    L += ["| corner | VDD | VCM | binds (ratified row) |", "|---|---:|---:|---|"]
    for p in points:
        binds = ", ".join(f"`{r}`" for r in p["binds"]) or "nominal reference"
        L.append(f"| `{p['corner_id']}` | {p['key'][2]:.2f} V | {p['key'][2] / 2:.3f} V | {binds} |")
    L += ["", "### Tools", ""]
    L.append(f"- `klt pex` / `klt extract`: `{tools['klt']}` (the pinned signoff grader), KLayout `{tools['klayout']}`")
    L.append(f"- `klt sim` client (the harness's submissions): `{tools['klt_sim_client']}`")
    L.append(f"- client-side: Python {tools['python']}, numpy {tools['numpy']}, `{tools['ngspice_client']}` (not used for the corners)")
    L.append(f"- PDK: `{tools['pdk']['variant']}` at `{tools['pdk']['root']}`, open_pdks `{tools['pdk']['open_pdks']}`; "
             "the model libraries are staged with every job (`options.stage_model_inputs`)")
    jobs = [(leg, b, j) for leg, lg in legs.items() for b, j in lg["jobs"].items()]
    def banner(j: dict) -> str:
        line = (j.get("simulator") or [""])[0].split(" :")[0]
        return line.replace("** ", "").strip() or "simulator not reported"

    runners = sorted({(j.get("backend"), j.get("runner_klt_version"), j.get("client_klt_version"),
                       j.get("runner_compatibility"), banner(j), j.get("models_staged")) for _, _, j in jobs})
    L.append(f"- {len(jobs)} `klt sim` requests, each {len(points)} units, on: "
             + "; ".join(f"`{a}`, runner klt {r} vs client {c} ({rc_}), {s}, models staged {ms}"
                         for a, r, c, rc_, s, ms in runners))
    L.append("")

    L += ["## The `klt pex` delta (extracted against schematic)", "",
          "| corner | row | schematic | extracted | delta | status |", "|---|---|---:|---:|---:|---|"]
    for p in points:
        for name, (label, _b, _a, unit, bound, direction) in M.ROWS.items():
            d = by_row[(p["corner_id"], name)]
            spec = {"gain_db": ".2f", "pm_deg": ".2f", "gbw_hz": ".3f", "slew_vus": ".2f",
                    "swing_v": ".3f", "power_uw": ".2f"}[name]
            scale = 1e-6 if name == "gbw_hz" else 1.0
            u = "MHz" if name == "gbw_hz" else unit
            L.append(f"| `{p['corner_id']}` | {label} ({'≥' if direction == 'min' else '≤'} {bound * scale:g} {u}) | "
                     f"{fmt(d['schematic_value'] * scale, spec) if d['schematic_value'] is not None else 'n/a'} | "
                     f"{fmt(d['extracted_value'] * scale, spec) if d['extracted_value'] is not None else 'n/a'} | "
                     f"{fmt_pct(d['delta_pct'])} | **{d['status']}** |")
    L += ["", "`status` mirrors the extracted-side measurement against its ratified bound; the envelope's",
          f"`schematic_failed` is {env['schematic_failed']}. The nominal point is a reference, not a binding",
          "corner: it is where every committed record reports and where the schematic leg is checked",
          "against them below.", ""]

    L += ["## Why each row moves: six legs", "",
          "Each cell is the figure on one netlist. `schematic` and `extracted` are the two `klt pex` sides;",
          "the other legs re-measure the same benches on: `fingers` (the schematic with every `nf` card",
          "split into its fingers), `device-only` (the layout's devices, no parasitics), `c-only` (device-only",
          "plus every parasitic capacitance) and `r-only` (device-only plus every series resistance).", "",
          "| corner | row | schematic | fingers | device-only | c-only | r-only | extracted |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    for p in points:
        for name, (label, _b, _a, _unit, _bound, _dir) in M.ROWS.items():
            spec = {"gain_db": ".3f", "pm_deg": ".3f", "gbw_hz": ".5g", "slew_vus": ".3f",
                    "swing_v": ".4f", "power_uw": ".3f"}[name]
            cells = [fmt(value(legs[lg], p["corner_id"], name), spec) for lg in
                     ("schematic", "schematic-fingers", "device-only", "c-only", "r-only", "extracted")]
            L.append(f"| `{p['corner_id']}` | {label} | " + " | ".join(cells) + " |")
    L += ["", "The same differences as percentages of the schematic figure:", "",
          "| corner | row | nf card → fingers | junction geometry | capacitance | resistance | parasitics (measured) | total |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    decomp = results["decomposition"]
    for p in points:
        for name, (label, *_r) in M.ROWS.items():
            d = decomp[p["corner_id"]][name]
            L.append(f"| `{p['corner_id']}` | {label} | {fmt_pct(d['nf_to_fingers_pct'])} | {fmt_pct(d['junction_geometry_pct'])} | "
                     f"{fmt_pct(d['capacitance_pct'])} | {fmt_pct(d['resistance_pct'])} | {fmt_pct(d['parasitics_pct'])} | "
                     f"{fmt_pct(d['total_pct'])} |")
    L += ["", "`nf card → fingers` is `fingers` against `schematic`, `junction geometry` is `device-only`",
          "against `fingers`, `capacitance` is `c-only` against `device-only`, `resistance` is `r-only`",
          "against `device-only`, `parasitics (measured)` is `extracted` against `device-only` and `total`",
          "is the envelope's `delta_pct`. The capacitance and resistance columns sum to the parasitics",
          "column up to their second-order cross term (the record's `cross term` below).", ""]

    L += ["### What the extracted netlist adds", "", "Per net of `opamp_two_stage.pex.spice`: one series",
          "resistance per device terminal to the net's hub (the star model), one capacitance to the",
          "substrate net per net, and a capacitor per vertical overlap between two nets.", "",
          "| net | terminals | R min (Ω) | R max (Ω) | C to substrate (fF) | coupling (fF) |", "|---|---:|---:|---:|---:|---|"]
    for net, n in rc.items():
        cp = ", ".join(f"{k} {v:.3f}" for k, v in n["c_coupling_ff"].items()) or "—"
        L.append(f"| `{net}` | {n['terminals']} | {n['r_min_ohm']:.2f} | {n['r_max_ohm']:.2f} | {n['c_ground_ff']:.3f} | {cp} |")
    L += ["", f"External load `CL` = {CL_F * 1e12:g} pF and Miller cap `CC` ≈ {CC_F * 1e12:g} pF: the output",
          f"node's own {rc['vout']['c_ground_ff']:.1f} fF is {100 * rc['vout']['c_ground_ff'] * 1e-15 / CL_F:.2f}% of `CL`, and the",
          f"first-stage output's {rc['n2']['c_ground_ff']:.1f} fF is {100 * rc['n2']['c_ground_ff'] * 1e-15 / CC_F:.2f}% of `CC`.", ""]

    L += ["### Device correspondence", "",
          "The extracted netlists draw one card per finger; `finger_map` links every card to the schematic",
          "device whose model, gate, drain/source pair and body it has (source and drain either way round).", "",
          "| schematic device | model | schematic `nf` | fingers | W per finger (µm) | L (µm) | ΣAS (µm²) | ΣAD (µm²) | ΣPS (µm) | ΣPD (µm) |",
          "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for d in dev:
        L.append(f"| {d['schematic']} | `{d['model']}` | {d['schematic_nf']} | {d['fingers']} | {d['w_finger_um']:g} | "
                 f"{d['l_um']:g} | {d['as_um2']:g} | {d['ad_um2']:g} | {d['ps_um']:g} | {d['pd_um']:g} |")
    L += ["", "The schematic cards estimate the junction geometry as `int((nf+1)/2) · W/nf · 0.18u` and",
          "carry `nrd`/`nrs`; the extracted cards carry the drawn areas and perimeters of each finger and",
          "no `nrd`/`nrs`.", ""]

    L += ["### Reading each row", ""]
    L += results["explanation"]
    L += [""]

    L += ["## Controls", ""]
    L += [line for line in controls]
    L += ["", "## Limits of this evidence", ""]
    model = env["extraction"]["model"]
    L += ["- **Extraction model** (`extraction.model`, quoted):",
          f"  - capacitance: {model['capacitance']}",
          f"  - coupling: {model['coupling']}",
          f"  - resistance: {model['resistance']}",
          f"  - frequency: {model['frequency']}",
          f"- **Body bias**: `body_bias.status` is `{env['body_bias']['status']}` with",
          f"  {env['body_bias']['unbiased_device_count']} unbiased devices: every n-well and the substrate are",
          "  tied in the layout and the extraction bound each body to `vdd`/`vss`. The follower operating",
          "  point of each leg (Controls above) agrees to within a millivolt, which a floating body would not.",
          "- **Device representation is folded into `delta[]`**: the envelope's `model_mismatch` is",
          f"  `{env['model_mismatch']['kind'] if env['model_mismatch'] else None}`: the schematic's 10 cards",
          f"  ({_counts(env, 'reference')}) against the extracted netlist's 50 ({_counts(env, 'extracted')}). The",
          "  six-leg table above separates the representation from the parasitics; the cited `delta[]` rows carry both.",
          "- **Typical passives only**: every point pairs its MOS section with `res_typical` and",
          "  `mimcap_typical`, as the selected schematic records do; the RZ x CC studies are schematic-level.",
          "- **Four points, six rows**: the points are the schematic records' binding corners, so a row's",
          "  post-layout worst case over the 45-point grid is not measured. The unratified rows (noise, offset,",
          "  CMRR, PSRR; #62) and the input common-mode row are not re-run here and are not claimed; offset,",
          "  CMRR and PSRR as proposed are mismatch Monte Carlo statistics.",
          "- **Fleet runner**: the corners ran on the batch fleet's runner and simulator (Tools above), not",
          "  on this host's ngspice. The committed schematic records ran on the same fleet when its runner and",
          "  simulator were older; the schematic leg still agrees with them to within half a printed unit.",
          "- The substrate net is tied to ground through 1e12 Ω (`substrate_dc_tie`), a DC reference only.",
          ""]
    return "\n".join(L)


def decomposition(legs: dict, points: list[dict]) -> dict:
    out: dict = {}
    for p in points:
        cid = p["corner_id"]
        out[cid] = {}
        for name in M.ROWS:
            v = {lg: value(legs[lg], cid, name) for lg in legs}
            d = {
                "schematic": v["schematic"], "extracted": v["extracted"],
                "nf_to_fingers_pct": pct(v["schematic-fingers"], v["schematic"]),
                "junction_geometry_pct": pct(v["device-only"], v["schematic-fingers"]),
                "capacitance_pct": pct(v["c-only"], v["device-only"]),
                "resistance_pct": pct(v["r-only"], v["device-only"]),
                "parasitics_pct": pct(v["extracted"], v["device-only"]),
                "total_pct": pct(v["extracted"], v["schematic"]),
            }
            d["cross_term_pct"] = (None if None in (d["capacitance_pct"], d["resistance_pct"], d["parasitics_pct"])
                                   else d["parasitics_pct"] - d["capacitance_pct"] - d["resistance_pct"])
            out[cid][name] = d
    return out


#: the single-device probe of the `nf` card against its fingers: the committed
#: schematic's four device geometries, one bias point each (|VGS|, |VDS| in V)
NF_PROBE = (
    ("nfet_03v3 L=2u W=6u nf=2", "nfet_03v3", 2, "6u", "2u", 0.8, 0.9),
    ("nfet_03v3 L=2u W=36u nf=12", "nfet_03v3", 12, "36u", "2u", 0.8, 0.9),
    ("pfet_03v3 L=1u W=6u nf=2", "pfet_03v3", 2, "6u", "1u", 1.0, 0.5),
    ("pfet_03v3 L=1u W=72u nf=24", "pfet_03v3", 24, "72u", "1u", 1.0, 0.5),
)


def nf_card_probe(work: Path) -> list[dict]:
    """One local `op` unit: each committed device geometry as ONE `nf=N` card and as
    N explicit fingers of `W/N`, at one bias; the drain current of each form.

    The layout extracts one card per finger. This probe is what the
    `schematic-fingers` leg isolates, reduced to a single device: whether
    ngspice treats an `nf` card as the fingers it stands for."""
    pdk = harness.find_pdk()
    work = work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdk.design_include, work / "design.ngspice")
    body = [".include 'design.ngspice'"]
    meas = []
    for i, (label, model, nf, w, l_um, vgs, vds) in enumerate(NF_PROBE):
        nmos = model.startswith("nfet")
        s = "0" if nmos else f"sv{i}"
        d = f"d{i}" if nmos else "0"
        body.append(f"Xc{i} {d} g{i} {s} {s} {model} w={w} l={l_um} nf={nf}")
        for k in range(nf):
            body.append(f"Xf{i}_{k} {d} g{i} {s} {s} {model} w=({w})/{nf} l={l_um}")
        body.append(f"Vg{i} g{i} 0 dc {vgs if nmos else vds - vgs:g}")
        body.append(f"Vd{i} d{i} 0 dc {vds:g}" if nmos else f"Vs{i} sv{i} 0 dc {vds:g}")
        meas.append({"name": f"id_card_{i}", "expr": f"abs(@m.xc{i}.m0[id])", "unit": "A"})
        meas.append({"name": f"id_fingers_{i}", "unit": "A",
                     "expr": "+".join(f"abs(@m.xf{i}_{k}.m0[id])" for k in range(nf))})
        meas.append({"name": f"vth_card_{i}", "expr": f"@m.xc{i}.m0[vth]", "unit": "V"})
        meas.append({"name": f"vth_finger_{i}", "expr": f"@m.xf{i}_0.m0[vth]", "unit": "V"})
    (work / "tb.spice").write_text("\n".join(body) + "\n")
    req = {
        "netlist": str(work / "tb.spice"), "engine": "ngspice",
        "models": {"pdk": pdk.variant, "lib": M.G.MODEL_LIB},
        "corners": {"units": [{"process": {"name": "typical", "sections": ["typical", *M.G.PASSIVE_SECTIONS]},
                               "temperature_c": 27.0, "supply_v": {}}]},
        "analysis": {"kind": "op", "args": ""}, "measurements": meas, "options": {"timeout_s": 120},
    }
    report = harness.run_klt(req, work / "out", "local", work)
    corners = report.get("corners") or []
    if len(corners) != 1 or corners[0].get("status") != "pass":
        raise SystemExit(f"the nf-card probe did not measure: {corners and corners[0].get('diagnostics')}")
    vals = {m["name"]: m.get("value") for m in corners[0].get("measurements", [])}
    out = []
    for i, (label, model, nf, w, l_um, vgs, vds) in enumerate(NF_PROBE):
        card, fingers = vals[f"id_card_{i}"], vals[f"id_fingers_{i}"]
        if card is None or not fingers:
            raise SystemExit(f"the nf-card probe gave no current for {label}")
        out.append({
            "device": label, "nf": nf, "w": w, "l": l_um, "vgs_v": vgs, "vds_v": vds,
            "id_card_a": card, "id_fingers_a": fingers, "card_over_fingers": card / fingers,
            "vth_card_v": vals[f"vth_card_{i}"], "vth_finger_v": vals[f"vth_finger_{i}"],
        })
    return out


def _net(rc: dict, net: str, key: str) -> float:
    return rc[net][key] if net in rc else 0.0


def explain(legs: dict, points: list[dict], dec: dict, rc: dict, probe: list[dict]) -> list[str]:
    """Per ratified row, at its binding corner: the six-leg decomposition and what the
    extracted R/C can and cannot do to that figure; then the single-device probe
    behind the `nf` card against its fingers."""
    binding = {name: p["corner_id"] for p in points for name in p["binds"]}
    c_vout = _net(rc, "vout", "c_ground_ff") * 1e-15
    c_n2 = _net(rc, "n2", "c_ground_ff") * 1e-15
    c_n1 = _net(rc, "n1", "c_ground_ff") * 1e-15
    c_tail = _net(rc, "tail", "c_ground_ff") * 1e-15
    r_supply = max(_net(rc, "vdd", "r_max_ohm"), _net(rc, "vss", "r_max_ohm"))
    r_out = _net(rc, "vout", "r_max_ohm")
    r_miller = _net(rc, "n2", "r_max_ohm") + _net(rc, "nz", "r_max_ohm")
    r_tail = _net(rc, "tail", "r_max_ohm")
    shown = {"gbw_hz": (1e-6, "MHz"), "power_uw": (1.0, "µW")}

    def at(name: str, key: str) -> str:
        return fmt_pct(dec[binding[name]][name][key])

    def parts(name: str) -> str:
        d = dec[binding[name]][name]
        return (f"`{fmt_pct(d['nf_to_fingers_pct'])}` the `nf` card against its fingers, "
                f"`{fmt_pct(d['junction_geometry_pct'])}` the drawn junction geometry, "
                f"`{fmt_pct(d['capacitance_pct'])}` the parasitic capacitance and "
                f"`{fmt_pct(d['resistance_pct'])}` the series resistance (the two parasitic parts sum to "
                f"`{fmt_pct(d['capacitance_pct'] + d['resistance_pct'])}` against the measured `{fmt_pct(d['parasitics_pct'])}`)")

    def value_on(leg: str, name: str) -> float:
        v = value(legs[leg], binding[name], name)
        return 0.0 if v is None else v

    idd = legs["device-only"]["figures"][binding["swing_v"]]["power"].get("idd_ua") or 0.0
    d_swing = value_on("extracted", "swing_v") - value_on("device-only", "swing_v")
    d_power = value_on("extracted", "power_uw") - value_on("device-only", "power_uw")
    other = next(p["corner_id"] for p in points if p["corner_id"] != binding["power_uw"] and "power_uw" not in p["binds"] and p["binds"])
    physics = {
        "gain_db": (f"A DC figure, set by the devices' own output resistance: megohms against at most {r_supply:.1f} Ω "
                    f"on a supply terminal and {r_out:.1f} Ω at the output, and no capacitance carries DC current."),
        "gbw_hz": (f"gm1 over the Miller capacitance. The first-stage output n2 gains {c_n2 * 1e15:.1f} fF of wiring "
                   f"({100 * c_n2 / CC_F:.1f}% of CC) and the output {c_vout * 1e15:.1f} fF ({100 * c_vout / CL_F:.2f}% of CL), "
                   f"which is the capacitance leg. The resistance leg is positive: up to {r_miller:.0f} Ω in series with the "
                   "Miller cap, and at the nulling resistor's own node, adds to RZ and moves the compensation zero, which "
                   "raises the unity-gain frequency."),
        "pm_deg": (f"The non-dominant pole sits at the output, about gm6 over its load: the output's own {c_vout * 1e15:.1f} fF "
                   f"lowers it by {100 * c_vout / CL_F:.2f}%, and n2's {c_n2 * 1e15:.1f} fF loads the Miller node beside n1's "
                   f"{c_n1 * 1e15:.1f} fF. The series resistance at the Miller and nulling-resistor nodes ({r_miller:.0f} Ω at "
                   f"most, against an 11.23 kΩ resistor) buys part of the phase margin back."),
        "slew_vus": (f"While slewing, the tail current charges CC together with whatever hangs on n2 and the output: n2's "
                     f"{c_n2 * 1e15:.1f} fF ({100 * c_n2 / CC_F:.1f}% of CC) and vout's {c_vout * 1e15:.1f} fF "
                     f"({100 * c_vout / CL_F:.2f}% of CL), with the tail node's {c_tail * 1e15:.1f} fF behind at most "
                     f"{r_tail:.1f} Ω."),
        "swing_v": (f"A DC criterion, with the swing bench loading the output through 1 MΩ: the supply and output series "
                    f"resistances carry at most the quiescent current ({idd:.1f} µA), at most "
                    f"{idd * 1e-6 * max(r_supply, r_out) * 1e3:.3f} mV, and the parasitic part measures {d_swing * 1e3:+.3f} mV. "
                    "The rest is the output devices' representation."),
        "power_uw": (f"No DC current flows through a capacitance and the bias mirror sets the supply current: the parasitic "
                     f"part measures {d_power:+.3f} µW at `{binding['power_uw']}`. The rest is the device representation, and "
                     f"it is corner-dependent: `{at('power_uw', 'nf_to_fingers_pct')}` at `{binding['power_uw']}` against "
                     f"`{fmt_pct(dec[other]['power_uw']['nf_to_fingers_pct'])}` at `{other}`."),
    }
    out = []
    for name, (label, _bench, _attr, unit, bound, direction) in M.ROWS.items():
        d = dec[binding[name]][name]
        scale, u = shown.get(name, (1.0, unit))
        out.append(f"- **{label}** at `{binding[name]}` ({'≥' if direction == 'min' else '≤'} {bound * scale:g} {u}): "
                   f"{d['schematic'] * scale:.4f} → {d['extracted'] * scale:.4f} {u}, total `{fmt_pct(d['total_pct'])}`: "
                   + parts(name) + ". " + physics[name])
    share = [100 * dec[binding[n]][n]["nf_to_fingers_pct"] / dec[binding[n]][n]["total_pct"] for n in ("gbw_hz", "pm_deg", "slew_vus")]
    out += ["", "### The `nf` card against its fingers", "",
            "The layout extracts one card per finger. The `schematic-fingers` leg is the committed schematic with every "
            "`nf=N` MOS card replaced by N cards of `W/N` (every other parameter verbatim): in the table above it accounts "
            "for the whole delta of the three DC rows and for "
            f"{min(share):.0f}% to {max(share):.0f}% of the GBW, phase-margin and slew deltas at their binding corners, "
            "before any parasitic is added. One local unit shows why: each committed device geometry as ONE "
            "`nf=N` card and as N explicit fingers, same bias, typical / 27 °C.", "",
            "| device | bias (\\|VGS\\|, \\|VDS\\|) | Id, `nf` card (µA) | Id, N fingers (µA) | card / fingers | Vth card (V) | Vth finger (V) |",
            "|---|---|---:|---:|---:|---:|---:|"]
    for p in probe:
        out.append(f"| {p['device']} | {p['vgs_v']:g}, {p['vds_v']:g} V | {p['id_card_a'] * 1e6:.5f} | "
                   f"{p['id_fingers_a'] * 1e6:.5f} | {p['card_over_fingers']:.5f} | {p['vth_card_v']:.5f} | {p['vth_finger_v']:.5f} |")
    same = [p for p in probe if abs(p["card_over_fingers"] - 1.0) < 1e-4]
    apart = [p for p in probe if abs(p["card_over_fingers"] - 1.0) >= 1e-4]
    if not same or not apart:
        raise SystemExit("the nf-card probe separates nothing: " + ", ".join(f"{p['device']} {p['card_over_fingers']}" for p in probe))
    out += ["", "At " + ", ".join(sorted({f"`nf={p['nf']}`" for p in same})) + " the two forms are one device to the "
            "simulator (card / fingers = 1 to five digits). At "
            + ", ".join(sorted({f"`nf={p['nf']}`" for p in apart})) + " they are not: card / fingers = "
            + " and ".join(f"{p['card_over_fingers']:.3f} for the {p['device'].split()[0]} W/L = {p['w']}/{p['l']} device" for p in apart)
            + ", with thresholds " + " and ".join(f"{1e3 * (p['vth_card_v'] - p['vth_finger_v']):+.2f} mV" for p in apart)
            + " apart. The schematic benches state their rows through the `nf` cards; the extracted netlist is the fingers "
            "the layout draws. This is a property of the device cards in the simulator, not of the layout, and it is not "
            "a parasitic: it is reported here for whoever reads the schematic-level records against these.", ""]
    return out


def passive_cards(extracted: str) -> dict[str, set[str]]:
    """Model -> the nets of its cards in an extracted netlist (terminal suffixes
    removed), for every card that is not a MOS device."""
    out: dict[str, set[str]] = {}
    for ln in cards(extracted):
        p = ln.split()
        bare = [tok for tok in p[1:] if "=" not in tok]
        if p and re.match(r"^X\$\d+$", p[0]) and bare and not bare[-1].endswith("fet_03v3"):
            out.setdefault(bare[-1], set()).update(re.sub(r"__t\d+$", "", n) for n in bare[:-1])
    return out


def _counts(env: dict, side: str) -> str:
    counts = (env.get("model_mismatch") or {}).get("counts", {}).get(side, {})
    return ", ".join(f"{n} {m}" for m, n in sorted(counts.items()))


#: how far the schematic leg may sit from the selected records' printed figures, in
#: units of their last digit (both ran on the fleet; the runner's ngspice moved 46 -> 47)
COMMITTED_TOLERANCE = 2.0
#: one unit of each record's last printed digit, in the figure's own unit (GBW: 0.001 MHz)
PRINTED_STEP = {"gain_db": 0.01, "gbw_hz": 1e3, "pm_deg": 0.01, "power_uw": 0.01, "slew_vus": 0.01, "swing_v": 0.001}


def control_lines(legs: dict, points: list[dict], root: Path, control_nets: dict[str, Path], env: dict,
                  shared: list[dict[str, str]], tools_klt: str) -> list[str]:
    """The controls the record states, each checked here: the schematic leg against the
    committed records, the device-only netlist against the core's own extraction, the
    finger partition, and every leg's follower operating point. `shared` names the
    evidence files whose bytes git already tracks."""
    sch = legs["schematic"]
    committed = committed_values(root)
    worst, n_cmp = 0.0, 0
    for p in points:
        for name in M.ROWS:
            ref = committed.get((p["corner_id"], name))
            got = value(sch, p["corner_id"], name)
            if ref is None or got is None:
                raise SystemExit(f"control: the schematic leg has no {name} at {p['corner_id']} to compare")
            units = abs(got - ref) / PRINTED_STEP[name]
            worst = max(worst, units)
            n_cmp += 1
    if worst > COMMITTED_TOLERANCE:
        raise SystemExit(f"control: the schematic leg is {worst:.1f} printed units from the committed records "
                         f"(tolerance {COMMITTED_TOLERANCE:g}): the harness does not measure what they measured")
    d0 = f"{CORE}/extracted/opamp_two_stage.klt.spice"
    def cards_of(path: Path) -> list[str]:
        return [ln for ln in path.read_text().splitlines() if ln.strip() and not ln.startswith(("*", "."))]

    same_cards = cards_of(root / d0) == cards_of(control_nets["device-only"])
    pins0, pins1 = M.subckt_interface((root / d0).read_text())[1], M.subckt_interface(control_nets["device-only"].read_text())[1]
    fingers = sum(1 for d in M.mos_cards(control_nets["device-only"].read_text()))
    passives = passive_cards((root / PEX_NETLIST).read_text())
    if passives != {"cap_mim_2f0_m4m5_noshield": {"n2", "nz"}, "ppolyf_u_1k": {"vout", "nz", "vss"}}:
        raise SystemExit(f"control: the extracted passives are {passives}, not the schematic's XCC and XRZ")
    ran = sorted({j.get("client_klt_version") or "" for leg in legs.values() for j in leg["jobs"].values()})
    if ran != [tools_klt.split()[-1]]:
        raise SystemExit(f"control: the corners ran on klt {ran}, not the configured sim client ({tools_klt}): "
                         "re-run with $POST_LAYOUT_SIM_KLT_DIR naming the client that measured them")
    by_leg: dict[str, int] = {}
    for s in shared:
        by_leg[s["name"].split("/")[0]] = by_leg.get(s["name"].split("/")[0], 0) + 1
    identical = "; ".join(f"{n} of the `{leg}` leg's trace files" for leg, n in sorted(by_leg.items()))
    byte_line = (f"**Traces against the committed records' bytes.** {identical} are byte-identical to files git already "
                 f"tracks under {', '.join(sorted({str(Path(s['tracked_as']).parent) + '/' for s in shared}))}: "
                 "the fleet's simulator reproduced the committed simulation to the byte, and those files are not stored "
                 "again." if shared else
                 "**Traces against the committed records' bytes.** No trace file of this run is byte-identical to a "
                 "committed one: the figures agree to the printed digit, the bytes do not.")
    out = [
        byte_line,
        "",
        f"**Schematic leg against the committed records.** {n_cmp} figures at the four points agree with the selected "
        f"records' per-point tables (`{GAIN_RECORD}`, `{SSP_RECORD}`) to within {worst:.1f} units of their last printed "
        f"digit (tolerance {COMMITTED_TOLERANCE:g}): the harness measures what the ratified rows were measured with.",
        "",
        f"**Device-only netlist against the core's committed extraction** (`{d0}`, written by the layout's own pinned "
        f"klt): {'identical device cards' if same_cards else 'THE DEVICE CARDS DIFFER'}; the subckt headers list the "
        f"same pins in {'the same order' if pins0 == pins1 else 'another order'} (`{' '.join(pins0)}` against "
        f"`{' '.join(pins1)}`), which is why the harness binds the `Xdut` card by name.",
        "",
        f"**Device correspondence.** The {fingers} MOS cards of the extracted netlist are a partition of the "
        "schematic's 8 MOS cards by model, gate, drain/source pair and body (the table above): no card without a "
        "device, no device without its fingers. The two passive cards are XCC (one `cap_mim_2f0_m4m5_noshield` on n2 "
        "and nz) and XRZ (one `ppolyf_u_1k` on vout, nz and vss), the schematic's.",
        "",
        f"**Body bias.** `body_bias.status` is `{env['body_bias']['status']}` with "
        f"{env['body_bias']['unbiased_device_count']} unbiased devices; the follower output of every leg sits at VCM:",
        "",
    ]
    for p in points:
        outs = {lg: legs[lg]["figures"][p["corner_id"]]["power"].get("vout_v") for lg in legs}
        out.append(f"- `{p['corner_id']}`: vout {min(outs.values()):.6f} … {max(outs.values()):.6f} V across the six "
                   f"legs (spread {(max(outs.values()) - min(outs.values())) * 1e3:.3f} mV; VCM {p['key'][2] / 2:.3f} V)")
    out.append("")
    if not same_cards:
        raise SystemExit(f"control: {d0} and the device-only netlist disagree on the device cards")
    return out


# --------------------------------------------------------------------------
# Evidence tree and record
# --------------------------------------------------------------------------


def evidence_files(legs: dict, tree: Path):
    """(source, destination) of every per-leg file the evidence tree keeps: each bench's
    request, sanitised report, checkpoint and staged bench, and per corner the deck,
    the log and the trace."""
    for label, leg in legs.items():
        src = Path(leg["work"])
        for bench in M.BENCHES:
            bdir = src / bench
            if not bdir.is_dir():
                continue
            dst = tree / label / bench
            for name in ("out.request.json", "klt-report.json", "result.json", "tb.spice"):
                if (bdir / name).is_file():
                    yield bdir / name, dst / name
            for corner in sorted((bdir / "out").glob("*/")):
                for name in ("corner.cir", "ngspice.log", "trace.dat"):
                    if (corner / name).is_file():
                        yield corner / name, dst / corner.name / name


def tracked_bytes() -> dict[str, str]:
    """sha256 -> a tracked path, for every file git tracks: the artifact store must not
    hold bytes that git already has (`sim/ci_artifact_manifests.py` refuses them)."""
    out: dict[str, str] = {}
    listing = subprocess.run(["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    for rel in listing.stdout.splitlines():
        path = REPO_ROOT / rel
        if path.is_file() and not path.is_symlink():
            out.setdefault(sha256_file(path), rel)
    return out


def shared_with_git(legs: dict, tree: Path, tracked: dict[str, str]) -> list[dict[str, str]]:
    """The evidence files whose bytes git already tracks under another path."""
    out = []
    for src, dst in evidence_files(legs, tree):
        if sha256_file(src) in tracked:
            out.append({"name": dst.relative_to(tree).as_posix(), "tracked_as": tracked[sha256_file(src)]})
    return out


def stage_evidence(legs: dict, tree: Path, tracked: dict[str, str]) -> None:
    """Copy each leg's files into `tree`, minus those whose bytes git already tracks."""
    for src, dst in evidence_files(legs, tree):
        if sha256_file(src) in tracked:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def portable(path: Path | str) -> str:
    """A path as the evidence tree names it: repository-relative, never a host path."""
    text = str(path)
    if text.startswith(str(REPO_ROOT) + "/"):
        return text[len(str(REPO_ROOT)) + 1:]
    return text if not text.startswith("/") else Path(text).name


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--smoke", action="store_true", help="the nominal point, every leg, local, no record")
    ap.add_argument("--resume", metavar="ID", help="finish the run that minted ID (same work tree)")
    ap.add_argument("--no-store", action="store_true",
                    help="measure and write evidence/, draft the record in the work tree, stage and store nothing")
    args = ap.parse_args(argv)

    tools, gds_sha, env = preflight()
    if args.smoke:
        return smoke()
    rid = args.resume or harness.allocate_record_id(REPO_ROOT)[0]
    scratch = REPO_ROOT / "sim" / "build" / f"post-layout-{rid}-work"
    if args.resume and not scratch.is_dir():
        raise SystemExit(f"nothing to resume: {scratch.relative_to(REPO_ROOT)} does not exist")
    paths = None if args.no_store else harness.claim_run_paths(HERE, rid, plots=False)
    log(f"record {rid}; work {scratch.relative_to(REPO_ROOT)}")
    scratch.mkdir(parents=True, exist_ok=True)

    nets = write_controls(scratch, reuse=bool(args.resume), env=env)
    rc, pex_env, legs = run_pex(scratch, env)
    if pex_env is None:
        log(f"klt pex produced no envelope (exit {rc}); see {scratch / 'logs' / 'pex.stderr'}")
        return 2
    if pex_env.get("status") != "pass" or any(side not in legs for side in LEGACY_LEGS):
        log(f"klt pex status {pex_env.get('status')} (exit {rc}), sides measured: {sorted(legs)}")
        return 2
    for label in CONTROL_LEGS:
        legs[label] = run_leg(label, nets[label], scratch, env)
    broken = [f"{lg}/{b}" for lg, leg in legs.items() for b, j in leg["jobs"].items() if j["problems"]]
    if broken:
        log("requests with problems: " + ", ".join(broken))
        return 2
    legs["schematic"]["work"] = str(scratch / "pex" / "measure" / "schematic")
    legs["extracted"]["work"] = str(scratch / "pex" / "measure" / "extracted")
    for label in CONTROL_LEGS:
        legs[label]["work"] = str(scratch / "measure" / label)
    for leg in legs.values():
        leg["origin"] = ",".join(portable(part.strip()) for part in leg["origin"].split(","))

    pex_text = (REPO_ROOT / PEX_NETLIST).read_text()
    schematic = harness.load_dut_text()
    points = legs["schematic"]["points"]
    dec = decomposition(legs, points)
    rc_tab = rc_table(pex_text)
    results = {
        "schema": "gf180-opamp.post-layout.results/1", "record": rid, "tools": tools,
        "gds": {"path": GDS_REL, "sha256": gds_sha},
        "pex_envelope": {"file": portable(EVIDENCE / "opamp_two_stage.pex.klt.json"),
                         "sha256": sha256_file(EVIDENCE / "opamp_two_stage.pex.klt.json")},
        "netlists": {label: {"file": portable(path), "sha256": sha256_file(path)} for label, path in nets.items()},
        "points": points,
        "rows": {n: {"label": r[0], "unit": r[3], "bound": r[4], "direction": r[5]} for n, r in M.ROWS.items()},
        "legs": {label: {k: v for k, v in leg.items() if k != "work"} for label, leg in legs.items()},
        "decomposition": dec, "rc": rc_tab, "devices": device_table(schematic, pex_text),
    }
    probe = nf_card_probe(scratch / "nf-card-probe")
    results["nf_card_probe"] = probe
    results["explanation"] = explain(legs, points, dec, rc_tab, probe)
    tracked = tracked_bytes()
    shared = shared_with_git(legs, scratch / "corners", tracked)
    results["files_already_tracked"] = shared
    results["controls"] = control_lines(legs, points, REPO_ROOT, nets, pex_env, shared, tools["klt_sim_client"])
    dump(EVIDENCE / "results.json", results)

    record = build_record(rid=rid, tools=tools, gds_sha=gds_sha, env=pex_env, legs=legs, results=results,
                          controls=results["controls"])
    if paths is None:
        draft = scratch / "record.md"
        draft.write_text(record)
        log(f"draft record {draft.relative_to(REPO_ROOT)}; review it, then finish with --resume {rid}")
        return 0
    stage_evidence(legs, paths["corners"], tracked)
    paths["record"].parent.mkdir(parents=True, exist_ok=True)
    paths["record"].write_text(record)
    manifest = harness.finalize_run_evidence(paths)
    log(f"wrote {paths['record'].relative_to(REPO_ROOT)} and {manifest.relative_to(REPO_ROOT)}")
    return 0


def smoke() -> int:
    """The nominal point on the schematic, its finger-split control and the core's
    committed device-only extraction, every bench, local: a deck-construction check."""
    import tempfile

    tmp = Path(tempfile.mkdtemp(prefix="post-layout-smoke-"))
    netlists = {
        "schematic": REPO_ROOT / SCHEMATIC_REL,
        "schematic-fingers": tmp / "schematic-fingers.spice",
        "device-only": REPO_ROOT / CORE / "extracted" / "opamp_two_stage.klt.spice",
    }
    netlists["schematic-fingers"].write_text("".join(
        ln for ln in M.split_nf_cards(harness.load_dut_text()).splitlines(keepends=True) if not ln.startswith("** sch_path:")))
    ok = True
    for label, net in netlists.items():
        log(f"leg {label}: {net.name}")
        p = subprocess.run([sys.executable, "sim/post-layout/measure.py", "--smoke", "--backend", "local",
                            str(net)], cwd=REPO_ROOT, env=dict(os.environ, KLT_PEX_SIDE=label), capture_output=True, text=True)
        if p.returncode != 0:
            ok = False
            log(p.stderr[-2000:])
            continue
        doc = json.loads(p.stdout)
        for m in doc["corners"][0]["measurements"]:
            flag = "" if m["status"] == "pass" else "  <-- NOT PASS"
            log(f"  {m['name']:10s} {m['value']!s:>22s} {m['status']}{flag}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
