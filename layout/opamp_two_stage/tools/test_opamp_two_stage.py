#!/usr/bin/env python3
"""Offline tests for the full core's stage tool (issue #241).

No klt, no PDK, no KLayout: the tool's main() runs in a scratch directory with
pilot.klt answered from the committed evidence, so the committed results.json
and requests must follow from the committed reports, and every check the tool
makes on the finished layout is shown to stop the run when its report is bad.

    python3 layout/opamp_two_stage/tools/test_opamp_two_stage.py
"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
CORE = HERE.parent
sys.path.insert(0, str(CORE.parent / "pilot" / "tools"))
import pilot  # noqa: E402
import test_pilot  # noqa: E402  (the replay helpers of the two sub-blocks)

core = test_pilot.load_stage_tool("opamp_two_stage")
RESULTS = json.loads((CORE / "results.json").read_text())
CELL = core.CELL


class ReplayCoreKlt(test_pilot.ReplayKlt):
    """ReplayKlt plus the reports only the core makes. `edits` maps an evidence
    file name to a function that spoils the replayed report in place."""

    def __init__(self, edits):
        super().__init__("opamp_two_stage", CELL)
        self.edits = edits

    def _committed(self, name):
        rep = json.loads((self.stage / "evidence" / name).read_text())
        self.edits.get(name, lambda r: None)(rep)
        return rep

    def __call__(self, args, cwd, out_path=None, ok_rc=(0,)):
        if args[0] == "erc":
            return self._committed(out_path), 3 if "negctl" in out_path else 4
        if args[0] == "drc" and "--engine" in args:
            return self._committed("%s.drc.pdk.json" % CELL), 3
        if args[0] == "lvs" and ".lvs.pdk." in args[1]:
            return self._committed("%s.lvs.pdk.json" % CELL), 0
        return super().__call__(args, cwd, out_path, ok_rc)


def replay(case, edits=None, extracted=None):
    """main() in a scratch directory; `extracted` rewrites the extracted
    netlist after klt "wrote" it. Returns the scratch directory."""
    d = Path(tempfile.mkdtemp(prefix="core-main-"))
    case.addCleanup(shutil.rmtree, d, True)
    klt = ReplayCoreKlt(edits or {})
    check_plates = core.check_mim_plates

    def plates():
        p = d / "extracted" / ("%s.klt.spice" % CELL)
        if extracted:
            p.write_text(extracted(p.read_text()))
        return check_plates()

    mins = {b["params"]["flavor"]: b["pitch"]["min_col_pitch_um"]
            for b in RESULTS["blocks"] if "pitch" in b}
    with contextlib.ExitStack() as stack:
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        for obj, name, new in (
                (core, "CORE", str(d)), (core, "preflight_pdk", lambda: None),
                (core, "check_mim_plates", plates),
                # the severed-rail control edits a GDS, which needs KLayout
                (core, "check_severed_rail",
                 lambda: dict(RESULTS["erc"]["severed_rail_control"])),
                (core.first_stage, "min_col_pitch", lambda params: mins[params["flavor"]]),
                (pilot, "klt", klt), (pilot, "KLAYOUT_PIN", None),
                (pilot, "measure_bbox_um", lambda *a: dict(RESULTS["routed"]["bbox_um"]))):
            stack.enter_context(mock.patch.object(obj, name, new))
        core.main()
    return d


class CommittedEvidence(unittest.TestCase):
    """The committed core, replayed."""

    def test_replay_writes_the_committed_results_references_and_requests(self):
        d = replay(self)
        names = ["results.json"] + [
            str(p.relative_to(CORE)) for pattern in
            ("ref/*.spice", "evidence/*.request.json", "evidence/*.spec.json",
             "evidence/*.pdk.json")
            for p in sorted(CORE.glob(pattern))]
        self.assertEqual(len(names), 13)
        for name in names:
            with self.subTest(file=name):
                self.assertEqual((d / name).read_bytes(), (CORE / name).read_bytes())

    def test_every_schematic_device_is_placed_and_every_net_routed(self):
        cards = pilot.schematic_cards()
        self.assertEqual(sorted(core.INSTANCES), sorted(cards))
        nets = {n for nodes, _model, _prm in cards.values() for n in nodes}
        self.assertEqual(set(core.NET_PINS), nets)

    def test_bias_mirror_is_one_group_in_one_orientation(self):
        blocks = {b["id"]: b for b in RESULTS["blocks"]}
        self.assertEqual([blocks[b]["instances"] for b in ("m5", "mb1", "m7")],
                         [["XM5"], ["XMB1"], ["XM7"]])
        x = {b: core.TARGET_BBOX_UM[b][0] for b in ("m5", "mb1", "m7")}
        width = blocks["m5"]["bbox_um"]["x1"] - blocks["m5"]["bbox_um"]["x0"]
        self.assertAlmostEqual(x["mb1"] - x["m5"] - width, 1.56)
        self.assertAlmostEqual(x["m7"] - x["mb1"] - width, 1.56)
        for b in ("m5", "mb1", "m7"):
            self.assertEqual(core.TARGET_BBOX_UM[b][1], 0.0)
            self.assertNotIn("orientation", blocks[b])
            self.assertEqual((blocks[b]["params"]["w_um"], blocks[b]["params"]["l_um"]),
                             (3.0, 2.0))

    def test_metal5_routes_meet_the_pdk_top_metal_width(self):
        req = json.loads((CORE / "evidence" / ("%s.compose.request.json" % CELL)).read_text())
        legs = [(c["net"], leg.get("width_um", c.get("width_um", req["routing"]["width_um"])))
                for c in req["connectivity"] for leg in c["legs"]
                if "top_metal" in (leg.get("layer_role"), c["layer_role"])
                or any("top_metal" in w for w in leg["waypoints_um"])]
        self.assertEqual(legs, [("n2", 0.44)])


class Gates(unittest.TestCase):
    """Each check on the finished layout stops the run, before results.json."""

    def _stops(self, message, edits=None, extracted=None):
        with self.assertRaises(SystemExit) as cm:
            replay(self, edits, extracted)
        self.assertIn(message, str(cm.exception))

    def _erc(self, message, edit, control=False):
        name = "erc-supply.negctl-nwell-net" if control else "erc-supply"
        self._stops(message, {"%s.%s.klt.json" % (CELL, name): edit})

    def test_swapped_mim_plates(self):
        self._stops("MIM plates", extracted=lambda t: t.replace(" nz n2 cap_", " n2 nz cap_"))

    def test_erc_finding(self):
        self._erc("erc is not clean", lambda r: r["erc_findings"].append({"rule": "erc.x"}))

    def test_split_supply(self):
        self._erc("one island per supply", lambda r: r["nets"][1].update(matched_islands=2))

    def test_severed_unlabelled_supply(self):
        self._erc("no unlabelled conductor", lambda r: r["nets"][1].update(unlabelled_islands=1))

    def test_unchecked_tie(self):
        self._erc("every tie checked", lambda r: r["erc_coverage"]["checked"].remove(
            'erc.missing_tie:["nwell"]'))

    def test_erc_control_that_passes(self):
        self._erc("negative control", lambda r: r.update(erc_status="clean", erc_findings=[]),
                  control=True)

    def test_pdk_drc_rule_outside_the_density_list(self):
        self._stops("outside the coverage rules", {
            "%s.drc.pdk.json" % CELL: lambda r: r["rule_counts"].update({"MT.1": 6})})

    def test_pdk_lvs_mismatch(self):
        self._stops("pdk lvs", {
            "%s.lvs.pdk.json" % CELL: lambda r: r.update(status="mismatch", error_count=1)})

    def test_report_of_another_layout(self):
        for name in ("erc-supply.klt", "drc.pdk", "lvs.pdk"):
            with self.subTest(report=name):
                self._stops("not of the routed GDS", {
                    "%s.%s.json" % (CELL, name):
                        lambda r: r["provenance"]["input"].update(content_hash="sha256:0")})


if __name__ == "__main__":
    unittest.main()
