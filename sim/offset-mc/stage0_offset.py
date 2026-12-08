#!/usr/bin/env python3
"""DR-0007 Stage 0 (issue #62): offset statistics of the retained 45-point
Monte Carlo at the consumers' temperature/supply range -- offline.

Stage 0 of the bounded validation plan in
`spec/decision-records/0007-noise-offset-requirement-basis.md` §5 is
"offline, no simulation, no cost". This script reads committed evidence
only and never runs a simulator, `klt`, the batch fleet or the network:

    sim/offset-mc/corners/20261010-185141-e4be1ac/offset_samples.csv
    sim/offset-mc/corners/20261010-185141-e4be1ac/klt-report.json
    sim/offset-mc/records/20261010-185141-e4be1ac.md
    sim/offset-mc/corners/20261009-072205-96bf3cc/offset_samples.csv   (history)
    sim/offset-mc/records/20261009-072205-96bf3cc.md                    (history)

What it does
------------
1. Integrity of the retained samples, re-applying the driver's extraction
   checks to the committed bytes: header, row count, exactly N samples with
   distinct indices at each of the 45 grid points, grid axes and VCM = VDD/2
   on every row, finite values, the valid follower window, the offset/vout
   cross-check and the seed identities. The CSV is then compared row by row
   -- and byte for byte -- with `run_offset_mc.extract_grid` applied to the
   retained `klt` report.
2. Statistics per grid point with the driver's definitions
   (`run_offset_mc.stats_of`): mean, sample sigma (n-1), 3 sigma,
   |mean| + 3 sigma, skew, excess kurtosis, empirical min/max; and pooled
   over the consumer-relevant temperature/supply subsets (the whole grid --
   both consumers state -40...125 C and 2.97-3.63 V -- plus each
   temperature, supply, MOS corner and T x VDD cell).
3. The grid record's per-point table, headline, T x VDD table and
   measurement fingerprint are checked against the re-derived values; the
   historical 27 C / 3.30 V record's figure is recomputed from its own
   samples (history only).
4. The gap to the consumer figures is reported at the grid's own conditions
   only, each figure labelled historical or descriptive, and the noise
   position is recorded: the bandgap's output band is known (0.1-10 Hz at
   VREF) but its threshold, amplifier share and amplifier-input-to-VREF noise
   gain are open, and the LDO waives its noise row, so no amplifier-referred
   band or bound exists to integrate against and none is invented.

Output (append-only: an existing file is never overwritten with different
bytes; a changed derivation must mint a new directory):

    records/20261010-185141-e4be1ac-stage0/stage0.md
    records/20261010-185141-e4be1ac-stage0/stage0_offset_per_point.csv
    records/20261010-185141-e4be1ac-stage0/stage0_offset_pooled.csv

    (CPython >= 3.12 required: the byte comparison depends on the 3.12 compensated float sum.)
    python3 sim/offset-mc/stage0_offset.py            # write once
    python3 sim/offset-mc/stage0_offset.py --check    # re-derive; compare byte for byte
    python3 sim/offset-mc/stage0_offset.py --stdout   # print the note, write nothing

No numeric offset or noise limit is proposed, ratified or judged here: the
noise and offset rows of `spec/target-spec.md` stay `[TBD]`. Exit 0 when
every check passes and the output is written or current, 1 when a check
fails or the committed output is stale, 2 on a usage error or an
append-only refusal.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import run_offset_mc as r  # noqa: E402

SOURCE_RECORD = "20261010-185141-e4be1ac"
HISTORICAL_RECORD = r.NOMINAL_RECORD
OUT_DIRNAME = f"{SOURCE_RECORD}-stage0"
OUT_NOTE = "stage0.md"
OUT_PER_POINT = "stage0_offset_per_point.csv"
OUT_POOLED = "stage0_offset_pooled.csv"
DR_REL = "spec/decision-records/0007-noise-offset-requirement-basis.md"
EXP_REL = "sim/offset-mc"


CSV_HEADER = ["corner", "temperature_c", "vdd_v", "vcm_v", "sample_index", "rndseed", "mismatch_seed",
              "process_seed", "vout_v", "offset_v"]
HIST_CSV_HEADER = ["corner", "sample_index", "rndseed", "mismatch_seed", "process_seed", "vout_v", "offset_v"]

PER_POINT_COLUMNS = ["corner", "temperature_c", "vdd_v", "vcm_v", "n", "mean_mv", "sigma_mv", "three_sigma_mv",
                     "abs_mean_plus_3sigma_mv", "min_mv", "max_mv", "skew", "ex_kurt"]
POOLED_COLUMNS = ["group", "label", "points", "n", "mean_mv", "sigma_mv", "three_sigma_mv",
                  "abs_mean_plus_3sigma_mv", "min_mv", "max_mv", "skew", "ex_kurt",
                  "worst_point_corner", "worst_point_temperature_c", "worst_point_vdd_v",
                  "worst_point_abs_mean_plus_3sigma_mv"]

CONSUMER_SOURCES = {
    "gf180-ldo": {
        "path": "spec/decision-records/DR-0045-error-amp-slot-offset-divider-noise-answers.md",
        "commit": "7d037302f2d2e07d2890b6741b46275a0af899e1",
        "questions": "Q1–Q3",
    },
    "gf180-bandgap": {
        "path": "design/amplifier-allocation-answers.md",
        "commit": "0cb910b138bf5befec6f7f8a2b15f0347c3dd74a",
        "questions": "Q4–Q6",
    },
}
SOURCES_READ_ON = "2026-12-07"

CONSUMER_FIGURES = {
    "gf180-bandgap": {"label": "historical DUT", "random_3s_v": 0.5319e-3, "systematic_v": None,
                      "offset_to_vref_vv": 16.13, "vcm_v": 0.704704},
    "gf180-ldo": {"label": "descriptive", "random_3s_v": 2.33e-3, "systematic_v": 0.61e-3,
                  "offset_to_vout_vv": 1.5, "vcm_v": 1.20},
}

_HIST_WORST_RX = re.compile(r"^- \*\*Worst corner by \|mean\| \+ 3 sigma\*\*: `(\w+)` \((\d+\.\d+) mV\)", re.M)


class Stage0Error(Exception):
    """An input is missing or unreadable: nothing can be derived (exit 2)."""


class Checks:
    """The note's integrity rows: every check either passes or names its problem."""

    def __init__(self) -> None:
        self.rows: list[tuple[str, str, str]] = []
        self.problems: list[str] = []

    def ok(self, name: str, detail: str = "") -> None:
        self.rows.append((name, "pass", detail))

    def bad(self, name: str, detail: str) -> None:
        self.rows.append((name, "FAIL", detail))
        self.problems.append(f"{name}: {detail}")

    def add(self, passed: bool, name: str, ok_detail: str, bad_detail: str) -> None:
        (self.ok if passed else self.bad)(name, ok_detail if passed else bad_detail)


def _first(items: list[str], limit: int = 3) -> str:
    shown = "; ".join(items[:limit])
    return shown + (f"; … {len(items) - limit} more" if len(items) > limit else "")


def thousands(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _vcm_of() -> dict[float, float]:
    return dict(zip(*r.mc.grid_axes("full")[1:]))


def rel_se_pct(n: int) -> float:
    """Relative standard error of a normal sample sigma, in percent."""
    return 100.0 / math.sqrt(2 * (n - 1))


@dataclass
class Row:
    key: r.Key
    vcm: float
    index: int
    seeds: tuple[int, int, int]
    vout: float
    offset: float


@dataclass
class Samples:
    path: Path
    sha256: str
    nbytes: int
    raw: bytes
    rows: list[Row]
    by_point: dict[r.Key, list[Row]]
    ncols: int = 0
    malformed: list[str] = field(default_factory=list)
    nonfinite: list[str] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)


def _typed(rec: list[str], nominal: bool) -> tuple | None:
    """(key, vcm, index, seeds, vout, offset) of one CSV record in the grid
    format, or (corner, index, seeds, vout, offset) in the nominal format;
    None when a field does not parse as its type."""
    try:
        if nominal:
            return rec[0], int(rec[1]), (int(rec[2]), int(rec[3]), int(rec[4])), float(rec[5]), float(rec[6])
        return ((rec[0], float(rec[1]), float(rec[2])), float(rec[3]), int(rec[4]),
                (int(rec[5]), int(rec[6]), int(rec[7])), float(rec[8]), float(rec[9]))
    except ValueError:
        return None


