#!/usr/bin/env python3
"""No-simulator self-test of the Stage B runner (issue #295).

    python3 sim/buck-load-gbw-pm/test_stage_b.py
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_stage_b as B  # noqa: E402

A, S = B.A, B.harness
RETAINED = HERE / "corners" / B.STAGE_A_RECORD
CF = A.VC_BIAS_ASSUMED


def setUpModule():
    A.configure(1.5)


def load_dat(path):
    d = np.loadtxt(path)
    return d[:, 0], d[:, 1] + 1j * d[:, 2]


FREQ, BETA = load_dat(RETAINED / "beta.dat")
AOL = {name: load_dat(RETAINED / f"{name}.dat")[1]
       for name in ("ac_nominal", "ac_lfb1e+08", "ac_lfb1e+10", "ac_lfb10000", "ac_vc+0.15", "ac_vc-0.15")}
REGION_LOG = [(RETAINED / f"region_{i}.log").read_text() for i in range(3)]
SUFFIXES = [s for _, s in B.REGION_UNITS] + [B.SWING_UNIT] + [s for _, _, s in B.AC_UNITS]
TRACE = {"ac_nom": "ac_nominal", "ac_lfb1e8": "ac_lfb1e+08", "ac_lfb1e10": "ac_lfb1e+10", "ac_lfb1e4": "ac_lfb10000",
         "ac_vm015": "ac_vc-0.15", "ac_vp015": "ac_vc+0.15"}


def freqs():
    return np.logspace(-1, 9, 201)


def rawfile(names, cols) -> str:
    """An ngspice ASCII complex rawfile (the shape `harness.parse_ascii_complex_raw` reads)."""
    n = len(cols[0])
    head = ["Title: synthetic", "Date: x", "Plotname: AC Analysis", "Flags: complex", f"No. Variables: {len(names)}",
            f"No. Points: {n}", "Variables:", *[f"\t{i}\t{name}\tvoltage" for i, name in enumerate(names)], "Values:"]
    body = []
    for k in range(n):
        body.append(f" {k}\t{cols[0][k].real:.15e},{cols[0][k].imag:.15e}")
        body += [f"\t{c[k].real:.15e},{c[k].imag:.15e}" for c in cols[1:]]
    return "\n".join(head + body) + "\n"


def wrdata(x, *ys) -> str:
    """ngspice `wrdata` layout: one (x, y) column pair per vector, a row per sweep point."""
    return "\n".join(" ".join(f"{c:.7e}" for y in ys for c in (x[i], y[i])) for i in range(len(x))) + "\n"


def swing_text(vdd, lo=0.25, hi=None):
    """A forced-VC sweep of `tb_swing_load`: XM7 (vds = vc) is saturated from `lo` up, XM6
    (vds = vdd - vc) up to `hi` (default the rail minus its own room); on everywhere."""
    x = np.round(np.arange(0.0, vdd + 1e-9, 0.01), 2)
    vdsat7, vdsat6 = lo - 0.05, (vdd - (vdd - 0.25 if hi is None else hi)) - 0.05
    on = np.ones_like(x) * 6e-5
    return wrdata(x, x, vdd - x, np.full_like(x, vdsat6), np.ones_like(x), np.full_like(x, 0.78), on,
                  x, np.full_like(x, vdsat7), np.ones_like(x) * 0.87, np.full_like(x, 0.67), on)


def fake_args(**kw):
    return SimpleNamespace(**{"backend": "batch", "batch_runner_version_check": None, "batch_capacity_wait_s": 600.0,
                              "batch_submit_retries": 2, "batch_retry_wait_s": 0.0, "keep_work": None, **kw})


PIN = S.PINNED_PDK_REV


def fake_pdk(tmp: Path) -> B.Pdk:
    (tmp / "SOURCES").write_text(f"open_pdks {PIN}\n")
    (tmp / "libs.tech" / "ngspice").mkdir(parents=True, exist_ok=True)
    (tmp / "libs.tech" / "ngspice" / "design.ngspice").write_text("* PDK globals\n")
    return B.Pdk(tmp, "gf180mcuD", "test")


def copy_unit_inputs(work, outdir, units):
    """The deck and its relative includes as staged by klt in each unit."""
    for u in units:
        dst = outdir / u.id
        dst.mkdir(parents=True, exist_ok=True)
        for name in [f"{u.id}.cir", *re.findall(r"^\.include '([^']+)'", u.deck, re.M)]:
            shutil.copyfile(work / name, dst / name)


def kept_run(d: Path, **kw):
    """A `--keep-work` directory as `main()` leaves it: the staged plan, the request, and
    klt's collected `out/` with its `report.json`."""
    units = B.plan_units("gf180mcuD")
    pdk = fake_pdk(d)
    work = d / "kw"
    req = B.write_plan(work, units, pdk, fake_args())
    (work / "out.request.json").write_text(json.dumps(req, indent=2))  # what `run_klt` stages
    report = write_collection(work / "out", units, **kw)
    report["environment"] = {"remote": fake_remote(pdk)}
    copy_unit_inputs(work, work / "out", units)
    (work / "out" / "report.json").write_text(json.dumps(report))  # what klt writes on completion
    return work, units, req


def fake_report(units, ran=None) -> dict:
    return {"mode": "decks", "backend": "batch", "status": "pass", "unit_count": len(units), "units": [
        {"id": u.id, "status": "pass" if (ran is None or ran.get(u.id, True)) else "error", "exit_code": 0,
         "deck_sha256": hashlib.sha256(u.deck.encode()).hexdigest(), "outputs": list(u.outputs), "missing_outputs": []}
        for u in units]}


def fake_remote(pdk, stamp=None, token=PIN, compat="match", compared="match") -> dict:
    """A collected batch job's `environment.remote`: the runner gate, the pool and the
    worker's PDK stamp, all agreeing with the client's pinned tree unless told otherwise."""
    return {"provider": "aws-batch-fleet", "job_id": "klt-sim-test", "instance_type": "m7i.4xlarge", "spot": True,
            "runner_klt_version": "0.10.0", "client_klt_version": "0.10.11.dev1", "runner_compatibility": compat,
            "elapsed_seconds": 100, "physical_cores": "8",
            "worker_environment": {"pdk": {"stamp_sha256": stamp or B.sources_stamp(pdk.path / "SOURCES"), "stamp_text": f"open_pdks {token}"},
                                   "pdk_stamp_comparison": {"status": compared}}}


class Plan(unittest.TestCase):
    def test_grid_is_the_existing_45_points(self):
        keys = B.expected_keys()
        self.assertEqual(len(keys), 45)
        self.assertEqual(set(k[0] for k in keys), {"typical", "ff", "ss", "fs", "sf"})
        self.assertEqual((B.CORNERS, B.TEMPS_C, B.SUPPLIES_V), (["typical", "ff", "ss", "fs", "sf"], [-40.0, 27.0, 125.0], [2.97, 3.3, 3.63]))
        self.assertEqual(keys[0], ("typical", -40.0, 2.97))
        self.assertIn(B.NOMINAL, keys)

    def test_stage_a_constants_the_suffixes_name(self):
        self.assertEqual(A.VC_OFFSETS, (0.0, -0.15, +0.15))
        self.assertEqual(A.LFB_ISOLATION, (1e8, 1e10))
        self.assertEqual((A.LFB_NOMINAL, A.LFB_INADEQUATE), (1e9, 1e4))
        self.assertEqual([s for _, s in B.REGION_UNITS], ["region_nom", "region_m015", "region_p015"])
        self.assertEqual([(lfb, off) for lfb, off, _ in B.AC_UNITS],
                         [(1e9, 0.0), (1e8, 0.0), (1e10, 0.0), (1e4, 0.0), (1e9, -0.15), (1e9, 0.15)])

    def test_ten_units_per_point_plus_two(self):
        units = B.plan_units("gf180mcuD")
        self.assertEqual(len(units), 452)
        ids = [u.id for u in units]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", i) for i in ids))
        self.assertEqual([u.id for u in units[-2:]], [B.PASSIVE_UNIT, B.PLANT_UNIT])
        nom = [u for u in units if u.key == B.NOMINAL]
        self.assertEqual(len(nom), 10)
        stem = S.point_stem(B.NOMINAL)
        self.assertEqual([u.id[len(stem) + 1:] for u in nom],
                         ["region_nom", "region_m015", "region_p015", "swing", "ac_nom", "ac_lfb1e8", "ac_lfb1e10", "ac_lfb1e4", "ac_vm015", "ac_vp015"])
        self.assertTrue(all(u.key is None for u in units[-2:]))
        self.assertTrue(all(u.lfb is None or u.vc_offset == 0.0 or u.lfb == A.LFB_NOMINAL for u in units))

    def test_smoke_plan_is_the_nominal_point(self):
        units = B.plan_units("gf180mcuD", [B.NOMINAL])
        self.assertEqual(len(units), 12)
        self.assertTrue(all(u.key in (None, B.NOMINAL) for u in units))


