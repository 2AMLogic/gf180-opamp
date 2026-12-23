#!/usr/bin/env python3
"""No-simulator self-test of the Stage A runner's classification logic (issue #295).

    python3 sim/buck-load-gbw-pm/test_stage_a.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_stage_a as S  # noqa: E402


def freqs():
    return np.logspace(-1, 9, 201)


def two_pole(a0_db=80.0, p1=100.0, p2=2e6):
    f = freqs()
    return f, 10 ** (a0_db / 20) / ((1 + 1j * f / p1) * (1 + 1j * f / p2))


def dev(on=True, sat=True, name="M1"):
    return S.DevOp(name, "r", 5e-6, 0.8 if on else 0.5, 0.68, 1.0 if sat else 0.0, 0.1, 1e-5, on, sat)


def load_dat(path):
    d = np.loadtxt(path)
    return d[:, 0], d[:, 1] + 1j * d[:, 2]


def record(sweeps):
    """A record rendered without a simulator; only its header and the C1-C4 table matter here."""
    with mock.patch.object(S, "ngspice_version", return_value="ngspice-test"):
        return S.build_record(record="t", stamp=datetime(2026, 12, 21), pdk=S.Pdk(Path("/nonexistent"), "gf180mcuD", "test"),
                              regions=[], nominal=None, vc_runs=[], iso={}, iso_problems=[],
                              cls={"kind": "valid", "faults": []}, beta_errs=[], argv=[], sha="0000000", sweeps=sweeps)


def line(md, prefix):
    hits = [l for l in md.splitlines() if l.startswith(prefix)]
    assert len(hits) == 1, hits
    return hits[0]


def sweep(name, ok=True):
    """A DC input sweep result; an ok one carries data so the record's section 4 renders."""
    if not ok:
        return S.SweepRun(name, False, "no result")
    vin = np.arange(0.0, 1.5001, 0.05)
    return S.SweepRun(name, True, "", vin, {"v(vc)": vin.copy(), "v(xdut.tail)": np.full_like(vin, 0.6)})


class Plateau(unittest.TestCase):
    def test_flat_passes(self):
        f, h = two_pole()
        self.assertTrue(S.plateau_check(f, h)["ok"])

    def test_inadequate_isolation_rejected(self):
        f = freqs()
        h = 1000 / (1 + 1j * 1e-1 * 1e4 / (2 * np.pi * f * 1e4 + 1e-30) * 0 + 1j * f / 0.5)  # pole inside decade
        self.assertFalse(S.plateau_check(f, h)["ok"])

    def test_wrong_polarity_rejected(self):
        f, h = two_pole()
        self.assertIn("polarity", S.plateau_check(f, -h)["reason"])

    def test_nonfinite_rejected(self):
        f, h = two_pole()
        h[3] = np.nan
        self.assertFalse(S.plateau_check(f, h)["ok"])


class Crossings(unittest.TestCase):
    def test_single_pole_unity(self):
        f = freqs()
        h = 1000 / (1 + 1j * f / 1e3)
        (fx, d), = S.level_crossings(f, 20 * np.log10(abs(h)))
        self.assertEqual(d, "down")
        self.assertAlmostEqual(fx / 1e6, 1.0, delta=0.03)

    def test_small_signal_known_margin(self):
        f, aol = two_pole(80, 100.0, 2e6)
        beta = np.full_like(aol, 0.01)  # 1/beta = 40 dB
        r = S.small_signal(f, aol, beta)
        down = [c for c in r["crossings"] if c["direction"] == "down"]
        self.assertEqual(len(down), 1)
        # |T| = 1 where |Aol| = 100: GBW = 1e4 * 100 Hz = 1e6 Hz, so f ~ 1e4 Hz
        self.assertAlmostEqual(down[0]["f_hz"] / 1e4, 1.0, delta=0.05)
        want = 180 - np.degrees(np.arctan(down[0]["f_hz"] / 100.0)) - np.degrees(np.arctan(down[0]["f_hz"] / 2e6))
        self.assertAlmostEqual(down[0]["margin_deg"], want, delta=0.5)


NAN = float("nan")