def load_samples(path: Path, keys: list[r.Key], header: list[str]) -> Samples:
    """A committed per-sample CSV (grid or nominal format) as typed rows.
    Structural defects are recorded on the result (`malformed`, `nonfinite`,
    `unexpected`) for `check_samples` to report; nothing is dropped silently."""
    raw = path.read_bytes()
    sm = Samples(path, hashlib.sha256(raw).hexdigest(), len(raw), raw, [], {k: [] for k in keys}, len(header))
    reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""))
    if next(reader, None) != header:
        sm.malformed.append(f"header is not {header}")
    nominal = header == HIST_CSV_HEADER
    for lineno, rec in enumerate(reader, 2):
        if len(rec) != len(header):
            sm.malformed.append(f"line {lineno}: {len(rec)} fields, expected {len(header)}")
            continue
        t = _typed(rec, nominal)
        if t is None:
            sm.malformed.append(f"line {lineno}: a field does not parse as its type ({','.join(rec)})")
            continue
        if nominal:
            key, vcm, index, seeds, vout, off = (t[0], r.TEMP_C, r.VDD_V), r.VCM_V, t[1], t[2], t[3], t[4]
        else:
            key, vcm, index, seeds, vout, off = t
        if key not in sm.by_point:
            sm.unexpected.append(f"line {lineno}: {r.fmt_key(key)}")
            continue
        if not (math.isfinite(vcm) and math.isfinite(vout) and math.isfinite(off)):
            sm.nonfinite.append(f"line {lineno}: non-finite vout_v/offset_v at {r.fmt_key(key)}")
            continue
        if min(seeds) < 0:
            sm.malformed.append(f"line {lineno}: negative seed at {r.fmt_key(key)}")
            continue
        row = Row(key, vcm, index, seeds, vout, off)
        sm.rows.append(row)
        sm.by_point[key].append(row)
    return sm


def check_samples(sm: Samples, keys: list[r.Key], n: int, vcm_of: dict[float, float], c: Checks, tag: str,
                  recorded: bool = True) -> dict:
    """Counts per point, indices, axes/VCM, the follower window, the
    offset/vout cross-check and the seed identities. Returns the observed
    extremes. `recorded=False` is the nominal-format CSV, which has no
    temperature, supply or VCM column: those are the run's settings, taken from
    the driver constants by the loader, so the point-set and VCM rows say so
    and check only what the file records (corner, seeds, vout, offset)."""
    rows = sm.rows
    want = len(keys) * n
    c.add(not sm.malformed, f"{tag}: every record parses",
          f"{thousands(len(rows))} records x {sm.ncols} columns", _first(sm.malformed))
    if recorded:
        c.add(not sm.unexpected, f"{tag}: no record outside the point set",
              f"every record's corner / T / VDD is one of the {len(keys)} points", _first(sm.unexpected))
    else:
        c.add(not sm.unexpected, f"{tag}: no record outside the corner set",
              f"every record's corner is one of the {len(keys)} corners; the file has no T / VDD column, so "
              f"{r.TEMP_C:g} °C and {r.VDD_V:.2f} V are the run's settings, not checked here", _first(sm.unexpected))
    c.add(not sm.nonfinite, f"{tag}: finite `vout_v` / `offset_v`",
          f"all {thousands(len(rows))} finite", _first(sm.nonfinite))
    c.add(len(rows) == want, f"{tag}: row count", f"{thousands(len(rows))} rows = {len(keys)} points x N={n}",
          f"{len(rows)} rows, expected {want}")
    per = {k: len(sm.by_point[k]) for k in keys}
    off = [f"{r.fmt_key(k)}: {v}" for k, v in per.items() if v != n]
    c.add(not off, f"{tag}: samples per point", f"{len(keys)}/{len(keys)} points carry exactly N={n}", _first(off))
    bad_idx = [r.fmt_key(k) for k in keys if sorted(x.index for x in sm.by_point[k]) != list(range(n))]
    c.add(not bad_idx, f"{tag}: sample indices per point", f"distinct and exactly 0…{n - 1} at every point",
          _first(bad_idx))
    vcm_bad = sum(1 for x in rows if abs(x.vcm - vcm_of[x.key[2]]) > r.TIE_TOL_V)
    if recorded:
        c.add(vcm_bad == 0 and not sm.unexpected, f"{tag}: grid axes and VCM on every record",
              f"{thousands(len(rows))}/{thousands(want)} records; VCM within {r.TIE_TOL_V:g} V of "
              f"{', '.join(f'{v:g}' for v in vcm_of.values())} V (VCM = VDD/2)",
              f"{vcm_bad} records disagree with the commanded VCM")
    else:
        c.add(not sm.unexpected, f"{tag}: run settings (not recorded fields)",
              f"the file records no T, VDD or VCM; {thousands(len(rows))} records are read under the run's "
              f"{r.TEMP_C:g} °C / {r.VDD_V:.2f} V / VCM {r.VCM_V:g} V settings (assumed from the driver "
              f"constants, not verified against a measurement)", "records outside the corner set")
    max_abs = max((abs(x.offset) for x in rows), default=0.0)
    out = sum(1 for x in rows if abs(x.offset) > r.OFFSET_VALID_ABS_V)
    c.add(out == 0, f"{tag}: valid follower window",
          f"|offset| < {r.OFFSET_VALID_ABS_V:g} V on every record (largest {max_abs * 1e3:.3f} mV)",
          f"{out} records outside the window")
    tol = r.XCHK_TOL_V + r.TIE_TOL_V
    max_dev = max((abs(x.offset - (x.vout - x.vcm)) for x in rows), default=0.0)
    c.add(max_dev <= tol, f"{tag}: `offset_v` agrees with `vout_v - vcm_v`" if recorded else
          f"{tag}: `offset_v` agrees with `vout_v` − the assumed run VCM",
          f"largest deviation {max_dev:.1e} V, limit {tol:.1e} V (the driver's {r.XCHK_TOL_V:g} V cross-check "
          f"plus the {r.TIE_TOL_V:g} V VCM tie)", f"largest deviation {max_dev:.3e} V exceeds {tol:.1e} V")
    rnd = {x.seeds[0] for x in rows}
    mis = {x.seeds[1] for x in rows}
    proc = [{x.seeds[2] for x in sm.by_point[k]} for k in keys]
    n_proc = len(set().union(*proc)) if proc else 0
    const = all(len(v) == 1 for v in proc)
    c.add(len(rnd) == len(rows) == want and len(mis) == len(rows) and const and n_proc == len(keys),
          f"{tag}: seed identities",
          f"rndseed {thousands(len(rnd))} distinct; mismatch_seed {thousands(len(mis))} distinct (no sample "
          f"reuses a mismatch draw across points); process_seed constant within each point, {n_proc} distinct "
          f"over {len(keys)} points",
          f"rndseed {len(rnd)} distinct / {len(rows)} rows; mismatch_seed {len(mis)} distinct; process_seed "
          f"constant per point: {const}, {n_proc} distinct")
    return {"max_abs_offset_v": max_abs, "max_xchk_dev_v": max_dev, "distinct_rndseed": len(rnd),
            "distinct_mismatch_seed": len(mis), "distinct_process_seed": n_proc, "xchk_limit_v": tol}


def point_stats(by_point: dict[r.Key, list[Row]], keys: list[r.Key]) -> dict[r.Key, r.Stats]:
    return {k: r.stats_of([x.offset for x in sorted(by_point[k], key=lambda x: x.index)]) for k in keys}


def pooled_stats(by_point: dict[r.Key, list[Row]], keys: list[r.Key]) -> r.Stats:
    """The samples of `keys` concatenated, through the driver's `stats_of`."""
    return r.stats_of([x.offset for k in keys for x in by_point[k]])