class Decks(unittest.TestCase):
    POINTS = (B.NOMINAL, ("ss", 125.0, 2.97), ("ff", -40.0, 3.63))

    def units(self):
        return [u for k in self.POINTS for u in B.point_units(k, "gf180mcuD")]

    def test_corner_sections_temp_and_supply(self):
        for u in self.units():
            corner, temp, vdd = u.key
            stem = S.point_stem(u.key)
            self.assertTrue(u.id.startswith(stem + "_"))
            self.assertEqual(u.id, stem + "_" + u.id[len(stem) + 1:])
            lib = B.model_lib("gf180mcuD")
            self.assertEqual(u.deck.splitlines()[1:4],
                             [f".lib {lib} {s}" for s in (corner, "res_typical", "mimcap_typical")])
            self.assertEqual(u.deck.splitlines()[4], f".temp {temp:g}")
            body = u.deck.split(".control")[0]
            param = re.findall(r"^\.param (.*)$", body, re.M)
            self.assertEqual(len(param), 1)
            self.assertTrue(param[0].endswith(f"vdd={vdd:g}"), param[0])
            self.assertIn("Vdd vdd 0 dc {vdd}", body)
            self.assertNotIn("dc 3.3", body)
            self.assertNotIn("Vdd vdd 0 dc 3.3", body)
            for inc in ("'design.ngspice'", f"'{S.DUT_INCLUDE_NAME}'") + (() if u.lfb is None and not u.outputs == ("swing.dat",) else ("'consumer_load.inc'",)):
                self.assertIn(f".include {inc}", body)
            self.assertNotIn(".include '/", body)

    def test_bodies_pass_the_stage_a_guards(self):
        for u in self.units():
            body = u.deck.split("\n\n", 1)[1].rsplit("\n\n.control", 1)[0]
            self.assertEqual(A.guard_tb(body, name=u.id, need_dut=True), [])
        passive = B.passive_unit("gf180mcuD")
        self.assertEqual(A.guard_tb(passive.deck.split("\n\n", 1)[1].rsplit("\n\n.control", 1)[0], name="p", need_dut=False), [])

    def test_every_written_file_is_declared(self):
        for u in self.units():
            written = set(re.findall(r"^\s*(?:write|wrdata) (\S+)", u.deck, re.M))
            self.assertEqual(written, set(u.outputs), u.id)
            self.assertEqual(written, {"aol.raw", "gc.raw"} if u.lfb is not None else ({"swing.dat"} if u.outputs else set()), u.id)
        swing = next(u for u in self.units() if u.id.endswith("_swing"))
        self.assertIn("wrdata swing.dat v(vc) " + " ".join(B.SWING_VECTORS), swing.deck)
        self.assertIn(".save v(vc) " + " ".join(B.SWING_VECTORS), swing.deck)
        self.assertEqual(swing.outputs, ("swing.dat",))
        self.assertIn(f"dc Vvc 0 {swing.key[2]:g} {B.SWING_STEP_V:g}", swing.deck)

    def test_region_units_are_stage_a_s_region_deck(self):
        for off, sfx in B.REGION_UNITS:
            u = next(x for x in self.units() if x.id == f"typical_27c_3.30v_{sfx}")
            self.assertIn(f".param vcb={CF + off:g} vref=1.5 vdd=3.3", u.deck)
            self.assertNotIn("Xload", u.deck)
        ac = next(x for x in self.units() if x.id == "typical_27c_3.30v_ac_lfb1e8")
        self.assertIn(".param lfb=1e+08 vcb=1.4 vref=1.5 vbuck=1.8 vdd=3.3", ac.deck)
        self.assertEqual(ac.outputs, ("aol.raw", "gc.raw"))

    def test_ac_unit_moves_the_stimulus_to_vbuck(self):
        ctl = next(x for x in self.units() if x.id == "typical_27c_3.30v_ac_nom").deck.split(".control")[1].split(".endc")[0]
        lines = [ln.strip() for ln in ctl.splitlines() if ln.strip()]
        self.assertEqual(lines[:2], ["op", "print v(xdut.tail) v(xdut.n1) v(xdut.n2) v(xdut.nz) v(vc) v(fbn) v(vinp)"])
        self.assertEqual(lines[-7:], [B.AC_LINE, "set filetype=ascii", "write aol.raw v(vc) v(vinp) v(fbn) v(vbuck)", "alter Vref ac 0",
                                       "alter Vbuck ac 1", B.AC_LINE, "write gc.raw v(vc) v(vbuck) v(fbn) v(vinp)"])

    def test_set_supply_refuses_an_unexpected_bench(self):
        with self.assertRaises(RuntimeError):
            B.set_supply("Vdd vdd 0 dc 3.3\nVdd vdd 0 dc 3.3\n.param a=1\n", 3.0)
        with self.assertRaises(RuntimeError):
            B.set_supply("Vdd vdd 0 dc 3.3\n", 3.0)  # no .param line
        with self.assertRaises(RuntimeError):
            B.set_supply("Vdd vdd 0 dc 3.3\n.param a=1 vdd=3\n", 3.0)

    def test_passive_and_plant_units(self):
        passive = B.passive_unit("gf180mcuD")
        self.assertEqual(passive.outputs, ("beta.raw", "gamma.raw"))
        self.assertNotIn("Xdut", passive.deck)
        plant = B.plant_unit()
        self.assertEqual(plant.outputs, ("plant.raw",))
        self.assertNotIn(".lib", plant.deck)
        self.assertNotIn("Eop", plant.deck)
        self.assertNotIn("Vinj", plant.deck)
        for line in B.consumer_plant_text().splitlines():
            if line.startswith(("Vsrc", "Bsw", "Rpk", "Lpk", "Rdc", "L1", "Cw", "Cout", "Resr", "Lesl", "Iload")):
                self.assertIn(line, plant.deck)
        self.assertIn("Vc vc 0 DC {duty*vramp} AC 1", plant.deck)


class Request(unittest.TestCase):
    def test_batch_block_and_decks(self):
        units = B.plan_units("gf180mcuD", [B.NOMINAL])
        req = B.build_request(units, "gf180mcuD", fake_args())
        self.assertEqual(req["batch"], {"capacity_wait_s": 600.0})
        self.assertEqual(req["models"], {"pdk": "gf180mcuD"})
        self.assertEqual(req["backend"], "batch")
        self.assertEqual(len(req["decks"]), 12)
        for d, u in zip(req["decks"], units):
            self.assertEqual((d["id"], d["deck"], d["outputs"], d["timeout_s"]), (u.id, f"{u.id}.cir", list(u.outputs), B.UNIT_TIMEOUT_S))
        warn = B.build_request(units, "gf180mcuD", fake_args(batch_runner_version_check="warn", batch_capacity_wait_s=None))
        self.assertEqual(warn["batch"], {"runner_version_check": "warn"})

    def test_submit_retries_only_a_capacity_refusal(self):
        calls = []

        def klt(req, outdir, backend, workdir, env=None):
            calls.append(backend)
            if len(calls) <= 2:
                raise B.KltError("klt sim error: batch_no_capacity: the fleet is full")
            return {"units": []}

        with mock.patch.object(B, "run_klt", klt):
            self.assertEqual(B.submit({}, Path("/w"), Path("/o"), fake_args(batch_submit_retries=2)), {"units": []})
        self.assertEqual(calls, ["batch"] * 3)
        with mock.patch.object(B, "run_klt", mock.Mock(side_effect=B.KltError("klt sim error: request is missing required field"))):
            with self.assertRaises(B.KltError):
                B.submit({}, Path("/w"), Path("/o"), fake_args(batch_submit_retries=2))
        exhausted = mock.Mock(side_effect=B.KltError("x batch_no_capacity"))
        with mock.patch.object(B, "run_klt", exhausted), mock.patch.object(B.time, "sleep"):
            with self.assertRaises(B.KltError):
                B.submit({}, Path("/w"), Path("/o"), fake_args(batch_submit_retries=0))
        self.assertEqual(exhausted.call_count, 1)

    def test_dry_run_refuses_an_invalid_request(self):
        proc = mock.Mock(returncode=1, stdout=json.dumps({"status": "error", "error": {"message": "bad"}}), stderr="")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(B.subprocess, "run", return_value=proc):
            with self.assertRaises(B.KltError):
                B.dry_run(Path(tmp), {}, fake_args())


