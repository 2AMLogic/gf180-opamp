#!/usr/bin/env python3
"""Tests for the T1 item 5 envelopes and their manifest declaration (issue #242).

No simulator, PDK or klt: the limits are tied to `spec/target-spec.md`, the
declared rows to its Sec. 2 table, and the cited envelopes to the committed
benches, DUT and grid.

    python3 sim/signoff-item5/test_signoff_item5.py
"""

from __future__ import annotations

import copy
import json
import math
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

import run_signoff_item5 as r  # noqa: E402

SPEC = REPO / "spec" / "target-spec.md"
MANIFEST = REPO / "manifests" / "gf180-opamp.json"
SIGNOFF = REPO / "manifests" / "gf180-opamp.signoff.json"
README = REPO / "manifests" / "README.md"

#: First cell of each spec Sec. 2 row (text before any parenthesis) -> declared row id.
ROW_IDS = {
    "Open-loop DC gain": "dc-gain", "GBW": "gbw", "Phase margin": "phase-margin", "Slew rate": "slew-rate",
    "Input-referred noise": "input-referred-noise", "Input-referred offset": "input-referred-offset",
    "CMRR": "cmrr", "PSRR": "psrr", "Input common-mode range": "input-common-mode-range",
    "Output swing": "output-swing", "Quiescent power": "quiescent-power", "Area": "area",
}
WANT = r.g.expected_keys(r.s.CORNERS, r.s.TEMPS_C, r.s.SUPPLIES_V)
PDK = type("Pdk", (), {"variant": "gf180mcuD"})()


def spec_rows() -> dict[str, tuple[str, str]]:
    """{first cell label: (Target cell, Status cell)} of the Sec. 2 table."""
    sec = SPEC.read_text().split("## 2. Performance targets", 1)[1].split("\n\n", 2)[1]
    out = {}
    for line in sec.splitlines()[2:]:
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)[1:-1]]
        out[cells[0].split(" (")[0]] = (cells[1], cells[-1])
    return out


def spec_bound(label: str) -> float:
    return float(re.match(r"\*\*[≥≤] ([\d.]+)", spec_rows()[label][0]).group(1))


def limits(measurement: str) -> dict:
    return next(c.limits for c in r.CHECKS if c.measurement == measurement)


def declared() -> list[dict]:
    return json.loads(MANIFEST.read_text())["spec_rows"]["5"]


def citations() -> list[tuple[str, dict, dict]]:
    """[(bench, manifest citation, envelope)]"""
    out = []
    for c in json.loads(MANIFEST.read_text())["evidence"]["5"]:
        out.append((Path(c["file"]).parent.name, c, json.loads((REPO / c["file"]).read_text())))
    return out


#: rows the spec has ratified but that no `klt sim` envelope grades: they stay declared gaps of
#: item 5 (never covered or met). {spec label: what the gap text must say}
RATIFIED_UNCITED = {"Input-referred offset": ("DR-0012", "not met", "no klt sim envelope")}


class LimitsMatchTheSpec(unittest.TestCase):
    """Every limit is recomputed here from the number printed in the spec table."""

    def test_gain_rows(self):
        self.assertEqual(limits("a_first_db"), {"min": spec_bound("Open-loop DC gain")})
        self.assertEqual(limits("gbw_hz"), {"min": spec_bound("GBW") * 1e6})
        pm = limits("ph_gbw_rad")
        self.assertAlmostEqual(180 + math.degrees(pm["min"]), spec_bound("Phase margin"), places=5)
        self.assertGreaterEqual(180 + math.degrees(pm["min"]), spec_bound("Phase margin"))  # never looser
        self.assertEqual(pm["max"], 0.0)

    def test_slew_is_the_span_over_the_time_limit(self):
        for name in ("trise_s", "tfall_s"):
            card = next(m["spice"] for m in r.EXTRA["slew"] if m["name"] == name)
            first, last = (float(v) for v in re.findall(r"VAL=(\S+)", card))
            self.assertEqual({first, last}, {-0.3, 0.3})
            self.assertEqual(first < last, name == "trise_s")
            lim = limits(name)
            self.assertAlmostEqual(abs(last - first) / lim["max"] * 1e-6, spec_bound("Slew rate"), places=9)
            self.assertEqual(lim["min"], 0.0)

    def test_swing_and_power(self):
        self.assertEqual(limits("swing_v"), {"min": spec_bound("Output swing")})
        i = limits("ivdd_a")["min"]
        self.assertAlmostEqual(-i * 3.63 * 1e6, spec_bound("Quiescent power"), places=9)
        self.assertLess(max(-i * v * 1e6 for v in (2.97, 3.30)), spec_bound("Quiescent power"))


