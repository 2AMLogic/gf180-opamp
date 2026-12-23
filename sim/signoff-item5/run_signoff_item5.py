#!/usr/bin/env python3
"""`klt sim` envelopes that GRADE the ratified spec rows, for T1 item 5 (issue #242).

The experiment drivers judge `spec/target-spec.md` in Python and send `klt sim`
no `limits`, so `klt signoff` refuses their reports (`no_limits_checked`). This
runner re-runs the same committed benches on the same 45-point grid with each
ratified bound attached to its measurement as `limits` + `spec_row`, one
request per bench (gain, slew, swing, power), and commits the four envelopes
that `manifests/gf180-opamp.json` cites.

Nothing is re-defined here: benches, staging guards, grid, analyses and bounds
come from `sim/gain-gbw-pm` and `sim/slew-swing-power`. Those drivers stay the
source for margins. Before anything is written, every point's rawfile goes
through their extraction too, and a point `klt` passes but a driver fails (or
whose value disagrees) blocks the run. See README.md.

    python3 sim/signoff-item5/run_signoff_item5.py           # full grid + record
    python3 sim/signoff-item5/run_signoff_item5.py --smoke   # one local point per bench, writes nothing

Exit status: 0 when the evidence is complete, INCLUDING when a row misses its
bound (a miss is a result; the envelope then says `fail`); 1 when it is not
(nothing is written); 2 when a request could not be run or stored.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(REPO_ROOT / "sim"))

import harness as h  # noqa: E402

s = h.load_sibling("slew_swing_power_driver", "sim/slew-swing-power/run_slew_swing_power.py")
g = s.g  # the gain driver, as the slew/swing/power driver loads it

BENCHES = ("gain", "slew", "swing", "power")
TESTBENCH = {"gain": g.TESTBENCH, **{f: s.TESTBENCH[f] for f in ("slew", "swing", "power")}}
CAPACITY_WAIT_S = 600.0

# --------------------------------------------------------------------------
# Limits: each is the drivers' ratified bound, restated for the measured quantity
# --------------------------------------------------------------------------

#: PM = 180 deg + phase(vout) at unity gain. Rounded to 7 digits (2.4e-9 rad stricter).
PHASE_MIN_RAD = round(math.radians(g.PM_MIN_DEG - 180.0), 7)
#: Half of the driver's 20 % -> 80 % span of the 1 V step, about VCM.
SLEW_HALF_SPAN_V = round((s.SLEW_HI_FRAC - s.SLEW_LO_FRAC) * s.SLEW_STEP_V / 2, 9)
SLEW_TIME_MAX_S = round(2 * SLEW_HALF_SPAN_V / (s.SLEW_MIN_VUS * 1e6), 15)
#: i(Vdd) is negative. Exact at the highest supply, stricter below it.
IVDD_MIN_A = -s.POWER_MAX_UW * 1e-6 / max(s.SUPPLIES_V)


def _edge(name: str, kind: str, first: float, last: float) -> dict:
    v = "par('v(vout)-v(vcm)')"
    return {"name": name, "unit": "s",
            "spice": f".meas tran {name} TRIG {v} VAL={first:g} {kind}=1 TARG {v} VAL={last:g} {kind}=1"}


def swing_expr() -> str:
    """Span of vout over the samples where the closed loop still has gain and
    M6 and M7 are saturated: the driver's criterion with a fixed slope
    threshold (mid-range gain is -1) and no interpolation between samples."""
    sat = "".join(f"*(abs(@m.xdut.{d}.m0[vds]) ge abs(@m.xdut.{d}.m0[vdsat]))" for d in ("xm6", "xm7"))
    ok = f"((abs(deriv(v(vout))) ge {s.SWING_FRAC:.5f}){sat})"
    return f"vecmax(v(vout)*{ok}-1e3*(1-{ok}))-vecmin(v(vout)*{ok}+1e3*(1-{ok}))"


#: Measurements the drivers do not request.
EXTRA = {
    "slew": [_edge("trise_s", "RISE", -SLEW_HALF_SPAN_V, SLEW_HALF_SPAN_V),
             _edge("tfall_s", "FALL", SLEW_HALF_SPAN_V, -SLEW_HALF_SPAN_V)],
    "swing": [{"name": "swing_v", "unit": "V", "expr": swing_expr()}],
}


@dataclass(frozen=True)
class Check:
    row: str  # row id in manifests/gf180-opamp.json spec_rows["5"]
    bench: str
    measurement: str
    limits: dict


CHECKS = (
    Check("dc-gain", "gain", "a_first_db", {"min": g.GAIN_MIN_DB}),
    Check("gbw", "gain", "gbw_hz", {"min": g.GBW_MIN_HZ}),
    # max 0: a phase wrapped past -180 deg reads positive and must not pass.
    Check("phase-margin", "gain", "ph_gbw_rad", {"min": PHASE_MIN_RAD, "max": 0.0}),
    # min 0: a TRIG/TARG pair on the wrong crossings reads negative and must not pass.
    Check("slew-rate", "slew", "trise_s", {"min": 0.0, "max": SLEW_TIME_MAX_S}),
    Check("slew-rate", "slew", "tfall_s", {"min": 0.0, "max": SLEW_TIME_MAX_S}),
    Check("output-swing", "swing", "swing_v", {"min": s.SWING_MIN_V}),
    Check("quiescent-power", "power", "ivdd_a", {"min": IVDD_MIN_A}),
)

#: row -> (label, unit, value in spec units from one corner's measurements and VDD, driver verdict)
ROWS = {
    "dc-gain": ("DC gain", "dB", lambda v, vdd: v["a_first_db"],
                lambda m: g.point_passes(m, "dc_gain_db", g.GAIN_MIN_DB)),
    "gbw": ("GBW", "MHz", lambda v, vdd: v["gbw_hz"] / 1e6,
            lambda m: g.point_passes(m, "gbw_hz", g.GBW_MIN_HZ)),
    "phase-margin": ("Phase margin", "deg", lambda v, vdd: 180 + math.degrees(v["ph_gbw_rad"]),
                     lambda m: g.point_passes(m, "pm_deg", g.PM_MIN_DEG)),
    "slew-rate": ("Slew rate (slower edge)", "V/us",
                  lambda v, vdd: 2e-6 * SLEW_HALF_SPAN_V / max(v["trise_s"], v["tfall_s"]),
                  lambda m: s.point_passes(m, "slew")),
    "output-swing": ("Output swing", "Vpp", lambda v, vdd: v["swing_v"], lambda m: s.point_passes(m, "swing")),
    "quiescent-power": ("Quiescent power", "uW", lambda v, vdd: -v["ivdd_a"] * vdd * 1e6,
                        lambda m: s.point_passes(m, "power")),
}

# Agreement with the driver extraction. The gain and power values are already
# cross-checked by the drivers' own analyse functions.
XCHK_SLEW_REL = 0.02
XCHK_SWING_V = 0.02  # two edges, each within one 5 mV sweep sample plus the -3 dB interpolation


def rows_of(bench: str) -> list[str]:
    return list(dict.fromkeys(c.row for c in CHECKS if c.bench == bench))


# --------------------------------------------------------------------------
# Requests
# --------------------------------------------------------------------------


def bench_hash(bench: str) -> str:
    return "sha256:" + hashlib.sha256(TESTBENCH[bench].read_bytes()).hexdigest()


def materialise(bench: str, work: Path, pdk) -> Path:
    """The driver's own staging and guards, then the committed bench verbatim.

    `design.ngspice` and the DUT sit next to it and klt resolves the relative
    includes there, so the envelope's `provenance.input.content_hash` is the
    sha256 of the committed `tb_*.spice`, not of a copy with temporary paths."""
    path = g.materialise(work, pdk) if bench == "gain" else s.materialise(bench, work, pdk)
    path.write_bytes(TESTBENCH[bench].read_bytes())
    return path


def make_request(bench: str, netlist: Path, pdk, corners, temps, supplies) -> dict:
    """The driver's request plus `limits` and `spec_row` on the graded measurements."""
    if bench == "gain":
        req = g.ac_request(netlist, pdk, corners, temps, supplies)
    else:
        req = s.make_request(bench, netlist, pdk, corners, temps, supplies)
    req["measurements"] = [dict(m) for m in req["measurements"] + EXTRA.get(bench, [])]
    by_name = {m["name"]: m for m in req["measurements"]}
    for c in CHECKS:
        if c.bench == bench:
            by_name[c.measurement].update(limits=dict(c.limits), spec_row=c.row)
    return req


