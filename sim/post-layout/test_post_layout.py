#!/usr/bin/env python3
"""Offline tests for sim/post-layout (issue #279): the `klt pex` harness's deck
construction and the committed post-layout evidence. No simulator, no fleet;
numpy and the pinned PDK file layout are not needed except where a test says so.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import measure as M  # noqa: E402
import run_pex as R  # noqa: E402

EVIDENCE = HERE / "evidence"
EXTRACTED = REPO / "layout/opamp_two_stage/extracted/opamp_two_stage.klt.spice"


def write(tmp: Path, name: str, text: str) -> Path:
    p = tmp / name
    p.write_text(text)
    return p


class Interface(unittest.TestCase):
    def test_header_is_case_insensitive_and_continuations_join(self):
        text = "*.iopin vdd\n.SUBCKT opamp_two_stage vdd vss\n+ vinp vinn vout ibias\nXCC a b cap\n.ENDS\n"
        self.assertEqual(M.subckt_interface(text), ("opamp_two_stage", ["vdd", "vss", "vinp", "vinn", "vout", "ibias"]))

    def test_no_or_two_subckts_are_refused(self):
        with self.assertRaises(ValueError):
            M.subckt_interface("V1 a 0 1\n")
        with self.assertRaises(ValueError):
            M.subckt_interface(".subckt a x\n.ends\n.subckt b y\n.ends\n")


class LoadDut(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_the_export_is_normalised_and_guarded(self):
        dut = M.load_dut(REPO / "design/netlist/opamp_two_stage.spice")
        self.assertEqual(dut.pins, ["vdd", "vss", "vinp", "vinn", "vout", "ibias"])
        self.assertEqual(len(dut.cards), 8)
        self.assertEqual(dut.text, M.harness.load_dut_text())

    def test_a_tampered_export_is_refused(self):
        raw = (REPO / "design/netlist/opamp_two_stage.spice").read_text().replace("XM6 vout n2 vdd vdd pfet_03v3 L=1u W=72u", "XM6 vout n2 vdd vdd pfet_03v3 L=1u W=71u")
        with self.assertRaisesRegex(ValueError, "not the committed design"):
            M.load_dut(write(self.tmp, "tampered.spice", raw))

    def test_a_plain_subckt_passes_through(self):
        text = ".subckt opamp_two_stage vdd vss vinp vinn vout ibias\nXCC a b cap_mim_x\n.ends\n"
        dut = M.load_dut(write(self.tmp, "plain.spice", text))
        self.assertEqual(dut.text, text)
        self.assertEqual(dut.pins, ["vdd", "vss", "vinp", "vinn", "vout", "ibias"])

    def test_no_subckt_or_another_cell_is_refused(self):
        with self.assertRaises(ValueError):
            M.load_dut(write(self.tmp, "none.spice", "V1 a 0 1\n"))
        with self.assertRaisesRegex(ValueError, "is not opamp_two_stage"):
            M.load_dut(write(self.tmp, "other.spice", ".subckt other a b\n.ends\n"))


class Xdut(unittest.TestCase):
    SCHEMATIC = M.schematic_pins()
    EXTRACTED = ["ibias", "vdd", "vinn", "vinp", "vout", "vss"]

    def dut(self, pins):
        return M.Dut(".subckt opamp_two_stage " + " ".join(pins) + "\n.ends\n", "x")

    def test_nodes_are_rebound_by_name(self):
        tb = "Xdut vdd 0 vinp vout vout ibias opamp_two_stage\n"
        got = M.reorder_xdut(tb, self.dut(self.EXTRACTED))
        self.assertEqual(got, "Xdut ibias vdd vout vinp vout 0 opamp_two_stage\n")

    def test_the_schematic_order_leaves_the_card_alone(self):
        tb = "Xdut vdd 0 vinp vinn vout ibias opamp_two_stage\n"
        self.assertEqual(M.reorder_xdut(tb, self.dut(self.SCHEMATIC)), tb)
        self.assertEqual(M.reorder_xdut("*.iopin vdd\n" + tb + "CL vout 0 2p\n", self.dut(self.SCHEMATIC)),
                         "*.iopin vdd\n" + tb + "CL vout 0 2p\n")

    def test_another_port_set_is_refused(self):
        with self.assertRaisesRegex(ValueError, "the DUT declares ports"):
            M.reorder_xdut("Xdut vdd 0 vinp vinn vout ibias opamp_two_stage\n", self.dut(["vdd", "vss", "a", "b", "c", "d"]))

    def test_a_second_xdut_card_is_refused(self):
        tb = "Xdut vdd 0 vinp vinn vout ibias opamp_two_stage\nXdut vdd 0 vinp vinn vout ibias opamp_two_stage\n"
        with self.assertRaisesRegex(ValueError, "exactly one"):
            M.reorder_xdut(tb, self.dut(self.SCHEMATIC))


class FingerMap(unittest.TestCase):
    def test_the_committed_extraction_is_ten_devices(self):
        fmap = M.finger_map(M.harness.load_dut_text(), EXTRACTED.read_text())
        self.assertEqual({k: len(v) for k, v in fmap.items()},
                         {"xmb1": 2, "xm5": 2, "xm1": 2, "xm2": 2, "xm3": 2, "xm4": 2, "xm6": 24, "xm7": 12})
        self.assertEqual(sum(len(v) for v in fmap.values()), 48)

    def test_a_card_with_another_gate_has_no_device(self):
        text = EXTRACTED.read_text().replace("X$23 vout n2 vdd vdd", "X$23 vout n1 vdd vdd", 1)
        with self.assertRaisesRegex(ValueError, "no counterpart"):
            M.finger_map(M.harness.load_dut_text(), text)

    def test_a_device_with_no_finger_at_all_is_refused(self):
        text = "\n".join(ln for ln in EXTRACTED.read_text().splitlines() if not ln.startswith("X$"))
        text += "\n" + "\n".join(ln for ln in EXTRACTED.read_text().splitlines() if ln.startswith("X$") and " ibias vss vss nfet_03v3" not in ln and " vss ibias vout vss nfet_03v3" not in ln and " vout ibias vss vss nfet_03v3" not in ln)
        with self.assertRaisesRegex(ValueError, "XM7: no card"):
            M.finger_map(M.harness.load_dut_text(), text)

    def test_the_parasitic_terminal_suffix_is_ignored(self):
        lines = []
        for i, ln in enumerate(EXTRACTED.read_text().splitlines()):
            if ln.startswith("X$"):
                p = ln.split()
                ln = " ".join([p[0]] + [f"{n}__t{i}" for n in p[1:5]] + p[5:])
            lines.append(ln)
        fmap = M.finger_map(M.harness.load_dut_text(), "\n".join(lines))
        plain = M.finger_map(M.harness.load_dut_text(), EXTRACTED.read_text())
        self.assertEqual({k: [c.name for c in v] for k, v in fmap.items()}, {k: [c.name for c in v] for k, v in plain.items()})

    def test_output_fingers_are_the_schematic_instances_or_every_finger(self):
        sch = M.Dut(M.harness.load_dut_text(), "x")
        self.assertEqual(M.output_fingers(sch), {"xm6": ["xm6"], "xm7": ["xm7"]})
        ext = M.Dut(EXTRACTED.read_text(), "x")
        got = M.output_fingers(ext)
        self.assertEqual((len(got["xm6"]), len(got["xm7"])), (24, 12))
        self.assertEqual(got["xm6"][:3], ["X$23", "X$24", "X$25"])

    def test_passives_are_not_mos_cards(self):
        self.assertEqual([c.name for c in M.mos_cards("XCC n2 nz cap_mim_2f0 c_width=1u m=1\nXRZ a b c ppolyf r=1\n")], [])


class SplitNf(unittest.TestCase):
    def test_every_nf_card_becomes_its_fingers(self):
        text = M.split_nf_cards(M.harness.load_dut_text())
        cards = M.mos_cards(text)
        self.assertEqual(len(cards), 48)
        self.assertEqual({c.nf for c in cards}, {1})
        self.assertEqual(len({c.name for c in cards}), 48)
        xm6 = [ln for ln in text.splitlines() if ln.startswith("XM6_")]
        self.assertEqual(len(xm6), 24)
        self.assertIn("L=1u W=(72u)/24 ad=", xm6[0])
        self.assertIn("ad='int((nf+1)/2) * W/nf * 0.18u'", xm6[0])
        self.assertNotIn(" nf=", xm6[0])
        for card in ("XCC n2 nz cap_mim_2f0_m4m5_noshield", "XRZ vout nz vss ppolyf_u_1k"):
            self.assertTrue(any(ln.startswith(card) for ln in text.splitlines()))
        self.assertEqual(M.subckt_interface(text)[1], M.schematic_pins())

    def test_unparsable_parameters_are_refused(self):
        bad = ".subckt opamp_two_stage a b c d\nXM1 a b c d nfet_03v3 L=1u W=2u nf=2 ad='x\n.ends\n"
        with self.assertRaisesRegex(ValueError, "cannot parse"):
            M.split_nf_cards(bad)


class WorstFinger(unittest.TestCase):
    def test_the_binding_fingers_actual_vectors_are_used(self):
        vec = {}
        vds = np.array([[1.0, 1.0, 1.0, 1.0, 1.0], [2.0, 0.5, 2.0, 2.0, 2.0], [3.0, 3.0, 0.2, 3.0, -3.0]])
        vdsat = np.array([[0.3, 0.3, 0.3, 0.3, 0.3], [0.3, 0.3, 0.3, 0.3, 0.3], [0.3, 0.3, 0.3, 0.3, 0.3]])
        for i in range(3):
            vec[f"v(@m.xdut.x${i + 1}.m0[vds])"] = vds[i]
            vec[f"v(@m.xdut.x${i + 1}.m0[vdsat])"] = vdsat[i]
        M.worst_finger_vectors(vec, ["X$1", "X$2", "X$3"], "xm6")
        np.testing.assert_array_equal(vec["v(@m.xdut.xm6.m0[vds])"], [1.0, 0.5, 0.2, 1.0, 1.0])
        np.testing.assert_array_equal(vec["v(@m.xdut.xm6.m0[vdsat])"], [0.3] * 5)


class Staging(unittest.TestCase):
    def test_the_committed_benches_guard_and_stage_per_dut(self):
        bench = M.BENCHES["swing"].read_text()
        self.assertEqual(M.harness.guard_testbench_core(bench), [])
        self.assertEqual(M._SAVE_RE.findall(bench), [".save v(vin) v(vout) @m.xdut.xm6.m0[vds] @m.xdut.xm6.m0[vdsat] @m.xdut.xm7.m0[vds] @m.xdut.xm7.m0[vdsat]"])
        ext = M.Dut(EXTRACTED.read_text(), "x")
        got = M.swing_save(bench, ext)
        save = M._SAVE_RE.findall(got)[0]
        self.assertEqual(save.count("@m.xdut."), 72)
        self.assertIn("@m.xdut.X$7.m0[vds]", save)
        self.assertNotIn("xm6", save)
        self.assertEqual(M._SAVE_RE.findall(M.swing_save(bench, M.Dut(M.harness.load_dut_text(), "x"))),
                         M._SAVE_RE.findall(bench))

    def test_units_request_names_the_binding_points(self):
        req = M.make_request("ac", Path("/abs/tb.spice"), M.BINDING_POINTS)
        units = req["corners"]["units"]
        self.assertEqual([u["process"]["name"] for u in units], ["ss", "fs", "ff", "typical"])
        self.assertEqual([(u["temperature_c"], u["supply_v"]) for u in units],
                         [(125.0, {"vdd": 2.97, "vcm": 1.485}), (125.0, {"vdd": 2.97, "vcm": 1.485}),
                          (-40.0, {"vdd": 3.63, "vcm": 1.815}), (27.0, {"vdd": 3.3, "vcm": 1.65})])
        self.assertEqual(units[0]["process"]["sections"], ["ss", "res_typical", "mimcap_typical"])
        self.assertEqual(req["batch"], {"capacity_wait_s": 600, "runner_version_check": "warn"})
        for bench in ("power", "slew", "swing"):
            r = M.make_request(bench, Path("/abs/tb.spice"), M.BINDING_POINTS)
            self.assertEqual(len(r["corners"]["units"]), 4)
            self.assertNotIn("process", r["corners"])


class Document(unittest.TestCase):
    FIG = {"ac": {"valid": True, "dc_gain_db": 93.5, "gbw_hz": 9e6, "pm_deg": 65.0},
           "power": {"valid": True, "power_uw": 300.0}, "slew": {"valid": False, "reason": "an edge never crossed"},
           "swing": {"valid": True, "swing_v": 2.1}}

    def test_each_row_is_judged_against_its_ratified_bound(self):
        doc = M.document((M.BINDING_POINTS[0],), {(M.BINDING_POINTS[0].key): self.FIG})
        got = {m["name"]: m for m in doc["corners"][0]["measurements"]}
        self.assertEqual([m["name"] for m in doc["corners"][0]["measurements"]], list(M.ROWS))
        self.assertEqual((got["gain_db"]["value"], got["gain_db"]["status"]), (93.5, "pass"))
        self.assertEqual((got["gbw_hz"]["status"], got["pm_deg"]["status"]), ("fail", "pass"))
        self.assertEqual((got["slew_vus"]["value"], got["slew_vus"]["status"]), (None, "error"))
        self.assertIn("an edge never crossed", got["slew_vus"]["message"])
        self.assertEqual(got["swing_v"]["status"], "fail")
        self.assertEqual(got["power_uw"]["status"], "pass")

    def test_an_unmeasured_point_is_an_error_row(self):
        doc = M.document((M.NOMINAL_POINT,), {})
        m = doc["corners"][0]["measurements"][0]
        self.assertEqual((m["value"], m["status"]), (None, "error"))

    def test_corner_ids_are_unique_and_readable(self):
        ids = [p.corner_id for p in M.BINDING_POINTS]
        self.assertEqual(ids, ["ss/2.97V/125C", "fs/2.97V/125C", "ff/3.63V/-40C", "typical/3.30V/27C"])
        self.assertEqual(len(set(ids)), 4)

    def test_bounds_are_the_drivers_own(self):
        self.assertEqual(M.ROWS["gain_db"][4], M.G.GAIN_MIN_DB)
        self.assertEqual(M.ROWS["gbw_hz"][4], M.G.GBW_MIN_HZ)
        self.assertEqual(M.ROWS["pm_deg"][4], M.G.PM_MIN_DEG)
        self.assertEqual(M.ROWS["slew_vus"][4], M.S.SLEW_MIN_VUS)
        self.assertEqual(M.ROWS["swing_v"][4], M.S.SWING_MIN_V)
        self.assertEqual(M.ROWS["power_uw"][4], M.S.POWER_MAX_UW)


class Stdout(unittest.TestCase):
    def test_stdout_carries_the_document_however_noisy_the_measurement(self):
        import contextlib
        import io
        from unittest import mock

        def noisy(dut, points, work, backend, **_kw):
            print("  batch submit refused (1/3); retrying in 120s: a driver's notice on stdout")
            print("klt sim: warning: another one", file=sys.stderr)
            return {"document": {"corners": [{"corner_id": "x", "measurements": [{"name": "gain_db", "value": 1.0, "status": "fail"}]}]},
                    "jobs": {}, "netlist_sha256": ""}

        out, err = io.StringIO(), io.StringIO()
        argv = ["--smoke", "--work", str(Path(tempfile.mkdtemp())), str(REPO / "design/netlist/opamp_two_stage.spice")]
        with mock.patch.object(M, "measure", noisy), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = M.main(argv)
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.getvalue())["corners"][0]["corner_id"], "x")
        self.assertIn("batch submit refused", err.getvalue())
        self.assertEqual(out.getvalue().count("\n"), 1)

    def test_an_incomplete_leg_exits_2_with_valid_stdout(self):
        import contextlib
        import io
        from unittest import mock

        leg = {"document": {"corners": []}, "jobs": {"ac": {"problems": ["simulation failed"]}}, "netlist_sha256": ""}
        out, err = io.StringIO(), io.StringIO()
        argv = ["--smoke", "--work", str(Path(tempfile.mkdtemp())), str(REPO / "design/netlist/opamp_two_stage.spice")]
        with mock.patch.object(M, "measure", lambda *a, **k: dict(leg)), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(M.main(argv), 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("INCOMPLETE", err.getvalue())


class SimClientEnv(unittest.TestCase):
    """The sim client goes on PATH without its venv's `python3` going with it."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.venv = self.tmp / "venv" / "bin"
        self.venv.mkdir(parents=True)
        for name in ("klt", "python3"):
            (self.venv / name).write_text("#!/bin/sh\nexit 1\n")
            (self.venv / name).chmod(0o755)

    def test_the_default_client_leaves_path_alone(self):
        link = self.tmp / "klt"
        link.symlink_to(self.venv / "klt")  # how pipx and `uv tool` expose it
        env = R.sim_client_env(str(self.venv), str(link))
        self.assertEqual(env.get("PATH"), os.environ.get("PATH"))

    def test_another_client_shadows_klt_only(self):
        env = R.sim_client_env(str(self.venv), str(self.tmp / "other-klt"))
        self.assertEqual(Path(shutil.which("klt", path=env["PATH"])).resolve(), (self.venv / "klt").resolve())
        self.assertEqual(shutil.which("python3", path=env["PATH"]), shutil.which("python3"))