class Region(unittest.TestCase):
    def ops(self, **kw):
        return {"xm1": dev(name="M1", **kw), "xm2": dev(name="M2", **kw), "xm5": dev(name="M5")}

    def lost(self, name="M5"):
        return S.DevOp(name, "r", NAN, NAN, NAN, NAN, NAN, NAN, False, False)

    def test_valid(self):
        self.assertEqual(S.region_verdict(self.ops()), (True, True, []))

    def test_pair_off_is_a_measured_invalid_region(self):
        measured, valid, why = S.region_verdict(self.ops(on=False))
        self.assertEqual((measured, valid), (True, False))
        self.assertTrue(any("off" in w for w in why))

    def test_missing_is_never_valid_and_not_measured(self):
        ops = self.ops()
        ops["xm5"] = self.lost()
        measured, valid, why = S.region_verdict(ops)
        self.assertEqual((measured, valid), (False, False))
        self.assertEqual(why, ["M5: operating point missing (id, vgs, vth, vds, vdsat)"])

    def test_missing_reason_names_the_value(self):
        ops = self.ops()
        ops["xm1"] = S.DevOp("M1", "r", 5e-6, NAN, 0.68, 1.0, 0.1, 1e-5, False, True)
        self.assertEqual(S.region_verdict(ops)[2], ["M1: operating point missing (vgs)"])

    def test_partially_measured_is_not_measured(self):
        ops = self.ops()
        ops["xm1"] = self.lost("M1")
        self.assertEqual(S.region_verdict(ops)[:2], (False, False))

    def test_unmeasured_device_carries_no_region_label(self):
        self.assertEqual(self.lost().region, "n/a")
        self.assertEqual((dev().region, dev(sat=False).region, dev(on=False).region), ("sat", "triode", "off"))


class Classification(unittest.TestCase):
    base = dict(region_measured=True, region_reasons=[], region_valid=True, servo_ok=True,
                iso_problems=[], plateau_ok=True, ac_region_reproduces=True)

    def test_valid(self):
        self.assertEqual(S.classify(**self.base)["kind"], "valid")

    def test_invalid_region_is_finding_and_stops(self):
        c = S.classify(**{**self.base, "region_valid": False})
        self.assertEqual((c["kind"], c["stop"]), ("finding", True))

    def test_unmeasured_region_is_bench_fault_not_finding(self):
        lost = ["M1: operating point missing (vgs)"]
        c = S.classify(**{**self.base, "region_measured": False, "region_reasons": lost, "region_valid": False})
        self.assertEqual((c["kind"], c["stop"]), ("bench-fault", False))
        self.assertEqual(len(c["faults"]), 1)
        self.assertIn(lost[0], c["faults"][0])

    def test_failed_region_run_named_in_the_fault(self):
        c = S.classify(**{**self.base, "region_measured": False, "region_valid": False,
                          "region_reasons": ["operating point not produced", "Error: singular matrix"]})
        self.assertEqual(c["kind"], "bench-fault")
        self.assertIn("singular matrix", c["faults"][0])

    def test_exit_code(self):
        base = {k: v for k, v in self.base.items() if not k.startswith("region")}
        for region, code in (((True, [], True), 0), ((True, [], False), 0),
                             ((False, ["M1: operating point missing (vgs)"], False), 1)):
            cls = S.classify(**{**base, "region_measured": region[0], "region_reasons": region[1],
                                "region_valid": region[2]})
            self.assertEqual(S.exit_code(cls), code)

    def test_servo_failure_is_bench_fault_not_finding(self):
        self.assertEqual(S.classify(**{**self.base, "servo_ok": False})["kind"], "bench-fault")

    def test_ac_only_invalid_region_is_bench_fault(self):
        self.assertEqual(S.classify(**{**self.base, "ac_region_reproduces": False})["kind"], "bench-fault")

    def test_iso_failure_is_bench_fault(self):
        self.assertEqual(S.classify(**{**self.base, "iso_problems": ["x"]})["kind"], "bench-fault")

    def test_routing_never_opens_a_row(self):
        for k in ("finding", "bench-fault", "valid"):
            self.assertNotIn("GBW >=", S.route(k))
        self.assertIn("unknown", S.route("valid"))