# --------------------------------------------------------------------------
# Checks on a returned report
# --------------------------------------------------------------------------


def envelope(report: dict) -> dict:
    """`report` as committed: no driver-private keys, no host paths."""
    rep = json.loads(json.dumps({k: v for k, v in report.items() if not k.startswith("_")})
                     .replace(str(Path.home()), "~"))
    for c in rep.get("corners", []):
        arts = c.get("artifacts") or {}
        c["artifacts"] = {k: Path(v).name if isinstance(v, str) else v for k, v in arts.items()}
    return rep


def envelope_problems(bench: str, rep: dict, want: list) -> list[str]:
    """Why `rep` is not the graded run it claims to be. A missed bound is not a
    problem here: status `fail` is a result."""
    bad: list[str] = []
    if rep.get("status") not in ("pass", "fail"):
        bad.append(f"status is {rep.get('status')!r}, not a verdict")
    seen = h.index_corners(rep, want, bad)
    bad += [f"missing result for {h.fmt_key(k)}" for k in want if k not in seen]
    rollup = {m["name"]: m for m in rep.get("measurements", [])}
    for c in (c for c in CHECKS if c.bench == bench):
        m = rollup.get(c.measurement) or {}
        if m.get("limits") != c.limits or m.get("spec_row") != c.row:
            bad.append(f"{c.measurement}: limits {m.get('limits')} / spec_row {m.get('spec_row')!r}, "
                       f"expected {c.limits} / {c.row!r}")
        for k, corner in seen.items():
            if h.meas(corner).get(c.measurement) is None:
                bad.append(f"{c.measurement}: no value at {h.fmt_key(k)}")
    prov, env = rep.get("provenance") or {}, rep.get("environment") or {}
    if (prov.get("input") or {}).get("content_hash") != bench_hash(bench):
        bad.append(f"input is not the committed {TESTBENCH[bench].name}")
    if h.sha256_text(h.load_dut_text()) not in {f.get("sha256") for f in env.get("netlist_closure") or []}:
        bad.append("the current design/netlist export is not in the simulated netlist closure (stale DUT)")
    if h.PINNED_PDK_REV not in str((prov.get("pdk") or {}).get("version")):
        bad.append(f"PDK {(prov.get('pdk') or {}).get('version')!r} is not the pinned {h.PINNED_PDK_REV}")
    if h.remote_of(rep):
        # `provenance.pdk` describes the client. klt rewrites include names in the staged copy,
        # so follow client library -> staged copy -> what the runner reports it received.
        staged = env.get("staged_model_inputs") or []
        ran = {x.get("name"): x.get("sha256") for x in h.remote_of(rep).get("runner_model_inputs") or []}
        if (env.get("models_lib_sha256") not in {x.get("source_sha256") for x in staged}
                or any(ran.get(x["name"]) != x["sha256"] for x in staged)):
            bad.append("the runner did not simulate the client's model library")
    return bad


