#!/usr/bin/env python3
"""Tests for the layout-pilot negative-control gate predicate (issue #338),
the shared 7-step composed-layout stage pipeline (issue #445), the shared
compose-request mechanics (issue #542), the shared schematic-to-generator
parameter builders (issue #519), the shared negative-control reference
mutation (issue #559), the shared KLayout LVS request builder (issue #565)
and the shared negative-control runner (issue #569).

No simulator, no klt, no PDK, no network: the gate's tripped predicate is a
pure function, exercised on inline dicts, plus one check that it reproduces
the verdicts recorded in the committed results.json. The stage-pipeline
tests run run_stage_pipeline() end-to-end in a scratch stage directory with
a stubbed pilot.klt / pilot.measure_bbox_um, against the committed
schematic netlist. The routing-mechanics tests replay both stage tools'
routing callbacks on their tracked evidence and bind the requests they emit
to the committed compose requests byte for byte. The parameter-builder tests
bind the three pure builders and every producer (pilot main, both stage
tools) to the committed results records byte for byte. The reference-mutation
tests exercise the shared card-parameter replacement on inline cards and
both stage tools' negative-control callbacks on scratch copies of their
committed references. The LVS-request tests replay every producer (pilot
main, both stage tools' main) offline in a scratch directory on its
committed evidence and bind the requests it writes to the committed LVS
request files byte for byte, and bind each negative control to the shared
runner, fed with its producer's own positive request.

    python3 layout/pilot/tools/test_pilot.py   # or: python3 -m unittest
"""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import pilot  # noqa: E402
import stage  # noqa: E402

RESULTS = HERE.parent / "results.json"


def ctl(status="mismatch", dperr=1, nc_sha="a" * 64, pos_sha="a" * 64):
    """An otherwise-tripping control carrying exactly the fields the gate reads.

    The hash conjunct is computed by the production predicate from two
    evidence-shaped environment dicts -- the same shape `main()` receives
    from the klt evidence files -- never re-implemented here, so a regression
    in `layout_sha256_matches` cannot pass this suite (issue #338 review)."""
    nc_env = {} if nc_sha is None else {"layout_sha256": nc_sha}
    pos_env = {} if pos_sha is None else {"layout_sha256": pos_sha}
    return {"status": status, "device_property_errors": dperr,
            "layout_sha256_matches_positive": pilot.layout_sha256_matches(nc_env, pos_env)}


class TestLayoutSha256Matches(unittest.TestCase):
    """The presence-and-equality predicate itself, on evidence-shaped dicts
    (including the `{}` / missing-key case a klt release dropping the field
    would actually produce)."""

    def test_equal_present_hashes_match(self):
        self.assertTrue(pilot.layout_sha256_matches({"layout_sha256": "a" * 64},
                                                    {"layout_sha256": "a" * 64}))

    def test_missing_key_on_both_sides_does_not_match(self):
        self.assertFalse(pilot.layout_sha256_matches({}, {}))

    def test_missing_key_on_one_side_does_not_match(self):
        self.assertFalse(pilot.layout_sha256_matches({}, {"layout_sha256": "a" * 64}))
        self.assertFalse(pilot.layout_sha256_matches({"layout_sha256": "a" * 64}, {}))

    def test_none_value_does_not_match(self):
        self.assertFalse(pilot.layout_sha256_matches({"layout_sha256": None},
                                                     {"layout_sha256": "a" * 64}))
        self.assertFalse(pilot.layout_sha256_matches({"layout_sha256": None},
                                                     {"layout_sha256": None}))

    def test_empty_hash_does_not_count_as_present(self):
        self.assertFalse(pilot.layout_sha256_matches({"layout_sha256": ""},
                                                     {"layout_sha256": "a" * 64}))

    def test_differing_hashes_do_not_match(self):
        self.assertFalse(pilot.layout_sha256_matches({"layout_sha256": "a" * 64},
                                                     {"layout_sha256": "b" * 64}))


class TestControlTripped(unittest.TestCase):
    def test_matching_hashes_trip(self):
        self.assertTrue(pilot.control_tripped(ctl()))

    def test_missing_hash_on_both_sides_does_not_trip(self):
        self.assertFalse(pilot.control_tripped(ctl(nc_sha=None, pos_sha=None)))

    def test_empty_hash_does_not_count_as_present(self):
        self.assertFalse(pilot.control_tripped(ctl(nc_sha="", pos_sha="a" * 64)))
        self.assertFalse(pilot.control_tripped(ctl(nc_sha="a" * 64, pos_sha="")))

    def test_differing_hashes_do_not_trip(self):
        self.assertFalse(pilot.control_tripped(ctl(nc_sha="a" * 64, pos_sha="b" * 64)))

    def test_missing_positive_hash_does_not_trip(self):
        self.assertFalse(pilot.control_tripped(ctl(nc_sha="a" * 64, pos_sha=None)))

    def test_status_match_does_not_trip(self):
        self.assertFalse(pilot.control_tripped(ctl(status="match")))

    def test_no_device_property_error_does_not_trip(self):
        self.assertFalse(pilot.control_tripped(ctl(dperr=0)))