class Isolation(unittest.TestCase):
    RETAINED_RECORD = HERE / "corners" / "20261112-230854-c12a109"
    RETAINED_TRACE_FILES = ((S.LFB_NOMINAL, "ac_nominal"), (1e8, "ac_lfb1e+08"), (1e10, "ac_lfb1e+10"),
                            (S.LFB_INADEQUATE, "ac_lfb10000"))

    def run_for(self, lfb, plateau_ok=True, fx=1e5, ph=-120.0, dc=90.0):
        pl = dict(ok=plateau_ok, reason="" if plateau_ok else "no plateau: lowest decade varies 2.000 dB",
                  spread_db=0.01 if plateau_ok else 2.0, phase_deg=0.0 if plateau_ok else 60.0, dc_db=dc)
        return {"plateau": pl,
                "crossings": [{"f_hz": fx, "direction": "down", "phase_deg": ph, "margin_deg": 180 + ph}]}

    def analyzed(self, aol):
        return S.small_signal(freqs()[:len(aol)], aol, np.full(len(aol), 0.01))

    def runs(self, over=None):
        r = {S.LFB_NOMINAL: self.run_for(1), 1e8: self.run_for(1), 1e10: self.run_for(1),
             S.LFB_INADEQUATE: self.run_for(1, plateau_ok=False)}
        r.update(over or {})
        return r

    def retained_runs(self):
        _, beta = load_dat(self.RETAINED_RECORD / "beta.dat")
        r = {}
        for lfb, name in self.RETAINED_TRACE_FILES:
            f, aol = load_dat(self.RETAINED_RECORD / f"{name}.dat")
            r[lfb] = S.small_signal(f, aol, beta)
        return r

    def control_problem(self, runs):
        p = S.isolation_verdict(runs)
        self.assertEqual(len(p), 1, p)
        self.assertRegex(p[0], rf"^inadequate Lfb {S.LFB_INADEQUATE:g}\b")
        return p[0]

    def test_ok(self):
        self.assertEqual(S.isolation_verdict(self.runs()), [])

    def test_retained_control_passes_the_study(self):
        runs = self.retained_runs()
        self.assertFalse(runs[S.LFB_INADEQUATE]["plateau"]["ok"])
        self.assertEqual(S.isolation_verdict(runs), [])

    def test_inadequate_must_be_rejected(self):
        self.assertIn("NOT rejected", self.control_problem(self.runs({S.LFB_INADEQUATE: self.run_for(1)})))

    def test_missing_control_reported(self):
        self.assertIn("no usable AC trace", self.control_problem(self.runs({S.LFB_INADEQUATE: None})))

    def test_missing_retained_control_reported(self):
        runs = self.retained_runs()
        runs[S.LFB_INADEQUATE] = None
        self.assertIn("no usable AC trace", self.control_problem(runs))

    def check_failed_ac_control(self, expected_note):
        freq_beta, beta = load_dat(self.RETAINED_RECORD / "beta.dat")
        with tempfile.TemporaryDirectory() as scratch:
            work = Path(scratch)
            name = "ac_lfb10000"
            (work / f"{name}.raw").touch()
            pdk = S.Pdk(work, "gf180mcuD", "test")
            with patch.object(S, "run_ngspice", return_value=("", work / f"{name}.cir")):
                control = S.run_ac(work, pdk, name, S.LFB_INADEQUATE, S.VC_BIAS_ASSUMED, beta, freq_beta)

        self.assertFalse(control.ok_run)
        self.assertIsNone(control.result)
        self.assertIn(expected_note, control.note)
        runs = self.retained_runs()
        runs[S.LFB_INADEQUATE] = control.result
        problem = self.control_problem(runs)
        self.assertIn("no usable AC trace", problem)
        verdict = S.classify(region_measured=True, region_reasons=[], region_valid=True, servo_ok=True,
                             iso_problems=[problem], plateau_ok=True, ac_region_reproduces=True)
        self.assertEqual((verdict["kind"], verdict["stop"]), ("bench-fault", False))

    def test_run_ac_short_control_trace(self):
        freq, aol = load_dat(self.RETAINED_RECORD / "ac_lfb10000.dat")
        vectors = {"frequency": freq[:5], "v(vc)": aol[:5], "v(vinp)": np.ones(5), "v(fbn)": np.zeros(5)}
        with patch.object(S, "read_raw", return_value=vectors):
            self.check_failed_ac_control("frequency axis differs from the 1/beta run")

    def test_run_ac_unreadable_control_rawfile(self):
        with patch.object(S, "read_raw", side_effect=PermissionError("permission denied")):
            self.check_failed_ac_control("permission denied")

    def test_unusable_control_trace_reported(self):
        f, aol = two_pole()
        bad = aol.copy()
        bad[3] = np.nan
        for why, trace in (("non-finite data", bad), ("too few points or mismatched shapes", aol[:5])):
            with self.subTest(why):
                res = self.analyzed(trace)
                self.assertEqual(res["plateau"], dict(ok=False, reason=why))
                self.assertIn(f"no usable AC trace ({why})", self.control_problem(
                    self.runs({S.LFB_INADEQUATE: res})))

    def test_control_defect_is_bench_fault(self):
        f, aol = two_pole()
        controls = {"missing": None, "passes the plateau check": self.run_for(1),
                    "unusable trace": self.analyzed(aol[:5])}
        for label, control in controls.items():
            with self.subTest(label):
                p = S.isolation_verdict(self.runs({S.LFB_INADEQUATE: control}))
                c = S.classify(region_measured=True, region_reasons=[], region_valid=True,
                               servo_ok=True, iso_problems=p, plateau_ok=True, ac_region_reproduces=True)
                self.assertEqual((c["kind"], c["stop"]), ("bench-fault", False))

    def test_disagreement_reported(self):
        p = S.isolation_verdict(self.runs({1e8: self.run_for(1, fx=1.2e5)}))
        self.assertTrue(any("crossing frequency" in x for x in p))