class Requests(unittest.TestCase):
    def driver_request(self, bench):
        args = (Path("tb.spice"), PDK, r.s.CORNERS, r.s.TEMPS_C, r.s.SUPPLIES_V)
        return (r.g.ac_request(*args) if bench == "gain" else r.s.make_request(bench, *args),
                r.make_request(bench, *args))

    def test_only_limits_tags_and_extra_measurements_are_added(self):
        for bench in r.BENCHES:
            base, req = self.driver_request(bench)
            extra = [m["name"] for m in r.EXTRA.get(bench, [])]
            stripped = copy.deepcopy(req)
            stripped["measurements"] = [{k: v for k, v in m.items() if k not in ("limits", "spec_row")}
                                        for m in req["measurements"] if m["name"] not in extra]
            self.assertEqual(stripped, base, bench)
            graded = {m["name"]: (m["spec_row"], m["limits"]) for m in req["measurements"] if "limits" in m}
            self.assertEqual(graded, {c.measurement: (c.row, c.limits) for c in r.CHECKS if c.bench == bench})

    def test_45_points_typical_passives(self):
        for bench in r.BENCHES:
            axes = self.driver_request(bench)[1]["corners"]
            self.assertEqual(len(axes["process"]) * len(axes["temperature_c"]) * len(axes["supply_v"]["vdd"]), 45)
            for p in axes["process"]:
                self.assertEqual(p["sections"], [p["name"], "res_typical", "mimcap_typical"])


class ManifestDeclaration(unittest.TestCase):
    def test_declares_exactly_the_spec_rows(self):
        self.assertEqual(set(spec_rows()), set(ROW_IDS))
        self.assertEqual([d["id"] for d in declared()], [ROW_IDS[k] for k in spec_rows()])

    def test_a_row_is_a_gap_exactly_when_the_spec_has_not_ratified_it(self):
        gaps = {d["id"]: d.get("gap") for d in declared()}
        for label, (_target, status) in spec_rows().items():
            ratified = status.startswith("**Ratified")
            if label in RATIFIED_UNCITED:
                self.assertTrue(ratified, f"{label}: listed as ratified without an envelope, but is not ratified")
                for text in RATIFIED_UNCITED[label]:
                    self.assertIn(text, gaps[ROW_IDS[label]] or "", label)
                continue
            self.assertEqual(gaps[ROW_IDS[label]] is None, ratified, f"{label}: {status[:60]}")
        self.assertEqual({k for k, v in gaps.items() if v is None}, set(r.ROWS))

    def test_each_citation_is_pinned_and_covers_its_bench(self):
        cites = citations()
        self.assertEqual([b for b, _, _ in cites], list(r.BENCHES))
        self.assertEqual(len({Path(c["file"]).parents[1] for _, c, _ in cites}), 1, "citations mix run ids")
        for bench, c, env in cites:
            self.assertEqual(c["rows"], r.rows_of(bench))
            self.assertEqual(c["content_hash"], env["provenance"]["input"]["content_hash"])
            self.assertEqual(c["content_hash"], r.bench_hash(bench))

    def test_signoff_record_is_partial_coverage_with_derived_rows(self):
        item = next(i for i in json.loads(SIGNOFF.read_text())["items"] if i["id"] == 5)
        self.assertEqual((item["status"], item["reason"]), ("unmet", "partial_coverage"))
        self.assertEqual({c["status"] for c in item["citations_graded"]}, {"met"})
        d = item["detail"]
        self.assertEqual((d["failed_rows"], d["uncovered_rows"]), ([], []))
        self.assertEqual(d["row_sources"], {row: "derived" for row in r.ROWS})
        self.assertEqual(d["declared_gaps"], [x for x in declared() if "gap" in x])

    def test_readme_table_agrees_with_the_envelopes(self):
        lines = {m.group(1): m.group(0) for m in re.finditer(r"^\| `([a-z-]+)` \|.*$", README.read_text(), re.M)}
        for d in declared():
            line = lines[d["id"]]
            if "gap" in d:
                self.assertIn("| gap |", line)
                self.assertIn(d["gap"], line)
                continue
            bench, _, env = next(x for x in citations() if d["id"] in x[1]["rows"])
            got = r.row_summary(d["id"], env)
            self.assertIn(f"| {bench} |", line)
            self.assertIn(r.h.fmt_key(got["binding"]), line)
            self.assertIn(f"{got['value']:.4g} {r.ROWS[d['id']][1]}", line)
            self.assertIn(f"{got['verdict']} {got['n_pass']}/{got['n']}", line)