class Driver(unittest.TestCase):
    def test_extraction_settings_are_the_core_layouts_own(self):
        pilot = (REPO / "layout/pilot/tools/pilot.py").read_text()
        stage = (REPO / "layout/pilot/tools/stage.py").read_text()
        output = (REPO / "layout/output_stage/tools/output_stage.py").read_text()
        core = (REPO / "layout/opamp_two_stage/tools/opamp_two_stage.py").read_text()
        self.assertEqual(R.EXTRACT_ARGS[R.EXTRACT_ARGS.index("--pdk") + 1], re.search(r'^PDK = "([^"]+)"', pilot, re.M).group(1))
        self.assertEqual(R.EXTRACT_ARGS[1], re.search(r'^DECK = "([^"]+)"', stage, re.M).group(1))
        opts = re.search(r"^DECK_OPTIONS = \((.*)\)$", output, re.M).group(1)
        for opt in re.findall(r'"([^"]+)"', opts):
            self.assertIn(opt, R.EXTRACT_ARGS)
        self.assertEqual(R.EXTRACT_ARGS[-2:], ["--pins", re.search(r'^SUBNET_PORTS = "([^"]+)"', core, re.M).group(1).replace(" ", ",")])
        self.assertEqual(R.KLT_PIN, "klt 0.8.0")
        self.assertEqual(re.search(r"klayout-tools==([\d.]+)", (REPO / ".github/workflows/signoff.yml").read_text()).group(1), "0.8.0")

    def test_rc_table_reads_the_star_model(self):
        text = ("Rn1_t0 n1__t0 n1 73.8\nRn1_t1 n1__t1 n1 10.7\nCn1 n1 vsubs 6.5e-15\nCcc_n1_n2 n1 n2 1e-17\n"
                "Cn2 n2 vsubs 2e-14\nRvsubs_dctie vsubs 0 1e12\n")
        rc = R.rc_table(text)
        self.assertEqual(rc["n1"], {"terminals": 2, "r_min_ohm": 10.7, "r_max_ohm": 73.8, "c_ground_ff": 6.5, "c_coupling_ff": {"n2": 0.01}})
        self.assertEqual(rc["n2"]["c_coupling_ff"], {"n1": 0.01})
        self.assertNotIn("vsubs", rc)

    def test_si(self):
        self.assertEqual([R.si(s) for s in ("1.8U", "0.9P", "2")], [1.8e-6, 0.9e-12, 2.0])
        self.assertAlmostEqual(R.si("4.6U"), 4.6e-6)
        for bad in ("1.8Ux", "U", "", "1.8 U"):
            with self.assertRaises(ValueError):
                R.si(bad)