def crosscheck(bench: str, report: dict, want: list) -> tuple[dict, list[str]]:
    """Run the driver's rawfile extraction on every point and compare.

    Returns `(artifacts per point, problems)`. klt may be stricter than the
    driver (the power limit is, below 3.63 V) but never more lenient."""
    if bench == "gain":
        results, arts, bad = g.analyse_ac_report(report, want)
    else:
        results, arts, bad = s.analyse_report(bench, report, want)
    corners = {h.point_key(c): c for c in report.get("corners", [])}
    for k, m in results.items():
        vals = h.meas(corners[k])
        status = {x["name"]: x.get("status") for x in corners[k].get("measurements", [])}
        if not m.valid:
            bad.append(f"{h.fmt_key(k)}: driver extraction invalid: {m.reason}")
            continue
        for row in rows_of(bench):
            names = [c.measurement for c in CHECKS if c.row == row]
            if any(vals.get(n) is None for n in names):
                continue  # reported by envelope_problems
            if all(status[n] == "pass" for n in names) and not ROWS[row][3](m):
                bad.append(f"{h.fmt_key(k)}: klt passes {row} but the driver extraction fails it")
            mine = ROWS[row][2](vals, k[2])
            if row == "slew-rate" and abs(mine / m.slew_vus - 1) > XCHK_SLEW_REL:
                bad.append(f"{h.fmt_key(k)}: slew {mine:.3f} V/us vs driver {m.slew_vus:.3f} V/us")
            if row == "output-swing" and abs(mine - m.swing_v) > XCHK_SWING_V:
                bad.append(f"{h.fmt_key(k)}: swing {mine:.4f} V vs driver {m.swing_v:.4f} V")
    return arts, bad