class CommittedEnvelopes(unittest.TestCase):
    def test_graded_run_of_the_committed_bench_dut_grid_and_pdk(self):
        for bench, _, env in citations():
            self.assertEqual(r.envelope_problems(bench, env, WANT), [], bench)
            self.assertEqual((env["status"], env["corner_count"], env["passed"]), ("pass", 45, 45))

    def test_no_host_paths(self):
        for bench, c, _ in citations():
            self.assertNotRegex((REPO / c["file"]).read_text(), r"/home/|/tmp/|/Users/", bench)

    def test_problems_are_detected(self):
        bench, _, good = citations()[0]

        def problems(edit):
            env = copy.deepcopy(good)
            edit(env)
            return "; ".join(r.envelope_problems(bench, env, WANT))

        self.assertIn("missing result", problems(lambda e: e["corners"].pop()))
        self.assertIn("a_first_db: limits None", problems(lambda e: e["measurements"][0].update(limits=None)))
        self.assertIn("expected", problems(lambda e: e["measurements"][0].update(limits={"min": 50.0})))
        self.assertIn("spec_row 'gbw'", problems(lambda e: e["measurements"][0].update(spec_row="gbw")))
        self.assertIn("no value", problems(lambda e: e["corners"][3]["measurements"][1].update(value=None)))
        self.assertIn("not a verdict", problems(lambda e: e.update(status="not_checked")))
        self.assertIn("not the committed", problems(lambda e: e["provenance"]["input"].update(content_hash="sha256:0")))
        self.assertIn("stale DUT", problems(lambda e: e["environment"].update(netlist_closure=[])))
        self.assertIn("not the pinned", problems(lambda e: e["provenance"]["pdk"].update(version="open_pdks c6d73a3")))
        self.assertIn("did not simulate the client's", problems(
            lambda e: e["environment"]["remote"]["runner_model_inputs"][0].update(sha256="0")))
        self.assertIn("did not simulate the client's", problems(
            lambda e: e["environment"].pop("staged_model_inputs")))
        self.assertEqual("", problems(lambda e: e.update(status="fail")))  # a missed bound is a result


class CrossCheck(unittest.TestCase):
    """klt may be stricter than the driver, never more lenient."""

    K = ("ss", 125.0, 2.97)

    def run_slew(self, driver_vus, t=38.7e-9, status="pass", valid=True):
        rep = {"corners": [{"process": "ss", "temperature_c": 125, "supply_v": {"vdd": 2.97}, "measurements": [
            {"name": n, "value": t, "status": status} for n in ("trise_s", "tfall_s")]}]}
        m = r.s.Metrics("slew", valid, "stub", slew_vus=driver_vus)
        with mock.patch.object(r.s, "analyse_report", return_value=({self.K: m}, {}, [])):
            return "; ".join(r.crosscheck("slew", rep, [self.K])[1])

    def test_agreement_passes(self):
        self.assertEqual(self.run_slew(15.50), "")

    def test_lenient_klt_pass_blocks(self):
        self.assertIn("klt passes slew-rate but the driver", self.run_slew(9.9, t=59.9e-9))

    def test_disagreement_and_invalid_extraction_block(self):
        self.assertIn("vs driver", self.run_slew(12.0))
        self.assertIn("driver extraction invalid", self.run_slew(15.5, valid=False))

    def test_stricter_klt_is_allowed(self):
        self.assertEqual(self.run_slew(15.50, status="fail"), "")


if __name__ == "__main__":
    unittest.main()