@unittest.skipUnless((EVIDENCE / "results.json").is_file(), "no committed post-layout run")
class CommittedEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = json.loads((EVIDENCE / "results.json").read_text())
        cls.env = json.loads((EVIDENCE / "opamp_two_stage.pex.klt.json").read_text())

    def test_every_leg_measured_every_point_and_row(self):
        legs = self.res["legs"]
        self.assertEqual(sorted(legs), sorted(R.LEGACY_LEGS + R.CONTROL_LEGS))
        for label, leg in legs.items():
            self.assertEqual(sorted(leg["figures"]), sorted(p["corner_id"] for p in self.res["points"]), label)
            for cid, figs in leg["figures"].items():
                self.assertEqual(sorted(figs), sorted(M.BENCHES), (label, cid))
                for name, (_l, bench, attr, _u, _b, _d) in M.ROWS.items():
                    self.assertTrue(figs[bench]["valid"], (label, cid, name))
                    self.assertIsInstance(figs[bench][attr], float, (label, cid, name))
            for bench, job in leg["jobs"].items():
                self.assertEqual(job["problems"], [], (label, bench))
                self.assertIsNotNone(job["job_id"], (label, bench))

    def test_the_envelope_diffs_the_two_legs_it_names(self):
        rows = {(d["corner_id"], d["spec_row"]): d for d in self.env["delta"]}
        self.assertEqual(len(rows), len(self.res["points"]) * len(M.ROWS))
        for p in self.res["points"]:
            for name in M.ROWS:
                d = rows[(p["corner_id"], name)]
                s = R.value(self.res["legs"]["schematic"], p["corner_id"], name)
                x = R.value(self.res["legs"]["extracted"], p["corner_id"], name)
                self.assertAlmostEqual(d["schematic_value"], s, places=9)
                self.assertAlmostEqual(d["extracted_value"], x, places=9)
                self.assertEqual(d["status"], "pass")
        self.assertEqual(self.env["status"], "pass")
        self.assertEqual(self.env["body_bias"]["status"], "biased")
        self.assertEqual(self.env["provenance"]["klt_version"], R.KLT_PIN.split()[1])
        self.assertEqual(self.env["measurement"]["command"], R.MEASURE_COMMAND.split())

    def test_netlists_are_the_committed_ones(self):
        for label, n in self.res["netlists"].items():
            self.assertEqual(R.sha256_file(REPO / n["file"]), n["sha256"], label)
        self.assertEqual(R.sha256_file(REPO / R.PEX_NETLIST), self.env["extraction"]["netlist_sha256"].split(":")[-1])
        self.assertEqual(R.sha256_file(REPO / R.GDS_REL), self.env["provenance"]["input"]["content_hash"].split(":")[1])
        self.assertEqual(R.sha256_file(REPO / R.SCHEMATIC_REL), self.env["reference_netlist_sha256"].split(":")[1])

    def test_decomposition_adds_up(self):
        for cid, rows in self.res["decomposition"].items():
            for name, d in rows.items():
                self.assertAlmostEqual(d["capacitance_pct"] + d["resistance_pct"] + d["cross_term_pct"], d["parasitics_pct"], places=9)
                self.assertAlmostEqual(100 * (d["extracted"] - d["schematic"]) / abs(d["schematic"]), d["total_pct"], places=9)

    def test_no_host_paths_in_the_committed_evidence(self):
        for path in sorted(EVIDENCE.glob("*.json")) + sorted(EVIDENCE.glob("*.spice")) + sorted((HERE / "records").glob("*.md")):
            self.assertIsNone(re.search(r"/home/|/tmp/|loom-nt|loom-worker|\.klt/", path.read_text()), path.name)

    def test_the_schematic_fingers_are_devices_of_the_committed_schematic(self):
        text = (EVIDENCE / "opamp_two_stage.schematic-fingers.spice").read_text()
        self.assertEqual(text, "".join(ln for ln in M.split_nf_cards(M.harness.load_dut_text()).splitlines(keepends=True)
                                       if not ln.startswith("** sch_path:")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