class ConsumerPlant(unittest.TestCase):
    def test_vendored_plant_is_pinned(self):
        text = B.consumer_plant_text()
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), B.CONSUMER_PLANT_SHA256)
        with mock.patch.object(B, "CONSUMER_PLANT", HERE / "testbench" / "tb_ac.spice"):
            with self.assertRaises(RuntimeError):
                B.consumer_plant_text()

    def test_parameters(self):
        p = B.parse_params(B.consumer_plant_text())
        self.assertEqual((p["vin"], p["lfac"], p["ceff"], p["esr"], p["iload"]), (5.0, 1.0, 6e-6, 5e-3, 0.25))
        self.assertEqual([round(p[k], 18) for k in ("l0", "dcr", "cw", "esl", "rpk", "lpk", "vramp")],
                         [round(v, 18) for v in (3.3e-6, 0.1, 3e-12, 5e-10, 0.05, 1e-9, 1.0)])
        self.assertEqual(B.spice_num("4.55k"), 4550.0)
        self.assertAlmostEqual(B.spice_num("35.7p"), 35.7e-12)
        self.assertAlmostEqual(B.spice_num("1.75n"), 1.75e-9)
        self.assertEqual(B.spice_num("2meg"), 2e6)
        with self.assertRaises(ValueError):
            B.spice_num("5x")

    def test_load_values_are_the_decision_record_s(self):
        lv = B.load_values(A.CFG["load"].read_text())
        np.testing.assert_allclose([lv[k] for k in ("rtop", "r3", "c3", "rbot", "r2", "c1", "c2")],
                                   [1e4, 204.0, 780e-12, 5e4, 4550.0, 1.75e-9, 35.7e-12], rtol=1e-12)

    def test_gc_ideal_is_the_consumer_s_closed_form(self):
        lv = B.load_values(A.CFG["load"].read_text())
        f, s = freqs(), 2j * np.pi * freqs()
        rtop, r3, c3, r2, c1, c2 = (lv[k] for k in ("rtop", "r3", "c3", "r2", "c1", "c2"))
        closed = ((1 + s * r2 * c1) * (1 + s * (rtop + r3) * c3)
                  / (s * rtop * (c1 + c2) * (1 + s * r2 * c1 * c2 / (c1 + c2)) * (1 + s * r3 * c3)))
        np.testing.assert_allclose(np.abs(B.gc_ideal(f, lv)), np.abs(closed), rtol=1e-12)
        mid = (f > 2e5) & (f < 5e5)
        self.assertTrue(np.all(np.degrees(np.angle(B.gc_ideal(f, lv)[mid])) < -80))  # inverting: lagging

    def test_gvd_shape(self):
        p = B.parse_params(B.consumer_plant_text())
        f = np.array([1e3, 35.9e3, 1e6])
        g = B.gvd(f, p)
        self.assertAlmostEqual(abs(g[0]), 5.0, delta=0.05)  # Vin / Vramp below the LC double pole
        self.assertLess(abs(g[2]), 0.5)
        self.assertGreater(abs(g[1]), abs(g[0]))  # the resonance peak
        np.testing.assert_allclose(np.abs(B.gvd(f, p, B.RAMP_SIMULATED_VPP)) / np.abs(g), 1.0 / B.RAMP_SIMULATED_VPP, rtol=1e-12)

    def test_loop_metrics_reproduce_the_consumer_s_nominal_point(self):
        lv, p = B.load_values(A.CFG["load"].read_text()), B.parse_params(B.consumer_plant_text())
        f = np.logspace(2, np.log10(20e6), 100 * 3 + 1)
        m = B.loop_metrics(f, B.loop_gain(f, B.gc_ideal(f, lv), p))
        self.assertLessEqual(abs(m["fc_hz"] / 1e3 / B.CONSUMER_NOMINAL["fc_khz"] - 1), B.TOL_VS_CONSUMER["fc_rel"])
        self.assertLessEqual(abs(m["pm_deg"] - B.CONSUMER_NOMINAL["pm_deg"]), B.TOL_VS_CONSUMER["pm_deg"])
        self.assertLessEqual(abs(m["gm_db"] - B.CONSUMER_NOMINAL["gm_db"]), B.TOL_VS_CONSUMER["gm_db"])
        self.assertEqual((m["n_unity"], m["n_180"]), (1, 2))

    def test_loop_metrics_definitions(self):
        f = freqs()
        t = 1e5 / (1j * f)  # a pure integrator crossing at 100 kHz: PM 90, never -180
        m = B.loop_metrics(f, t)
        self.assertAlmostEqual(m["fc_hz"] / 1e5, 1.0, delta=0.03)
        self.assertAlmostEqual(m["pm_deg"], 90.0, delta=0.5)
        self.assertIsNone(m["gm_db"])
        self.assertEqual(B.meets_c4(m), {"fc": True, "pm": True, "gm": False})
        self.assertEqual(B.c4_str(m), "meets / meets / misses")
        none = B.loop_metrics(f, np.full_like(f, 1e-3, dtype=complex))
        self.assertIsNone(none["fc_hz"])
        self.assertEqual(B.meets_c4(none), {"fc": False, "pm": False, "gm": False})
        self.assertEqual(B.unwrap_deg([170, -170, -175, 185]), [170.0, 190.0, 185.0, 185.0])

    def test_gc_metrics(self):
        f = freqs()
        g = B.gc_metrics(f, np.full(f.shape, 3 + 1j, dtype=complex), np.full(f.shape, 3 + 1j, dtype=complex))
        self.assertEqual((g["worst_db"], g["worst_ph"]), (0.0, 0.0))
        self.assertEqual(set(g["spots"]), set(B.GC_SPOTS_HZ))
        lag = B.gc_metrics(f, -1j * np.ones_like(f), np.ones_like(f))
        self.assertAlmostEqual(lag["spots"][1e6][0], 0.0)
        self.assertAlmostEqual(lag["spots"][1e6][1], -90.0)


class Swing(unittest.TestCase):
    def test_interval_and_window(self):
        sw = B.swing_from_text(swing_text(3.3), 3.3)
        self.assertTrue(sw.valid)
        self.assertEqual((sw.lo, sw.hi, sw.n), (0.25, 3.05, 331))
        self.assertTrue(B.window_fits(sw))
        narrow = B.swing_from_text(swing_text(3.3, lo=1.3), 3.3)
        self.assertFalse(B.window_fits(narrow))

    def test_invalid_sweeps(self):
        self.assertFalse(B.swing_from_text(swing_text(3.3, lo=1.5), 3.3).valid)  # not saturated at VC_bias
        text = swing_text(3.3).replace("1.4000000e+00 1.4000000e+00", "1.4000000e+00 1.3000000e+00")
        self.assertNotEqual(text, swing_text(3.3))
        self.assertIn("follow", B.swing_from_text(text, 3.3).note)
        with self.assertRaises(ValueError):  # the driver turns this into "unparseable sweep"
            B.swing_from_text("0 0 1 2\n", 3.3)
        nan = swing_text(3.3).splitlines()
        nan[140] = nan[140].replace("1.4000000e+00", "nan", 1)
        self.assertIn("non-finite", B.swing_from_text("\n".join(nan) + "\n", 3.3).note)

    def test_only_the_whole_requested_sweep_gives_a_swing(self):
        for vdd in B.SUPPLIES_V:
            rows = swing_text(vdd).splitlines()
            self.assertTrue(B.swing_from_text("\n".join(rows), vdd).valid, vdd)
            for what, part in (("stops early", rows[:201]), ("starts late", rows[5:]), ("one point short", rows[:-1]),
                               ("gapped above VC_bias", rows[:200] + rows[210:]), ("coarser step", rows[::2]),
                               ("repeated point", rows[:150] + rows[149:])):
                with self.subTest(what, vdd=vdd):
                    sw = B.swing_from_text("\n".join(part), vdd)
                    self.assertFalse(sw.valid)
                    self.assertIn("incomplete sweep", sw.note)
                    self.assertFalse(B.window_fits(sw))
        self.assertIn("incomplete", B.swing_from_text(swing_text(3.3), 3.63).note)  # another supply's sweep