class Guards(unittest.TestCase):
    def test_committed_benches_pass(self):
        self.assertEqual(S.guard_tb(S.TB_REGION.read_text(), name="r"), [])
        self.assertEqual(S.guard_tb(S.TB_AC.read_text(), name="a"), [])
        self.assertEqual(S.guard_tb(S.TB_BETA.read_text(), name="b", need_dut=False), [])
        self.assertEqual(S.guard_load_inc(S.LOAD_INC.read_text()), [])

    def test_hand_declared_mosfet_rejected(self):
        self.assertTrue(S.guard_tb(S.TB_AC.read_text() + "\nM1 a b c d nfet_03v3\n", name="a"))

    def test_changed_consumer_value_rejected(self):
        self.assertTrue(S.guard_load_inc(S.LOAD_INC.read_text().replace("R2 fbn z 4.55k", "R2 fbn z 5k")))


class Cm1p5(unittest.TestCase):
    def tearDown(self):
        S.configure(0.6)

    def test_default_is_original_case(self):
        self.assertEqual((S.CFG["vcm"], S.CFG["rbot"], S.CFG["sweep"]), (0.6, "5k", False))

    def test_cm1p5_selects_new_load_and_sweep(self):
        S.configure(1.5)
        self.assertEqual((S.CFG["rbot"], S.CFG["sweep"]), ("50k", True))
        self.assertEqual(S.guard_load_inc(S.CFG["load"].read_text(), "50k"), [])

    def test_unsupported_vcm_rejected(self):
        with self.assertRaises(ValueError):
            S.configure(1.0)

    def test_load_guard_is_per_case(self):
        new = S.LOAD_INC_CM1P5.read_text()
        self.assertTrue(S.guard_load_inc(new, "5k"))  # 50k load fails the 0.6 V expectation
        self.assertTrue(S.guard_load_inc(S.LOAD_INC.read_text(), "50k"))

    def test_new_load_other_values_unchanged(self):
        errs = S.guard_load_inc(S.LOAD_INC_CM1P5.read_text().replace("C1 z vc 1.75n", "C1 z vc 2n"), "50k")
        self.assertEqual(len(errs), 1)
        self.assertIn(": c1 is", errs[0])

    def test_sweep_benches_guarded(self):
        self.assertEqual(S.guard_tb(S.TB_SWEEP_FOLLOWER.read_text(), name="f"), [])
        self.assertEqual(S.guard_tb(S.TB_SWEEP_OPEN.read_text(), name="o"), [])