def row_summary(row: str, rep: dict) -> dict:
    """Verdict, pass count, binding corner and its value (spec units) of one row."""
    checks = [c for c in CHECKS if c.row == row]
    worst = []  # (smallest margin of the row's measurements, point, value)
    for c in rep["corners"]:
        ms = {m["name"]: m for m in c["measurements"]}
        k = h.point_key(c)
        worst.append((min(ms[x.measurement]["margin"] for x in checks), k,
                      ROWS[row][2](h.meas(c), k[2]),
                      all(ms[x.measurement]["status"] == "pass" for x in checks)))
    margin, k, value, _ = min(worst, key=lambda t: t[0])
    n = sum(w[3] for w in worst)
    return {"verdict": "PASS" if n == len(worst) else "FAIL", "n_pass": n, "n": len(worst), "binding": k, "value": value}


# --------------------------------------------------------------------------
# Record
# --------------------------------------------------------------------------


def fmt_limits(limits: dict) -> str:
    return ", ".join(f"{k} {v:.8g}" for k, v in limits.items())


def build_record(rid: str, stamp, pdk, envs: dict[str, dict], texts: dict[str, str], walls: dict[str, float]) -> str:
    L = [
        f"# Record {rid}", "",
        f"- **Record ID**: {rid}",
        f"- **Date**: {stamp:%Y-%m-%d %H:%M:%S} UTC",
        "- **Claim**: the six ratified rows of `spec/target-spec.md` Sec. 2, each graded by `klt sim` itself "
        "(`limits` + `spec_row`) over the 45-point grid. Cited by T1 item 5 in `manifests/gf180-opamp.json` (issue #242).",
        f"- **PDK revision**: {pdk.variant}, open_pdks `{pdk.version}` (via {pdk.source})",
        f"- **Tools**: {h.klt_version()}",
        "- **Execution**: one `klt sim` corner-matrix request per bench:",
        *[h.exec_line(b, envs[b], walls[b]) for b in BENCHES],
        f"- **DUT**: `design/netlist/opamp_two_stage.spice`, wrapper-normalised sha256 `{h.sha256_text(h.load_dut_text())}`, "
        f"in full in `netlist-snapshots/{rid}.spice` with the benches and requests",
        "- **Corner matrix**: MOS typical, ff, ss, fs, sf x -40 / 27 / 125 C x VDD 2.97 / 3.30 / 3.63 V (VCM = VDD/2). "
        "Passives are `res_typical` and `mimcap_typical` at every point: no passive-corner coverage. "
        "3.3 V rail only; the 5 V row is not opened.",
        "- **Statistical convention**: N/A, deterministic corners; no mismatch or Monte Carlo.",
        "- **Cross-check**: each point's rawfile also went through the experiment drivers' extraction. Every point was "
        "valid there, no point passed here and failed there, and the values agreed within tolerance "
        "(a disagreement blocks the record).",
        "- **Margins**: use the characterization report. These figures come from `.meas` / `expr`, which read the "
        "sample grid slightly differently from the drivers' rawfile extraction.",
        "", "## Verdicts", "",
        "| Row id | Measurement and limit | Verdict | Points | Value at the binding corner | Binding corner |",
        "|---|---|---|---|---|---|",
    ]
    for row, (_label, unit, _v, _d) in ROWS.items():
        cs = [c for c in CHECKS if c.row == row]
        r = row_summary(row, envs[cs[0].bench])
        lim = "; ".join(f"`{c.measurement}` {fmt_limits(c.limits)}" for c in cs)
        L.append(f"| `{row}` | {lim} | **{r['verdict']}** | {r['n_pass']}/{r['n']} | {r['value']:.4g} {unit} | "
                 f"{h.fmt_key(r['binding'])} |")
    L += ["", "## Envelopes (committed)", "", "| Bench | File | sha256 | Status |", "|---|---|---|---|"]
    L += [f"| {b} | `corners/{rid}/{b}/klt-report.json` | `{h.sha256_text(texts[b])}` | `{envs[b]['status']}` |"
          for b in BENCHES]
    L += ["", "## All 45 points", "",
          "| Process | T (C) | VDD (V) | " + " | ".join(f"{lab} ({u})" for lab, u, _, _ in ROWS.values()) + " |",
          "|---|---|---|" + "---|" * len(ROWS)]
    by = {b: {h.point_key(c): h.meas(c) for c in envs[b]["corners"]} for b in BENCHES}
    for k in by["gain"]:
        vals = {n: v for b in BENCHES for n, v in by[b][k].items()}
        L.append(f"| `{k[0]}` | {k[1]:g} | {k[2]:.2f} | "
                 + " | ".join(f"{f(vals, k[2]):.4g}" for _, _, f, _ in ROWS.values()) + " |")
    return "\n".join(L) + "\n"