LV = B.load_values(A.CFG["load"].read_text())
IDEAL = B.gc_ideal(FREQ, LV)


def unit_files(uid: str, vdd: float, g: float = 1.0, tail_triode: bool = False) -> dict[str, str]:
    """What one collected unit holds, in klt's layout: `stdout.bin`, `stderr.bin` and its
    declared outputs, built from the retained Stage A traces scaled by `g`."""
    if uid == B.PASSIVE_UNIT:
        ones = np.ones_like(FREQ)
        return {"stdout.bin": "done\n", "stderr.bin": "",
                "beta.raw": rawfile(["frequency", "v(vc)", "v(fbn)"], [FREQ.astype(complex), ones, BETA]),
                "gamma.raw": rawfile(["frequency", "v(vbuck)", "v(fbn)"], [FREQ.astype(complex), ones, -IDEAL * BETA])}
    if uid == B.PLANT_UNIT:
        return {"stdout.bin": "done\n", "stderr.bin": "",
                "plant.raw": rawfile(["frequency", "v(vo)", "v(vc)"],
                                     [FREQ.astype(complex), B.gvd(FREQ, B.parse_params(B.consumer_plant_text())), np.ones_like(FREQ)])}
    sfx = next(s for s in SUFFIXES if uid.endswith("_" + s))
    if sfx.startswith("region_"):
        j = [s for _, s in B.REGION_UNITS].index(sfx)
        log = REGION_LOG[j]
        if tail_triode:
            log = re.sub(r"^(@m\.xdut\.xm5\.m0\[vds\]) = \S+$", r"\1 = 1.000000e-03", log, flags=re.M)
        return {"stdout.bin": log, "stderr.bin": ""}
    if sfx == "swing":
        return {"stdout.bin": "Note: Simulation executed from .control section\n", "stderr.bin": "", "swing.dat": swing_text(vdd)}
    aol = AOL[TRACE[sfx]] * g
    vc = aol / (1 + aol * BETA)
    z = np.zeros_like(FREQ)
    return {"stdout.bin": (RETAINED / "ac_nominal.log").read_text(), "stderr.bin": "",
            "aol.raw": rawfile(["frequency", "v(vc)", "v(vinp)", "v(fbn)", "v(vbuck)"], [FREQ.astype(complex), vc, np.ones_like(FREQ), BETA * vc, z]),
            "gc.raw": rawfile(["frequency", "v(vc)", "v(vbuck)", "v(fbn)", "v(vinp)"],
                              [FREQ.astype(complex), IDEAL * (aol * BETA) / (1 + aol * BETA), np.ones_like(FREQ), z, z])}


FLAT_GAIN_DB = np.zeros(45)


def write_collection(outdir: Path, units, gain_db=FLAT_GAIN_DB, tail_triode=(), missing=()) -> dict:
    """A collected klt deck-list run in klt's layout: `<outdir>/<id>/` per unit."""
    keys = B.expected_keys()
    report = fake_report(units)
    by_id = {u["id"]: u for u in report["units"]}
    for u in units:
        i = next((j for j, k in enumerate(keys) if u.id.startswith(S.point_stem(k) + "_")), None)
        if i is not None and any(u.id == f"{S.point_stem(keys[i])}_{s}" for j, s in missing if j == i):
            by_id[u.id]["status"] = "error"
            continue
        d = outdir / u.id
        d.mkdir(parents=True)
        files = unit_files(u.id, keys[i][2] if i is not None else 3.3, 10 ** (gain_db[i] / 20) if i is not None else 1.0,
                           i in tail_triode)
        for name, text in files.items():
            (d / name).write_text(text)
    return report