class CaseSelection(unittest.TestCase):
    """Each common-mode case is defined once and selected as a unit, provenance included."""

    def tearDown(self):
        S.configure(0.6)

    def test_switch_selects_the_complete_case(self):
        for vcm in (0.6, 1.5, 0.6):
            S.configure(vcm)
            self.assertEqual(S.CFG, S.VCM_CASES[vcm])

    def test_record_describes_the_selected_case(self):
        for vcm in (0.6, 1.5, 0.6):
            S.configure(vcm)
            case = S.VCM_CASES[vcm]
            md = record([sweep("follower")] if case["sweep"] else [])
            self.assertEqual(line(md, "- **Consumer load of record**"), f"- **Consumer load of record**: {case['load_note']}")
            self.assertIn(f"Rbot = {case['rbot']}", line(md, "- **Common mode / Rbot**"))
            c2 = line(md, "| C2 |")
            self.assertIn(f"VREF = FBN = {vcm:g} V as stated by the consumer ({case['c2_src']})", c2)
            if case["sweep"]:
                self.assertIn("covered only by the DC input sweep", c2)
            else:
                self.assertIn("; no soft-start VCM sweep", c2)

    def test_c2_row_absent_sweep(self):
        S.configure(1.5)
        for sweeps in ([], None):
            c2 = line(record(sweeps), "| C2 |")
            self.assertTrue(c2.endswith("; no soft-start VCM sweep |"), c2)
            self.assertNotIn("DC input sweep", c2)

    def test_c2_row_successful_sweep(self):
        c2 = line(record([sweep("follower"), sweep("open loop")]), "| C2 |")
        self.assertIn("the start-up ramp is covered only by the DC input sweep (static, not a transient) |", c2)
        self.assertNotIn("no result", c2)

    def test_c2_row_failed_sweep(self):
        c2 = line(record([sweep("follower"), sweep("open loop", ok=False)]), "| C2 |")
        self.assertIn("DC input sweep (static, not a transient), which gave no result for: open loop |", c2)
        self.assertNotIn("follower", c2)

    def test_c2_row_all_sweeps_failed(self):
        S.configure(1.5)
        names = ("follower", "open loop -1 mV", "open loop 0 mV", "open loop +1 mV")
        c2 = line(record([sweep(name, ok=False) for name in names]), "| C2 |")
        self.assertIn("static DC input sweeps were attempted but none yielded a result", c2)
        self.assertNotIn("covered", c2)


class Sweep(unittest.TestCase):
    def test_parse_wrdata(self):
        txt = "0 1 0 2\n0.5 3 0.5 4\n"
        x, cols = S.parse_wrdata(txt, 2)
        self.assertEqual(list(x), [0.0, 0.5])
        self.assertEqual(list(cols[1]), [2.0, 4.0])

    def test_parse_wrdata_wrong_width(self):
        with self.assertRaises(ValueError):
            S.parse_wrdata("0 1 0 2\n", 3)

    def test_rail_flags(self):
        got = S.rail_flags(np.array([0.0, 0.5, 3.25, float("nan")]))
        self.assertEqual(got, ["low", "ok", "high", "undefined"])


#: A two-point complex (`.ac`) rawfile carrying the vectors `run_ac` has ngspice write.
RAW_AC = (
    "Title: t\nPlotname: AC Analysis\nFlags: complex\nNo. Variables: 4\nNo. Points: 2\n"
    "Variables:\n\t0\tfrequency\tfrequency grid=3\n\t1\tv(vc)\tvoltage\n"
    "\t2\tv(vinp)\tvoltage\n\t3\tv(fbn)\tvoltage\nValues:\n"
    " 0\t1.0e0,0.0e0\n\t2.0e0,1.0e0\n\t1.0e0,0.0e0\n\t1.0e-6,0.0e0\n\n"
    " 1\t1.0e1,0.0e0\n\t1.0e0,-1.0e0\n\t1.0e0,0.0e0\n\t0.0e0,0.0e0\n"
)
AC_NAMES = ("v(vc)", "v(vinp)", "v(fbn)")