def subsets(keys: list[r.Key]) -> list[tuple[str, str, list[r.Key]]]:
    """(group, label, member points) of every pooled subset, in note order."""
    temps, supplies, _ = r.mc.grid_axes("full")
    out = [("grid", "whole grid (both consumers' temperature/supply range)", list(keys))]
    out += [("temperature", f"T = {t:g} °C", [k for k in keys if k[1] == t]) for t in temps]
    out += [("supply", f"VDD = {v:.2f} V", [k for k in keys if k[2] == v]) for v in supplies]
    out += [("corner", f"MOS corner {p}", [k for k in keys if k[0] == p]) for p in r.CORNERS]
    out += [("cell", f"{t:g} °C / {v:.2f} V", [k for k in keys if k[1] == t and k[2] == v])
            for t in temps for v in supplies]
    return out


@dataclass
class Pooled:
    group: str
    label: str
    keys: list[r.Key]
    stats: r.Stats
    worst: r.Key


def pooled_rows(by_point: dict, keys: list[r.Key], stats: dict[r.Key, r.Stats]) -> list[Pooled]:
    out = []
    for group, label, members in subsets(keys):
        out.append(Pooled(group, label, members, pooled_stats(by_point, members),
                          max(members, key=lambda k: stats[k].worst_extreme)))
    return out


def spread_facts(stats: dict[r.Key, r.Stats], pooled: r.Stats) -> tuple[dict, bool]:
    """Between/within split of a pooled sigma, and whether the exact variance
    identity holds for the computed pieces."""
    m = len(stats)
    n = stats[next(iter(stats))].n
    means = [s.mean for s in stats.values()]
    sigs = [s.sigma for s in stats.values()]
    within = statistics.fmean(s.sigma ** 2 * (s.n - 1) / s.n for s in stats.values())
    between = statistics.pvariance(means)
    identity = (within + between) * (m * n) / (m * n - 1)
    rel = abs(pooled.sigma ** 2 - identity) / pooled.sigma ** 2
    mean_sigma = statistics.fmean(sigs)
    return {
        "n_points": m, "n_per_point": n, "n_pooled": m * n,
        "rms_sigma_v": math.sqrt(statistics.fmean(s * s for s in sigs)),
        "mean_sigma_v": mean_sigma, "min_sigma_v": min(sigs), "max_sigma_v": max(sigs),
        "sd_sigma_v": statistics.stdev(sigs),
        "mean_of_means_v": statistics.fmean(means), "sd_means_v": statistics.stdev(means),
        "max_abs_mean_v": max(abs(x) for x in means),
        "expected_sd_means_v": mean_sigma / math.sqrt(n),
        "expected_sd_sigma_v": mean_sigma / math.sqrt(2 * (n - 1)),
        "identity_rel_err": rel,
    }, rel < 1e-9


def render_grid_csv(samples: dict, vcm_of: dict[float, float]) -> str:
    """The text `run_offset_mc.write_grid_csv` writes for `samples` (a parity
    test pins the two together)."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_HEADER)
    for k in r.grid_keys("full"):
        for s in sorted(samples.get(k, []), key=lambda s: -1 if s.index is None else s.index):
            w.writerow([k[0], k[1], k[2], vcm_of[k[2]], s.index, s.seed, s.mismatch_seed, s.process_seed,
                        repr(s.vout_v), repr(s.offset_v)])
    return buf.getvalue()


def _vinp_dev(report: dict, vcm_of: dict[float, float]) -> float:
    """Largest |measured vinp - commanded VCM| over the report's corners."""
    worst = 0.0
    for cor in report.get("corners", []):
        try:
            k = r._point_of(cor)
            vinp = float(r._meas(cor).get("vinp_v"))
        except (KeyError, TypeError, ValueError):
            continue
        if k[2] in vcm_of:
            worst = max(worst, abs(vinp - vcm_of[k[2]]))
    return worst


def check_report(sm: Samples, report: dict, n: int, vcm_of: dict[float, float], c: Checks) -> None:
    """The CSV against the driver's own extraction of the retained report."""
    keys = r.grid_keys("full")
    want = len(keys) * n
    cc = report.get("corner_count")
    counts = {k: report.get(k, 0) for k in ("passed", "failed", "errored", "inconclusive")}
    corners = report.get("corners", [])
    bad_status = sum(1 for cor in corners if cor.get("status") != "pass")
    acct_ok = (cc in (None, want) and len(corners) == want and report.get("status") == "pass"
               and counts["passed"] == want and not any(counts[k] for k in ("failed", "errored", "inconclusive"))
               and bad_status == 0)
    c.add(acct_ok, "klt report: unit accounting",
          f"run status pass, corner_count {cc}, passed {counts['passed']}, failed {counts['failed']}, "
          f"errored {counts['errored']}, inconclusive {counts['inconclusive']}; every one of the "
          f"{thousands(want)} units has status pass",
          f"run status {report.get('status')!r}, corner_count {cc}, {len(corners)} units, passed "
          f"{counts['passed']}, failed {counts['failed']}, errored {counts['errored']}, inconclusive "
          f"{counts['inconclusive']}, {bad_status} unit(s) not pass, for {thousands(want)} expected units")
    samples, problems = r.extract_grid(report, "full", n)
    c.add(not problems, "klt report: driver extraction re-applied (`extract_grid`)",
          f"every unit finite, vinp = commanded VCM, `vos_v` cross-check and follower window valid, "
          f"{n} distinct indices per point", _first(problems))
    mismatched = []
    for k in keys:
        got = sorted(sm.by_point[k], key=lambda x: x.index)
        exp = sorted(samples.get(k, []), key=lambda s: -1 if s.index is None else s.index)
        if len(got) != len(exp):
            mismatched.append(f"{r.fmt_key(k)}: {len(got)} CSV rows vs {len(exp)} report units")
            continue
        for x, s in zip(got, exp):
            if (x.index, x.seeds, x.vout, x.offset) != (s.index, (s.seed, s.mismatch_seed, s.process_seed),
                                                        s.vout_v, s.offset_v):
                mismatched.append(f"{r.fmt_key(k)} sample {x.index}: CSV row differs from the report unit")
                break
    dev = _vinp_dev(report, vcm_of)
    vinp = ("the measured vinp equals the commanded VCM" if dev == 0 else
            f"the measured vinp is within {dev:.1e} V of the commanded VCM")
    c.add(not mismatched, "CSV vs klt report: every row equals its report unit",
          f"{thousands(len(sm.rows))}/{thousands(want)} rows match on index, the three seeds, `vout_v` and "
          f"`offset_v`; {vinp}", _first(mismatched))
    c.add(render_grid_csv(samples, vcm_of).encode("utf-8") == sm.raw, "CSV vs klt report: bytes",
          "the CSV is byte-identical to the driver's `write_grid_csv` rendering of that extraction "
          f"({thousands(len(sm.rows))} records)",
          "the CSV differs from the driver's `write_grid_csv` rendering of that extraction")
    roll = r.grid_rollup_crosscheck(r.grid_stats(samples), report)
    inactive = r.mosfet_active(report) is False
    c.add(not roll and not inactive, "klt report: klt's own per-point rollup",
          "klt's `vos_v` rollup agrees with the re-derived mean and sigma at every point it reports",
          _first(roll + ["klt reports the mosfet family mismatch as structurally inactive"] * inactive))


def _section(text: str, heading: str) -> str:
    """The body of the `## ` section whose heading starts with `heading`."""
    m = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        raise Stage0Error(f"record has no '## {heading}' section")
    return m.group(1)


