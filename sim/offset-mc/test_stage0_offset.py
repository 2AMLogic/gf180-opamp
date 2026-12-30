#!/usr/bin/env python3
"""Tests for the DR-0007 Stage 0 offline re-derivation (issue #62).

No simulator, no `klt`, no network. The end-to-end tests run
`stage0_offset.build()` on the committed tree and compare with the committed
Stage 0 output; the integrity tests feed a synthetic 45-point CSV / klt-report
pair (and mutated copies of the committed records) through the checks and
require each deliberate defect to be named; parity tests pin the note's
rendering of the grid record's rows to `run_offset_mc.build_grid_record`
itself.

    python3 sim/offset-mc/test_stage0_offset.py          # or: python3 -m unittest
"""

from __future__ import annotations

import contextlib
import copy
import datetime
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run_offset_mc as r  # noqa: E402
import stage0_offset as s  # noqa: E402
from harness import Pdk  # noqa: E402  (on sys.path via the driver)

_CACHE: dict = {}


def committed() -> s.Bundle:
    """`build()` on the committed tree, once per process."""
    if "b" not in _CACHE:
        _CACHE["b"] = s.build(s.REPO_ROOT)
    return _CACHE["b"]


def synthetic(n: int = 6) -> dict:
    """A deterministic klt report of the 45-point grid with `n` units per point."""
    keys = r.grid_keys("full")
    _, supplies, vcms = r.mc.grid_axes("full")
    vcm_of = dict(zip(supplies, vcms))
    corners = []
    for ci, k in enumerate(keys):
        for i in range(n):
            vos = ((ci * 7 + i * 13) % 23 - 11) * 1e-3 * (1 + 0.01 * ci)
            corners.append({
                "corner_id": f"{k[0]}/vcm={vcm_of[k[2]]}_vdd={k[2]:.3f}V/{k[1]:g}C/mc{i}",
                "process": k[0], "supply_v": {"vdd": k[2], "vcm": vcm_of[k[2]]}, "temperature_c": k[1],
                "status": "pass",
                "measurements": [{"name": "vout_v", "value": vcm_of[k[2]] + vos},
                                 {"name": "vinp_v", "value": vcm_of[k[2]]}, {"name": "vos_v", "value": vos}],
                "monte_carlo": {"sample_index": i, "seed": 1000 + ci * n + i, "process_seed": 7 + ci,
                                "mismatch_seed": 5000 + ci * n + i},
            })
    return {"status": "pass", "corners": corners, "corner_count": len(corners), "passed": len(corners),
            "failed": 0, "errored": 0, "inconclusive": 0}


def csv_text(report: dict, n: int) -> str:
    """The CSV the driver writes for `report`."""
    samples, problems = r.extract_grid(report, "full", n)
    assert not problems, problems
    buf = io.StringIO()
    r.serialise_grid_csv(buf, samples)
    return buf.getvalue()


def run_checks(text: str, report: dict, n: int) -> list[str]:
    """`check_samples` + `check_report` on a CSV text / report pair."""
    _, supplies, vcms = r.mc.grid_axes("full")
    vcm_of = dict(zip(supplies, vcms))
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "offset_samples.csv"
        p.write_bytes(text.encode())
        c = s.Checks()
        sm = s.load_samples(p, r.grid_keys("full"), s.CSV_HEADER)
        s.check_samples(sm, r.grid_keys("full"), n, vcm_of, c, "retained CSV")
        s.check_report(sm, report, n, vcm_of, c)
    return c.problems


def mutate(text: str, old: str, new: str) -> str:
    assert old in text, f"anchor not found: {old!r}"
    return text.replace(old, new, 1)


def table_widths(note: str) -> list[list[int]]:
    """Cell counts of every line of every Markdown table in `note`."""
    widths, current = [], []
    for ln in note.splitlines():
        if ln.startswith("|"):
            current.append(len(re.split(r"(?<!\\)\|", ln.strip().strip("|"))))
        elif current:
            widths.append(current)
            current = []
    if current:
        widths.append(current)
    return widths


class CommittedOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = committed()

    def test_every_check_passes(self):
        self.assertEqual(self.b.checks.problems, [])
        self.assertTrue(self.b.checks.rows)
        self.assertEqual({status for _, status, _ in self.b.checks.rows}, {"pass"})

    def test_committed_output_is_current_byte_for_byte(self):
        out_dir = s.REPO_ROOT / s.EXP_REL / "records" / s.OUT_DIRNAME
        for name, text in s.outputs(self.b).items():
            with self.subTest(name=name):
                self.assertEqual((out_dir / name).read_bytes(), text.encode("utf-8"))

    def test_check_cli_exits_zero_and_writes_nothing(self):
        before = sorted(p for p in (s.REPO_ROOT / s.EXP_REL / "records").rglob("*"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(s.main(["--check"]), 0)
        self.assertEqual(sorted(p for p in (s.REPO_ROOT / s.EXP_REL / "records").rglob("*")), before)

    def test_worst_point_is_the_figure_the_issue_cites(self):
        we, ws = self.b.worst["extreme"], self.b.worst["sigma"]
        self.assertEqual(we, ("typical", 27.0, 3.3))
        self.assertEqual(f"{self.b.stats[we].worst_extreme*1e3:.3f}", "15.458")
        self.assertEqual(f"{self.b.stats[we].mean*1e3:+.3f}", "-0.619")
        self.assertEqual(f"{self.b.stats[we].sigma*1e3:.3f}", "4.946")
        self.assertEqual(f"{self.b.stats[ws].sigma*1e3:.3f}", "4.946")
        self.assertEqual(len(self.b.stats), 45)
        self.assertEqual({st.n for st in self.b.stats.values()}, {300})

    def test_historical_csv_rows_do_not_claim_unrecorded_fields(self):
        rows = {n: d for n, _, d in self.b.checks.rows if n.startswith("historical CSV")}
        self.assertNotIn("historical CSV: grid axes and VCM on every record", rows)
        self.assertNotIn("historical CSV: no record outside the point set", rows)
        self.assertIn("no T / VDD column", rows["historical CSV: no record outside the corner set"])
        self.assertIn("not verified against a measurement", rows["historical CSV: run settings (not recorded fields)"])
        self.assertIn("historical CSV: `offset_v` agrees with `vout_v` − the assumed run VCM", rows)
        # the retained 45-point CSV does record its conditions, so keeps the checked wording
        self.assertIn("retained CSV: grid axes and VCM on every record", {n for n, _, _ in self.b.checks.rows})

    def test_historical_figure_is_cited_as_history_only(self):
        self.assertEqual(self.b.hist_worst, "sf")
        self.assertEqual(f"{self.b.nominal['sf'].worst_extreme*1e3:.3f}", "15.635")
        self.assertEqual(s.HISTORICAL_RECORD, "20261009-072205-96bf3cc")
        note = self.b.note
        self.assertIn("Historical figure, cited as history only: 15.635 mV at `sf`", note)
        self.assertIn("Worst linear 3σ over the 45 points: 15.458 mV", note)

    def test_statistics_use_the_driver_definitions(self):
        b = self.b
        for k, st in b.stats.items():
            values = [x.offset for x in s.load_samples(b.inputs["csv"], r.grid_keys("full"), s.CSV_HEADER).by_point[k]]
            ref = r.stats_of(values)
            self.assertEqual((st.mean, st.sigma, st.skew, st.ex_kurt, st.vmin, st.vmax),
                             (ref.mean, ref.sigma, ref.skew, ref.ex_kurt, ref.vmin, ref.vmax))
            self.assertAlmostEqual(st.worst_extreme, abs(st.mean) + 3 * st.sigma)

    def test_pooled_subsets_partition_the_grid(self):
        keys = set(r.grid_keys("full"))
        groups: dict[str, list[s.Pooled]] = {}
        for p in self.b.pooled:
            groups.setdefault(p.group, []).append(p)
        self.assertEqual([len(groups[g]) for g in ("grid", "temperature", "supply", "corner", "cell")], [1, 3, 3, 5, 9])
        for name, rows in groups.items():
            with self.subTest(group=name):
                members = [k for p in rows for k in p.keys]
                self.assertEqual(len(members), len(set(members)))
                self.assertEqual(set(members), keys)
        self.assertEqual({p.stats.n for p in groups["grid"]}, {13500})
        self.assertEqual({p.stats.n for p in groups["temperature"] + groups["supply"]}, {4500})
        self.assertEqual({p.stats.n for p in groups["corner"]}, {2700})
        self.assertEqual({p.stats.n for p in groups["cell"]}, {1500})
        self.assertEqual(len(self.b.pooled), 21)

    def test_pooled_row_is_the_concatenated_samples(self):
        b = self.b
        by = s.load_samples(b.inputs["csv"], r.grid_keys("full"), s.CSV_HEADER).by_point
        for p in b.pooled:
            with self.subTest(label=p.label):
                st = r.stats_of([x.offset for k in p.keys for x in by[k]])
                self.assertEqual((st.n, st.mean, st.sigma), (p.stats.n, p.stats.mean, p.stats.sigma))
                self.assertEqual(p.worst, max(p.keys, key=lambda k: b.stats[k].worst_extreme))
                self.assertLessEqual(p.stats.worst_extreme + 1e-12, b.stats[p.worst].worst_extreme)

    def test_whole_grid_pooled_figure_and_variance_identity(self):
        grid = next(p for p in self.b.pooled if p.group == "grid").stats
        self.assertEqual(f"{grid.worst_extreme*1e3:.3f}", "13.821")
        self.assertEqual(f"{grid.sigma*1e3:.3f}", "4.605")
        self.assertLess(self.b.spread["identity_rel_err"], 1e-12)
        self.assertLess(self.b.spread["sd_means_v"] * 1e3, 1.0)
        self.assertAlmostEqual(s.rel_se_pct(300), 4.09, places=2)

    def test_note_limits_evidence_to_measured_operating_conditions(self):
        note = self.b.note
        for needle in ("Non-ratifying evidence", "1.20 V (DR-0045 Q2)", "0.7047 V",
                       "1.485, 1.65, 1.815 V", "reachability without trim remain unknown",
                       "validity under mismatch at that voltage is unmeasured",
                       "Process corners have no population weights", "statistics are descriptive"):
            with self.subTest(needle=needle):
                self.assertIn(needle, note)
        for needle in ("Ratio grid / consumer", "23.2 mV at VOUT", "0.5319 mV"):
            self.assertNotIn(needle, note)

    def test_ratification_questions_link_to_follow_up(self):
        note = self.b.note
        self.assertIn("https://github.com/2AMLogic/gf180-opamp/issues/545", note)
        self.assertIn("0.1–10 Hz VREF band", note)
        self.assertIn("offset-to-VREF transfer", note)
        self.assertNotIn("## 7. Noise", note)

    def test_report_settings_check_identifies_both_sources(self):
        rows = {name: detail for name, _, detail in self.b.checks.rows}
        detail = rows["klt report: Monte Carlo settings equal the fingerprint"]
        self.assertIn("klt-report.json environment.monte_carlo", detail)
        self.assertIn("grid record's fingerprint inputs", detail)
        self.assertIn("n=300, seed=45, vary='mismatch'", detail)

    def test_note_keeps_both_rows_open_and_ratifies_nothing(self):
        note = self.b.note
        self.assertIn("rows of `spec/target-spec.md` stay `[TBD]`", note)
        self.assertIn("No numeric offset or noise limit", note)
        self.assertNotIn("Closes #62", note)
        self.assertIn("nothing below is a PASS/FAIL", note)

    def test_consumer_sources_are_pinned_by_permalink(self):
        for repo, src in s.CONSUMER_SOURCES.items():
            self.assertRegex(src["commit"], r"^[0-9a-f]{40}$")
            self.assertEqual(s.consumer_url(repo), f"https://github.com/2AMLogic/{repo}/blob/{src['commit']}/{src['path']}")
            self.assertIn(s.consumer_url(repo), self.b.note)

    def test_provenance_pins_every_input(self):
        b = self.b
        self.assertEqual(set(b.shas), {"csv", "report", "record", "hist_csv", "hist_record"})
        self.assertEqual(b.shas["csv"], "67932852d4984cf5c5ce5672b6ceb00d02f71f643852609fa546ccf5d4f72ea4")
        for name, sha in b.shas.items():
            with self.subTest(name=name):
                self.assertEqual(s.hashlib.sha256(b.inputs[name].read_bytes()).hexdigest(), sha)
                self.assertIn(sha, b.note)
        self.assertEqual(b.rec["fingerprint"], "d433e96768d0fd07b324bfe95537379bd8e9782e81503771e86a6e443fb2d348")
        self.assertEqual(b.rec["dut_sha_prefix"], "33b58dac62c747de")

    def test_every_markdown_table_is_well_formed(self):
        widths = table_widths(self.b.note)
        self.assertEqual(len(widths), 4)
        for table in widths:
            with self.subTest(width=table[0]):
                self.assertEqual(len(set(table)), 1, table)

    def test_csv_tables_parse_and_match_the_note(self):
        b = self.b
        per = list(s.csv.DictReader(io.StringIO(b.per_point_csv)))
        self.assertEqual(len(per), 45)
        self.assertEqual(list(per[0].keys()), s.PER_POINT_COLUMNS)
        self.assertEqual([f"{float(row['abs_mean_plus_3sigma_mv']):.3f}" for row in per if row["corner"] == "typical"
                          and row["temperature_c"] == "27" and row["vdd_v"] == "3.30"], ["15.458"])
        pooled = list(s.csv.DictReader(io.StringIO(b.pooled_csv)))
        self.assertEqual(len(pooled), 21)
        self.assertEqual(list(pooled[0].keys()), s.POOLED_COLUMNS)
        self.assertEqual(pooled[0]["n"], "13500")
        self.assertEqual(pooled[0]["label"], "whole grid (both consumers' temperature/supply range)")
        self.assertTrue(all(line.isascii() for line in b.pooled_csv.splitlines()))

    def test_relative_links_resolve(self):
        note_dir = s.REPO_ROOT / s.EXP_REL / "records" / s.OUT_DIRNAME
        for target in re.findall(r"\]\((\.\./[^)]+)\)", self.b.note):
            with self.subTest(target=target):
                self.assertTrue((note_dir / target).resolve().is_file(), target)


class RetainedCsvBytesTests(unittest.TestCase):
    """The driver's writer against the retained grid evidence."""

    @classmethod
    def setUpClass(cls):
        corners = s.REPO_ROOT / s.EXP_REL / "corners" / s.SOURCE_RECORD
        cls.raw = (corners / "offset_samples.csv").read_bytes()
        cls.report = json.loads((corners / "klt-report.json").read_text(encoding="utf-8"))

    def test_file_writer_reproduces_the_retained_csv(self):
        samples, problems = r.extract_grid(self.report, "full", r.MC_N)
        self.assertEqual(problems, [])
        self.assertEqual(sum(map(len, samples.values())), 13500)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "offset_samples.csv"
            r.write_grid_csv(p, samples)
            self.assertEqual(p.read_bytes(), self.raw)

    def test_newline_only_change_fails_the_byte_check_alone(self):
        mutated = self.raw.replace(b"\r\n", b"\n")
        self.assertNotEqual(mutated, self.raw)
        problems = run_checks(mutated.decode("utf-8"), self.report, r.MC_N)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("CSV vs klt report: bytes", problems[0])


class SyntheticIntegrityTests(unittest.TestCase):
    n = 6

    def test_clean_pair_passes(self):
        report = synthetic(self.n)
        self.assertEqual(run_checks(csv_text(report, self.n), report, self.n), [])

    def check_defect(self, text: str, report: dict, *needles: str) -> None:
        problems = run_checks(text, report, self.n)
        joined = "\n".join(problems)
        for needle in needles:
            with self.subTest(needle=needle):
                self.assertIn(needle, joined)
        return problems

    def test_dropped_row_is_caught(self):
        report = synthetic(self.n)
        lines = csv_text(report, self.n).splitlines(keepends=True)
        self.check_defect("".join(lines[:5] + lines[6:]), report, "retained CSV: row count", "samples per point",
                          "seed identities", "CSV rows vs", "bytes")

    def test_duplicate_sample_index_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        lines = text.splitlines(keepends=True)
        self.check_defect("".join(lines[:4] + [lines[3].replace(",1,", ",0,")] + lines[5:]), report,
                          "sample indices per point", "CSV row differs from the report unit", "bytes")

    def test_non_finite_offset_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        first = text.splitlines()[1]
        self.check_defect(mutate(text, first, first.rsplit(",", 1)[0] + ",nan"), report, "finite `vout_v` / `offset_v`")

    def test_wrong_vcm_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        first = text.splitlines()[1]
        self.check_defect(mutate(text, first, first.replace(",1.485,0,", ",1.650,0,", 1)), report,
                          "grid axes and VCM on every record", "agrees with `vout_v - vcm_v`", "bytes")

    def test_unexpected_point_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        first = text.splitlines()[1]
        self.check_defect(mutate(text, first, first.replace("typical,-40.0,2.97,", "typical,-40.0,3.80,", 1)), report,
                          "no record outside the point set", "row count", "samples per point", "bytes")

    def test_offset_outside_the_follower_window_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        first = text.splitlines()[1]
        cells = first.split(",")
        cells[8], cells[9] = repr(float(cells[3]) + 0.3), repr(0.3)
        self.check_defect(mutate(text, first, ",".join(cells)), report, "valid follower window",
                          "CSV row differs from the report unit", "bytes")

    def test_offset_inconsistent_with_vout_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        first = text.splitlines()[1]
        cells = first.split(",")
        cells[8] = repr(float(cells[8]) + 0.01)
        self.check_defect(mutate(text, first, ",".join(cells)), report, "`offset_v` agrees with `vout_v - vcm_v`",
                          "CSV row differs from the report unit", "bytes")

    def test_reused_mismatch_seed_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        lines = text.splitlines(keepends=True)
        seeds = lines[1].split(",")
        dup = ",".join(seeds[:6] + [seeds[6].replace("5000", "5001")] + seeds[7:])
        self.check_defect("".join([lines[0], dup] + lines[2:]), report, "seed identities", "bytes")

    def test_malformed_record_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        lines = text.splitlines(keepends=True)
        self.check_defect("".join(lines + ["typical,-40.0,2.97,1.485,0\r\n"]), report, "every record parses")
        self.check_defect("".join(lines + ["typical,-40.0,2.97,1.485,x,1,2,3,1.48,0.0\r\n"]), report,
                          "every record parses")

    def test_wrong_header_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        self.check_defect(mutate(text, s.CSV_HEADER[0], "process"), report, "every record parses")

    def test_report_unit_changed_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        cor = report["corners"][10]
        cor["measurements"][2]["value"] += 1e-3
        cor["measurements"][0]["value"] += 1e-3
        self.check_defect(text, report, "CSV row differs from the report unit", "bytes")

    def test_report_seed_changed_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        report["corners"][7]["monte_carlo"]["mismatch_seed"] += 1
        self.check_defect(text, report, "CSV row differs from the report unit", "bytes")

    def test_report_failed_unit_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        cor = report["corners"][3]
        cor["status"] = "error"
        cor["measurements"][2]["value"] = None
        report["failed"] = 1
        self.check_defect(text, report, "unit accounting", "driver extraction re-applied", "CSV rows vs")

    def test_report_inconclusive_unit_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        report["corners"][3]["status"] = "inconclusive"
        report["status"] = "inconclusive"
        report["passed"] -= 1
        report["inconclusive"] = 1
        self.check_defect(text, report, "unit accounting", "inconclusive 1")

    def test_report_inconclusive_run_status_alone_is_caught(self):
        report = synthetic(self.n)
        report["status"] = "inconclusive"
        self.check_defect(csv_text(report, self.n), report, "unit accounting")

    def test_report_vinp_off_commanded_vcm_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        report["corners"][0]["measurements"][1]["value"] += 1e-3
        self.check_defect(text, report, "driver extraction re-applied", "CSV rows vs")

    def test_report_rollup_disagreement_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        first = r.grid_keys("full")[0]
        cid = next(c["corner_id"] for c in report["corners"] if r._point_of(c) == first)
        report["measurements"] = [{"name": "vos_v", "unit": "V", "monte_carlo": {"by_corner": [
            {"corner_id": re.sub(r"/mc\d+$", "", cid), "mean": 1.0, "sigma": 2.0}]}}]
        self.check_defect(text, report, "klt's own per-point rollup")

    def test_report_malformed_rollup_container_or_entry_is_caught(self):
        first = r.grid_keys("full")[0]
        base = synthetic(self.n)
        cid = re.sub(r"/mc\d+$", "", next(c["corner_id"] for c in base["corners"] if r._point_of(c) == first))
        entry = {"corner_id": cid, "mean": 0.0, "sigma": 1.0}
        for label, by_corner in (("null entry", [None, entry]), ("object keyed by corner id", {cid: entry})):
            with self.subTest(label):
                report = synthetic(self.n)
                text = csv_text(report, self.n)
                report["measurements"] = [{"name": "vos_v", "unit": "V", "monte_carlo": {"by_corner": by_corner}}]
                self.check_defect(text, report, "klt's own per-point rollup", "klt rollup:")

    def test_report_rollup_missing_or_null_statistic_is_caught(self):
        for field in ("mean", "sigma"):
            for value in (None, "absent"):
                with self.subTest(field=field, value=value):
                    report = synthetic(self.n)
                    text = csv_text(report, self.n)
                    first = r.grid_keys("full")[0]
                    cid = next(c["corner_id"] for c in report["corners"] if r._point_of(c) == first)
                    entry = {"corner_id": re.sub(r"/mc\d+$", "", cid), "mean": 0.0, "sigma": 1.0}
                    if value == "absent":
                        del entry[field]
                    else:
                        entry[field] = None
                    report["measurements"] = [{"name": "vos_v", "unit": "V",
                                               "monte_carlo": {"by_corner": [entry]}}]
                    self.check_defect(text, report, "klt's own per-point rollup")
                    self.assertIn(f"rollup {field} is missing or not finite", "\n".join(run_checks(text, report, self.n)))

    def test_report_rollup_unknown_or_duplicate_id_is_caught(self):
        for label, mutate, needle in (
                ("unknown", lambda ids: ids[0] + "-typo", "matches no grid point"),
                ("duplicate", lambda ids: ids[1], "duplicate corner_id")):
            with self.subTest(label):
                report = synthetic(self.n)
                text = csv_text(report, self.n)
                ids = []
                for k in r.grid_keys("full"):
                    c = next(c for c in report["corners"] if r._point_of(c) == k)
                    ids.append(re.sub(r"/mc\d+$", "", c["corner_id"]))
                stats = r.grid_stats(r.extract_grid(report, "full", self.n)[0])
                entries = [{"corner_id": i, "mean": stats[k].mean, "sigma": stats[k].sigma}
                           for i, k in zip(ids, r.grid_keys("full"))]
                entries[0] = dict(entries[0], corner_id=mutate(ids), mean=1.0)
                report["measurements"] = [{"name": "vos_v", "unit": "V", "monte_carlo": {"by_corner": entries}}]
                self.check_defect(text, report, "klt's own per-point rollup")
                self.assertIn(needle, "\n".join(run_checks(text, report, self.n)))

    def test_inactive_mismatch_report_is_caught(self):
        report = synthetic(self.n)
        text = csv_text(report, self.n)
        report["environment"] = {"monte_carlo": {"family_mismatch": [{"family": "mosfet", "active": False}]}}
        self.check_defect(text, report, "structurally inactive")


class RecordCheckTests(unittest.TestCase):
    """Mutated copies of the committed records against the re-derived statistics."""

    @classmethod
    def setUpClass(cls):
        cls.b = committed()
        cls.text = cls.b.inputs["record"].read_text(encoding="utf-8")
        cls.hist_text = cls.b.inputs["hist_record"].read_text(encoding="utf-8")

    def problems(self, text: str, hist_text: str | None = None) -> list[str]:
        b = self.b
        c = s.Checks()
        hist_worst = s.check_history(hist_text or self.hist_text, b.nominal, c)
        rec = s.parse_record(text)
        s.check_record(text, rec, b.stats, b.worst, b.nominal, hist_worst, b.jobs, c)
        return c.problems

    def test_unmutated_records_pass(self):
        self.assertEqual(self.problems(self.text), [])

    def test_per_point_cell_change_is_caught(self):
        mutated = mutate(self.text, "| typical | 27 | 3.30 | 300 | -0.619 | 4.946 | 14.839 | 15.458 |",
                         "| typical | 27 | 3.30 | 300 | -0.619 | 4.946 | 14.839 | 15.459 |")
        self.assertIn("grid record: per-point table", "\n".join(self.problems(mutated)))

    def test_missing_per_point_row_is_caught(self):
        lines = self.text.splitlines(keepends=True)
        row = next(i for i, ln in enumerate(lines) if ln.startswith("| typical | 27 | 3.30 |"))
        mutated = "".join(lines[:row] + lines[row + 1:])
        self.assertIn("grid record: per-point table", "\n".join(self.problems(mutated)))

    def test_headline_change_is_caught(self):
        mutated = mutate(self.text, "**15.458 mV** at `typical / 27 C / 3.30 V`", "**15.459 mV** at `typical / 27 C / 3.30 V`")
        self.assertIn("grid record: headline", "\n".join(self.problems(mutated)))

    def test_tvdd_cell_change_is_caught(self):
        mutated = mutate(self.text, "| 27 C | 14.843 (fs) | 15.458 (typical) |", "| 27 C | 14.843 (fs) | 15.457 (typical) |")
        self.assertIn("grid record: T × VDD worst-corner table", "\n".join(self.problems(mutated)))

    def test_job_id_change_is_caught(self):
        mutated = mutate(self.text, "`klt-sim-2339c5923953`", "`klt-sim-000000000000`")
        self.assertIn("grid record: fleet jobs equal the report's", "\n".join(self.problems(mutated)))

    def test_fingerprint_input_change_is_caught(self):
        mutated = mutate(self.text, '"monte_carlo":{"model_switch":"sw_stat_mismatch","n":300,',
                         '"monte_carlo":{"model_switch":"sw_stat_mismatch","n":301,')
        self.assertIn("grid record: measurement fingerprint", "\n".join(self.problems(mutated)))
        self.assertIn("grid record: fingerprinted conditions equal driver constants", "\n".join(self.problems(mutated)))

    def test_fingerprint_hash_change_is_caught(self):
        mutated = mutate(self.text, "sha256 `d433e96768d0fd07", "sha256 `000000000000fd07")
        self.assertIn("grid record: measurement fingerprint", "\n".join(self.problems(mutated)))

    def test_non_canonical_fingerprint_inputs_are_caught(self):
        mutated = mutate(self.text, '{"analysis":{"args"', '{"analysis": {"args"')
        self.assertIn("grid record: measurement fingerprint", "\n".join(self.problems(mutated)))

    def test_missing_fingerprint_section_is_not_derivable(self):
        with self.assertRaises(s.Stage0Error):
            s.parse_record(self.text.split("## Measurement fingerprint inputs")[0])

    def test_historical_figure_change_is_caught(self):
        mutated = mutate(self.hist_text, "`sf` (15.635 mV)", "`sf` (15.634 mV)")
        self.assertIn("historical record: worst-corner figure", "\n".join(self.problems(self.text, mutated)))

    def test_historical_table_change_is_caught(self):
        mutated = mutate(self.hist_text, "| sf | 300 | -0.619 | 5.006 | 15.017 |", "| sf | 300 | -0.619 | 5.007 | 15.017 |")
        self.assertIn("historical record: per-corner table", "\n".join(self.problems(self.text, mutated)))


class ParityTests(unittest.TestCase):
    """The note's rendering of the grid record's rows against the driver's."""

    @classmethod
    def setUpClass(cls):
        cls.b = committed()
        cls.built = r.build_grid_record(
            record=s.SOURCE_RECORD, stamp=datetime.datetime(2026, 10, 10, 18, 51),
            pdk=Pdk(Path("/nonexistent"), "gf180mcuD", "test"), ngspice="ngspice-46", kver="klt 0.7.0",
            report={}, stats=cls.b.stats, worst=cls.b.worst, stats_problems=[],
            sw_off=r.DetRun("switch-off", "sw_stat_mismatch=0", -3e-6), imb=r.DetRun("imbalance", "M1", -8.472e-3),
            proc_stats=None, proc_note="", off_stats=None, off_note="", wall_s=4824.0, dut_sha="ab" * 32,
            n_units=13500, nominal_ref=cls.b.nominal)

    def test_per_point_rows_match_build_grid_record(self):
        keys = r.grid_keys("full")
        rows = [ln for ln in s._section(self.built, "Offset statistics per grid point").splitlines() if ln.startswith("|")]
        self.assertEqual(rows[2:], [s.record_row(k, self.b.stats[k]) for k in keys])

    def test_headline_lines_match_build_grid_record(self):
        for ln in s.headline_lines(self.b.stats, self.b.worst, self.b.nominal, self.b.hist_worst):
            self.assertIn(ln, self.built)

    def test_tvdd_rows_match_build_grid_record(self):
        rows = [ln for ln in s._section(self.built, "Linear 3-sigma offset by temperature and supply").splitlines()
                if ln.startswith("|") and " C |" in ln]
        self.assertEqual(rows, s.tvdd_rows(self.b.stats))

    def test_historical_rows_match_build_record(self):
        built = r.build_record(
            record=s.HISTORICAL_RECORD, stamp=datetime.datetime(2026, 10, 9, 7, 22),
            pdk=Pdk(Path("/nonexistent"), "gf180mcuD", "test"), ngspice="ngspice-42", kver="klt 0.7.0",
            report={}, stats=self.b.nominal, worst=r.worst_corners(self.b.nominal), stats_problems=[],
            sw_off=r.DetRun("switch-off", "sw_stat_mismatch=0", -1.4e-5), imb=r.DetRun("imbalance", "M1", -8.484e-3),
            proc_stats=None, proc_note="", proc_report=None, off_stats=None, off_note="", wall_s=524.0,
            dut_sha="ab" * 32, n_units=1500, seed_range=(1, 2))
        rows = [ln for ln in s._section(built, "Offset statistics per corner").splitlines() if ln.startswith("|")]
        self.assertEqual(rows[2:], [s._hist_row(p, self.b.nominal[p]) for p in r.CORNERS])

    def test_note_table_equals_the_record_table(self):
        note_rows = [ln for ln in s._section(self.b.note, "3. Offset statistics per grid point").splitlines()
                     if ln.startswith("|")][2:]
        rec_rows = [ln for ln in s._section(self.b.inputs["record"].read_text(encoding="utf-8"),
                                            "Offset statistics per grid point").splitlines() if ln.startswith("|")][2:]
        note_cells = [s._cells(ln) for ln in note_rows]
        rec_cells = [s._cells(ln) for ln in rec_rows]
        self.assertEqual([c[:3] + c[4:] for c in note_cells], rec_cells)
        vcm_of = dict(zip(*r.mc.grid_axes("full")[1:]))
        self.assertEqual([c[3] for c in note_cells], [f"{vcm_of[float(c[2])]:g}" for c in rec_cells])


class ReportSettingsTests(unittest.TestCase):
    def test_contradictory_settings_refuse_all_output(self):
        b = committed()
        report = json.loads(b.inputs["report"].read_bytes())
        mc = report["environment"]["monte_carlo"]
        original = mc.copy()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, source in b.inputs.items():
                target = root / source.relative_to(s.REPO_ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                if name == "report":
                    report_path = target
                else:
                    target.symlink_to(source)
            out_dir = root / s.EXP_REL / "records" / s.OUT_DIRNAME
            for field, value in (("n", 299), ("seed", 46), ("vary", "process")):
                with self.subTest(field=field):
                    mc.update(original)
                    mc[field] = value
                    report_path.write_text(json.dumps(report), encoding="utf-8")
                    for args in ([], ["--stdout"], ["--check"]):
                        with mock.patch.object(s, "REPO_ROOT", root), \
                                contextlib.redirect_stdout(io.StringIO()) as out, \
                                contextlib.redirect_stderr(io.StringIO()) as err:
                            self.assertEqual(s.main(args), 1)
                        self.assertIn("Monte Carlo settings equal the fingerprint", err.getvalue())
                        self.assertIn(f"{field}: report {value!r}, fingerprint {original[field]!r}", err.getvalue())
                        self.assertEqual(out.getvalue(), "")
                        self.assertFalse(out_dir.exists())

    def test_missing_or_malformed_settings_fail(self):
        rec = committed().rec
        valid = {field: rec["inputs"]["monte_carlo"][field] for field in ("n", "seed", "vary")}
        for settings in (None, [], {}, dict(valid, n="300"), dict(valid, seed=True),
                         dict(valid, vary=None)):
            with self.subTest(settings=settings):
                c = s.Checks()
                s.check_mc_settings({"environment": {"monte_carlo": settings}}, rec, c)
                self.assertTrue(c.problems)
                self.assertIn("Monte Carlo settings equal the fingerprint", c.problems[0])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.b = committed()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.out_dir = self.root / s.EXP_REL / "records" / s.OUT_DIRNAME
        patchers = [mock.patch.object(s, "REPO_ROOT", self.root),
                    mock.patch.object(s, "build", lambda root=None: self.b)]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)

    def test_writes_once_then_is_append_only(self):
        self.assertEqual(s.main([]), 0)
        for name, text in s.outputs(self.b).items():
            self.assertEqual((self.out_dir / name).read_bytes(), text.encode("utf-8"))
        self.assertEqual(s.main([]), 0)
        (self.out_dir / s.OUT_POOLED).write_text("someone edited the evidence\n", encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(s.main([]), 2)
            self.assertEqual(s.main(["--check"]), 1)
        self.assertEqual((self.out_dir / s.OUT_POOLED).read_text(encoding="utf-8"), "someone edited the evidence\n")

    def test_check_reports_missing_output(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(s.main(["--check"]), 1)
        self.assertFalse(self.out_dir.exists())

    def test_stdout_writes_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(s.main(["--stdout"]), 0)
        self.assertEqual(out.getvalue(), self.b.note)
        self.assertFalse(self.out_dir.exists())

    def test_failing_check_writes_nothing(self):
        broken = copy.copy(self.b)
        broken.checks = s.Checks()
        broken.checks.bad("a check", "a problem")
        with mock.patch.object(s, "build", lambda root=None: broken), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(s.main([]), 1)
        self.assertIn("a check: a problem", err.getvalue())
        self.assertFalse(self.out_dir.exists())

    def test_stdout_refuses_a_failing_check_without_a_note(self):
        broken = copy.copy(self.b)
        broken.checks = s.Checks()
        broken.checks.bad("klt report: klt's own per-point rollup", "rollup mean is missing or not finite (None)")
        out = io.StringIO()
        with mock.patch.object(s, "build", lambda root=None: broken), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(s.main(["--stdout"]), 1)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("rollup mean is missing or not finite", err.getvalue())

    def test_missing_input_is_an_error_not_a_check(self):
        with mock.patch.object(s, "build", side_effect=s.Stage0Error("missing committed input(s): x")), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(s.main(["--check"]), 2)
        self.assertIn("missing committed input(s): x", err.getvalue())


class HelperTests(unittest.TestCase):
    def test_thousands(self):
        self.assertEqual(s.thousands(13500), "13 500")
        self.assertEqual(s.thousands(300), "300")

    def test_cell_escapes_pipes(self):
        self.assertEqual(s._cell("|mean|+3σ"), "\\|mean\\|+3σ")

    def test_cells_split_on_unescaped_pipes_only(self):
        self.assertEqual(s._cells("| a | b \\| c | 3 |"), ["a", "b \\| c", "3"])

    def test_section_needs_prefix_only(self):
        self.assertEqual(s._section("x\n## Head (note)\nbody\n## Next\n", "Head"), "body\n")
        with self.assertRaises(s.Stage0Error):
            s._section("x\n", "Head")

    def test_subsets_order(self):
        subs = s.subsets(r.grid_keys("full"))
        self.assertEqual([g for g, _, _ in subs][:5], ["grid", "temperature", "temperature", "temperature", "supply"])
        self.assertEqual(len(subs), 21)

    def test_sources_are_pinned(self):
        self.assertEqual(s.SOURCE_RECORD, "20261010-185141-e4be1ac")
        self.assertEqual(s.OUT_DIRNAME, "20261010-185141-e4be1ac-stage0")


if __name__ == "__main__":
    unittest.main(verbosity=1)