class TestExtractedPins(unittest.TestCase):
    """The shared extracted-netlist terminal parser (issue #439, hoisted from
    the stage tools): the top .subckt's terminal list with '+ ' continuation
    lines joined, stopping at the card's end."""

    def _write(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "extracted.klt.spice"
        path.write_text(text)
        return str(path)

    def test_joins_continuation_lines_and_stops_at_card_end(self):
        path = self._write(
            "* extracted by klt\n"
            ".subckt first_stage vdd vss vinp vinn\n"
            "+ tail n1 n2 ibias\n"
            "XM5 tail vdd vss vdd nfet_lvt w=7.2u l=1u nf=4\n"
            ".ends\n"
            "* a later card must not be picked up\n"
            ".subckt other x y\n")
        self.assertEqual(pilot.extracted_pins(path),
                         ["vdd", "vss", "vinp", "vinn",
                          "tail", "n1", "n2", "ibias"])

    def test_subckt_keyword_is_case_insensitive(self):
        path = self._write(".SUBCKT output_stage n2 vout\n+ ibias\n.ends\n")
        self.assertEqual(pilot.extracted_pins(path),
                         ["n2", "vout", "ibias"])

    def test_card_without_continuations(self):
        path = self._write(".subckt top a b\nX1 a b dev\n.ends\n")
        self.assertEqual(pilot.extracted_pins(path), ["a", "b"])

    def test_lines_before_the_card_are_skipped(self):
        path = self._write("* header comment\n+ not a continuation\n.subckt top a\n+ b\n.ends\n")
        self.assertEqual(pilot.extracted_pins(path), ["a", "b"])


class TestPreflightEngine(unittest.TestCase):
    """The shared scratch-dir engine probe (issue #439, hoisted from the stage
    tools), with klt stubbed: no klt, no PDK, no klayout, no network."""

    OK_REPORT = {"provenance": {"klayout_version": "0.30.12"}}

    def test_default_probe_is_the_unit_mos_array_in_cwd(self):
        with mock.patch.object(pilot, "klt",
                               return_value=(self.OK_REPORT, 0)) as klt_spy, \
                mock.patch.object(pilot, "check_engine") as check:
            pilot.preflight_engine("/tmp/some-cwd")
        cmd, cwd = klt_spy.call_args[0][0], klt_spy.call_args[0][1]
        self.assertEqual(cwd, "/tmp/some-cwd")
        self.assertEqual(cmd[:2], ["gen", "mos_array"])
        self.assertEqual(cmd[cmd.index("--pdk") + 1], pilot.PDK)
        self.assertEqual(json.loads(cmd[cmd.index("--params") + 1]),
                         {"w_um": 1.0, "l_um": 1.0, "fingers": 1})
        self.assertEqual(cmd[cmd.index("--cell-name") + 1], "preflight")
        self.assertTrue(cmd[cmd.index("-o") + 1].endswith("preflight.gds"))
        check.assert_called_once_with(self.OK_REPORT)

    def test_explicit_generator_and_params_are_probed_verbatim(self):
        params = {"plate_w_um": 16.8, "plate_h_um": 16.8, "num": 1}
        with mock.patch.object(pilot, "klt",
                               return_value=(self.OK_REPORT, 0)) as klt_spy, \
                mock.patch.object(pilot, "check_engine"):
            pilot.preflight_engine("/tmp/some-cwd", "cap_array", params)
        cmd = klt_spy.call_args[0][0]
        self.assertEqual(cmd[:2], ["gen", "cap_array"])
        self.assertEqual(json.loads(cmd[cmd.index("--params") + 1]), params)

    def test_engine_mismatch_refuses_the_run(self):
        old_pin = pilot.KLAYOUT_PIN
        pilot.KLAYOUT_PIN = "0.30.12"
        try:
            rep = {"provenance": {"klayout_version": "9.9.9"}}
            with mock.patch.object(pilot, "klt", return_value=(rep, 0)):
                with self.assertRaises(SystemExit):
                    pilot.preflight_engine("/tmp/some-cwd")
        finally:
            pilot.KLAYOUT_PIN = old_pin

    def test_failed_probe_raises(self):
        with mock.patch.object(pilot, "klt", return_value=({}, 3)):
            with self.assertRaises(AssertionError):
                pilot.preflight_engine("/tmp/some-cwd")


class TestCommittedVerdictsPreserved(unittest.TestCase):
    def test_committed_results_still_trip_under_hardened_predicate(self):
        controls = json.loads(RESULTS.read_text())["negative_controls"]
        self.assertTrue(controls)
        for c in controls:
            self.assertTrue(c["layout_sha256"],
                            "%s: recorded layout_sha256 is not present" % c["cell"])
            self.assertTrue(c["layout_sha256_matches_positive"],
                            "%s: recorded hash match is not present-and-equal" % c["cell"])
            self.assertTrue(pilot.control_tripped(c),
                            "%s: hardened gate would flip the recorded verdict" % c["cell"])


# ------------------------------------------------- shared stage pipeline ---

def load_stage_tool(name):
    spec = importlib.util.spec_from_file_location(
        name, HERE.parent.parent / name / "tools" / ("%s.py" % name))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


first_stage = load_stage_tool("first_stage")
output_stage = load_stage_tool("output_stage")

#: the GDS bytes the fake klt leaves behind: fixed, so the sha256 bindings
#: the pipeline asserts (DRC provenance, LVS envelope) are precomputable
DUMMY_GDS = b"dummy routed gds bytes for the shared stage pipeline tests\n"
DUMMY_GDS_SHA = hashlib.sha256(DUMMY_GDS).hexdigest()
FAKE_BBOX = {"x0": 0.0, "y0": 0.0, "x1": 24.0, "y1": 12.0,
             "width": 24.0, "height": 12.0}
#: a diff_pair generation report's widened pitch (col = min + 0.5 margin)
DIFF_PAIR_PITCH = {"pitch_x_clamped": False, "col_pitch_um": 1.5,
                   "min_col_pitch_um": 1.0}

CARDS = pilot.schematic_cards()


def card_device_counts(instances, extra=None):
    """Fingers sum per bare MOS flavor plus the stage's extra devices -- the
    derivation both stage tools document for their extractor check."""
    want = dict(extra or {})
    for inst in instances:
        model = CARDS[inst][1]
        if model.startswith(("nfet", "pfet")):
            key = model.split("_")[0]
            want[key] = want.get(key, 0) + int(CARDS[inst][2]["nf"])
    return want


def ports_of(net_pins):
    """One generator port per distinct (block, port) the nets terminate on."""
    ports = {}
    for pins in net_pins.values():
        for b, p in pins:
            names = [q["name"] for q in ports.setdefault(b, [])]
            if p not in names:
                ports[b].append({"name": p, "x_um": 1.0, "y_um": 2.0})
    return ports


class FakeKlt:
    """pilot.klt stand-in: canned evidence envelopes per verb, leaving the
    files a real klt would (the per-block and routed GDS, the extracted
    netlist) so the pipeline's sha256 bindings and extracted-pin parse run
    against real files. A test installs a failure path by overriding one of
    the envelope attributes (drc_env, lvs_env, nc_env, routed_pins) before
    the run."""

    def __init__(self, cell, interface_pins, net_pins, ports, device_counts,
                 diff_pair_pitch=None):
        self.cell = cell
        self.interface_pins = list(interface_pins)
        self.ports = ports
        self.diff_pair_pitch = diff_pair_pitch
        self.deck_env = {"content_hash": "f" * 64}
        self.drc_env = self.clean_drc()
        self.lvs_env = self.matching_lvs()
        self.nc_env = self.tripped_control()
        self.routed_pins = list(interface_pins)
        self.extract_env = {"status": "extracted", "device_counts": device_counts}
        nets = sorted(net_pins)
        self.placed_env = {
            "bbox_um": {"x0": 0.0, "y0": 0.0, "x1": 24.0, "y1": 12.0},
            "unrouted_nets": nets,
            "nets": [{"net": n, "legs": [{"reason": "routing not requested"}]}
                     for n in nets],
            "blocks": [{"id": b, "offset_um": {"x": 1.0, "y": 0.0},
                        "bbox_um": {"x0": 0.0, "y0": 0.0, "x1": 4.0, "y1": 8.0}}
                       for b in ports],
            "pins": [{"net": n} for n in self.interface_pins],
        }
        self.calls = []

    def clean_drc(self):
        return {"status": "clean", "violation_count": 0,
                "coverage": {"rules_checked": ["a", "b"], "rules_skipped": []},
                "provenance": {"input": {"content_hash": "sha256:" + DUMMY_GDS_SHA,
                                         "role": "layout"}}}

    def matching_lvs(self):
        return {"status": "match", "error_count": 0, "mismatch_count": 0,
                "counts": {"devices": 7}, "category_error_counts": {},
                "environment": {"layout_sha256": DUMMY_GDS_SHA}}

    def tripped_control(self):
        return {"status": "mismatch", "error_count": 2, "mismatch_count": 1,
                "category_error_counts": {"device.property": 2},
                "environment": {"layout_sha256": DUMMY_GDS_SHA}}

    def routed_env(self):
        return {"bbox_um": {"x0": 0.0, "y0": 0.0, "x1": 26.0, "y1": 14.0},
                "unrouted_nets": [],
                "nets": [{"net": n, "status": "routed",
                          "legs": [{"routed": True, "route_length_um": 4.25}]}
                         for n in self.placed_env["unrouted_nets"]],
                "pins": [{"net": n} for n in self.routed_pins]}

    def __call__(self, args, cwd, out_path=None, ok_rc=(0,)):
        verb = args[0]
        self.calls.append(list(args))
        if verb == "gen":
            return self._gen(args, cwd)
        if verb == "gen-compose":
            return self._compose(args, cwd)
        if verb == "deck":
            return dict(self.deck_env), 0
        if verb == "drc":
            return dict(self.drc_env), 0
        if verb == "extract":
            return self._extract(args, cwd)
        assert verb == "lvs", args
        if "negctl" in args[1]:
            return dict(self.nc_env), 3
        return dict(self.lvs_env), 0

    def _block_id(self, args):
        name = args[args.index("--cell-name") + 1]
        return name[len(self.cell) + 1:] if name.startswith(self.cell + "_") else name

    def _gen(self, args, cwd):
        out = args[args.index("-o") + 1]
        with open(os.path.join(cwd, out), "wb") as f:
            f.write(DUMMY_GDS)
        rep = {"bbox_um": {"x0": 0.0, "y0": 0.0, "x1": 4.0, "y1": 8.0},
               "ports": list(self.ports.get(self._block_id(args), [])),
               "provenance": {"klayout_version": "0.30.12"}}
        if args[1] == "diff_pair" and self.diff_pair_pitch:
            rep["drc_hints"] = {"pitch": dict(self.diff_pair_pitch)}
        return rep, 0

    def _compose(self, args, cwd):
        with open(os.path.join(cwd, args[1])) as f:
            req = json.load(f)
        if "placed" in os.path.basename(args[1]):
            return dict(self.placed_env), 3
        with open(os.path.join(cwd, req["options"]["output"]), "wb") as f:
            f.write(DUMMY_GDS)
        return self.routed_env(), 0

    def _extract(self, args, cwd):
        out = args[args.index("-o") + 1]
        with open(os.path.join(cwd, out), "w") as f:
            f.write(".subckt %s %s\nX1 %s dev\n.ends\n"
                    % (self.cell, " ".join(self.interface_pins),
                       " ".join(self.interface_pins)))
        return dict(self.extract_env), 0


#: a first_stage-shaped topology: a diff_pair input group (pitch widened over
#: the generator minimum) plus a mos_array tail, three interface ports, one
#: internal-free net set. Sizes derive from the committed XM1/XM2/XM5 cards.
FS_NET_PINS = {
    "vinp": (("ing", "Q2_1_G"), ("ing", "Q2_2_G")),
    "vinn": (("ing", "Q1_1_G"), ("ing", "Q1_2_G")),
    "tail": (("ing", "Q1_1_S"), ("tailb", "U0_D")),
}
FS_PINS = (
    {"net": "vinp", "block": "ing", "port": "Q2_1_G"},
    {"net": "vinn", "block": "ing", "port": "Q1_1_G"},
    {"net": "tail", "block": "tailb", "port": "U0_D"},
)

#: an output_stage-shaped topology: mos + cap + res blocks, an internal net
#: (nz) that is routed and labelled but not a subckt port, the poly_res deck
#: option, and non-MOS expected device counts.
OS_NET_PINS = {
    "n2": (("m6b", "U0_G"), ("ccb", "C0_BOT")),
    "nz": (("ccb", "C0_TOP"), ("rzb", "R0_B")),
    "vout": (("m6b", "U0_D"), ("rzb", "R0_A")),
    "vss": (("m7b", "U0_S"), ("m7b", "TAP_S")),
}
OS_PINS = (
    {"net": "n2", "block": "ccb", "port": "C0_BOT"},
    {"net": "vout", "block": "rzb", "port": "R0_A"},
    {"net": "vss", "block": "m7b", "port": "TAP_S"},
)


def stub_routing_plan(placed_req, placed, gen_reports):
    """A minimal stand-in for a stage's build_routed_request: the pipeline
    only ships the request to gen-compose, never inspects the legs."""
    routed = json.loads(json.dumps(placed_req))
    routed["routing"] = {"layer_role": "metal2", "width_um": 0.28}
    for c in routed["connectivity"]:
        c["layer_role"] = "metal2"
        c["legs"] = []
    return routed


def fs_build_blocks(cards):
    blocks = []
    for bid, gen, insts, flavor in (("ing", "diff_pair", ("XM1", "XM2"), "nfet"),
                                    ("tailb", "mos_array", ("XM5",), "nfet")):
        prm = cards[insts[0]][2]
        nf = int(prm["nf"])
        params = {"w_um": round(pilot.num_um(prm["w"]) / nf, 6),
                  "l_um": pilot.num_um(prm["l"]), "flavor": flavor}
        if gen == "diff_pair":
            params.update({"splits": nf,
                           "pitch_x_um": DIFF_PAIR_PITCH["col_pitch_um"]})
        else:
            params.update({"fingers": nf, "rows": 1, "cols": 1})
        blocks.append({"id": bid, "generator": gen, "instances": list(insts),
                       "params": params})
    return blocks


def os_build_blocks(cards):
    blocks = []
    for bid, gen, insts, flavor in (("m6b", "mos_array", ("XM6",), "pfet"),
                                    ("m7b", "mos_array", ("XM7",), "nfet"),
                                    ("ccb", "cap_array", ("XCC",), None),
                                    ("rzb", "res_array", ("XRZ",), None)):
        _, model, prm = cards[insts[0]]
        if gen == "mos_array":
            nf = int(prm["nf"])
            params = {"w_um": round(pilot.num_um(prm["w"]) / nf, 6),
                      "l_um": pilot.num_um(prm["l"]), "fingers": nf,
                      "rows": 1, "cols": 1, "flavor": flavor}
        elif gen == "cap_array":
            params = {"plate_w_um": pilot.num_um(prm["c_width"]),
                      "plate_h_um": pilot.num_um(prm["c_length"]), "num": 1}
        else:
            params = {"length_um": pilot.num_um(prm["r_length"]),
                      "width_um": pilot.num_um(prm["r_width"]), "num": 1}
        blocks.append({"id": bid, "generator": gen, "instances": list(insts),
                       "params": params})
    return blocks


class TestStagePipeline(unittest.TestCase):
    """The hoisted 7-step pipeline (issue #445): happy paths for a
    first_stage-shaped and an output_stage-shaped configuration, and the
    failure paths (DRC violation, LVS mismatch, wrong routed pins, negative
    control that does not trip). Everything runs in a scratch stage dir."""

    def _stage_dir(self):
        d = tempfile.mkdtemp(prefix="stage-pipeline-")
        self.addCleanup(shutil.rmtree, d, True)
        return Path(d)

    def _run(self, kwargs, fake, stage_dir):
        with mock.patch.object(pilot, "klt", fake), \
                mock.patch.object(pilot, "measure_bbox_um",
                                  return_value=dict(FAKE_BBOX)), \
                mock.patch.object(pilot, "KLAYOUT_PIN", None):
            return stage.run_stage_pipeline(stage_dir=str(stage_dir), **kwargs)

    def _fs_kwargs(self):
        return dict(
            cell="tstage",
            results_schema="gf180-opamp.layout-first-stage.results/1",
            instances=("XM5", "XM1", "XM2"), subnet_ports="vinp vinn tail",
            ref_note=("offline pipeline test;",),
            placement={"strategy": "row", "order": ["ing", "tailb"],
                       "spacing_um": 1.0},
            net_pins=FS_NET_PINS, pins=FS_PINS, blocks_key="groups",
            build_blocks=fs_build_blocks, build_routed_request=stub_routing_plan,
            build_neg_control=first_stage.build_neg_control,
            on_block_gen=first_stage.check_group_gen,
            record_placed=True,
            net_plane={"vinp": "metal3", "vinn": "metal4", "tail": "metal2"},
            lvs_compare_parameters={"nfet": ["W", "L"], "pfet": ["W", "L"]})

    def _fs_fake(self):
        return FakeKlt("tstage", "vinp vinn tail".split(), FS_NET_PINS,
                       ports_of(FS_NET_PINS),
                       card_device_counts(("XM5", "XM1", "XM2")),
                       diff_pair_pitch=DIFF_PAIR_PITCH)

    def _os_kwargs(self):
        return dict(
            cell="ostage",
            results_schema="gf180-opamp.layout-output-stage.results/1",
            instances=("XM6", "XM7", "XMB1", "XCC", "XRZ"),
            subnet_ports="n2 vout vss",
            ref_note=("offline pipeline test; nz is internal.",),
            placement={"strategy": "row", "order": ["m6b", "m7b", "ccb", "rzb"],
                       "spacing_um": 4.0},
            net_pins=OS_NET_PINS, pins=OS_PINS, blocks_key="blocks",
            build_blocks=os_build_blocks, build_routed_request=stub_routing_plan,
            build_neg_control=output_stage.build_neg_control,
            preflight_first_block=True,
            extract_deck_options=("poly_res=1k",),
            extra_device_counts={"cap_mim_2f0_m4m5_noshield": 1,
                                 "ppolyf_u_1k": 1},
            lvs_compare_parameters={"nfet": ["W", "L"], "pfet": ["W", "L"],
                                    "cap_mim_2f0_m4m5_noshield": ["C", "A"],
                                    "ppolyf_u_1k": ["L", "W"]})

    def _os_fake(self):
        return FakeKlt("ostage", "n2 vout vss".split(), OS_NET_PINS,
                       ports_of(OS_NET_PINS),
                       card_device_counts(("XM6", "XM7", "XMB1", "XCC", "XRZ"),
                                          {"cap_mim_2f0_m4m5_noshield": 1,
                                           "ppolyf_u_1k": 1}))

    # ------------------------------------------------------ happy paths ---
    def test_first_stage_shape_happy_path(self):
        d = self._stage_dir()
        fake = self._fs_fake()
        results = self._run(self._fs_kwargs(), fake, d)
        self.assertEqual(results["schema"],
                         "gf180-opamp.layout-first-stage.results/1")
        self.assertEqual(results["instances"], ["XM5", "XM1", "XM2"])
        self.assertEqual([g["id"] for g in results["groups"]], ["ing", "tailb"])
        self.assertEqual(results["groups"][0]["pitch"]["col_pitch_um"], 1.5)
        self.assertNotIn("pitch", results["groups"][1])
        self.assertIn("placed", results)  # first_stage records the placed pass
        self.assertEqual(results["routed"]["nets"]["tail"]["plane"], "metal2")
        self.assertEqual(results["routed"]["pins_labelled"],
                         ["vinp", "vinn", "tail"])
        self.assertEqual(results["routed"]["bbox_um"], FAKE_BBOX)
        self.assertEqual(results["routed"]["layout_sha256"], DUMMY_GDS_SHA)
        self.assertEqual(results["extract"]["device_counts"],
                         card_device_counts(("XM5", "XM1", "XM2")))
        self.assertEqual(results["extract"]["pins"], ["vinp", "vinn", "tail"])
        self.assertEqual(results["lvs"]["status"], "match")
        nc = results["negative_control"]
        self.assertTrue(nc["tripped"])
        self.assertEqual(nc["altered_instance"], "XM1")
        self.assertEqual((nc["schematic_value"], nc["control_value"]),
                         ("3.6u", "7.2u"))
        # results.json is what was returned, the cut reference counts the
        # instances (#445: only five is spelled out), the control's mutated
        # copy is separate, and the placed request carries the topology
        self.assertEqual(json.loads((d / "results.json").read_text()), results)
        ref = (d / "ref" / "tstage.klt.spice").read_text()
        self.assertIn("the 3 instance cards", ref)
        negref = (d / "ref" / "tstage.negctl-w.klt.spice").read_text()
        self.assertIn("W=7.2u", negref)
        self.assertNotIn("W=7.2u", ref)
        placed_req = json.loads(
            (d / "evidence" / "tstage.placed.request.json").read_text())
        self.assertEqual(placed_req["placement"]["order"], ["ing", "tailb"])
        self.assertEqual(placed_req["pins"], [dict(p) for p in FS_PINS])
        self.assertEqual(sorted(c["net"] for c in placed_req["connectivity"]),
                         ["tail", "vinn", "vinp"])
        # no lvs deck_options for a stage without extract deck options
        lvs_req = json.loads(
            (d / "evidence" / "tstage.lvs.klt.request.json").read_text())
        self.assertNotIn("deck_options", lvs_req["layout"])

    def test_output_stage_shape_happy_path(self):
        d = self._stage_dir()
        fake = self._os_fake()
        results = self._run(self._os_kwargs(), fake, d)
        self.assertEqual(results["schema"],
                         "gf180-opamp.layout-output-stage.results/1")
        self.assertEqual([b["id"] for b in results["blocks"]],
                         ["m6b", "m7b", "ccb", "rzb"])
        self.assertNotIn("placed", results)  # output_stage does not record it
        self.assertNotIn("plane", results["routed"]["nets"]["vout"])
        self.assertEqual(sorted(results["routed"]["nets"]),
                         ["n2", "nz", "vout", "vss"])  # nz routed, not a port
        self.assertEqual(results["routed"]["pins_labelled"],
                         ["n2", "vout", "vss"])
        nc = results["negative_control"]
        self.assertTrue(nc["tripped"])
        self.assertNotIn("altered_instance", nc)  # output_stage schema
        self.assertEqual((nc["schematic_value"], nc["control_value"]),
                         ("16.8u", "20u"))
        self.assertEqual(results["extract"]["device_counts"]["nfet"], 14)
        self.assertEqual(results["extract"]["device_counts"]["pfet"], 24)
        # five instance cards keep the written-out count (#445)
        self.assertIn("the five instance cards",
                      (d / "ref" / "ostage.klt.spice").read_text())
        # the deck option reaches extract and the LVS request's deck_options
        extract_calls = [c for c in fake.calls if c[0] == "extract"]
        self.assertEqual(len(extract_calls), 1)
        self.assertEqual(
            extract_calls[0][extract_calls[0].index("--deck-option") + 1],
            "poly_res=1k")
        lvs_req = json.loads(
            (d / "evidence" / "ostage.lvs.klt.request.json").read_text())
        self.assertEqual(lvs_req["layout"]["deck_options"], {"poly_res": "1k"})
        self.assertEqual(lvs_req["layout"]["declared_pins"],
                         ["n2", "vout", "vss"])

    # --------------------------------- the full core's optional inputs (#241) ---
    def _placed_request(self, d):
        return json.loads((d / "evidence" / "tstage.placed.request.json").read_text())

    def test_block_orientation_reaches_the_request_and_the_results(self):
        def build_blocks(cards):
            blocks = fs_build_blocks(cards)
            blocks[1]["orientation"] = "mirror_y"
            return blocks

        d = self._stage_dir()
        results = self._run(dict(self._fs_kwargs(), build_blocks=build_blocks),
                            self._fs_fake(), d)
        self.assertEqual(self._placed_request(d)["blocks"],
                         [{"id": "ing", "generator_report": "ing.gen.json"},
                          {"id": "tailb", "generator_report": "tailb.gen.json",
                           "orientation": "mirror_y"}])
        self.assertNotIn("orientation", results["groups"][0])
        self.assertEqual(results["groups"][1]["orientation"], "mirror_y")

    def test_finger_folding_is_on_unless_the_stage_turns_it_off(self):
        for kwargs, want in (({}, True), ({"lvs_combine_devices": False}, False)):
            with self.subTest(**kwargs):
                d = self._stage_dir()
                self._run(dict(self._fs_kwargs(), **kwargs), self._fs_fake(), d)
                for stem in ("tstage.lvs.klt", "tstage.negctl-w.lvs.klt"):
                    req = json.loads((d / "evidence" / (stem + ".request.json")).read_text())
                    self.assertIs(req["options"]["combine_devices"], want)

    def test_on_verified_runs_last_and_adds_to_the_results(self):
        d, seen = self._stage_dir(), []

        def on_verified(results):
            seen.append((results["negative_control"]["tripped"],
                         (d / "results.json").exists()))
            results["extra"] = {"status": "clean"}

        self._run(dict(self._fs_kwargs(), on_verified=on_verified), self._fs_fake(), d)
        self.assertEqual(seen, [(True, False)])
        self.assertEqual(json.loads((d / "results.json").read_text())["extra"],
                         {"status": "clean"})

    def test_a_failing_on_verified_leaves_no_results(self):
        d = self._stage_dir()
        with self.assertRaises(SystemExit):
            self._run(dict(self._fs_kwargs(),
                           on_verified=mock.Mock(side_effect=SystemExit("gate"))),
                      self._fs_fake(), d)
        self.assertFalse((d / "results.json").exists())

    # ---------------------------------------------------- failure paths ---
    def test_drc_violation_fails_the_pipeline(self):
        d = self._stage_dir()
        fake = self._fs_fake()
        fake.drc_env = {"status": "violations", "violation_count": 1,
                        "coverage": {"rules_checked": [], "rules_skipped": []},
                        "violations": [{"rule": "M2.SP.1", "details": "x"}],
                        "provenance": {"input": {
                            "content_hash": "sha256:" + DUMMY_GDS_SHA,
                            "role": "layout"}}}
        with self.assertRaises(AssertionError):
            self._run(self._fs_kwargs(), fake, d)
        self.assertFalse((d / "results.json").exists())

    def test_lvs_mismatch_fails_the_pipeline(self):
        d = self._stage_dir()
        fake = self._fs_fake()
        fake.lvs_env = {"status": "mismatch", "error_count": 1,
                        "mismatch_count": 1, "counts": {},
                        "mismatches": [{"category": "net"}],
                        "environment": {"layout_sha256": DUMMY_GDS_SHA}}
        with self.assertRaises(AssertionError):
            self._run(self._fs_kwargs(), fake, d)
        self.assertFalse((d / "results.json").exists())

    def test_routed_pins_mismatch_fails_the_pipeline(self):
        # the check output_stage omitted when it cloned first_stage: the
        # routed interface must carry exactly the declared pin set
        d = self._stage_dir()
        fake = self._fs_fake()
        fake.routed_pins = ["vinp", "vinn"]  # tail's label went missing
        with self.assertRaises(AssertionError):
            self._run(self._fs_kwargs(), fake, d)
        self.assertFalse((d / "results.json").exists())

    def test_untripped_negative_control_fails_the_pipeline(self):
        d = self._stage_dir()
        fake = self._fs_fake()
        fake.nc_env = fake.matching_lvs()  # the control reports a match
        with self.assertRaises(SystemExit):
            self._run(self._fs_kwargs(), fake, d)
        self.assertFalse((d / "results.json").exists())


class TestStageReferenceBytes(unittest.TestCase):
    """The hoisted pipeline must preserve each stage's reference SPICE bytes
    (#445): cut_ref's header (now with a len(instances)-based card count)
    and both stages' negative-control mutators re-derive the committed
    ref/ files byte-for-byte from the schematic."""

    def _stage_dir(self, name):
        return HERE.parent.parent / name

    def test_first_stage_reference_and_control_bytes(self):
        committed = (self._stage_dir("first_stage") / "ref" /
                     "first_stage.klt.spice").read_text()
        self.assertEqual(
            pilot.cut_ref(first_stage.INSTANCES, first_stage.CELL,
                          first_stage.SUBNET_PORTS, first_stage.REF_NOTE),
            committed)
        ctl_text, fields = first_stage.build_neg_control(CARDS, committed)
        self.assertEqual(
            (self._stage_dir("first_stage") / "ref" /
             "first_stage.negctl-w.klt.spice").read_text(), ctl_text)
        self.assertEqual(fields["altered_instance"], "XM1")

    def test_output_stage_reference_and_control_bytes(self):
        committed = (self._stage_dir("output_stage") / "ref" /
                     "output_stage.klt.spice").read_text()
        self.assertEqual(
            pilot.cut_ref(output_stage.INSTANCES, output_stage.CELL,
                          output_stage.SUBNET_PORTS, output_stage.REF_NOTE),
            committed)
        ctl_text, fields = output_stage.build_neg_control(CARDS, committed)
        self.assertEqual(
            (self._stage_dir("output_stage") / "ref" /
             "output_stage.negctl-c_width.klt.spice").read_text(), ctl_text)
        self.assertNotIn("altered_instance", fields)

    def test_cut_ref_counts_instances_that_are_not_five(self):
        text = pilot.cut_ref(("XM1",), "solo", "a b", ("note",))
        self.assertIn("the 1 instance cards", text)
        self.assertIn("the five instance cards",
                      pilot.cut_ref(("XM1", "XM2", "XM3", "XM4", "XM5"),
                                    "penta", "a b", ("note",)))


# --------------------------------- shared reference mutation (#559) ---

TWO_CAPS = (
    ".subckt t a b\n"
    "XCC a b cap C_WIDTH=16.8u c_length=16.8u m=1\n"
    "XCC2 a b cap c_width=16.8u c_length=16.8u m=1\n"
    ".ends\n")
STAGE_TOOLS = {"first_stage": first_stage, "output_stage": output_stage}


def replace_once(text, old, new):
    """`text` with its single `old` replaced by `new`: a scratch edit that
    must land exactly once, in the true cut and in the control's copy alike,
    or the copy is not the probe the test names."""
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


def committed_ref(name, suffix=""):
    """A stage's committed reference under ref/: its true cut, or with
    `suffix` '.negctl-w' / '.negctl-c_width' the negative control's copy."""
    return (HERE.parent.parent / name / "ref" /
            ("%s%s.klt.spice" % (name, suffix))).read_text()


def scratch_edits():
    """The issue's probes as (stage, control-copy suffix, probe, (old, new)):
    a scratch edit of a stage's true cut that lands exactly once there and
    once in the control's committed copy, so the control built from the
    scratch cut compares with the committed control under the same edit."""
    return (
        ("first_stage", ".negctl-w", "XM1's W moved onto a continuation line",
         ("XM1 n1 vinn tail vss nfet_03v3 L=1u W=",
          "XM1 n1 vinn tail vss nfet_03v3 L=1u\n+ W=")),
        ("first_stage", ".negctl-w", "XM1's key in lower case",
         ("XM1 n1 vinn tail vss nfet_03v3 L=1u W=",
          "XM1 n1 vinn tail vss nfet_03v3 L=1u w=")),
        ("output_stage", ".negctl-c_width", "XCC's key in upper case",
         ("cap_mim_2f0_m4m5_noshield c_width=",
          "cap_mim_2f0_m4m5_noshield C_WIDTH=")),
        ("output_stage", ".negctl-c_width", "XCC's c_width moved onto a continuation line",
         ("cap_mim_2f0_m4m5_noshield c_width=",
          "cap_mim_2f0_m4m5_noshield\n+ c_width=")),
        ("output_stage", ".negctl-c_width", "a second capacitor of the same width",
         ("XRZ vout nz vss ppolyf_u_1k",
          "XCC2 n2 nz cap_mim_2f0_m4m5_noshield c_width=16.8u c_length=16.8u m=1\n"
          "XRZ vout nz vss ppolyf_u_1k")),
    )


class TestReplaceCardParam(unittest.TestCase):
    """pilot.replace_card_param (issue #559): one implementation of 'this
    instance's parameter, and only that one, changes' for a reference cut by
    cut_ref, which both stage callbacks carried as a private copy each -- a
    first-line regex in first_stage, a global string replace in output_stage.
    The card is found by its first token plus its '+' continuation lines, and
    the parameter is a schematic_cards() token: whole key, any case, the
    expected value. TWO_CAPS is two capacitor cards of the same plate width,
    the first with its key in upper case: an instance's parameter is told
    apart by the card it sits on and matched in any case, never by the value
    alone."""

    def test_replaces_only_the_named_instances_parameter(self):
        self.assertEqual(
            pilot.replace_card_param(TWO_CAPS, "XCC", "c_width", "16.8u", "20u"),
            TWO_CAPS.replace("C_WIDTH=16.8u", "C_WIDTH=20u"))

    def test_finds_the_parameter_on_a_continuation_line(self):
        for cont in ("+ W=3.6u", "+W=3.6u"):
            with self.subTest(continuation=cont):
                card = ("XM1 n1 vinn tail vss nfet_03v3 L=1u nf=2\n"
                        "%s ad='int((nf+1)/2) * W/nf * 0.18u'\n"
                        "+ m=1\n" % cont)
                self.assertEqual(
                    pilot.replace_card_param(card, "XM1", "w", "3.6u", "7.2u"),
                    card.replace("W=3.6u", "W=7.2u"))

    def test_the_key_is_a_whole_token(self):
        """'w' is not the tail of 'c_width'."""
        with self.assertRaises(ValueError):
            pilot.replace_card_param(TWO_CAPS, "XCC2", "w", "16.8u", "20u")

    def test_finds_every_parameter_the_parser_reads(self):
        """Parser parity on the committed cards: every parameter
        schematic_cards() records for every instance of a stage's reference
        is exactly one token for the helper, and changing it changes what
        the parser reads for that instance and parameter, nothing else."""
        for name, mod in STAGE_TOOLS.items():
            parsed = pilot.schematic_cards(committed_ref(name))
            for inst in mod.INSTANCES:
                for param, value in sorted(parsed[inst][2].items()):
                    with self.subTest(stage=name, instance=inst, param=param):
                        after = pilot.schematic_cards(pilot.replace_card_param(
                            committed_ref(name), inst, param, value, "X"))
                        self.assertEqual(after[inst][2],
                                         dict(parsed[inst][2], **{param: "X"}))
                        self.assertEqual({k: v for k, v in after.items() if k != inst},
                                         {k: v for k, v in parsed.items() if k != inst})

    def test_absent_target_fails(self):
        for probe, instance, param, original in (
                ("no such card", "XRZ", "c_width", "16.8u"),
                ("no such value", "XCC", "c_length", "17u"),
                ("no such key", "XCC", "w", "16.8u")):
            with self.subTest(probe=probe), \
                    self.assertRaisesRegex(ValueError, "not found"):
                pilot.replace_card_param(TWO_CAPS, instance, param, original, "20u")

    def test_ambiguous_target_fails(self):
        for probe, ref in (("the card twice",
                            TWO_CAPS.replace(".ends", "XCC a b cap c_width=16.8u m=1\n.ends")),
                           ("the key twice",
                            TWO_CAPS.replace("C_WIDTH=16.8u",
                                             "C_WIDTH=16.8u c_width=16.8u"))):
            with self.subTest(probe=probe), \
                    self.assertRaisesRegex(ValueError, "ambiguous"):
                pilot.replace_card_param(ref, "XCC", "c_width", "16.8u", "20u")


class TestNegControlReferenceMutation(unittest.TestCase):
    """Both stage tools' build_neg_control hooks mutate the reference through
    pilot.replace_card_param and keep their own choice of wrong value, header
    wording and metadata (issue #559)."""

    def test_stage_callbacks_mutate_through_the_shared_helper(self):
        """Each production callback hands the true cut, its instance, its
        parameter and both values to the shared helper exactly once."""
        for name, mod, call in (
                ("first_stage", first_stage, ("XM1", "w", "3.6u", "7.2u")),
                ("output_stage", output_stage, ("XCC", "c_width", "16.8u", "20u"))):
            with self.subTest(stage=name):
                true_ref = pilot.cut_ref(mod.INSTANCES, mod.CELL,
                                         mod.SUBNET_PORTS, mod.REF_NOTE)
                with mock.patch.object(pilot, "replace_card_param",
                                       wraps=pilot.replace_card_param) as spy:
                    mod.build_neg_control(CARDS, true_ref)
                spy.assert_called_once_with(true_ref, *call)

    def test_callbacks_ignore_commented_widths(self):
        for mod, instance, key, original, wrong in (
                (first_stage, "XM1", "W", "3.6u", "7.2u"),
                (output_stage, "XCC", "c_width", "16.8u", "20u")):
            for marker in (" $", ";", "//"):
                with self.subTest(instance=instance, marker=marker):
                    card = f"{instance} a b model"
                    width = f"{key}={original}"
                    comment = f"{marker} {width} {key}=unused"
                    ref = card + comment + "\n"
                    with self.assertRaisesRegex(ValueError, "not found"):
                        mod.build_neg_control(CARDS, ref)
                    self.assertEqual(pilot.schematic_cards(ref)[instance],
                                     (["a", "b"], "model", {}))

                    # A comment on the first line ends before the active width.
                    ref += f"+ {width}{comment}\n"
                    control, _ = mod.build_neg_control(pilot.schematic_cards(ref), ref)
                    self.assertTrue(control.endswith(
                        f"{card}{comment}\n+ {key}={wrong}{comment}\n"))

    def test_callback_replaces_a_wrapped_quoted_value(self):
        for newline in ("\n", "\r\n"):
            with self.subTest(newline=newline):
                start = "XCC a b cap $ ignore the following quote '"
                prefix = start + newline + "+ C_WIDTH="
                wrapped = "'16.8u" + newline + "+* 1'"
                suffix = " expr='keep $ ; // inside quotes' $ keep this comment" + newline
                ref = prefix + wrapped + suffix
                cards = pilot.schematic_cards(ref)
                self.assertEqual(cards["XCC"][2]["c_width"], "'16.8u * 1'")
                self.assertEqual(cards["XCC"][2]["expr"], "'keep $ ; // inside quotes'")
                control, fields = output_stage.build_neg_control(cards, ref)
                self.assertEqual(fields["schematic_value"], "'16.8u * 1'")
                self.assertTrue(control.endswith(prefix + "20u" + suffix))

    def test_callbacks_mutate_scratch_copies_of_the_committed_references(self):
        """On each scratch copy of a stage's true cut, the control is the
        committed control with the same edit applied: the intended parameter
        changed in place -- on a continuation line, under a key in either
        case -- the equal value on another instance untouched, and every
        other byte the same."""
        for name, suffix, probe, (old, new) in scratch_edits():
            with self.subTest(stage=name, probe=probe):
                ctl_text, _ = STAGE_TOOLS[name].build_neg_control(
                    CARDS, replace_once(committed_ref(name), old, new))
                self.assertEqual(ctl_text,
                                 replace_once(committed_ref(name, suffix), old, new))


# ------------------------------------------ shared routing mechanics (#542) ---

def replay_routed_request(name, mod):
    """A stage tool's build_routed_request run offline on what the pipeline
    hands it, read from the stage's tracked evidence: the placed request, the
    placement response and the per-block generator reports. Returns (the
    emitted request, serialized exactly as the pipeline writes
    evidence/<cell>.compose.request.json; that committed file's text; the
    placed request after the call; its copy taken before)."""
    ev = HERE.parent.parent / name / "evidence"
    cell = mod.CELL
    placed_req = json.loads(
        (ev / ("%s.placed.request.json" % cell)).read_text())
    placed = json.loads((ev / ("%s.placed.json" % cell)).read_text())
    gen_reports = {b["id"]: json.loads(
                       (ev / b["generator_report"]).read_text())
                   for b in placed_req["blocks"]}
    before = copy.deepcopy(placed_req)
    routed = mod.build_routed_request(placed_req, placed, gen_reports)
    return (json.dumps(routed, indent=2),
            (ev / ("%s.compose.request.json" % cell)).read_text(),
            placed_req, before)


class TestRoutedRequestBytes(unittest.TestCase):
    """The compose-request mechanics shared through stage.py (issue #542)
    must keep both production routing callbacks byte-faithful: replayed on
    the tracked inputs, each emits its committed compose request exactly --
    key order, routed-net order and coordinates included -- and leaves the
    placed request it was given untouched. The committed waypoints happen to
    carry at most two decimals, so the waypoint precision each stage passes
    is pinned by TestSharedRoutingMechanics, not by these bytes."""

    def _assert_committed(self, name, mod):
        emitted, committed, placed_req, before = (
            replay_routed_request(name, mod))
        self.assertEqual(emitted, committed)
        self.assertEqual(placed_req, before)

    def test_first_stage_request_bytes(self):
        self._assert_committed("first_stage", first_stage)

    def test_output_stage_request_bytes(self):
        self._assert_committed("output_stage", output_stage)


class TestSharedRoutingMechanics(unittest.TestCase):
    """stage.py's compose-request mechanics (issue #542): one implementation
    of the port transform, the leg formatter and the request assembly that
    both stage callbacks carried as a private copy each."""

    def test_placed_ports_translate_by_the_block_offset(self):
        placed = {"blocks": [{"id": "a", "offset_um": {"x": 10.0, "y": 3.0}},
                             {"id": "b", "offset_um": {"x": -2.5, "y": 0.25}}]}
        reports = {"a": {"ports": [{"name": "U0_D",
                                    "x_um": 1.5, "y_um": 2.25}]},
                   "b": {"ports": [{"name": "U0_G",
                                    "x_um": 0.5, "y_um": 1.0},
                                   {"name": "U0_D",
                                    "x_um": 1.0, "y_um": 1.0}]}}
        self.assertEqual(stage.placed_ports(placed, reports),
                         {("a", "U0_D"): (11.5, 5.25),
                          ("b", "U0_G"): (-2.0, 1.25),
                          ("b", "U0_D"): (-1.5, 1.25)})

    def test_placed_ports_orient_about_the_origin_before_translating(self):
        reports = {"a": {"ports": [{"name": "P", "x_um": 1.0, "y_um": 2.0}]}}
        for orientation, want in (("none", (11.0, 22.0)), ("mirror_x", (9.0, 22.0)),
                                  ("mirror_y", (11.0, 18.0)), ("rotate_180", (9.0, 18.0))):
            with self.subTest(orientation=orientation):
                placed = {"blocks": [{"id": "a", "offset_um": {"x": 10.0, "y": 20.0},
                                      "orientation": orientation}]}
                self.assertEqual(stage.placed_ports(placed, reports), {("a", "P"): want})

    def test_format_leg_rounds_each_waypoint_to_the_given_precision(self):
        wps = [[1.12345649, 2.0], [3.0, 4.5678949]]
        for ndigits, want in ((6, [[1.123456, 2.0], [3.0, 4.567895]]),
                              (4, [[1.1235, 2.0], [3.0, 4.5679]])):
            with self.subTest(ndigits=ndigits):
                self.assertEqual(
                    stage.format_leg(("a", "U0_D"), ("b", "U0_G"), wps,
                                     ndigits=ndigits),
                    {"from_pin": {"block": "a", "port": "U0_D"},
                     "to_pin": {"block": "b", "port": "U0_G"},
                     "waypoints_um": want})

    def test_routed_request_orders_nets_and_copies_the_placed_request(self):
        placed_req = {"connectivity": [{"net": "b", "pins": [1]},
                                       {"net": "a", "pins": [2]}],
                      "options": {"cell_name": "t"}}
        before = copy.deepcopy(placed_req)
        planes = {"a": "metal3", "b": "metal2"}
        legs = {"a": ["L1"], "b": ["L0"]}
        routed = stage.routed_request(placed_req, planes, legs)
        self.assertEqual(json.dumps(routed), json.dumps({
            "connectivity": [{"net": "b", "pins": [1], "layer_role": "metal2",
                              "legs": ["L0"]},
                             {"net": "a", "pins": [2], "layer_role": "metal3",
                              "legs": ["L1"]}],
            "options": {"cell_name": "t"},
            "routing": {"layer_role": "metal2", "width_um": 0.28}}))
        routed["options"]["cell_name"] = "x"
        routed["connectivity"][0]["legs"].append("L9")
        routed["connectivity"][1]["pins"].append(3)
        self.assertEqual(placed_req, before)
        reordered = stage.routed_request(placed_req, planes, legs,
                                         nets=("a", "b"))
        self.assertEqual([c["net"] for c in reordered["connectivity"]],
                         ["a", "b"])
        self.assertEqual(reordered["options"], {"cell_name": "t"})

    def test_stage_callbacks_route_through_the_shared_mechanics(self):
        """Both production callbacks take their ports, their legs and their
        request from stage.py -- each leg at the stage's own waypoint
        precision -- not from a private copy of the transform or the format."""
        for name, mod, ndigits in (("first_stage", first_stage, 6),
                                   ("output_stage", output_stage, 4)):
            with self.subTest(stage=name), contextlib.ExitStack() as stack:
                spies = {n: stack.enter_context(
                    mock.patch.object(stage, n, wraps=getattr(stage, n)))
                    for n in ("placed_ports", "format_leg", "routed_request")}
                emitted, _, _, _ = replay_routed_request(name, mod)
            conn = json.loads(emitted)["connectivity"]
            self.assertEqual(spies["format_leg"].call_count,
                             sum(len(c["legs"]) for c in conn))
            self.assertEqual({c.kwargs["ndigits"]
                              for c in spies["format_leg"].call_args_list},
                             {ndigits})
            for n in ("placed_ports", "routed_request"):
                self.assertEqual(spies[n].call_count, 1)


# ------------------------------------------ shared generator params (#519) ---

PILOT_RESULTS = json.loads(RESULTS.read_text())
CELLS = {c["cell"]: c
         for c in json.loads((HERE.parent / "cells.json").read_text())["cells"]}
FIRST_STAGE_RESULTS = json.loads(
    (HERE.parent.parent / "first_stage" / "results.json").read_text())
OUTPUT_STAGE_RESULTS = json.loads(
    (HERE.parent.parent / "output_stage" / "results.json").read_text())
GENERATOR_OF = {"mos": "mos_array", "mim": "cap_array", "res": "res_array"}
BUILDER_NAMES = ("mos_array_params", "cap_array_params", "res_array_params")


def serialized(params):
    """The params exactly as a producer hands them to `klt gen --params` and
    to results.json (json.dumps keeps insertion order, so key order is
    compared too, not only values)."""
    return json.dumps(params)


def non_square_cards():
    """CARDS with XCC's c_length edited: the non-square schematic card."""
    cards = {k: (v[0], v[1], dict(v[2])) for k, v in CARDS.items()}
    cards["XCC"][2]["c_length"] = "20u"
    return cards


def first_stage_min_pitch():
    """A min_col_pitch stub returning the minimum each committed diff_pair
    group recorded (the real probe needs klt; the floor follows L, so both
    groups share one)."""
    mins = {g["params"]["flavor"]: g["pitch"]["min_col_pitch_um"]
            for g in FIRST_STAGE_RESULTS["groups"] if "pitch" in g}
    return mock.patch.object(first_stage, "min_col_pitch",
                             side_effect=lambda params: mins[params["flavor"]])


def builder_spies(stack, names=BUILDER_NAMES):
    """Every named shared helper of the pilot module wrapped, so a test can
    see which producer called it with what."""
    return {n: stack.enter_context(mock.patch.object(pilot, n, wraps=getattr(pilot, n)))
            for n in names}


class TestSharedGeneratorParams(unittest.TestCase):
    """The three pure schematic-to-generator builders (issue #519): one
    mos_array / cap_array / res_array mapping, called by the pilot and by the
    stage tools. They must reproduce the committed results records byte for
    byte -- values and JSON key order -- so a regeneration reproduces its
    evidence, and every producer must route through them, not a private
    copy of the mapping."""

    def test_mos_builder_reproduces_the_committed_mos_cells(self):
        for cell in PILOT_RESULTS["cells"]:
            if cell["kind"] != "mos":
                continue
            spec = CELLS[cell["cell"]]
            with self.subTest(cell=cell["cell"]):
                self.assertEqual(serialized(pilot.mos_array_params(
                    CARDS[spec["schematic_instances"][0]][2], spec["flavor"])),
                    serialized(cell["gen_params"]))

    def test_cap_builder_reproduces_the_committed_mim_cell(self):
        cell = next(c for c in PILOT_RESULTS["cells"] if c["kind"] == "mim")
        self.assertEqual(serialized(pilot.cap_array_params(CARDS["XCC"][2])),
                         serialized(cell["gen_params"]))

    def test_res_builder_reproduces_the_committed_res_cell(self):
        cell = next(c for c in PILOT_RESULTS["cells"] if c["kind"] == "res")
        _, model, prm = CARDS["XRZ"]
        self.assertEqual(serialized(pilot.res_array_params(prm, model)),
                         serialized(cell["gen_params"]))

    def test_cap_builder_rejects_a_non_square_plate(self):
        with self.assertRaises(AssertionError) as cm:
            pilot.cap_array_params(non_square_cards()["XCC"][2])
        self.assertEqual(str(cm.exception), "cap_array generates square plates")

    def test_first_stage_groups_reproduce_the_committed_params(self):
        with first_stage_min_pitch():
            groups = first_stage.build_groups(CARDS)
        self.assertEqual([serialized(g["params"]) for g in groups],
                         [serialized(g["params"])
                          for g in FIRST_STAGE_RESULTS["groups"]])

    def test_output_stage_blocks_reproduce_the_committed_params(self):
        blocks = output_stage.build_blocks(CARDS)
        self.assertEqual([serialized(b["params"]) for b in blocks],
                         [serialized(b["params"])
                          for b in OUTPUT_STAGE_RESULTS["blocks"]])

    def test_output_stage_rejects_a_non_square_plate(self):
        with self.assertRaises(AssertionError) as cm:
            output_stage.build_blocks(non_square_cards())
        self.assertEqual(str(cm.exception), "cap_array generates square plates")

    def test_stage_builders_route_through_the_shared_builders(self):
        """Both stage tools call the pilot's builders with the schematic card
        -- the MOS builder for every mos_array block, the first-stage tail
        included -- and the diff_pair keeps its own parameter shape."""
        with contextlib.ExitStack() as stack:
            spies = builder_spies(stack)
            stack.enter_context(first_stage_min_pitch())
            groups = first_stage.build_groups(CARDS)
            blocks = output_stage.build_blocks(CARDS)
        self.assertEqual([(g["id"], g["generator"]) for g in groups],
                         [("in", "diff_pair"), ("load", "diff_pair"),
                          ("tail", "mos_array")])
        self.assertEqual([(b["id"], b["generator"]) for b in blocks],
                         [("m6", "mos_array"), ("mb1", "mos_array"),
                          ("m7", "mos_array"), ("cc", "cap_array"),
                          ("rz", "res_array")])
        self.assertEqual(spies["mos_array_params"].call_args_list, [
            mock.call(CARDS["XM5"][2], "nfet"),  # the first-stage tail
            mock.call(CARDS["XM6"][2], "pfet"),
            mock.call(CARDS["XMB1"][2], "nfet"),
            mock.call(CARDS["XM7"][2], "nfet")])
        self.assertEqual(spies["cap_array_params"].call_args_list,
                         [mock.call(CARDS["XCC"][2])])
        self.assertEqual(spies["res_array_params"].call_args_list,
                         [mock.call(CARDS["XRZ"][2], "ppolyf_u_1k")])

    def test_pilot_generates_every_cell_through_the_shared_builders(self):
        """main() hands klt the builders' output verbatim: one gen per cell,
        its --params text equal to the committed gen_params."""
        _, gens, spies = run_pilot_main(self)
        cells = PILOT_RESULTS["cells"]
        self.assertEqual([(c, g) for c, g, _ in gens],
                         [(c["cell"], GENERATOR_OF[c["kind"]]) for c in cells])
        self.assertEqual([p for _, _, p in gens],
                         [serialized(c["gen_params"]) for c in cells])
        mos = [c for c in cells if c["kind"] == "mos"]
        self.assertEqual(spies["mos_array_params"].call_args_list, [
            mock.call(CARDS[c["schematic_instances"][0]][2], CELLS[c["cell"]]["flavor"])
            for c in mos])
        self.assertEqual(spies["cap_array_params"].call_args_list,
                         [mock.call(CARDS["XCC"][2])])
        self.assertEqual(spies["res_array_params"].call_args_list,
                         [mock.call(CARDS["XRZ"][2], "ppolyf_u_1k")])


def run_pilot_main(case, names=BUILDER_NAMES):
    """pilot.main() offline in a scratch PILOT dir holding a copy of
    cells.json (main() wipes gds/ ref/ extracted/ evidence/ before it
    generates): klt and add_labels stubbed, every helper named in
    `names` wrapped. klt is stubbed rather than klt_json so the shared control
    runner's own lvs call is covered as well. Returns (the scratch dir,
    (cell, generator, --params) per `klt gen` call in cells.json order, the
    spies). main() ends at its gate with SystemExit -- the controls cannot
    trip on stub envelopes -- after every cell generated and every LVS
    request written."""
    gens = []

    def fake_klt(args, cwd, out_path=None, ok_rc=(0,)):
        if args[0] == "gen":
            gens.append((args[args.index("--cell-name") + 1], args[1],
                         args[args.index("--params") + 1]))
            with open(os.path.join(cwd, args[args.index("-o") + 1]), "wb") as f:
                f.write(b"x")
            return {"bbox_um": {"x0": 0.0, "y0": 0.0, "x1": 1.0, "y1": 1.0},
                    "ports": [], "provenance": {}}, 0
        return {"status": "mismatch", "error_count": 1,
                "category_error_counts": {"device.property": 1},
                "environment": {}}, 3

    tmp = tempfile.mkdtemp(prefix="pilot-main-")
    case.addCleanup(shutil.rmtree, tmp, True)
    shutil.copy(HERE.parent / "cells.json", tmp)
    with contextlib.ExitStack() as stack:
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(mock.patch.object(pilot, "PILOT", tmp))
        stack.enter_context(mock.patch.object(pilot, "KLAYOUT_PIN", None))
        stack.enter_context(mock.patch.object(pilot, "klt", fake_klt))
        stack.enter_context(mock.patch.object(pilot, "add_labels", lambda *a, **k: 0))
        spies = builder_spies(stack, names)
        with case.assertRaises(SystemExit):
            pilot.main()
    return tmp, gens, spies


# ------------------------------------------------- shared LVS request (#565) ---

class TestLvsRequest(unittest.TestCase):
    """pilot.lvs_request (issue #565): the one serialization of the KLayout
    LVS request -- the schema and engine, the '../' relative layout and
    reference paths, the subckt-call reference form -- that the pilot and
    the shared stage runner both call, where each spelled the shape out
    itself. Deck options and declared pins are written into the layout entry
    only when the caller passes them, after the top and in that order; the
    comparison options are the caller's, passed through as given."""

    def test_without_deck_options_or_pins(self):
        req = pilot.lvs_request("c", "gds/c.gds", "ref/c.klt.spice",
                                {"combine_devices": True})
        self.assertEqual(json.dumps(req), json.dumps({
            "schema": "klt.lvs.request/1", "engine": "klayout",
            "layout": {"file": "../gds/c.gds", "deck": "gf180mcu", "top": "c"},
            "reference": {"netlist": "../ref/c.klt.spice", "top": "c",
                          "form": "subckt-call"},
            "options": {"combine_devices": True}}))

    def test_deck_options_and_declared_pins_follow_the_top(self):
        req = pilot.lvs_request("c", "gds/c.gds", "ref/c.klt.spice", {},
                                deck_options={"poly_res": "1k"},
                                declared_pins=["a", "b"])
        self.assertEqual(json.dumps(req["layout"]),
                         '{"file": "../gds/c.gds", "deck": "gf180mcu", "top": "c", '
                         '"deck_options": {"poly_res": "1k"}, '
                         '"declared_pins": ["a", "b"]}')

    def test_copies_the_callers_containers(self):
        deck_options, pins = {"poly_res": "1k"}, ["a"]
        req = pilot.lvs_request("c", "gds/c.gds", "ref/c.klt.spice", {},
                                deck_options=deck_options, declared_pins=pins)
        deck_options["poly_res"] = "2k"
        pins.append("b")
        self.assertEqual(json.dumps(req["layout"]),
                         '{"file": "../gds/c.gds", "deck": "gf180mcu", "top": "c", '
                         '"deck_options": {"poly_res": "1k"}, "declared_pins": ["a"]}')


class TestRunNegControl(unittest.TestCase):
    """pilot.run_neg_control (issue #569): the one way a layout tool writes
    and runs an LVS negative control. It writes the caller's reference text,
    derives the control request from the positive request by changing only
    the reference netlist -- the layout, the deck options, the declared pins
    and the comparison options are the positive request's own, never spelled
    out a second time -- and invokes `klt lvs` with the positive run's
    accepted exit codes. The positive request itself stays intact."""

    def test_control_is_written_and_run_from_the_positive_request(self):
        pos = pilot.lvs_request(
            "c", "gds/c.gds", "ref/c.klt.spice",
            {"combine_devices": True, "compare_parameters": {"m": ["W"]}},
            deck_options={"poly_res": "1k"}, declared_pins=["a", "b"])
        calls = []

        def fake_klt(args, cwd, out_path=None, ok_rc=(0,)):
            calls.append((args, cwd, out_path, ok_rc))
            return {"status": "mismatch"}, 3

        # the producers create ref/ and evidence/ before their first request
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(pilot, "klt", fake_klt):
            os.mkdir(os.path.join(d, "ref"))
            os.mkdir(os.path.join(d, "evidence"))
            out = pilot.run_neg_control("c", "w", "* control reference\n", pos, d)
            with open(os.path.join(d, "ref/c.negctl-w.klt.spice")) as f:
                self.assertEqual(f.read(), "* control reference\n")
            with open(os.path.join(d, "evidence/c.negctl-w.lvs.klt.request.json")) as f:
                written = f.read()
        self.assertEqual(out[:2], ({"status": "mismatch"}, 3))
        self.assertEqual(out[2:], ("ref/c.negctl-w.klt.spice",
                                   "evidence/c.negctl-w.lvs.klt.request.json",
                                   "evidence/c.negctl-w.lvs.klt.json"))
        ctl_req = json.loads(written)
        self.assertEqual(ctl_req, dict(
            pos, reference=dict(pos["reference"], netlist="../ref/c.negctl-w.klt.spice")))
        self.assertEqual(written, json.dumps(ctl_req, indent=2))  # as the committed requests
        self.assertEqual(pos["reference"]["netlist"], "../ref/c.klt.spice")
        self.assertEqual(calls, [(["lvs", "evidence/c.negctl-w.lvs.klt.request.json"], d,
                                  "evidence/c.negctl-w.lvs.klt.json", (0, 3))])


#: the module attribute each stage tool's main() names its stage directory by
STAGE_DIR_ATTR = {"first_stage": "FIRST", "output_stage": "STAGE"}


class ReplayKlt:
    """pilot.klt stand-in for a production stage main() run offline: each
    verb answers with the envelope klt committed for that very call (the
    pipeline names every evidence file it writes) and leaves the files the
    pipeline reads back: the per-block GDS, the routed GDS (the committed
    bytes, so the sha256 bindings hold against the committed DRC, extract
    and LVS envelopes) and the extracted netlist. The LVS requests are the
    one evidence the pipeline composes itself, so they are what the replay
    reproduces rather than replays. A call that names no evidence file is
    preflight_engine's scratch probe."""

    def __init__(self, name, cell):
        self.stage = HERE.parent.parent / name
        self.cell = cell

    def __call__(self, args, cwd, out_path=None, ok_rc=(0,)):
        verb = args[0]
        if out_path is None:
            with open(args[args.index("-o") + 1], "wb") as f:
                f.write(DUMMY_GDS)
            return {"provenance": {}}, 0
        envelope = json.loads((self.stage / out_path).read_text())
        if verb == "gen":
            with open(os.path.join(cwd, args[args.index("-o") + 1]), "wb") as f:
                f.write(DUMMY_GDS)
            return envelope, 0
        if verb == "gen-compose":
            if ".placed." in out_path:
                return envelope, 3
            with open(os.path.join(cwd, "gds/%s.gds" % self.cell), "wb") as f:
                f.write((self.stage / "gds" / ("%s.gds" % self.cell)).read_bytes())
            return envelope, 0
        if verb == "extract":
            with open(os.path.join(cwd, args[args.index("-o") + 1]), "wb") as f:
                f.write((self.stage / args[args.index("-o") + 1]).read_bytes())
            return envelope, 0
        assert verb in ("deck", "drc", "lvs"), args
        return envelope, 3 if verb == "lvs" and "negctl" in out_path else 0


def replay_stage_main(case, name, mod, wrapped=()):
    """A stage tool's main() -- the shared pipeline with its production
    hooks and constants -- run offline in a scratch stage directory on
    ReplayKlt's committed envelopes (first_stage's pitch probe answered
    from its committed report). Returns (the scratch directory, the spies
    on the wrapped pilot helpers)."""
    d = Path(tempfile.mkdtemp(prefix="stage-main-"))
    case.addCleanup(shutil.rmtree, d, True)
    with contextlib.ExitStack() as stack:
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        stack.enter_context(mock.patch.object(mod, STAGE_DIR_ATTR[name], str(d)))
        stack.enter_context(mock.patch.object(pilot, "klt", ReplayKlt(name, mod.CELL)))
        stack.enter_context(mock.patch.object(pilot, "measure_bbox_um",
                                              return_value=dict(FAKE_BBOX)))
        stack.enter_context(mock.patch.object(pilot, "KLAYOUT_PIN", None))
        if name == "first_stage":
            stack.enter_context(first_stage_min_pitch())
        spies = builder_spies(stack, wrapped)
        mod.main()
    return d, spies


class TestLvsRequestBytes(unittest.TestCase):
    """The LVS request builder shared through pilot.lvs_request (issue #565)
    must keep every producer byte-faithful. Each production entry point run
    offline in a scratch directory writes exactly its committed LVS request
    files -- schema, layout path, deck options, declared pins, reference
    path and comparison options, key order and indentation included: the
    pilot's seven positives and three controls, and the positive and the
    control request of each routed stage. Every control request is its
    positive's with only the reference netlist changed: the same GDS,
    compared against the perturbed reference."""

    def _assert_reproduced(self, scratch, committed, count):
        files = sorted(p.name
                       for p in (committed / "evidence").glob("*.lvs.klt.request.json"))
        self.assertEqual(len(files), count)
        self.assertEqual(sorted(p.name
                                for p in (scratch / "evidence").glob("*.lvs.klt.request.json")),
                         files)
        for name in files:
            with self.subTest(request=name):
                self.assertEqual((scratch / "evidence" / name).read_bytes(),
                                 (committed / "evidence" / name).read_bytes())
        for control in (scratch / "evidence").glob("*.negctl-*.lvs.klt.request.json"):
            cell, _, rest = control.name.partition(".negctl-")
            with self.subTest(control=control.name):
                ctl_req = json.loads(control.read_text())
                pos_req = json.loads(
                    control.with_name("%s.lvs.klt.request.json" % cell).read_text())
                self.assertEqual(ctl_req, dict(
                    pos_req, reference=dict(
                        pos_req["reference"],
                        netlist="../ref/%s.negctl-%s.klt.spice" % (cell, rest.split(".", 1)[0]))))

    def test_pilot_requests(self):
        scratch, _, _ = run_pilot_main(self, names=())
        self._assert_reproduced(Path(scratch), HERE.parent, 10)

    def test_first_stage_requests(self):
        scratch, _ = replay_stage_main(self, "first_stage", first_stage)
        self._assert_reproduced(scratch, HERE.parent.parent / "first_stage", 2)

    def test_output_stage_requests(self):
        scratch, _ = replay_stage_main(self, "output_stage", output_stage)
        self._assert_reproduced(scratch, HERE.parent.parent / "output_stage", 2)


class TestLvsRequestProducers(unittest.TestCase):
    """Every producer takes its positive request from pilot.lvs_request, not
    from a private copy of the request shape: the pilot's main() once per
    cell, with the poly resistor deck option and no declared pins; the shared
    stage runner once per run, with the stage's declared pins and the deck
    options it extracted with, if any. The comparison options stay with the
    caller. No producer builds its control a second time (issue #569): each
    hands pilot.run_neg_control its own positive request -- the very dict it
    wrote as the positive request file -- and its reference text, and the
    control derives from that request."""

    def test_pilot_main_builds_each_positive_request_through_the_builder(self):
        """One lvs_request call per cell and no second one for a control: the
        three controls derive from their positive requests instead."""
        _, _, spies = run_pilot_main(self, names=("lvs_request",))
        deck = {"poly_res": "1k"}
        want = []
        for cell in (c["cell"] for c in PILOT_RESULTS["cells"]):
            gds = "gds/%s.gds" % cell
            want.append(mock.call(cell, gds, "ref/%s.klt.spice" % cell, mock.ANY,
                                  deck_options=deck))
        self.assertEqual(spies["lvs_request"].call_args_list, want)

    def test_pilot_main_runs_each_control_from_its_positive_request(self):
        """Each control goes through the shared runner in cells.json order,
        with the pilot's own reference text and the cell's positive request
        as main() wrote it; every NEG_CONTROLS cell gets one."""
        scratch, _, spies = run_pilot_main(self, names=("run_neg_control",))
        want = []
        for rec in PILOT_RESULTS["cells"]:
            nc = pilot.NEG_CONTROLS.get(rec["cell"])
            if not nc:
                continue
            spec = CELLS[rec["cell"]]
            _nodes, model, prm = CARDS[spec["schematic_instances"][0]]
            positive = Path(scratch, "evidence", "%s.lvs.klt.request.json" % rec["cell"])
            want.append(mock.call(
                rec["cell"], nc["param"],
                pilot.negctl_ref_text(rec["cell"], spec["kind"], model, prm,
                                      nc["param"], nc["wrong"]),
                json.loads(positive.read_text()), scratch))
        self.assertEqual(spies["run_neg_control"].call_args_list, want)

    def test_stage_runner_builds_its_request_through_the_builder(self):
        for name, mod, deck in (("first_stage", first_stage, None),
                                ("output_stage", output_stage, {"poly_res": "1k"})):
            with self.subTest(stage=name):
                _, spies = replay_stage_main(self, name, mod, ("lvs_request",))
                cell = mod.CELL
                self.assertEqual(spies["lvs_request"].call_args_list, [mock.call(
                    cell, "gds/%s.gds" % cell, "ref/%s.klt.spice" % cell,
                    {"combine_devices": True, "compare_parameters": mod.COMPARE_PARAMETERS},
                    deck_options=deck, declared_pins=mod.SUBNET_PORTS.split())])

    def test_stage_runner_runs_its_control_from_its_positive_request(self):
        """The runner's one control goes through the shared helper with the
        stage hook's reference text and the positive request the pipeline
        wrote -- so its declared pins and deck options come from that
        request, not from a second build."""
        for name, mod in (("first_stage", first_stage), ("output_stage", output_stage)):
            with self.subTest(stage=name):
                scratch, spies = replay_stage_main(
                    self, name, mod, ("lvs_request", "run_neg_control"))
                cell, param = mod.CELL, mod.NEG_CONTROL["param"]
                self.assertEqual(spies["lvs_request"].call_count, 1)
                positive = scratch / "evidence" / ("%s.lvs.klt.request.json" % cell)
                self.assertEqual(spies["run_neg_control"].call_args_list, [mock.call(
                    cell, param, committed_ref(name, ".negctl-%s" % param),
                    json.loads(positive.read_text()), str(scratch))])


if __name__ == "__main__":
    unittest.main()
