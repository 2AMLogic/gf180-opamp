#!/usr/bin/env python3
"""Tests of the offset closure study's S0 deliverables (issue #652).

No simulation: nothing here runs an analysis, calls klt or reaches a submit
path. `ElaborationTests` has ngspice read and expand each generated bench and
print the device cards it built (`listing e`), then quit before any analysis;
it is skipped without ngspice or the PDK (a failure under SIM_REQUIRE_PREREQS).

    python3 sim/offset-mc/test_closure_s1.py
"""

from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import closure_s1 as c  # noqa: E402
import harness  # noqa: E402
from harness import Pdk, PdkNotFound, find_pdk, skip_or_fail  # noqa: E402

r = c.r
PREREG = HERE / "closure-study-preregistration.md"
PLAN_REL = "spec/offset-closure-plan.md"
PLAN_COMMIT = "d4174dd80a121d79d0da8e573ba41f753acd9b31"
PLAN_SHA256 = "29c4e393f8d1226f15e09e1d33257a5258a54d8f22296072d8d1556cc9bf86e4"
BASELINES = {
    "20261010-185141-e4be1ac.md": "6d7f3da43d4c3c7a363d95931c52bf4b46b63635c6eb64dc9792cf7dfebec817",
    "20261102-180605-ce516ce.md": "afa9af8e82f9ab8212e169fe800d44edf40e6423e0ece568687b5b6f1c246fef",
}
#: Written out here, not taken from the module under test.
ON = {
    "pair": {"xm1", "xm2"},
    "mirror": {"xm3", "xm4"},
    "rest": {"xm5", "xm6", "xm7", "xmb1"},
    "all-on": {"xm1", "xm2", "xm3", "xm4", "xm5", "xm6", "xm7", "xmb1"},
    "all-off": set(),
}
UNITS = {"pair": 300, "mirror": 300, "rest": 300, "all-on": 300, "all-off": 40, "sensitivity": 16}


def fake_pdk(root: Path) -> Pdk:
    (root / "libs.tech" / "ngspice").mkdir(parents=True)
    (root / "libs.tech" / "ngspice" / "design.ngspice").write_text(".param sw_stat_mismatch = 0\n")
    return Pdk(root, "gf180mcuD", "test")


class Submitted(AssertionError):
    pass


@contextlib.contextmanager
def no_submission():
    """Every way out of the process, and every harness submit helper, raises."""
    def trip(*a, **kw):
        raise Submitted("a submission path was reached")

    with contextlib.ExitStack() as st:
        for target, name in ((subprocess, "run"), (subprocess, "Popen"), (os, "system"), (os, "posix_spawn"),
                             (socket, "socket"), (harness, "run_klt"), (harness, "run_klt_retrying"),
                             (harness, "run_klt_resubmitting"), (harness, "submit_request"), (r, "run_klt"),
                             (r, "run_klt_retrying"), (r, "run_klt_resubmitting")):
            st.enter_context(mock.patch.object(target, name, trip))
        yield