#: Run by a fresh interpreter (argv: this directory, rawfile text, vector names): reads the
#: rawfile through the Stage A reader, then prints every loaded gain-experiment module.
GAIN_LOAD_PROBE = """
import sys, tempfile
from pathlib import Path
here = Path(sys.argv[1])
sys.path.insert(0, str(here))
import run_stage_a as S
with tempfile.TemporaryDirectory() as scratch:
    raw = Path(scratch) / "ac.raw"
    raw.write_text(sys.argv[2])
    vec = S.read_raw(raw, tuple(sys.argv[3:]))
assert len(vec["frequency"]) == 2, vec
gain_dir = (here.parent / "gain-gbw-pm").resolve()
for name, module in sorted(sys.modules.items()):
    origin = getattr(module, "__file__", None)
    if name == "gain_gbw_pm_driver" or (origin and gain_dir in Path(origin).resolve().parents):
        print(name)
"""


class RawReader(unittest.TestCase):
    """`read_raw` on a complex rawfile, without the gain experiment (issue #573)."""

    def read(self, text, names=AC_NAMES):
        with tempfile.TemporaryDirectory() as scratch:
            raw = Path(scratch) / "ac.raw"
            raw.write_text(text)
            return S.read_raw(raw, names)

    def test_reads_every_vector(self):
        vec = self.read(RAW_AC)
        self.assertEqual(sorted(vec), ["frequency", "v(fbn)", "v(vc)", "v(vinp)"])
        np.testing.assert_array_equal(vec["frequency"], [1, 10])
        np.testing.assert_array_equal(vec["v(vc)"], [2 + 1j, 1 - 1j])
        np.testing.assert_array_equal(vec["v(vinp)"], [1, 1])
        np.testing.assert_array_equal(vec["v(fbn)"], [1e-6, 0])

    def test_malformed_rawfile_rejected(self):
        for why, text in (("has 8 values, expected 4 x 3 = 12", RAW_AC.replace("No. Points: 2", "No. Points: 3")),
                          ("non-finite values", RAW_AC.replace("2.0e0,1.0e0", "nan,1.0e0"))):
            with self.subTest(why), self.assertRaisesRegex(ValueError, why):
                self.read(text)

    def test_missing_required_vector_rejected(self):
        with self.assertRaisesRegex(ValueError, r"rawfile has no v\(vout\) vector"):
            self.read(RAW_AC, ("v(vc)", "v(vout)"))

    def test_reading_loads_no_gain_experiment_module(self):
        done = subprocess.run([sys.executable, "-c", GAIN_LOAD_PROBE, str(HERE), RAW_AC, *AC_NAMES],
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.split(), [])


CORNERS = HERE / "corners"
#: The two retained Stage A records: 1.50 V classified `valid`, 0.60 V a `finding`.
RETAINED = {1.5: CORNERS / "20261112-230854-c12a109", 0.6: CORNERS / "20261110-084324-e8a2a7b"}


def passing_ac(name, vc, ops):
    """An `AcRun` whose servo converged and whose plateau check passes."""
    r = S.AcRun(name, S.LFB_NOMINAL, vc, True, [], ops, {})
    f, h = two_pole()
    r.freq, r.aol, r.result = f, h, S.small_signal(f, h, np.full_like(h, 0.01))
    return r