def build_snapshot(rid: str, reqs: dict[str, dict]) -> str:
    L = [f"* netlist snapshot for sim/signoff-item5 record {rid} (issue #242)"]
    for b in BENCHES:
        L += [f"* ---- klt request ({b}) ----"]
        L += ["* | " + ln for ln in json.dumps(h.request_for_snapshot(reqs[b]), indent=1).splitlines()]
    L += ["", "* ---- DUT: design/netlist/opamp_two_stage.spice, wrapper-normalised ----", h.load_dut_text()]
    for b in BENCHES:
        L += [f"* ---- testbench: {TESTBENCH[b].relative_to(REPO_ROOT)} (verbatim) ----", TESTBENCH[b].read_text()]
    return "\n".join(L)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def smoke(pdk) -> int:
    print(f"smoke test: {g.NOMINAL} only, local, PDK={pdk.path}")
    proc, temp, vdd = g.NOMINAL
    failed = False
    with tempfile.TemporaryDirectory(prefix="item5-smoke-") as scratch:
        for b in BENCHES:
            wd = Path(scratch) / b
            req = make_request(b, materialise(b, wd, pdk), pdk, [proc], [temp], [vdd])
            try:
                rep = h.run_klt(req, wd / "out", "local", wd)
            except h.KltError as exc:
                print(f"SMOKE TEST FAILED ({b}): {exc}")
                return 1
            bad = envelope_problems(b, rep, [g.NOMINAL])
            bad += crosscheck(b, rep, [g.NOMINAL])[1]
            if bad:
                print(f"SMOKE TEST FAILED ({b}): " + "; ".join(bad))
                failed = True
                continue
            print(f"  {b}: klt status {rep['status']}; " + ", ".join(
                f"{row} {row_summary(row, rep)['value']:.4g} {ROWS[row][1]}" for row in rows_of(b)))
    if failed:
        return 1
    print("smoke test OK (graded and cross-checked; the 45-point verdicts are the full run's job)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--smoke", action="store_true", help="one nominal point per bench, local, no record")
    h.add_batch_args(ap, backend_help="klt execution backend (default: klt's own resolution, e.g. $KLT_SIM_BACKEND)")
    ap.set_defaults(batch_capacity_wait_s=CAPACITY_WAIT_S)
    args = ap.parse_args(argv)
    pdk = h.find_pdk()
    if args.smoke:
        return smoke(pdk)

    want = g.expected_keys(s.CORNERS, s.TEMPS_C, s.SUPPLIES_V)
    rid, stamp = h.allocate_record_id(REPO_ROOT)
    try:
        paths = h.claim_run_paths(HERE, rid, plots=False)
    except h._evidence_store().StoreError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"record {rid}: {len(want)} points x {len(BENCHES)} benches, open_pdks {pdk.version}, {h.klt_version()}")

    with tempfile.TemporaryDirectory(prefix="item5-") as scratch:
        work = Path(scratch)
        reqs = {b: make_request(b, materialise(b, work / b, pdk), pdk, s.CORNERS, s.TEMPS_C, s.SUPPLIES_V)
                for b in BENCHES}
        runs, errors = {}, []
        # Four independent off-host jobs; each thread only waits on its klt client.
        with ThreadPoolExecutor(len(BENCHES) if args.backend != "local" else 1) as pool:
            futures = {b: pool.submit(h.submit_request, b, reqs[b], args, work, units=len(want)) for b in BENCHES}
            for b, fut in futures.items():
                try:
                    runs[b] = fut.result()
                except h.KltError as exc:
                    errors.append(f"{b}: {str(exc)[-600:]}")
        if errors:
            print("ERROR: NO RECORD WRITTEN; request(s) could not be run:\n  " + "\n  ".join(errors), file=sys.stderr)
            return 2

        envs = {b: envelope(rep) for b, (rep, _, _) in runs.items()}
        problems = []
        for b in BENCHES:
            arts, bad = crosscheck(b, runs[b][0], want)
            problems += [f"{b}: {p}" for p in envelope_problems(b, envs[b], want) + bad]
            dest = paths["corners"] / b
            dest.mkdir(parents=True)
            for k, a in arts.items():
                for kind, ext in (("log", "log"), ("deck", "cir")):
                    if a[kind]:
                        shutil.copyfile(a[kind], dest / f"{h.point_stem(k)}.{ext}")
        if problems:
            # Only on a failure: git holds the envelopes, so the store must not.
            for b in BENCHES:
                (paths["corners"] / b / "klt-report.json").write_text(json.dumps(envs[b], indent=1))
            print(f"ERROR: NO RECORD WRITTEN (scratch kept in {paths['corners']}):\n  " + "\n  ".join(problems[:20]),
                  file=sys.stderr)
            return 1

        texts = {b: json.dumps(envs[b], indent=1) + "\n" for b in BENCHES}
        for key, text in (("record", build_record(rid, stamp, pdk, envs, texts, {b: r[2] for b, r in runs.items()})),
                          ("snapshot", build_snapshot(rid, reqs))):
            paths[key].parent.mkdir(parents=True, exist_ok=True)
            paths[key].write_text(text)

    print("  storing per-corner logs and decks...", flush=True)
    try:
        manifest = h.finalize_run_evidence(paths)
    except h._evidence_store().StoreError as exc:
        print(f"ERROR: NO RECORD WRITTEN: {exc}", file=sys.stderr)
        return 2
    for b in BENCHES:
        out = HERE / "corners" / rid / b / "klt-report.json"
        out.parent.mkdir(parents=True)
        out.write_text(texts[b])
    print(f"wrote {paths['record']}, {manifest.name} and {len(BENCHES)} envelopes")
    for row, (label, unit, _, _) in ROWS.items():
        r = row_summary(row, envs[next(c.bench for c in CHECKS if c.row == row)])
        print(f"  {label}: {r['verdict']} ({r['n_pass']}/{r['n']}), {r['value']:.4g} {unit} at {h.fmt_key(r['binding'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