class PreviewCase(unittest.TestCase):
    """One preview over a stub PDK, written with every submission path tripped."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        cls.out = cls.root / "s1"
        cls.netlist_before = r.DUT_EXPORT.read_bytes()
        with no_submission():
            cls.summary = c.preview(cls.out, fake_pdk(cls.root / "pdk"))
        cls.reqs = {n: json.loads((cls.out / f"{n}.request.json").read_text()) for n in UNITS}

    def bench(self, name: str) -> tuple[str, str]:
        return (self.out / name / "tb.spice").read_text(), (self.out / name / r.DUT_INCLUDE_NAME).read_text()


class SelectorTests(PreviewCase):
    def test_each_selection_enables_exactly_its_devices(self):
        for name, on in ON.items():
            with self.subTest(selection=name):
                self.assertEqual(c.effective_switch(*self.bench(name)), {d: float(d in on) for d in ON["all-on"]})

    def test_all_on_and_all_off_match_the_existing_global_switch_benches(self):
        pdk = fake_pdk(self.root / "pdk-global")
        for name, switch in (("all-on", 1), ("all-off", 0)):
            work = self.root / f"global-{switch}"
            tb = r.materialise(work, pdk, mismatch=switch).read_text()
            existing = c.effective_switch(tb, (work / r.DUT_INCLUDE_NAME).read_text())
            self.assertEqual(c.effective_switch(*self.bench(name)), existing)
            self.assertEqual(set(existing.values()), {float(switch)})

    def test_the_gate_is_the_only_edit_and_the_testbench_is_the_committed_one(self):
        committed = r.load_dut_text()
        for name in ON:
            tb, dut = self.bench(name)
            self.assertEqual(c.unselect_dut(dut), committed)
            self.assertIn("\n.param sw_stat_mismatch=1\n", tb)
            self.assertEqual(tb.replace(f"{self.out / name}/", ""), r.TESTBENCH.read_text())

    def test_the_committed_netlist_bytes_are_unchanged(self):
        self.assertEqual(r.DUT_EXPORT.read_bytes(), self.netlist_before)

    def test_a_device_outside_the_groups_is_refused(self):
        dut = r.load_dut_text()
        with self.assertRaises(ValueError):
            c.select_dut(dut, ("xm9",))
        extra = dut.replace("\nXM5 ", "\nXM9 a b c d nfet_03v3 L=1u W=1u\nXM5 ", 1)
        with self.assertRaises(RuntimeError):
            c.select_dut(extra, ())


class RequestTests(PreviewCase):
    def test_monte_carlo_requests(self):
        for name in ON:
            with self.subTest(selection=name):
                req = self.reqs[name]
                self.assertEqual(req["monte_carlo"], {"n": UNITS[name], "seed": 45, "vary": "mismatch"})
                self.assertEqual(req["corners"], {
                    "process": [{"name": "typical", "sections": ["typical", "res_typical", "mimcap_typical"]}],
                    "supply_v": {"vdd": [3.3], "vcm": [1.65]}, "temperature_c": [27.0]})
                self.assertEqual(Path(req["netlist"]), self.out / name / "tb.spice")
                self.assertTrue(req["options"]["stage_model_inputs"])

    def test_every_request_waits_for_capacity_and_pins_no_backend(self):
        for req in self.reqs.values():
            self.assertEqual(req["batch"]["capacity_wait_s"], 600)
            self.assertNotIn("backend", req)

    def test_sensitivity_is_16_deterministic_units_independent_of_the_selector(self):
        req = self.reqs["sensitivity"]
        self.assertNotIn("monte_carlo", req)
        self.assertEqual(len({d["id"] for d in req["decks"]}), 16)
        committed = r.load_dut_text().splitlines()
        moved = []
        for d in req["decks"]:
            deck = Path(d["deck"])
            text, dut = deck.read_text(), (deck.parent / r.DUT_INCLUDE_NAME).read_text()
            self.assertIn("\n.param sw_stat_mismatch=0\n", text)
            self.assertNotIn(c.WRAP_SUFFIX, dut)
            self.assertNotRegex(text, r"(?im)^\.include '/")  # klt refuses absolute includes in a deck
            self.assertIn("\nVdd vdd 0 dc 3.3\nVcm vinp 0 dc 1.65\n", text)
            self.assertIn("\n.temp 27\n", text)
            diff = [(a, b) for a, b in zip(committed, dut.splitlines(), strict=True) if a != b]
            self.assertEqual(len(diff), 1, d["id"])
            (a, b), w = diff[0], r" W=([\d.]+)u "
            self.assertEqual(re.sub(w, " ", a), re.sub(w, " ", b))
            moved.append((a.split()[0].lower(), round(float(re.search(w, b)[1]) / float(re.search(w, a)[1]), 6)))
        self.assertEqual(sorted(moved), sorted((dev, k) for dev in ON["all-on"] for k in (0.9, 1.1)))

    def test_request_count_and_total(self):
        self.assertEqual(self.summary["units"], UNITS)
        self.assertEqual((self.summary["requests"], self.summary["total_units"]), (6, 1256))
        self.assertEqual((self.summary["authorized"], self.summary["submitted"]), (False, False))


class SubmissionBoundaryTests(unittest.TestCase):
    def run_main(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            pdk = fake_pdk(Path(d) / "pdk")
            with mock.patch.object(c, "find_pdk", lambda: pdk), no_submission():
                try:
                    rc = c.main([a.replace("{tmp}", d) for a in argv])
                except SystemExit as exc:
                    rc = exc.code
        return rc, out.getvalue()

    def test_dry_run_reaches_no_submission_path_and_shows_the_accounting(self):
        rc, out = self.run_main("--dry-run", "--out", "{tmp}/s1")
        self.assertEqual(rc, 0, out)
        self.assertIn("6 requests, 1256 units", out)
        self.assertIn("S1 is not authorized", out)

    def test_the_tripwire_trips(self):
        with no_submission():
            with self.assertRaises(Submitted):
                harness.run_klt({}, Path("/nonexistent"), None, Path("/nonexistent"))
            with self.assertRaises(Submitted):
                subprocess.run(["true"])
        with mock.patch.object(c, "write_sensitivity", lambda out, pdk: subprocess.run(["klt", "sim"])):
            with self.assertRaises(Submitted):
                self.run_main("--dry-run", "--out", "{tmp}/s1")

    def test_without_dry_run_it_refuses(self):
        rc, out = self.run_main()
        self.assertEqual(rc, 2)
        self.assertIn("not authorized", out)

    def test_it_refuses_to_write_into_the_repository(self):
        target = HERE / "corners" / "s1-preview"
        rc, out = self.run_main("--dry-run", "--out", str(target))
        self.assertEqual(rc, 2)
        self.assertIn("scratch, not evidence", out)
        self.assertFalse(target.exists())


class ElaborationTests(unittest.TestCase):
    """What ngspice itself builds from each bench: read, expand, print, quit. No analysis."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("ngspice"):
            skip_or_fail("ngspice not found")
        try:
            cls.pdk = find_pdk()
        except PdkNotFound as exc:
            skip_or_fail(str(exc))
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve()
        c.preview(cls.root / "s1", cls.pdk)
        cls.cards = {n: cls.expand(cls.root / "s1" / n / "tb.spice") for n in ON}
        for sw in (0, 1):
            cls.cards[f"global-{sw}"] = cls.expand(r.materialise(cls.root / f"g{sw}", cls.pdk, mismatch=sw))

    @classmethod
    def expand(cls, tb: Path) -> dict[str, dict[str, float]]:
        """device -> every parameter of the MOSFET card ngspice expanded it to, at one fixed seed."""
        deck = ["* expansion only, no analysis", *(f".lib '{cls.pdk.model_lib}' {s}" for s in ("typical", *r.PASSIVE_SECTIONS)),
                f".include '{tb}'", ".options seed=45", ".control", "listing e", "quit", ".endc", ".end"]
        path = tb.parent / "expand.cir"
        path.write_text("\n".join(deck) + "\n")
        p = subprocess.run(["ngspice", "-b", str(path)], capture_output=True, text=True, cwd=tb.parent, timeout=120,
                           env={**os.environ, "HOME": str(tb.parent)})
        cards = {}
        for ln in p.stdout.splitlines():
            m = re.match(r"\s*\d+ : m\.xdut\.(\w+)\.(?:x[np]gate\.)?m0 (.*)", ln)
            if m:
                cards[m[1]] = {k: float(v) for k, v in re.findall(r"(\w+)=\s*(\S+)", m[2])}
        if set(cards) != ON["all-on"]:
            raise AssertionError(f"expected eight expanded MOSFETs, got {sorted(cards)}\n{p.stdout[-1500:]}{p.stderr[-1500:]}")
        return cards

    def test_each_selection_perturbs_exactly_its_devices(self):
        for name, on in ON.items():
            for dev, card in self.cards[name].items():
                with self.subTest(selection=name, device=dev):
                    if dev in on:
                        self.assertNotEqual(card["delvto"], 0.0)
                        self.assertNotEqual(card["mulu0"], 1.0)
                    else:
                        self.assertEqual((card["delvto"], card["mulu0"]), (0.0, 1.0))

    def test_all_on_and_all_off_build_the_global_switch_cards(self):
        # every parameter, geometry included; at one seed also the same draws
        self.assertEqual(self.cards["all-on"], self.cards["global-1"])
        self.assertEqual(self.cards["all-off"], self.cards["global-0"])

    def test_an_enabled_device_keeps_its_all_on_draw(self):
        for name in ("pair", "mirror", "rest"):
            for dev in ON[name]:
                self.assertEqual(self.cards[name][dev], self.cards["global-1"][dev], f"{name}/{dev}")


class PreregistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = PREREG.read_text()

    def plan(self) -> str:
        raw = (r.REPO_ROOT / PLAN_REL).read_bytes()
        if hashlib.sha256(raw).hexdigest() != PLAN_SHA256:  # the plan moved on: read the cited revision
            p = subprocess.run(["git", "-C", str(r.REPO_ROOT), "show", f"{PLAN_COMMIT}:{PLAN_REL}"], capture_output=True)
            if p.returncode:
                skip_or_fail(f"{PLAN_COMMIT} is not in this checkout")
            raw = p.stdout
        self.assertEqual(hashlib.sha256(raw).hexdigest(), PLAN_SHA256)
        return raw.decode()

    def test_the_rule_area_stop_and_stop_rules_are_verbatim(self):
        plan = self.plan()
        for start, end in (("### 3.3 The area stop", "\n## 4. "), ("### 6.1 The statistic", "\n## 7. "),
                           ("**Stop rules** (DR-0007", "\n**Executor**")):
            i = plan.index(start)
            self.assertIn("```markdown\n" + plan[i:plan.index(end, i)].rstrip("\n") + "\n```", self.text, start)

    def test_citations_and_baseline_pins(self):
        self.assertIn(PLAN_COMMIT, self.text)
        self.assertIn(PLAN_SHA256, self.text)
        self.assertIn(harness.PINNED_PDK_REV, self.text)
        for name, sha in BASELINES.items():
            self.assertEqual(hashlib.sha256((HERE / "records" / name).read_bytes()).hexdigest(), sha)
            self.assertIn(f"| `sim/offset-mc/records/{name}` | `{sha}` |", self.text)

    def test_the_control_thresholds_follow_from_the_retained_evidence(self):
        with (HERE / "corners" / "20261010-185141-e4be1ac" / "offset_samples.csv").open(newline="") as fh:
            vos = [float(x["offset_v"]) for x in csv.DictReader(fh)
                   if (x["corner"], float(x["temperature_c"]), float(x["vdd_v"])) == ("typical", 27.0, 3.3)]
        sigma, half = 1e3 * r.stats_of(vos).sigma, 2 * math.sqrt(2) / math.sqrt(2 * (len(vos) - 1))
        self.assertIn(f"**{sigma * (1 - half):.3f} to {sigma * (1 + half):.3f} mV**", self.text)
        rep = json.loads((HERE / "corners" / "20261018-130136-fbdbf60" / "controls" / "switch-off-mc.klt-report.json").read_text())
        off = {m["value"] for s in rep["corners"] for m in s["measurements"] if m["name"] == "vos_v"}
        self.assertEqual(len(off), 1)
        self.assertIn(f"**−{abs(off.pop()) * 1e3:.7f} mV**", self.text)

    def test_the_estimate_is_the_tools(self):
        e = c.estimate(6, 1256)
        self.assertIn(f"**{e['low_s']:.0f}–{e['high_s']:.0f} s**", self.text)
        self.assertIn(f"{e['mid_s']:.0f} s", self.text)


if __name__ == "__main__":
    unittest.main()