class Analysis(unittest.TestCase):
    """A whole 45-point run from synthetic evidence: the Stage A traces, re-labelled."""

    def build(self, tmp: Path, **kw):
        units = B.plan_units("gf180mcuD")
        ev = tmp / "evidence"
        report = write_collection(tmp / "out", units, **kw)
        B.collect_evidence(tmp / "out", units, ev)
        return units, ev, report

    def fixtures(self, tmp: Path, **kw):
        return self.build(tmp, **kw)

    def run_of(self, ev, report):
        return B.analyse(ev, report)

    def test_every_point_valid_and_every_check_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdk, units, ev, report = fake_pdk(Path(tmp)), *self.build(Path(tmp))
            report["environment"] = {"remote": fake_remote(pdk)}
            run = B.analyse(ev, report)
            self.assertEqual(len(run.points), 45)
            self.assertTrue(all(p.valid for p in run.points), [p.cls for p in run.points if not p.valid])
            self.assertTrue(all(not p.failed_units for p in run.points))
            checks = B.integrity(run, report, units, pdk)
            self.assertEqual([c for c in checks if not c[1]], [])
            hits = B.stop_rules(run, report, B.estimate(len(units)), 100.0, checks)
            self.assertEqual(hits, [])
            md = B.build_record(record="r", stamp=datetime(2026, 12, 22), sha="0000000", pdk=pdk, units=units, report=report,
                                backend="batch", run=run, est=B.estimate(len(units)), wall=200.0, checks=checks, hits=hits,
                                argv=[], n_collected=452)
            self.assertIn("**45 of 45 points valid** (valid 45); no stop rule was hit.", md)
            for heading in ("## 1. Point validity", "## 2. Quantity 2", "## 3. Quantity 1", "## 4. Quantity 3", "## 5. Quantity 4",
                            "## Integrity checks", "## C1–C4 status", "## Pre-submit estimate"):
                self.assertIn(heading, md)
            self.assertEqual(md.count(" | valid | "), 5 * 45)
            self.assertNotIn("FAILED", md)
            self.assertNotIn("STOP RULE", md)
            self.assertIn("Section 5 item 5: no row is opened by this record", md)
            self.assertNotIn("GBW >=", md)
            self.assertIn("| C4 |", md)
            # The synthetic Gc is ideal*T/(1+T). 150 kHz lies between sweep
            # samples, so both tables must interpolate on the log-frequency axis.
            self.assertIn("| typical / 27 C / 3.30 V | valid | +0.38 | -2.4 | -3.02 | -63.1 |", md)
            rows = md.split("| f | Gc_real (dB)", 1)[1].splitlines()[2:8]
            self.assertEqual(rows, [
                "| 10 kHz | 0.93 | 0.94 | -0.01 | -0.1 |",
                "| 20 kHz | -1.01 | -1.00 | -0.01 | -0.2 |",
                "| 150 kHz | 10.83 | 10.45 | +0.38 | -2.4 |",
                "| 1 MHz | 17.93 | 20.95 | -3.02 | -63.1 |",
                "| 2 MHz | 10.33 | 19.01 | -8.68 | -65.4 |",
                "| 10 MHz | -12.72 | 6.88 | -19.60 | -72.1 |",
            ])
            nom = next(p for p in run.points if p.key == B.NOMINAL)
            m = B.point_loop(nom, run)
            self.assertAlmostEqual(m["pub"][0.0]["fc_hz"] / 156e3, 1.0, delta=0.01)  # the synthetic Gc is ideal*T/(1+T)
            self.assertAlmostEqual(m["pub"][0.0]["pm_deg"], 59.29, delta=1.0)
            self.assertAlmostEqual(m["pub"][0.0]["gm_db"], 12.06, delta=0.5)
            summ = B.loop_summary(run, {p.key: B.point_loop(p, run) for p in run.points})
            self.assertEqual((summ["n_valid"], summ["c4"]["all"]), (45, 45))
            self.assertIn("all three together 45/45", md)

    def test_plots_of_a_45_point_run(self):
        if msg := S.require_plotting():  # the selftest environment installs NumPy only
            self.skipTest(msg)
        with tempfile.TemporaryDirectory() as tmp:
            _, ev, report = self.build(Path(tmp))
            out = Path(tmp) / "plots"
            names = B.plots(out, B.analyse(ev, report))
            self.assertEqual(names, ["loop_gain.png", "gc_ratio.png"])
            for name in names:
                self.assertEqual((out / name).read_bytes()[:8], b"\x89PNG\r\n\x1a\n", name)

    def test_plots_without_matplotlib_are_none_and_write_nothing(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, {"matplotlib": None}):
            out = Path(tmp) / "plots"
            self.assertEqual(B.plots(out, SimpleNamespace(freq=FREQ, points=[])), [])
            self.assertFalse(out.exists())

    def test_gain_spread_moves_the_loop_figures(self):
        with tempfile.TemporaryDirectory() as tmp:
            units, ev, report = self.build(Path(tmp), gain_db=np.linspace(-6, 6, 45))
            run = B.analyse(ev, report)
            keys = B.expected_keys()
            loops = {p.key: B.point_loop(p, run) for p in run.points}
            summ = B.loop_summary(run, loops)
            self.assertEqual(summ["n_valid"], 45)
            self.assertTrue(120e3 < summ["fc_min"][0] <= summ["fc_max"][0] < 250e3)  # set by Gc, not by Aol
            self.assertEqual((summ["fc_min"][1], summ["fc_max"][1]), (B.fmt_key(keys[-1]), B.fmt_key(keys[0])))
            gm_lo = loops[keys[0]]["pub"][0.0]["gm_db"]
            gm_hi = loops[keys[-1]]["pub"][0.0]["gm_db"]
            self.assertLess(gm_lo, gm_hi - 3.0)  # the finite Aol is what eats the gain margin
            self.assertEqual(summ["gm_min"][0], gm_lo)
            self.assertLess(summ["c4"]["gm"], 45)

    def test_a_point_with_the_tail_in_triode_is_a_finding_and_stops_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdk, units, ev, report = fake_pdk(Path(tmp)), *self.build(Path(tmp), tail_triode=(7, 30))
            report["environment"] = {"remote": fake_remote(pdk)}
            run = B.analyse(ev, report)
            bad = [p for p in run.points if not p.valid]
            self.assertEqual([B.fmt_key(p.key) for p in bad], [B.fmt_key(B.expected_keys()[7]), B.fmt_key(B.expected_keys()[30])])
            self.assertTrue(all(p.cls["kind"] == "finding" and p.cls["stop"] for p in bad))
            checks = B.integrity(run, report, units, pdk)
            hits = B.stop_rules(run, report, B.estimate(452), None, checks)
            self.assertEqual(len(hits), 1)
            self.assertIn("2 of 45 points invalid (2 finding)", hits[0])
            text = "\n".join(B.route(hits, run))
            self.assertIn("Section 5 item 3 (finding", text)
            self.assertIn("unknown", text)
            self.assertNotIn("GBW >=", text)

    def test_a_missing_unit_is_a_bench_fault(self):
        with tempfile.TemporaryDirectory() as tmp:
            units, ev, report = self.build(Path(tmp), missing=((3, "ac_lfb1e8"), (40, "region_nom")))
            report["environment"] = {"remote": fake_remote(fake_pdk(Path(tmp)))}
            run = B.analyse(ev, report)
            bad = {B.fmt_key(p.key): p for p in run.points if not p.valid}
            self.assertEqual(len(bad), 2)
            for p in bad.values():
                self.assertEqual(p.cls["kind"], "bench-fault")
                self.assertFalse(p.cls["stop"])
                self.assertTrue(p.failed_units)
            hits = B.stop_rules(run, report, B.estimate(452), None, B.integrity(run, report, units, fake_pdk(Path(tmp))))
            self.assertIn("Bench fault, not a finding", "\n".join(B.route(hits, run)))

    def test_a_failed_unit_invalidates_its_point_even_with_its_files_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            units, ev, report = self.build(Path(tmp))
            k = B.expected_keys()[0]
            ran = B.unit_ran(report)
            self.assertTrue(B.analyse_point(k, ev, ran, FREQ, BETA).valid)
            for sfx in SUFFIXES:
                with self.subTest(sfx):
                    p = B.analyse_point(k, ev, {**ran, f"{S.point_stem(k)}_{sfx}": False}, FREQ, BETA)
                    self.assertEqual((p.cls["kind"], p.failed_units), ("bench-fault", [sfx]))

    def test_a_failed_region_unit_is_never_a_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            units, ev, report = self.build(Path(tmp), tail_triode=(0,))
            k = B.expected_keys()[0]
            ran = B.unit_ran(report)
            self.assertEqual(B.analyse_point(k, ev, ran, FREQ, BETA).cls["kind"], "finding")
            p = B.analyse_point(k, ev, {**ran, f"{S.point_stem(k)}_region_nom": False}, FREQ, BETA)
            self.assertEqual(p.cls["kind"], "bench-fault")
            self.assertFalse(p.regions[0].measured)

    def test_a_partial_swing_sweep_is_a_bench_fault(self):
        with tempfile.TemporaryDirectory() as tmp:
            units, ev, report = self.build(Path(tmp))
            path = ev / "units" / f"{S.point_stem(B.NOMINAL)}_swing" / "swing.dat"
            path.write_text("".join(path.read_text().splitlines(keepends=True)[:201]))  # 0-2.00 V, still saturated
            p = B.analyse_point(B.NOMINAL, ev, B.unit_ran(report), FREQ, BETA)
            self.assertEqual(p.cls["kind"], "bench-fault")
            self.assertIn("swing into the load: incomplete sweep: 201 points over 0.00–2.00 V, not the 331", p.cls["faults"][0])

    def test_the_inadequate_lfb_control_must_be_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            units, ev, report = self.build(Path(tmp))
            stem = S.point_stem(B.expected_keys()[0])
            d = ev / "units" / f"{stem}_ac_lfb1e4"
            aol = AOL["ac_nominal"]
            (d / "aol.raw").write_text(rawfile(["frequency", "v(vc)", "v(vinp)", "v(fbn)", "v(vbuck)"],
                                               [FREQ.astype(complex), aol / (1 + aol * BETA), np.ones_like(FREQ), BETA * aol / (1 + aol * BETA), np.zeros_like(FREQ)]))
            run = B.analyse(ev, report)
            p = run.points[0]
            self.assertEqual(p.cls["kind"], "bench-fault")
            self.assertTrue(any("NOT rejected" in x for x in p.iso_problems))

    def test_an_unmeasured_region_is_a_bench_fault_never_a_finding(self):
        with tempfile.TemporaryDirectory() as tmp:
            units, ev, report = self.build(Path(tmp))
            d = ev / "units" / f"{S.point_stem(B.NOMINAL)}_region_nom"
            (d / "unit.log").write_text("Error: singular matrix\n")
            run = B.analyse(ev, report)
            p = next(x for x in run.points if x.key == B.NOMINAL)
            self.assertEqual(p.cls["kind"], "bench-fault")
            self.assertFalse(p.regions[0].measured)