def _cells(line: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def record_row(k: r.Key, st: r.Stats) -> str:
    """One per-point row exactly as `run_offset_mc.build_grid_record` renders it."""
    return (f"| {k[0]} | {k[1]:g} | {k[2]:.2f} | {st.n} | {r.mv(st.mean)} | {st.sigma*1e3:.3f} | "
            f"{st.three_sigma*1e3:.3f} | {st.worst_extreme*1e3:.3f} | {r.mv(st.vmin)} | {r.mv(st.vmax)} | "
            f"{st.skew:+.2f} | {st.ex_kurt:+.2f} |")


def _hist_row(p: str, st: r.Stats) -> str:
    """One per-corner row exactly as `run_offset_mc.build_record` renders it."""
    return (f"| {p} | {st.n} | {r.mv(st.mean)} | {st.sigma*1e3:.3f} | {st.three_sigma*1e3:.3f} | {r.mv(st.lo)} | "
            f"{r.mv(st.hi)} | {r.mv(st.vmin)} | {r.mv(st.vmax)} | {st.skew:+.2f} | {st.ex_kurt:+.2f} |")


def headline_lines(stats: dict, worst: dict, nominal: dict[str, r.Stats], hist_worst: str) -> list[str]:
    """The record's headline lines, regenerated from `stats` exactly as
    `build_grid_record` renders them."""
    keys = r.grid_keys("full")
    we, ws = worst["extreme"], worst["sigma"]
    nom = {k: st for k, st in stats.items() if k[1] == 27.0 and abs(k[2] - 3.30) < 1e-9}
    kn = max(nom, key=lambda k: nom[k].worst_extreme)
    return [
        f"- **Worst linear 3-sigma offset over the {len(keys)}-point grid**: **{stats[we].worst_extreme*1e3:.3f} mV** at "
        f"`{r.fmt_key(we)}` (mean {r.mv(stats[we].mean)}, sigma {stats[we].sigma*1e3:.3f}, "
        f"3 sigma {stats[we].three_sigma*1e3:.3f})",
        f"- **Worst sigma over the grid**: {stats[ws].sigma*1e3:.3f} mV (3 sigma {stats[ws].three_sigma*1e3:.3f}) "
        f"at `{r.fmt_key(ws)}`",
        f"- **27 C / 3.30 V figure** (record `{HISTORICAL_RECORD}`, recomputed from its committed samples): "
        f"{nominal[hist_worst].worst_extreme*1e3:.3f} mV at `{hist_worst}`; the grid's worst is "
        f"{(stats[we].worst_extreme - nominal[hist_worst].worst_extreme)*1e3:+.3f} mV from it "
        f"(x{stats[we].worst_extreme / nominal[hist_worst].worst_extreme:.3f})",
        f"- This grid's own 27 C / 3.30 V slice: worst {nom[kn].worst_extreme*1e3:.3f} mV at `{kn[0]}`",
    ]


def tvdd_rows(stats: dict) -> list[str]:
    """The record's T x VDD worst-corner table rows, regenerated."""
    temps, supplies, _ = r.mc.grid_axes("full")
    keys = r.grid_keys("full")
    out = []
    for t in temps:
        cells = []
        for v in supplies:
            pts = {k: stats[k] for k in keys if k[1] == t and k[2] == v and k in stats}
            kk = max(pts, key=lambda k: pts[k].worst_extreme)
            cells.append(f"{pts[kk].worst_extreme*1e3:.3f} ({kk[0]})")
        out.append(f"| {t:g} C | " + " | ".join(cells) + " |")
    return out


def parse_record(text: str) -> dict:
    """Header facts and the retained fingerprint inputs of the grid record."""
    fp = re.search(r"^- \*\*Measurement fingerprint\*\*: version (\d+), sha256 `([0-9a-f]{64})`", text, re.M)
    blk = re.search(r"^## Measurement fingerprint inputs\n.*?```json\n(\{.*\})\n```", text, re.S | re.M)
    if not fp or not blk:
        raise Stage0Error(f"{SOURCE_RECORD}.md carries no measurement fingerprint section")
    try:
        inputs = json.loads(blk.group(1))
    except ValueError as exc:
        raise Stage0Error(f"{SOURCE_RECORD}.md: fingerprint inputs are not JSON ({exc})") from None
    dut = re.search(r"wrapper-normalised include `([0-9a-f]+)`", text)
    pdk = re.search(r"^- \*\*PDK\*\*: (\S+) \(open_pdks `([0-9a-f]{40})`\)", text, re.M)
    date = re.search(r"^- \*\*Date\*\*: (\d{4}-\d{2}-\d{2}) \d{2}:\d{2} UTC; commit `([0-9a-f]+)`; issue #(\d+)",
                     text, re.M)
    return {
        "fingerprint_version": int(fp.group(1)), "fingerprint": fp.group(2), "inputs_line": blk.group(1),
        "inputs": inputs, "dut_sha_prefix": dut.group(1) if dut else "?",
        "pdk_variant": pdk.group(1) if pdk else "?", "pdk_rev": pdk.group(2) if pdk else "?",
        "date": date.group(1) if date else "?", "commit": date.group(2) if date else "?",
        "issue": date.group(3) if date else "?",
        "jobs": re.findall(r"`(klt-sim-[0-9a-f]+)`", text),
    }


def check_record(text: str, rec: dict, stats: dict, worst: dict, nominal: dict[str, r.Stats], hist_worst: str,
                 jobs: list[str], c: Checks) -> None:
    """The grid record against the re-derived statistics (display precision),
    its fleet jobs against the report's, and its fingerprint against its own
    retained inputs and the grid the CSV was taken on."""
    keys = r.grid_keys("full")
    lines = [ln for ln in _section(text, "Offset statistics per grid point").splitlines() if ln.startswith("|")]
    got: dict[r.Key, str] = {}
    for ln in lines[2:]:
        cells = _cells(ln)
        if len(cells) >= 3:
            try:
                got[(cells[0], float(cells[1]), float(cells[2]))] = ln
            except ValueError:
                continue
    want = {k: record_row(k, stats[k]) for k in keys}
    bad = [f"{r.fmt_key(k)}: record '{got.get(k, '<missing>')}' vs re-derived '{row}'"
           for k, row in want.items() if got.get(k) != row]
    bad += [f"unexpected row '{ln}'" for k, ln in got.items() if k not in want]
    c.add(not bad and len(lines) == len(keys) + 2, "grid record: per-point table",
          f"{len(keys)} rows x 9 statistics equal the re-derived values at display precision", _first(bad))
    missing = [ln for ln in headline_lines(stats, worst, nominal, hist_worst) if ln not in text]
    c.add(not missing, "grid record: headline",
          "worst |mean|+3σ, worst σ, the 27 °C / 3.30 V slice and the 27 °C / 3.30 V record figure equal the "
          "re-derived values", _first([f"line not found as derived: {ln}" for ln in missing]))
    tv = [ln for ln in _section(text, "Linear 3-sigma offset by temperature and supply").splitlines()
          if ln.startswith("|") and " C |" in ln]
    c.add(tv == tvdd_rows(stats), "grid record: T × VDD worst-corner table", "9 cells equal the re-derived values",
          f"record rows {tv} vs re-derived {tvdd_rows(stats)}")
    c.add(sorted(rec["jobs"]) == sorted(jobs) and bool(jobs), "grid record: fleet jobs equal the report's",
          f"{len(jobs)} job(s): {', '.join(f'`{j}`' for j in jobs)}", f"record names {rec['jobs']}; report names {jobs}")
    line, inputs = rec["inputs_line"], rec["inputs"]
    canon = json.dumps(inputs, sort_keys=True, separators=(",", ":")) == line
    c.add(canon and hashlib.sha256(line.encode()).hexdigest() == rec["fingerprint"],
          "grid record: measurement fingerprint",
          f"sha256 of the retained canonical inputs = `{rec['fingerprint'][:16]}…` (version {rec['fingerprint_version']})",
          "the retained inputs are not canonical JSON or do not hash to the header fingerprint")
    ax = inputs.get("corners") or {}
    mc = inputs.get("monte_carlo") or {}
    temps, supplies, vcms = r.mc.grid_axes("full")
    same = (inputs.get("grid") == "full" and ax.get("process") == r.CORNERS and ax.get("temperature_c") == temps
            and ax.get("supply_v") == supplies and ax.get("vcm_v") == vcms and mc.get("n") == r.MC_N
            and mc.get("seed") == r.MC_SEED and mc.get("vary") == r.MC_VARY
            and inputs.get("experiment") == r.mc.EXPERIMENT)
    c.add(same, "grid record: fingerprinted conditions equal the CSV's",
          "grid `full`, 5 corners x 3 temperatures x 3 supplies with VCM = VDD/2, "
          f"monte_carlo {{n: {r.MC_N}, seed: {r.MC_SEED}, vary: \"{r.MC_VARY}\"}}",
          "the fingerprinted axes or Monte Carlo settings differ from the grid the CSV was taken on")


def check_history(text: str, nominal: dict[str, r.Stats], c: Checks) -> str:
    """The historical 27 C / 3.30 V record's table and worst-corner figure
    against the re-derived statistics. Returns the worst corner's name."""
    worst = max(nominal, key=lambda p: nominal[p].worst_extreme)
    lines = [ln for ln in _section(text, "Offset statistics per corner").splitlines() if ln.startswith("|")]
    want = [_hist_row(p, nominal[p]) for p in r.CORNERS]
    c.add(lines[2:] == want, "historical record: per-corner table",
          f"{len(r.CORNERS)} rows equal the re-derived values at display precision",
          f"record rows {lines[2:]} vs re-derived {want}")
    m = _HIST_WORST_RX.search(text)
    c.add(bool(m) and m.groups() == (worst, f"{nominal[worst].worst_extreme*1e3:.3f}"),
          "historical record: worst-corner figure",
          f"|mean|+3σ {nominal[worst].worst_extreme*1e3:.3f} mV at `{worst}`, as the record states (history only)",
          f"record states {m.groups() if m else 'no figure'}; re-derived "
          f"{nominal[worst].worst_extreme*1e3:.3f} mV at `{worst}`")
    return worst


@dataclass
class Bundle:
    inputs: dict[str, Path]
    shas: dict[str, str]
    sizes: dict[str, int]
    checks: Checks
    stats: dict[r.Key, r.Stats]
    worst: dict[str, r.Key]
    pooled: list[Pooled]
    spread: dict
    nominal: dict[str, r.Stats]
    hist_worst: str
    facts: dict
    rec: dict
    jobs: list[str]
    note: str = ""
    per_point_csv: str = ""
    pooled_csv: str = ""


def _mv(x: float) -> str:
    return f"{x * 1e3:+.3f}"


def _uv(x: float) -> str:
    return f"{x * 1e3:.3f}"


def _s2(x: float) -> str:
    return f"{x:+.2f}"


def _cell(text: str) -> str:
    """Table-cell text: a literal pipe never opens a column."""
    return text.replace("|", "\\|")


def _rel(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def consumer_url(repo: str) -> str:
    s = CONSUMER_SOURCES[repo]
    return f"https://github.com/2AMLogic/{repo}/blob/{s['commit']}/{s['path']}"


def consumer_gaps(worst: dict, stats: dict, grid: r.Stats) -> list[tuple[str, str, str, float, str, float, float]]:
    """(consumer, figure, status label, figure mV, grid statistic, grid mV, ratio grid / consumer)."""
    we = worst["extreme"]
    comparables = [
        ("worst-point 3σ (mismatch only)", stats[we].three_sigma),
        ("worst-point |mean|+3σ", stats[we].worst_extreme),
        ("whole-grid pooled |mean|+3σ", grid.worst_extreme),
    ]
    out = []
    for who, fig in CONSUMER_FIGURES.items():
        for stat_label, value in comparables:
            out.append((who, "input-referred random offset, 3σ", fig["label"], fig["random_3s_v"] * 1e3, stat_label,
                        value * 1e3, value / fig["random_3s_v"]))
        if fig["systematic_v"] is not None:
            largest = max(abs(s.mean) for s in stats.values())
            out.append((who, "systematic offset, worst corner, input-referred", fig["label"], fig["systematic_v"] * 1e3,
                        "largest point |mean| over the grid (sampling-noise-limited; see below)", largest * 1e3, largest / fig["systematic_v"]))
    return out


def render_csv(b: Bundle) -> None:
    vcm_of = _vcm_of()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(PER_POINT_COLUMNS)
    for k in r.grid_keys("full"):
        st = b.stats[k]
        w.writerow([k[0], f"{k[1]:g}", f"{k[2]:.2f}", f"{vcm_of[k[2]]:g}", st.n, repr(st.mean * 1e3),
                    repr(st.sigma * 1e3), repr(st.three_sigma * 1e3), repr(st.worst_extreme * 1e3),
                    repr(st.vmin * 1e3), repr(st.vmax * 1e3), repr(st.skew), repr(st.ex_kurt)])
    b.per_point_csv = buf.getvalue()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(POOLED_COLUMNS)
    for p in b.pooled:
        st = p.stats
        w.writerow([p.group, p.label.replace("°", ""), len(p.keys), st.n, repr(st.mean * 1e3), repr(st.sigma * 1e3),
                    repr(st.three_sigma * 1e3), repr(st.worst_extreme * 1e3), repr(st.vmin * 1e3),
                    repr(st.vmax * 1e3), repr(st.skew), repr(st.ex_kurt), p.worst[0], f"{p.worst[1]:g}",
                    f"{p.worst[2]:.2f}", repr(b.stats[p.worst].worst_extreme * 1e3)])
    b.pooled_csv = buf.getvalue()


def render_note(b: Bundle) -> None:
    L: list[str] = []
    add = L.append
    keys = r.grid_keys("full")
    temps, supplies, vcms = r.mc.grid_axes("full")
    vcm_list = ", ".join(f"{v:g}" for v in vcms)
    n = b.stats[keys[0]].n
    n_units = len(keys) * n
    we, ws = b.worst["extreme"], b.worst["sigma"]
    grid = next(p for p in b.pooled if p.group == "grid").stats
    sp, rec = b.spread, b.rec
    src = f"records/{OUT_DIRNAME}"
    dr_link = f"../../../../{DR_REL}"
    bg, ldo = CONSUMER_FIGURES["gf180-bandgap"], CONSUMER_FIGURES["gf180-ldo"]
    src_lines = [f"  - `{repo}` — [{CONSUMER_SOURCES[repo]['path']}]({consumer_url(repo)}) at "
                 f"`{CONSUMER_SOURCES[repo]['commit'][:12]}` ({CONSUMER_SOURCES[repo]['questions']})."
                 for repo in CONSUMER_SOURCES]
    add(f"# DR-0007 Stage 0 — offset statistics at the consumers' temperature/supply range "
        f"(`{SOURCE_RECORD}`, offline; issue #62)")
    add("")
    add(f"- **What this is**: Stage 0 of [DR-0007]({dr_link}) §5 for the offset row, generated by "
        f"`{EXP_REL}/stage0_offset.py` from committed evidence only: the statistics of the retained 45-point "
        f"mismatch Monte Carlo, re-derived per point and pooled over the consumers' temperature/supply range, "
        f"with integrity checks, the gap to the consumer figures and the noise position. "
        f"**Offline: no simulation, no `klt` run, no fleet submission, no spend, no new measurement.**")
    add(f"- **What it is not**: no numeric offset or noise limit is proposed, ratified or judged here, and "
        f"nothing below is a PASS/FAIL, a tail-yield claim or a consumer-compatibility verdict. The noise and "
        f"offset rows of `spec/target-spec.md` stay `[TBD]` (DR-3 residuals (e1), (e2)). Stage 1/2 of the plan "
        f"need their own operator approval ([DR-0007]({dr_link}) §5, §7).")
    add(f"- **Reproduce**: `python3 {EXP_REL}/stage0_offset.py --check` re-derives this note and both tables "
        f"from the committed inputs and compares byte for byte (exit 0 = current). It needs CPython ≥ 3.12 "
        f"(the CSVs carry full-precision skew and excess kurtosis, which depend on the 3.12 compensated float `sum`); "
        f"an older interpreter exits 2 rather than report the tables stale.")
    add("")
    add("## 1. Provenance (committed inputs, read-only)")
    add("")
    add("| Input | Path | Bytes | sha256 |")
    add("|---|---|---|---|")
    for label, name in (("Retained per-sample offset CSV (45 points × N = 300)", "csv"),
                        ("Retained `klt sim` report of the grid", "report"),
                        ("Grid record", "record"),
                        ("Historical 27 °C / 3.30 V record's samples (history only)", "hist_csv"),
                        ("Historical 27 °C / 3.30 V record (history only)", "hist_record")):
        add(f"| {label} | `{_rel(b.inputs[name])}` | {thousands(b.sizes[name])} | `{b.shas[name]}` |")
    add("")
    add(f"- **Measured object and conditions** are those of the grid record: DUT `design/netlist/opamp_two_stage.spice` "
        f"(wrapper-normalised sha256 prefix `{rec['dut_sha_prefix']}`), {rec['pdk_variant']} "
        f"(open_pdks `{rec['pdk_rev']}`), record dated {rec['date']} at commit `{rec['commit']}` "
        f"(issue #{rec['issue']}), run as {len(b.jobs)} fleet job(s) ({', '.join(f'`{j}`' for j in b.jobs)}); "
        f"unity-gain follower, `Ibias` = 10 µA, DC; "
        f"`monte_carlo = {{n: {r.MC_N}, seed: {r.MC_SEED}, vary: \"{r.MC_VARY}\"}}`; `res_typical` + `mimcap_typical`; "
        f"measurement fingerprint version {rec['fingerprint_version']}, sha256 `{rec['fingerprint']}` (§2).")
    add("- **Pin freshness.** The grid record's PDK pin (open_pdks above) predates the current harness pin "
        "`f6eeac7`. The re-mint `sim/offset-mc/records/20261102-180605-ce516ce.md` ran at `f6eeac7` and its retained "
        "`offset_samples.csv` has the identical sha256 as the CSV above (`67932852…`), so the samples are "
        "unchanged at the current pin; its klt mismatch-activity report reads `active = True`, where the grid "
        "record's reads `active = None` (klt scanned the top-level netlist only). This note's inputs remain the "
        "grid record's.")
    add(f"- **Consumer sources**, read on {SOURCES_READ_ON} at the cited commits (other repositories; quoted, "
        f"not re-derived here):")
    L.extend(src_lines)
    add("")
    add("## 2. Integrity checks")
    add("")
    add("Every check was re-applied to the committed bytes and passes. A failing check writes no note: "
        "`stage0_offset.py` reports it and exits 1.")
    add("")
    add("| # | Check | Result | Observed |")
    add("|---|---|---|---|")
    for i, (name, status, detail) in enumerate(b.checks.rows, 1):
        add(f"| {i} | {_cell(name)} | {status} | {_cell(detail)} |")
    add("")
    add("## 3. Offset statistics per grid point")
    add("")
    add("Unity-gain follower, `vout − vinp`, input-referred. Values in mV; σ is the sample sigma (n−1); skew and "
        "excess kurtosis use population moments — the definitions of every committed record "
        "(`run_offset_mc.stats_of`). The mean contains the systematic offset.")
    add("")
    add("| corner | T (°C) | VDD (V) | VCM (V) | N | mean | σ | 3σ | \\|mean\\|+3σ | min | max | skew | ex.kurt |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k in keys:
        st = b.stats[k]
        add(f"| {k[0]} | {k[1]:g} | {k[2]:.2f} | {_vcm_of()[k[2]]:g} | {st.n} | {_mv(st.mean)} | {_uv(st.sigma)} | "
            f"{_uv(st.three_sigma)} | {_uv(st.worst_extreme)} | {_mv(st.vmin)} | {_mv(st.vmax)} | "
            f"{_s2(st.skew)} | {_s2(st.ex_kurt)} |")
    add("")
    add(f"Values in mV. Machine-readable copy at full precision: `{OUT_PER_POINT}` (same rows).")
    add("")
    add("## 4. Pooled statistics over the consumers' temperature/supply range")
    add("")
    add("Both consumers state the grid's own temperature and supply range — `gf180-ldo`: −40…125 °C, 2.97–3.63 V "
        "over line and temperature (DR-0045 Q1; its 0–50 mA load axis is a system condition with no counterpart in "
        "this bench); `gf180-bandgap`: −40…125 °C, 2.97–3.63 V (DR-0007 §3.1; its answer file names the same range "
        "as requested). The consumer-relevant subset is therefore the **whole grid**; the per-temperature, "
        "per-supply, per-corner and T × VDD slices are pooled as well, so a narrower consumer condition can be "
        "read off without recomputation.")
    add("")
    below = all(p.stats.worst_extreme <= b.stats[p.worst].worst_extreme for p in b.pooled)
    add("Pooling concatenates the samples of the member points, so a pooled σ holds the within-point mismatch "
        "spread *and* the spread of the point means, and the pooled skew / kurtosis mix distributions. A pooled "
        "row describes the retained samples; it is not a bound"
        + (", and here every pooled |mean|+3σ sits below the worst single point of its subset (last column)."
           if below else "; it is not comparable with the worst single point of its subset (last column)."))
    add("")
    add("| Pooled subset | points | N | mean | σ | 3σ | \\|mean\\|+3σ | min | max | skew | ex.kurt | "
        "worst point \\|mean\\|+3σ |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for p in b.pooled:
        st = p.stats
        add(f"| {p.label} | {len(p.keys)} | {thousands(st.n)} | {_mv(st.mean)} | {_uv(st.sigma)} | {_uv(st.three_sigma)} | "
            f"{_uv(st.worst_extreme)} | {_mv(st.vmin)} | {_mv(st.vmax)} | {_s2(st.skew)} | {_s2(st.ex_kurt)} | "
            f"{_uv(b.stats[p.worst].worst_extreme)} (`{r.fmt_key(p.worst)}`) |")
    add("")
    add(f"Values in mV. Machine-readable copy: `{OUT_POOLED}`.")
    add("")
    add(f"- **Between/within split.** The {sp['n_points']} point means have sample SD {sp['sd_means_v']*1e3:.3f} mV "
        f"(sampling alone would give about {sp['expected_sd_means_v']*1e3:.3f} mV if every point shared one mean); "
        f"the largest |mean| is {sp['max_abs_mean_v']*1e3:.3f} mV. The {sp['n_points']} point sigmas span "
        f"{sp['min_sigma_v']*1e3:.3f}–{sp['max_sigma_v']*1e3:.3f} mV, RMS {sp['rms_sigma_v']*1e3:.3f} mV, against a "
        f"sampling scatter of about {sp['expected_sd_sigma_v']*1e3:.3f} mV at N = {sp['n_per_point']}. The "
        f"whole-grid pooled σ ({grid.sigma*1e3:.3f} mV) is the within-point spread and that between-point term "
        f"combined (check {len(b.checks.rows)}: the variance identity closes to {sp['identity_rel_err']:.1e}).")
    temps_sigma = [p.stats.sigma for p in b.pooled if p.group == "temperature"]
    sup_sigma = [p.stats.sigma for p in b.pooled if p.group == "supply"]
    n_slice = next(p for p in b.pooled if p.group == "temperature").stats.n
    add(f"- **Precision.** A σ estimated from N samples carries a relative standard error of about "
        f"{rel_se_pct(n):.1f} % at N = {n} (one point), {rel_se_pct(n_slice):.2f} % at N = {thousands(n_slice)} "
        f"(one temperature or supply) and {rel_se_pct(n_units):.2f} % at N = {thousands(n_units)} (whole grid), "
        f"normal approximation. The pooled σ is {min(temps_sigma)*1e3:.3f}–{max(temps_sigma)*1e3:.3f} mV over the "
        f"three temperatures and {min(sup_sigma)*1e3:.3f}–{max(sup_sigma)*1e3:.3f} mV over the three supplies; "
        f"this note draws no conclusion from their ordering.")
    add("")
    add("## 5. Worst case and the historical figure")
    add("")
    add(f"- **Worst linear 3σ over the {len(keys)} points: {b.stats[we].worst_extreme*1e3:.3f} mV** at "
        f"`{r.fmt_key(we)}` (mean {_mv(b.stats[we].mean)} mV, σ {b.stats[we].sigma*1e3:.3f} mV, "
        f"3σ {b.stats[we].three_sigma*1e3:.3f} mV). This is the figure DR-0007 §1 and issue #62 cite, recomputed "
        f"here from the retained samples.")
    add(f"- **Worst σ: {b.stats[ws].sigma*1e3:.3f} mV** at `{r.fmt_key(ws)}`. The worst of {len(keys)} noisy "
        f"estimates is biased high by a few standard errors; |mean|+3σ is a statistic, not a tail-yield guarantee.")
    hist = b.nominal[b.hist_worst].worst_extreme
    grid_at_nominal = b.stats[b.hist_worst, r.TEMP_C, r.VDD_V].worst_extreme
    add(f"- **Historical figure, cited as history only: {hist*1e3:.3f} mV at `{b.hist_worst}`**, the worst corner "
        f"of the 27 °C / 3.30 V-only five-corner record `{HISTORICAL_RECORD}` (VCM {r.VCM_V:g} V), recomputed from "
        f"its own retained samples; the grid's worst is {(b.stats[we].worst_extreme - hist)*1e3:+.3f} mV from it. "
        f"The nominal-only re-mint at open_pdks `f6eeac7` also reports 15.635 mV at `sf` "
        f"with mismatch activity confirmed. At that same corner, temperature and supply, the grid gives "
        f"{_uv(grid_at_nominal)} mV. The two estimates differ by {abs(hist - grid_at_nominal)*1e3:.2f} mV. "
        f"[Nominal-only re-mint](../20261018-130136-fbdbf60.md)")
    add("")
    add("## 6. Gap to the consumer figures — at the grid's own conditions only")
    add("")
    add("The consumer figures describe each consumer's **own in-tree amplifier**, are input-referred like the "
        "grid statistic, and are quoted from the sources in §1. The two consumers differ in kind. "
        "`gf180-bandgap` **does state an allocation**: any amplifier occupying its slot must meet the "
        "0.5319 mV input-referred random 3σ input-offset allocation of its untrimmed budget (Q4); the figure's "
        "provenance is a historical schematic, and its offset-to-VREF gain was measured on an earlier core "
        "(labelled **historical DUT** there). `gf180-ldo`'s figures are **descriptive** (committed but descriptive: "
        "the in-tree amplifier's budgeted contribution), and it allocates no separate amplifier offset ceiling (DR-0045 Q1).")
    add("")
    add("| Consumer figure | Status | Value (mV) | Grid statistic (this note) | Value (mV) | Ratio grid / consumer |")
    add("|---|---|---|---|---|---|")
    for who, what, label, figure, stat_label, value, ratio in consumer_gaps(b.worst, b.stats, grid):
        add(f"| `{who}` {what} | {label} | {figure:g} | {_cell(stat_label)} | {value:.3f} | {ratio:.1f}× |")
    add("")
    add(f"- `gf180-bandgap` states its figure with the offset-to-VREF gain it was budgeted at: "
        f"{bg['random_3s_v']*1e3:.4f} mV × {bg['offset_to_vref_vv']:g} V/V = "
        f"{bg['random_3s_v']*bg['offset_to_vref_vv']*1e3:.2f} mV at VREF. The table compares input-referred values.")
    add(f"- The LDO's divider gain is 1/β = {ldo['offset_to_vout_vv']:g}. Applying that gain to the worst grid "
        f"|mean|+3σ ({_uv(b.stats[we].worst_extreme)} mV at VCM = {_vcm_of()[we[2]]:g} V) gives "
        f"{ldo['offset_to_vout_vv']*b.stats[we].worst_extreme*1e3:.1f} mV at VOUT. This hypothetical output term "
        "exceeds the LDO's descriptive 18 mV one-sided static allowance. Assessing its ratified ±36 mV "
        "regulator-only window requires offset at the LDO's operating point and the other regulator errors, "
        f"including load regulation. [LDO DR-0045, Q1–Q2]({consumer_url('gf180-ldo')})")
    add(f"- **Operating points differ.** The grid's VCM is VDD/2 ({vcm_list} V). The LDO holds its amplifier "
        f"inputs at {ldo['vcm_v']:.2f} V (DR-0045 Q2); the bandgap reports about {bg['vcm_v']:.4f} V at its "
        f"nominal point only, measured on its earlier core, before the Q2 array change, and unreported over its range (Q6). Whether this block's offset at those operating "
        f"points, without trim, would reach either consumer figure is **unknown**: it has not been measured. "
        f"Section 8 gives the measured common-mode limits for both voltages.")
    add(f"- **Systematic offset.** The {len(keys)} point means have a measured SD of {_uv(sp['sd_means_v'])} mV. "
        f"Their estimated standard errors (point σ/√{n}) average {_uv(sp['expected_sd_means_v'])} mV. "
        f"The largest absolute mean, {_uv(sp['max_abs_mean_v'])} mV, includes sampling variation, "
        "so the table's ratio cannot isolate systematic offset. With mismatch switched off "
        "(`sw_stat_mismatch = 0`), the grid record's deterministic control measures **−0.003 mV** "
        f"at typical / 27 °C / 3.30 V. [Grid record, Controls section](../{SOURCE_RECORD}.md)")
    add("- Every ratio above compares two different circuits at two different input common-mode voltages. No "
        "ratio is a verdict. The bandgap's 0.5319 mV is an allocation for any amplifier in its slot, but the "
        "amplifier target here stays `[TBD]` and compatibility at the bandgap's operating point is **unknown**; "
        "the LDO's figures allocate no ceiling.")
    add("")
    add("## 7. Noise — known output band, no amplifier requirement")
    add("")
    add("DR-0007 §5 Stage 0 also re-integrates the retained noise spectra over each consumer-requested band "
        "\"once Q3/Q5 define it\". The consumers define an output band at most, never an amplifier requirement:")
    add("")
    add("| Consumer | Answer | Source |")
    add("|---|---|---|")
    add(f"| `gf180-ldo` (Q3) | Output noise **not budgeted**: the output-noise row is explicitly waived "
        f"(DR-0004 amendment A11, README note 7). The stretch column names a conditional \"10 Hz–100 kHz µVrms "
        f"row if a consumer asks for one\" with no number, weighting or amplifier share. | "
        f"[DR-0045 § Q3]({consumer_url('gf180-ldo')}) |")
    add(f"| `gf180-bandgap` (Q5) | Output band **0.1–10 Hz at VREF** (known); the threshold is **not budgeted — "
        f"TBD**, awaiting an operator ruling (A6), and the amplifier allocation and the "
        f"amplifier-input-to-VREF noise gain are not stated. Its tracker holds a candidate derivation, "
        f"labelled unratified there. | "
        f"[`design/amplifier-allocation-answers.md` § Q5]({consumer_url('gf180-bandgap')}) |")
    add("")
    add("So the only known band is the bandgap's **0.1–10 Hz at VREF**; what is missing is the amplifier "
        "requirement — a threshold, the amplifier's allocation and the amplifier-input-to-VREF noise gain — and "
        "none is invented here: no threshold, no margin, no figure. Stage 0 of #62 is the offline offset increment, "
        "so the noise integral over 0.1–10 Hz (recomputable from the retained spectra, which start at 0.1 Hz) is "
        "**deferred**, not performed: the retained spectra are untouched and the noise row of "
        "`spec/target-spec.md` stays `[TBD]` (DR-3 residual (e1)).")
    add("")
    add("## 8. Operating-condition limits and what this note does not establish")
    add("")
    add(f"- **Input common mode.** VCM = VDD/2 ({vcm_list} V) at every point. Offset at the consumers' VCM "
        f"remains unmeasured (§6). The matched follower passed at the LDO's {ldo['vcm_v']:.2f} V at all "
        f"45 PVT points, 15 mV above the common lower edge of 1.185 V. The smallest tail-device (XM5) "
        f"saturation margin there was +11.1 mV. The bandgap's nominal {bg['vcm_v']:.4f} V (measured on its earlier core, before the Q2 array change) is below every "
        "measured passing interval (lowest passing sample 0.925 V). A Stage 1 offset comparison at the Q6 "
        "common mode would first need a valid amplifier operating point there. "
        "[Follower input common-mode sweep](../../../input-common-mode/records/20261010-164310-0127eb7.md)")
    add("- **Mismatch scope.** MOS mismatch only (`vary: \"mismatch\"`, `sw_stat_mismatch = 1`); global process "
        "enters through the five MOS corners only. `res_typical` + `mimcap_typical` at every point: the deck "
        "carries no resistor or MIM mismatch, and RZ/CC carry no DC current, so the DC offset does not depend on "
        "them.")
    add("- **Bench.** The unity-gain follower operates at DC with `Ibias` = 10 µA. For open-loop gain A, "
        "the extracted difference is `vout − vinp = Vos·A/(1+A) − VCM/(1+A)`. At the ratified 60 dB floor, "
        "A/(1+A) is 0.999001 (about 0.1 % below unity), and VCM/(1+A) is 1.65 mV at VCM = 1.65 V. "
        "Substituting the minimum gain of 93.79 dB into that formula gives estimates of 33.73 µV at "
        "1.65 V and 37.10 µV at 1.815 V (the highest grid VCM). They are conditional on the deterministic gain: "
        "that record measured 45 PVT points with mismatch off, and the mismatch report records only `vout_v`, "
        f"`vinp_v` and `vos_v`, so the minimum gain over the {thousands(n_units)} mismatch draws is **unknown**. "
        "The bench uses the pre-layout schematic and PDK "
        "identified in §1. [Gain record](../../../gain-gbw-pm/records/20261010-161514-0127eb7.md) "
        "and [summary in `sim/README.md`](../../../README.md)")
    add(f"- **Statistics.** N = {n} per point; all {thousands(n_units)} units are valid, so no failed or invalid "
        f"unit had to be accounted for and nothing was dropped. |mean|+3σ is a statistic, not a demonstrated "
        f"tail yield; the worst of {len(keys)} points is a maximum over noisy estimates; pooled rows mix points (§4).")
    add("- **Seeds.** The per-sample seeds are klt's derivation of base seed 45 and are checked for identity and "
        "distinctness only (§2); they are not re-derived here, because Stage 0 runs no `klt`.")
    add("- **Not established.** No numeric offset or noise limit; no ratification; no PASS/FAIL; consumer "
        "compatibility unknown; reachability without trim at the consumers' operating points unknown. Stage 1 "
        "(offset at the consumer VCM) and Stage 2 (noise at a consumer band) need their own operator approval "
        f"([DR-0007]({dr_link}) §5, §7), and the numeric record opens only after that (§7).")
    add("")
    add("## 9. Reproduce")
    add("")
    add("```")
    add(f"python3 {EXP_REL}/stage0_offset.py --check")
    add("```")
    add("")
    add("## Files")
    add("")
    add(f"- `{src}/{OUT_NOTE}` (this note), `{src}/{OUT_PER_POINT}`, `{src}/{OUT_POOLED}`")
    add(f"- Inputs: `{_rel(b.inputs['csv'])}`, `{_rel(b.inputs['report'])}`, `{_rel(b.inputs['record'])}`; "
        f"history: `{_rel(b.inputs['hist_csv'])}`, `{_rel(b.inputs['hist_record'])}`")
    add("")
    b.note = "\n".join(L)


def build(root: Path = REPO_ROOT) -> Bundle:
    """Run every check on the committed inputs and render the note and both
    tables. Never writes. When the retained samples or the report fail a
    check, the statistics and the note are not derived."""
    exp = root / EXP_REL
    inputs = {
        "csv": exp / "corners" / SOURCE_RECORD / "offset_samples.csv",
        "report": exp / "corners" / SOURCE_RECORD / "klt-report.json",
        "record": exp / "records" / f"{SOURCE_RECORD}.md",
        "hist_csv": exp / "corners" / HISTORICAL_RECORD / "offset_samples.csv",
        "hist_record": exp / "records" / f"{HISTORICAL_RECORD}.md",
    }
    missing = [str(p) for p in inputs.values() if not p.is_file()]
    if missing:
        raise Stage0Error("missing committed input(s): " + ", ".join(missing))
    c = Checks()
    empty = Bundle(inputs=inputs, shas={}, sizes={}, checks=c, stats={}, worst={}, pooled=[], spread={},
                   nominal={}, hist_worst="", facts={}, rec={}, jobs=[])
    keys = r.grid_keys("full")
    temps, supplies, vcms = r.mc.grid_axes("full")
    vcm_of = dict(zip(supplies, vcms))
    sm = load_samples(inputs["csv"], keys, CSV_HEADER)
    facts = check_samples(sm, keys, r.MC_N, vcm_of, c, "retained CSV")
    try:
        report = json.loads(inputs["report"].read_bytes())
    except ValueError as exc:
        raise Stage0Error(f"{inputs['report']}: not JSON ({exc})") from None
    jobs = [str(j.get("job_id", "?")) for j in r.remote_jobs(report)]
    check_report(sm, report, r.MC_N, vcm_of, c)
    hist_keys = [(p, r.TEMP_C, r.VDD_V) for p in r.CORNERS]
    hist_sm = load_samples(inputs["hist_csv"], hist_keys, HIST_CSV_HEADER)
    check_samples(hist_sm, hist_keys, r.MC_N, {r.VDD_V: r.VCM_V}, c, "historical CSV", recorded=False)
    if c.problems:
        return empty
    try:
        stats = point_stats(sm.by_point, keys)
        hist = r.nominal_reference(inputs["hist_csv"])
    except ValueError as exc:
        c.bad("statistics derivable", f"{len(keys)} points with N >= 2 finite samples each", str(exc))
        return empty
    if set(hist) != set(r.CORNERS):
        c.bad("historical record: corners", f"{len(r.CORNERS)} corners", f"{sorted(hist)}")
        return empty
    worst = r.worst_points(stats)
    rec = parse_record(inputs["record"].read_text(encoding="utf-8"))
    hist_text = inputs["hist_record"].read_text(encoding="utf-8")
    hist_worst = check_history(hist_text, hist, c)
    check_record(inputs["record"].read_text(encoding="utf-8"), rec, stats, worst, hist, hist_worst, jobs, c)
    pooled = pooled_rows(sm.by_point, keys, stats)
    spread, closed = spread_facts(stats, next(p for p in pooled if p.group == "grid").stats)
    c.add(closed, "pooled-variance identity",
          f"whole-grid pooled σ² = within + between, closed to a relative {spread['identity_rel_err']:.1e}",
          f"whole-grid pooled σ² differs from within + between by a relative {spread['identity_rel_err']:.3e}")
    b = Bundle(inputs=inputs, shas={k: hashlib.sha256(p.read_bytes()).hexdigest() for k, p in inputs.items()},
               sizes={k: p.stat().st_size for k, p in inputs.items()}, checks=c, stats=stats, worst=worst,
               pooled=pooled, spread=spread, nominal=hist, hist_worst=hist_worst, facts=facts, rec=rec, jobs=jobs)
    render_csv(b)
    render_note(b)
    return b


def outputs(b: Bundle) -> dict[str, str]:
    return {OUT_NOTE: b.note, OUT_PER_POINT: b.per_point_csv, OUT_POOLED: b.pooled_csv}


MIN_PYTHON = (3, 12)


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < MIN_PYTHON:
        # Builtin `sum()` of floats is compensated only from CPython 3.12; `run_offset_mc.stats_of` uses it, so
        # skew and excess kurtosis differ in the last digits on 3.11 and the byte comparison would be spurious.
        print(f"stage0_offset: error: CPython >= {MIN_PYTHON[0]}.{MIN_PYTHON[1]} required "
              f"(running {sys.version_info.major}.{sys.version_info.minor}): the committed CSVs hold the full float "
              f"repr of skew/kurtosis, which depends on the 3.12 float `sum`", file=sys.stderr)
        return 2
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="re-derive in memory and compare with the committed output; write nothing")
    ap.add_argument("--stdout", action="store_true", help="print the note instead of writing anything")
    a = ap.parse_args(argv)
    try:
        b = build(REPO_ROOT)
    except (Stage0Error, ValueError) as exc:
        print(f"stage0_offset: error: {exc}", file=sys.stderr)
        return 2
    if b.checks.problems:
        print(f"stage0_offset: {len(b.checks.problems)} integrity check(s) failed; nothing is written:",
              file=sys.stderr)
        for p in b.checks.problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    outs = outputs(b)
    if a.stdout:
        sys.stdout.write(b.note)
        return 0
    out_dir = REPO_ROOT / EXP_REL / "records" / OUT_DIRNAME
    if a.check:
        stale = [name for name, text in outs.items()
                 if not (out_dir / name).is_file() or (out_dir / name).read_bytes() != text.encode("utf-8")]
        if stale:
            print(f"stage0_offset: --check: committed Stage 0 output is stale or missing: {', '.join(stale)}",
                  file=sys.stderr)
            return 1
        print(f"stage0_offset: --check: committed Stage 0 note and tables are current "
              f"({len(b.checks.rows)} checks pass)")
        return 0
    differing = [name for name, text in outs.items()
                 if (out_dir / name).exists() and (out_dir / name).read_bytes() != text.encode("utf-8")]
    if differing:
        print(f"stage0_offset: refusing to overwrite {', '.join(differing)}: Stage 0 evidence is append-only; "
              "a changed derivation must mint a new directory", file=sys.stderr)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, text in outs.items():
        p = out_dir / name
        if not p.exists():
            with open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
            print(f"wrote {p.relative_to(REPO_ROOT)}")
    print(f"stage0_offset: Stage 0 output current ({len(b.checks.rows)} checks pass)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