class Replay(unittest.TestCase):
    """Retained region logs replayed through the simulator-free half of the runner,
    every other bench check passing (issue #551)."""

    def verdict(self, vcm, region_log=None, region_index=0):
        S.configure(vcm)
        ops = S.device_ops(S.parse_values((RETAINED[vcm] / "ac_nominal.log").read_text()))
        nominal = passing_ac("ac_nominal", S.VC_BIAS_ASSUMED, ops)
        vc_runs = [passing_ac(f"ac_vc{o:+.2f}", S.VC_BIAS_ASSUMED + o, ops) for o in S.VC_OFFSETS[1:]]
        regions = []
        for i, offset in enumerate(S.VC_OFFSETS):
            if i == region_index and region_log is not None:
                log = region_log
            else:
                log = (RETAINED[vcm] / f"region_{i}.log").read_text()
            regions.append(S.region_from_log(log, S.VC_BIAS_ASSUMED + offset))
        cls = S.classify_runs(regions, nominal, vc_runs, [], [])
        return regions[region_index], cls, S.exit_code(cls)

    def tearDown(self):
        S.configure(0.6)

    @staticmethod
    def without(log, accessor):
        return "\n".join(ln for ln in log.splitlines() if accessor not in ln)

    def test_intact_1p50v_log_stays_valid(self):
        region, cls, code = self.verdict(1.5)
        self.assertTrue(region.measured and region.valid)
        self.assertEqual((cls["kind"], cls["stop"], code), ("valid", False, 0))

    def test_omitted_xm1_vgs_is_a_bench_fault(self):
        log = self.without((RETAINED[1.5] / "region_0.log").read_text(), "xm1.m0[vgs]")
        region, cls, code = self.verdict(1.5, log)
        self.assertFalse(region.measured)
        self.assertEqual((cls["kind"], cls["stop"], code), ("bench-fault", False, 1))
        self.assertEqual(cls["faults"], ["closure-independent region check did not complete: "
                                         "VC = 1.40 V: M1: operating point missing (vgs)"])

    def test_missing_vgs_at_lower_vc_is_a_bench_fault(self):
        log = self.without((RETAINED[1.5] / "region_1.log").read_text(), "xm1.m0[vgs]")
        region, cls, code = self.verdict(1.5, log, region_index=1)
        self.assertFalse(region.measured)
        self.assertEqual((cls["kind"], cls["stop"], code), ("bench-fault", False, 1))
        self.assertEqual(cls["faults"], ["closure-independent region check did not complete: "
                                         "VC = 1.25 V: M1: operating point missing (vgs)"])

    def test_empty_upper_vc_log_is_a_bench_fault_at_either_common_mode(self):
        for vcm in RETAINED:
            with self.subTest(vcm=vcm):
                region, cls, code = self.verdict(vcm, "", region_index=2)
                self.assertFalse(region.measured)
                self.assertEqual((cls["kind"], cls["stop"], code), ("bench-fault", False, 1))
                self.assertEqual(cls["faults"], ["closure-independent region check did not complete: "
                                                 "VC = 1.55 V: operating point not produced"])

    def test_empty_region_log_is_a_bench_fault(self):
        region, cls, code = self.verdict(1.5, "")
        self.assertFalse(region.measured)
        self.assertEqual((cls["kind"], cls["stop"], code), ("bench-fault", False, 1))
        self.assertTrue(any("operating point not produced" in f for f in cls["faults"]), cls["faults"])

    def test_failed_region_run_is_a_bench_fault(self):
        log = (RETAINED[1.5] / "region_0.log").read_text() + "\nError: singular matrix\n"
        region, cls, code = self.verdict(1.5, log)
        self.assertFalse(region.ok_run or region.measured)
        self.assertEqual((cls["kind"], code), ("bench-fault", 1))
        self.assertTrue(any("singular matrix" in f for f in cls["faults"]), cls["faults"])

    def test_intact_0p60v_log_stays_a_finding(self):
        region, cls, code = self.verdict(0.6)
        self.assertTrue(region.measured)
        self.assertFalse(region.valid)
        self.assertEqual((cls["kind"], cls["stop"], code), ("finding", True, 0))
        self.assertTrue(any("is off" in r for r in region.reasons), region.reasons)
        self.assertTrue(any("not saturated" in r for r in region.reasons), region.reasons)

    def test_partially_measured_0p60v_log_is_not_a_finding(self):
        log = self.without((RETAINED[0.6] / "region_0.log").read_text(), "xm1.m0[vgs]")
        region, cls, code = self.verdict(0.6, log)
        self.assertFalse(region.measured)
        self.assertEqual((cls["kind"], cls["stop"], code), ("bench-fault", False, 1))


if __name__ == "__main__":
    unittest.main()