class StopRules(unittest.TestCase):
    def test_estimate_from_the_precedent(self):
        e = B.estimate(452)
        self.assertTrue(B.PRECEDENT.is_file())
        self.assertEqual((e["precedent_units"], e["units"], e["precedent_cores"], e["workers"]), (45, 452, 8, 2))
        self.assertAlmostEqual(e["estimate_s"], e["launch_s"] + 452 * e["unit_s"] / 2 + e["collect_s"])
        self.assertAlmostEqual(e["unit_s"], 1.5 * e["precedent_unit_mean_s"])
        self.assertGreater(e["estimate_s"], 100)
        self.assertEqual(e["instance_type"], "m7i.4xlarge")

    def test_rules(self):
        run = SimpleNamespace(points=[SimpleNamespace(key=B.NOMINAL, cls={"kind": "valid", "faults": []}, valid=True)] * 45)
        checks = [("a", True, ""), ("b", False, "why")]
        self.assertEqual(B.stop_rules(run, {}, {"estimate_s": 100}, 150.0, [("a", True, "")]), [])
        self.assertIn("integrity check failed: b: why", B.stop_rules(run, {}, {"estimate_s": 100}, 150.0, checks)[0])
        self.assertIn("exceeds 2 x", B.stop_rules(run, {}, {"estimate_s": 100}, 201.0, [])[0])
        self.assertIn("runner gate", B.stop_rules(run, {"environment": {"remote": {"runner_compatibility": "mismatch"}}}, {"estimate_s": 1e9}, None, [])[0])
        bad = SimpleNamespace(points=[SimpleNamespace(key=B.NOMINAL, cls={"kind": "bench-fault", "faults": ["x"]}, valid=False)])
        self.assertIn("1 of 1 points invalid (1 bench-fault)", B.stop_rules(bad, {}, {"estimate_s": 1e9}, None, [])[0])

    def test_sources_stamp_is_klt_s_scheme(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = fake_pdk(Path(tmp)).path / "SOURCES"
            crlf, bare = p.with_name("a"), p.with_name("b")
            crlf.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
            bare.write_bytes(p.read_bytes().rstrip(b"\n"))
            self.assertEqual({B.sources_stamp(x) for x in (p, crlf, bare)}, {"4ca10280ae9f293aa1ff69f0060a52e0026929111bda881503717469b429ce67"})
            (Path(tmp) / "other").write_text("open_pdks c6d73a35f524070e85faff4a6a9eef49553ebc2\n")
            self.assertNotEqual(B.sources_stamp(Path(tmp) / "other"), B.sources_stamp(p))

    def test_the_worker_stamp_check_reads_the_token_and_klt_s_comparison(self):
        analysis = Analysis()
        with tempfile.TemporaryDirectory() as tmp:
            pdk, units, ev, report = fake_pdk(Path(tmp)), *analysis.fixtures(Path(tmp))
            for rem, ok in ((fake_remote(pdk), True), (fake_remote(pdk, token="c6d73a35f524070e85faff4a6a9eef49553ebc2"), False),
                            (fake_remote(pdk, stamp="0" * 64), False), (fake_remote(pdk, compared="mismatch"), False),
                            (fake_remote(pdk, compared="not_comparable", token=PIN), False)):
                report["environment"] = {"remote": rem}
                got = dict((name, good) for name, good, _ in B.integrity(analysis.run_of(ev, report), report, units, pdk))["worker PDK stamp"]
                self.assertEqual(got, ok, rem["worker_environment"])

    def test_a_full_result_must_name_its_batch_job(self):
        analysis = Analysis()
        with tempfile.TemporaryDirectory() as tmp:
            pdk, units, ev, report = fake_pdk(Path(tmp)), *analysis.fixtures(Path(tmp))
            run = analysis.run_of(ev, report)

            def failed(rep, **kw):
                return [name for name, ok, _ in B.integrity(run, rep, units, pdk, **kw) if not ok]

            remote = {"environment": {"remote": fake_remote(pdk)}}
            self.assertEqual(failed({**report, **remote}), [])
            for rep in (report, {**report, "environment": {}}, {**report, "environment": {"remote": {}}},
                        {**report, "environment": {"remote": {**fake_remote(pdk), "job_id": None}}},
                        {**report, **remote, "backend": "local"}):
                self.assertEqual(failed(rep), ["batch provenance"])
            self.assertEqual(failed({**report, "environment": {"remote": fake_remote(pdk, compat=None)}}), ["runner gate"])
            self.assertEqual(failed(report, local=True), [])  # the smoke test only

    def test_unit_accounting_counts_completed_units(self):
        analysis = Analysis()
        with tempfile.TemporaryDirectory() as tmp:
            pdk, units, ev, report = fake_pdk(Path(tmp)), *analysis.fixtures(Path(tmp))
            run = analysis.run_of(ev, report)
            report["units"][3].update(status="error", exit_code=1)
            got = {name: (ok, why) for name, ok, why in B.integrity(run, report, units, pdk, local=True)}
            self.assertEqual(got["unit accounting"], (False, f"1 of 452 units did not complete, e.g. ['{units[3].id}']"))

    def test_absent_extrema_are_unavailable(self):
        self.assertEqual(B.extreme((9.654, "p"), ".2f", " dB"), "9.65 dB (p)")
        self.assertEqual(B.extreme(None, ".2f", " dB"), "unavailable")
        self.assertEqual(B.fc_range({"fc_min": (154300.0, "a"), "fc_max": (158900.0, "b")}), "154–159 kHz")
        self.assertEqual(B.fc_range({"fc_min": None, "fc_max": None}), "unavailable")

    def test_unit_ran(self):
        self.assertEqual(B.unit_ran({"units": [{"id": "a", "status": "pass", "missing_outputs": []},
                                               {"id": "b", "status": "pass", "missing_outputs": ["x.raw"]},
                                               {"id": "c", "status": "error", "missing_outputs": []}]}),
                         {"a": True, "b": False, "c": False})

    def test_sanitise_report(self):
        rep = {"_exit_code": 0, "outdir": {"path": "/tmp/w/out", "scope": "external"},
               "environment": {"ngspice_binary": "/home/u/.local/bin/ngspice", "remote": {"client_ngspice_binary": "/x/ngspice"}},
               "units": [{"stdout": "/tmp/w/out/u/stdout.bin"}]}
        with tempfile.TemporaryDirectory() as tmp:
            out = B.sanitise_report(rep, Path(tmp))
        self.assertNotIn("_exit_code", out)
        self.assertEqual(out["environment"]["ngspice_binary"], "ngspice")
        self.assertEqual(out["environment"]["remote"]["client_ngspice_binary"], "ngspice")
        self.assertTrue(out["units"][0]["stdout"].endswith("u/stdout.bin"))

    def test_snapshot_and_smoke_lines(self):
        units = B.plan_units("gf180mcuD", [B.NOMINAL])
        snap = B.build_snapshot("r", {"decks": []}, units)
        self.assertEqual(snap.count("*==== rendered deck "), 12)
        self.assertIn("*==== consumer_buck_avg.spice ====", snap)

        self.assertIn("*==== tb_swing_load.spice ====", snap)
        self.assertIn("* | .lib \"$PDK_ROOT/gf180mcuD/libs.tech/ngspice/sm141064.ngspice\" typical", snap)
        self.assertIn("*==== DUT (committed export through subckt_from_export) ====", snap)

    def test_shown_argv(self):
        self.assertEqual(B.shown_argv(["--smoke"], None, ""), ["--smoke"])
        self.assertEqual(B.shown_argv(["--collected", "/tmp/x/kw", "--collected-note", "long story"],
                                      Path("/tmp/x/kw"), "long story"),
                         ["--collected", "kw", "--collected-note", "<text: see Written from a collected run>"])

    def test_cli(self):
        a = B.parse_args([])
        self.assertEqual((a.backend, a.batch_capacity_wait_s, a.batch_submit_retries, a.batch_runner_version_check), ("batch", 600.0, 2, None))
        self.assertEqual(S.batch_block(a), {"capacity_wait_s": 600.0})
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            B.parse_args(["--smoke", "--dry-run"])
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            B.parse_args(["--recompute", "r", "--smoke"])

    def test_cli_keeps_the_approved_execution_limits(self):
        for n in (0, 1, 2):
            self.assertEqual(B.parse_args(["--batch-submit-retries", str(n)]).batch_submit_retries, n)
        for argv in (["--batch-submit-retries", "3"], ["--batch-submit-retries", "-1"], ["--backend", "local"],
                     ["--backend", "local", "--dry-run"], ["--batch-capacity-wait-s", "5"]):
            with self.subTest(argv), mock.patch("sys.stderr"), self.assertRaises(SystemExit):
                B.parse_args(argv)


class EndToEnd(unittest.TestCase):
    """`main()` against a fake klt (no simulator, no fleet, no broker): the record path."""

    def test_recompute_checks_the_snapshot_and_restored_bytes_and_only_appends_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            root = repo / "sim" / HERE.name
            records = root / "records"
            records.mkdir(parents=True)
            retained = root / "corners" / B.STAGE_A_RECORD
            retained.mkdir(parents=True)
            shutil.copyfile(RETAINED / "ac_nominal.dat", retained / "ac_nominal.dat")
            pdk = fake_pdk(repo)
            units, ev, report = Analysis().build(repo)
            report.update(backend="batch", environment={"remote": fake_remote(pdk)})
            (ev / "klt-report.json").write_text(json.dumps(report))
            tree = repo / "sim" / "build" / f"{root.name}-old"
            tree.parent.mkdir()
            ev.rename(tree)
            entries = []
            for path, name in B.evidence_store.stage_files(tree, f"sim/{root.name}/corners/old"):
                sha, size = B.evidence_store.sha256_file(path)
                entries.append({"name": name, "size": size, "sha256": sha, "kind": "evidence",
                                "producer": {"tool": "klt"}, "uri": f"artifact:evidence/test/{sha}"})
            manifest = B.evidence_store.manifest_path(repo, root.name, "old")
            B.evidence_store.install_manifest({"schema_version": 1, "entries": entries}, manifest)
            original = (f"- **PDK**: {pdk.variant} (open_pdks {PIN})\n- **Execution**: job id `klt-sim-test`\n"
                        "Observed: 124 s from request to collection\n")
            (records / "old.md").write_text(original)
            snapshot = root / "netlist-snapshots" / "old.spice"
            snapshot.parent.mkdir()
            req = B.build_request(units, pdk.variant, fake_args())
            snapshot.write_text(B.build_snapshot("old", req, units))
            est = B.estimate(len(units))
            with mock.patch.object(B, "HERE", root), mock.patch.object(B, "REPO_ROOT", repo), \
                    mock.patch.object(B, "find_pdk", return_value=pdk), mock.patch.object(B, "estimate", return_value=est), \
                    mock.patch.object(B, "allocate_record_id", return_value=("new", datetime(2027, 1, 1))), \
                    mock.patch.object(B, "submit", side_effect=AssertionError("must not submit")), \
                    mock.patch.object(B, "claim_run_paths", side_effect=AssertionError("must not store")), \
                    mock.patch.object(B, "ngspice_version", side_effect=AssertionError("must not invoke ngspice")):
                self.assertEqual(B.main(["--recompute", "old"]), 0)
                md = (records / "new.md").read_text()
                self.assertIn("**Supersedes** [`old`](old.md)", md)
                self.assertIn("45 of 45 points valid", md)
                self.assertIn("124 s from request to collection", md)
                self.assertIn(manifest.name, md)
                self.assertIn("netlist-snapshots/old.spice", md)
                self.assertFalse((snapshot.parent / "new.spice").exists())
                self.assertEqual((records / "old.md").read_text(), original)
                with self.assertRaises(FileExistsError):
                    B.recompute("old", pdk, units, req, est)
                with self.assertRaisesRegex(ValueError, "snapshot"):
                    B.recompute("old", pdk, units, {**req, "backend": "local"}, est)
                raw = tree / "units" / B.PLANT_UNIT / "plant.raw"
                raw.write_bytes(b"x" * raw.stat().st_size)
                with self.assertRaisesRegex(ValueError, "restored evidence"):
                    B.recompute("old", pdk, units, req, est)
                self.assertEqual((records / "new.md").read_text(), md)

    def test_main_writes_a_record_and_exits_by_the_stop_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            root = d / "buck-load-gbw-pm"
            for sub in ("records", "netlist-snapshots"):
                (root / sub).mkdir(parents=True)
            retained = root / "corners" / B.STAGE_A_RECORD  # the Stage A trace the nominal check reads
            retained.mkdir(parents=True)
            shutil.copyfile(RETAINED / "ac_nominal.dat", retained / "ac_nominal.dat")
            pdk = fake_pdk(d)

            def fake_submit(req, work, outdir, args, env=None):
                self.assertEqual(args.backend, "batch")
                self.assertEqual(req["batch"], {"capacity_wait_s": 600.0})
                for deck in req["decks"]:
                    self.assertEqual(hashlib.sha256((work / deck["deck"]).read_bytes()).hexdigest(),
                                     fake_report([u for u in units if u.id == deck["id"]])["units"][0]["deck_sha256"])
                report = write_collection(outdir, units)
                report["environment"] = {"remote": fake_remote(pdk)}
                return report

            units = B.plan_units("gf180mcuD")
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    mock.patch.object(B, "HERE", root), mock.patch.object(B, "find_pdk", return_value=pdk), \
                    mock.patch.object(B, "klt_version", return_value="klt-test"), \
                    mock.patch.object(B, "ngspice_version", return_value="ngspice-test"), \
                    mock.patch.object(B, "submit", fake_submit), \
                    mock.patch.object(B, "claim_run_paths", lambda base, record: S.claim_record_paths(base, record)), \
                    mock.patch.object(B, "finalize_run_evidence", mock.Mock(return_value=None)) as finalize:
                self.assertEqual(B.main([]), 0)
            rec = next((root / "records").glob("*.md"))
            md = rec.read_text()
            self.assertIn("**45 of 45 points valid** (valid 45); no stop rule was hit.", md)
            self.assertTrue((root / "netlist-snapshots" / f"{rec.stem}.spice").is_file())
            ev = Path(finalize.call_args[0][0]["corners"])
            self.assertEqual(len(list((ev / "units").iterdir())), 452)
            self.assertTrue((ev / "klt-report.json").is_file())
            self.assertNotIn(d.name, (ev / "klt-report.json").read_text())
            self.assertIn("points: 45 of 45 valid", out.getvalue())
            self.assertIn("klt-test", out.getvalue())

    def recorded(self, d: Path, edit=lambda report: None) -> tuple[int, str, str, Path]:
        """`main([])` on a synthetic collection whose report `edit` may alter:
        (exit code, record, console output, evidence tree)."""
        root = d / "buck-load-gbw-pm"
        for sub in ("records", "netlist-snapshots"):
            (root / sub).mkdir(parents=True)
        retained = root / "corners" / B.STAGE_A_RECORD
        retained.mkdir(parents=True)
        shutil.copyfile(RETAINED / "ac_nominal.dat", retained / "ac_nominal.dat")
        pdk = fake_pdk(d)

        def fake_submit(req, work, outdir, args, env=None):
            report = write_collection(outdir, B.plan_units("gf180mcuD"))
            report["environment"] = {"remote": fake_remote(pdk)}
            edit(report)
            return report

        with contextlib.redirect_stdout(io.StringIO()) as out, \
                mock.patch.object(B, "HERE", root), mock.patch.object(B, "find_pdk", return_value=pdk), \
                mock.patch.object(B, "klt_version", return_value="klt-test"), \
                mock.patch.object(B, "ngspice_version", return_value="ngspice-test"), \
                mock.patch.object(B, "submit", fake_submit), mock.patch.object(B, "plots"), \
                mock.patch.object(B, "claim_run_paths", lambda base, record: S.claim_record_paths(base, record)), \
                mock.patch.object(B, "finalize_run_evidence", mock.Mock(return_value=None)) as finalize:
            code = B.main([])
        md = next((root / "records").glob("*.md")).read_text()
        return code, md, out.getvalue(), Path(finalize.call_args[0][0]["corners"])

    def test_a_failed_region_unit_with_an_intact_log_stops_the_run(self):
        uid = "typical_-40c_2.97v_region_nom"

        def fail(report):
            next(u for u in report["units"] if u["id"] == uid).update(status="error", exit_code=1)

        with tempfile.TemporaryDirectory() as tmp:
            code, md, out, ev = self.recorded(Path(tmp), fail)
            self.assertEqual(code, 1)
            self.assertEqual((ev / "units" / uid / "unit.log").read_text().strip(), REGION_LOG[0].strip())  # kept
        self.assertIn("unit statuses error 1, pass 451", md)
        self.assertIn("**44 of 45 points valid** (bench-fault 1, valid 44); STOP RULE (DR-0008 §4): 1 of 45 points invalid", md)
        self.assertIn(f"region unit {uid} did not complete", md)
        self.assertIn("| unit accounting | FAILED |", md)
        self.assertIn("Bench fault, not a finding", md)
        self.assertIn("STOP RULE: 1 of 45 points invalid (1 bench-fault)", out)

    def test_a_result_without_batch_provenance_stops_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, md, out, _ = self.recorded(Path(tmp), lambda report: report.pop("environment"))
        self.assertEqual(code, 1)
        self.assertIn("| batch provenance | FAILED |", md)
        self.assertIn("STOP RULE: integrity check failed: batch provenance", out)
        self.assertNotIn("; local", md)

    def test_a_loop_without_a_gain_margin_is_recorded_as_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(B, "loop_gain", lambda freq, *_: 1e5 / (1j * freq)):  # PM 90, never -180 degrees
            code, md, out, _ = self.recorded(Path(tmp))
        self.assertEqual(code, 0)
        self.assertEqual(md.count("GM min unavailable"), 2)  # the published plant and the 0.613 V ramp
        self.assertEqual(md.count("| meets / meets / misses |"), 45)
        self.assertIn("Figures meeting C4: fc 45/45, PM 45/45, GM 0/45; all three together 0/45.", md)
        self.assertIn("GM min unavailable; C4 all three at 0/45", out)

    def test_collected_run_is_recorded_without_a_new_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            root = d / "buck-load-gbw-pm"
            for sub in ("records", "netlist-snapshots"):
                (root / sub).mkdir(parents=True)
            retained = root / "corners" / B.STAGE_A_RECORD
            retained.mkdir(parents=True)
            shutil.copyfile(RETAINED / "ac_nominal.dat", retained / "ac_nominal.dat")
            pdk = fake_pdk(d)
            units = B.plan_units("gf180mcuD")
            kw = d / "kw"

            def fake_submit(req, work, outdir, args, env=None):
                (work / "out.request.json").write_text(json.dumps(req, indent=2))  # run_klt's staging
                report = write_collection(outdir, units)
                report["environment"] = {"remote": fake_remote(pdk)}
                copy_unit_inputs(work, outdir, units)
                (outdir / "report.json").write_text(json.dumps(report))
                return report

            with contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(B, "HERE", root), mock.patch.object(B, "find_pdk", return_value=pdk), \
                    mock.patch.object(B, "klt_version", return_value="klt-test"), \
                    mock.patch.object(B, "ngspice_version", return_value="ngspice-test"), \
                    mock.patch.object(B, "claim_run_paths", lambda base, record: S.claim_record_paths(base, record)), \
                    mock.patch.object(B, "finalize_run_evidence", mock.Mock(return_value=None)):
                with mock.patch.object(B, "submit", fake_submit):
                    self.assertEqual(B.main(["--keep-work", str(kw)]), 0)
                with mock.patch.object(B, "submit", mock.Mock(side_effect=AssertionError("must not submit"))):
                    self.assertEqual(B.main(["--collected", str(kw), "--collected-note", "the fleet refused two launches"]), 0)
            recs = sorted((root / "records").glob("*.md"))
            self.assertEqual(len(recs), 2)
            md = recs[-1].read_text()
            self.assertIn("**Written from a collected run** (`--collected`)", md)
            self.assertIn("Why: the fleet refused two launches", md)
            self.assertIn("from request to collection (file times of the kept directory)", md)
            self.assertIn("**45 of 45 points valid** (valid 45); no stop rule was hit.", md)

    def test_main_exits_two_when_no_unit_comes_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            root = d / "buck-load-gbw-pm"
            for sub in ("records", "netlist-snapshots"):
                (root / sub).mkdir(parents=True)
            pdk = fake_pdk(d)
            refused = {"status": "error", "units": [{"id": "u", "status": "error", "diagnostics": [
                {"code": "batch_job_failed", "message": "batch_runner_version_mismatch"}]}], "environment": {}}
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err, \
                    mock.patch.object(B, "HERE", root), mock.patch.object(B, "find_pdk", return_value=pdk), \
                    mock.patch.object(B, "klt_version", return_value="klt-test"), \
                    mock.patch.object(B, "submit", mock.Mock(return_value=refused)), \
                    mock.patch.object(B, "claim_run_paths", lambda base, record: S.claim_record_paths(base, record)):
                self.assertEqual(B.main([]), 2)
            self.assertIn("NO RECORD WRITTEN", err.getvalue())
            self.assertIn("batch_runner_version_mismatch", err.getvalue())
            self.assertEqual(list((root / "records").iterdir()), [])
            self.assertEqual(list((root / "corners").iterdir()), [])

    def test_main_exits_two_without_a_record_when_the_submit_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            root = d / "buck-load-gbw-pm"
            for sub in ("records", "netlist-snapshots"):
                (root / sub).mkdir(parents=True)
            pdk = fake_pdk(d)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err, \
                    mock.patch.object(B, "HERE", root), mock.patch.object(B, "find_pdk", return_value=pdk), \
                    mock.patch.object(B, "klt_version", return_value="klt-test"), \
                    mock.patch.object(B, "submit", mock.Mock(side_effect=B.KltError("batch_runner_version_mismatch"))), \
                    mock.patch.object(B, "claim_run_paths", lambda base, record: S.claim_record_paths(base, record)):
                self.assertEqual(B.main([]), 2)
            self.assertIn("NO RECORD WRITTEN", err.getvalue())
            self.assertEqual(list((root / "records").iterdir()), [])


class Collected(unittest.TestCase):
    """`--collected`: a record from a run this driver already collected, checked against the plan."""

    def test_accepted_when_it_is_this_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            work, units, req = kept_run(d)
            fresh = d / "fresh"
            requested = 1_800_000_000  # the run's times are the kept files' own, not this test's speed
            os.utime(work / "out.request.json", (requested, requested))
            os.utime(work / "out" / "report.json", (requested + 124, requested + 124))
            report, prov = B.reuse_collected(work, fresh, B.write_plan(fresh, units, fake_pdk(d), fake_args()), units)
            self.assertEqual((report["unit_count"], report["_exit_code"]), (452, 0))
            self.assertEqual(prov["wall_s"], 124.0)
            self.assertEqual(prov["requested_at"], datetime.fromtimestamp(requested, tz=timezone.utc))

    def test_refused_when_anything_differs(self):
        for what in ("deck", "request", "report", "directory"):
                with self.subTest(what), tempfile.TemporaryDirectory() as sub:
                    d = Path(sub)
                    work, units, req = kept_run(d)
                    fresh = d / "fresh"
                    B.write_plan(fresh, units, fake_pdk(d), fake_args())
                    deck = work / "out" / units[5].id / f"{units[5].id}.cir"
                    if what == "deck":
                        deck.write_text(deck.read_text() + "* changed\n")
                        why = "differ"
                    elif what == "request":
                        (work / "out.request.json").write_text(json.dumps({**req, "batch": {"capacity_wait_s": 5}}))
                        why = "requested differently"
                    elif what == "report":
                        (work / "out" / "report.json").write_text(json.dumps({"mode": "decks", "unit_count": 451}))
                        why = "not the deck-list report"
                    else:
                        shutil.rmtree(work / "out")
                        why = "not a kept work directory"
                    with self.assertRaises(B.KltError) as ctx:
                        B.reuse_collected(work, fresh, B.write_plan(fresh, units, fake_pdk(d), fake_args()), units)
                    self.assertIn(why, str(ctx.exception))

    def test_refuses_changed_or_missing_includes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            work, units, req = kept_run(d)
            fresh = d / "fresh"
            B.write_plan(fresh, units, fake_pdk(d), fake_args())
            unit = work / "out" / f"{S.point_stem(B.NOMINAL)}_ac_nom"
            for directory in (work, unit):
                for name in (S.DUT_INCLUDE_NAME, "consumer_load.inc", "design.ngspice"):
                    with self.subTest(directory=directory, name=name):
                        path = directory / name
                        original = path.read_bytes()
                        path.write_bytes(original.replace(b"\n", b"\r\n"))
                        with self.assertRaisesRegex(B.KltError, name):
                            B.reuse_collected(work, fresh, req, units)
                        path.unlink()
                        with self.assertRaisesRegex(B.KltError, name):
                            B.reuse_collected(work, fresh, req, units)
                        path.write_bytes(original)


class StageASplit(unittest.TestCase):
    def test_run_ac_splits_into_op_and_trace(self):
        with tempfile.TemporaryDirectory() as scratch:
            work = Path(scratch)
            name = "ac_x"
            (work / f"{name}.raw").touch()
            pdk = S.Pdk(work, "gf180mcuD", "test")
            with mock.patch.object(A, "run_ngspice", return_value=("", work / f"{name}.cir")):
                r = A.run_ac(work, pdk, name, A.LFB_NOMINAL, CF, BETA, FREQ)
            self.assertFalse(r.ok_run)
            self.assertTrue(r.note.startswith("unparseable rawfile"), r.note)
            (work / f"{name}.raw").unlink()
            with mock.patch.object(A, "run_ngspice", return_value=("", work / f"{name}.cir")):
                r = A.run_ac(work, pdk, name, A.LFB_NOMINAL, CF, BETA, FREQ)
            self.assertEqual(r.note, "no result: no rawfile written")
            with mock.patch.object(A, "run_ngspice", return_value=("Error: singular matrix\n", work / f"{name}.cir")):
                r = A.run_ac(work, pdk, name, A.LFB_NOMINAL, CF, BETA, FREQ)
            self.assertEqual(r.note, "no result: Error: singular matrix")


if __name__ == "__main__":
    unittest.main()
