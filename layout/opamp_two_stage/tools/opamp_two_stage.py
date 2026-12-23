#!/usr/bin/env python3
"""Regenerate the full op-amp core layout and re-run DRC / extract / LVS / ERC.

Do not call directly -- use layout/opamp_two_stage/regen.sh, which pins the
tool environment and checks the tool/PDK identities before this script is
allowed to run.

What this builds (issue #241): all ten devices of
design/netlist/opamp_two_stage.spice in one routed, labelled cell. The seven
steps of layout/pilot/tools/stage.py run first:

  1. the block parameters come from the two sub-block tools' own builders
     (first_stage.build_groups, output_stage.build_blocks), so a size, split
     or pitch is derived from the schematic in one place
  2. the reference netlist is the ten instance cards, cut verbatim, with the
     netlist's own port list
  3./4. `klt gen-compose` places the eight blocks on an explicit
     two-dimensional floorplan and routes the ten nets with explicit legs
  5./6./7. curated-deck DRC, extraction, LVS and an LVS negative control

and then, on the same GDS (check_core below):

  a. the MIM plate orientation is asserted from the extracted netlist: LVS
     reports `match` with the plates either way round, so it cannot check it
     (spec/decision-records/0011-metal-stack-and-mim-orientation.md)
  b. `klt erc` with a supply spec that declares vdd, vss, the n-well tie and
     the substrate tie, and two controls that must fail: the n-well tie on
     the wrong supply (erc.missing_tie) and a cut vss rail
     (erc.unlabelled_conductor)
  c. the PDK's own DRC deck (recorded beside the curated deck, which stays the
     pass/fail gate): any rule outside PDK_DRC_EXPECTED stops the run
  d. the PDK's own LVS deck as a second engine

Everything is written under layout/opamp_two_stage/.
"""
import json
import os
import re
import shutil
import sys
import tempfile

CORE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.abspath(os.path.join(CORE, "..", ".."))
for _tools in ("pilot", "first_stage", "output_stage"):
    sys.path.insert(0, os.path.join(REPO, "layout", _tools, "tools"))
import pilot  # noqa: E402
import stage  # noqa: E402  (the shared stage pipeline, issue #445)
import first_stage  # noqa: E402  (the in / load / tail group builder)
import output_stage  # noqa: E402  (the m6 / mb1 / m7 / cc / rz block builder)

CELL = "opamp_two_stage"

#: every instance card of the schematic, in its order
INSTANCES = ("XMB1", "XM5", "XM1", "XM2", "XM3", "XM4", "XM6", "XM7", "XCC", "XRZ")
#: the block's interface: the schematic's own port list and order
SUBNET_PORTS = "vdd vss vinp vinn vout ibias"

#: the sub-block builders' ids -> the ids used here
BLOCK_IDS = {"tail": "m5"}

#: gen-compose orientation per block. The PMOS blocks are flipped so that
#: their sources face the vdd rail and their gates and drains face the
#: channel; the MIM is rotated so that its bottom-plate port faces east (the
#: resistor's nz end) and its top-plate port faces south (the channel).
#: XMB1, XM5 and XM7 carry no entry: all three are drawn the same way round.
ORIENTATION = {"load": "mirror_y", "m6": "mirror_y", "cc": "rotate_180"}

#: lower-left corner of each block's bounding box (um). NMOS row at the
#: bottom, PMOS row at the top, the passives to the east.
TARGET_BBOX_UM = {
    "in": (0.0, 0.0),
    "m5": (9.0, 0.0),        # the bias mirror: XM5, XMB1, XM7 side by side,
    "mb1": (18.6, 0.0),      # the diode XMB1 in the middle, equal 1.56 um
    "m7": (28.2, 0.0),       # gaps between the three guard rings
    "load": (0.0, 11.0),     # above the input pair, on the same columns
    "m6": (21.24, 14.48),    # east edge on XM7's
    "cc": (68.52, 4.4),
    "rz": (64.4, 0.0),
}
PLACEMENT = {"strategy": "explicit", "order": list(TARGET_BBOX_UM),
             "target_bbox_um": {b: {"x": x, "y": y} for b, (x, y) in TARGET_BBOX_UM.items()}}

#: the ten nets and the block ports their terminals land on
NET_PINS = {
    "vdd": (("load", "M1_1_S"), ("load", "M1_2_S"), ("load", "M2_1_S"), ("load", "M2_2_S"),
            ("load", "TAP_S"), ("m6", "U0_S"), ("m6", "TAP_S")),
    "vss": (("in", "TAP_S"), ("m5", "U0_S"), ("m5", "TAP_S"), ("mb1", "U0_S"),
            ("mb1", "TAP_S"), ("m7", "U0_S"), ("m7", "TAP_S")),
    "vinp": (("in", "Q2_1_G"), ("in", "Q2_2_G")),
    "vinn": (("in", "Q1_1_G"), ("in", "Q1_2_G")),
    "tail": (("in", "Q1_1_S"), ("in", "Q2_1_S"), ("in", "Q2_2_S"), ("in", "Q1_2_S"),
             ("m5", "U0_D")),
    "n1": (("in", "Q1_1_D"), ("in", "Q1_2_D"), ("load", "M1_1_D"), ("load", "M1_2_D"),
           ("load", "M1_1_G"), ("load", "M1_2_G"), ("load", "M2_1_G"), ("load", "M2_2_G")),
    "n2": (("in", "Q2_1_D"), ("in", "Q2_2_D"), ("load", "M2_1_D"), ("load", "M2_2_D"),
           ("m6", "U0_G"), ("cc", "C0_TOP")),
    "nz": (("rz", "R0_B"), ("cc", "C0_BOT")),
    "vout": (("m6", "U0_D"), ("m7", "U0_D"), ("rz", "R0_A")),
    "ibias": (("m5", "U0_G"), ("mb1", "U0_G"), ("mb1", "U0_D"), ("m7", "U0_G")),
}

#: one routed terminal per interface net; gen-compose writes the label on the
#: net's route
PINS = (
    {"net": "vdd", "block": "load", "port": "TAP_S"},
    {"net": "vss", "block": "in", "port": "TAP_S"},
    {"net": "vinp", "block": "in", "port": "Q2_1_G"},
    {"net": "vinn", "block": "in", "port": "Q1_1_G"},
    {"net": "vout", "block": "m6", "port": "U0_D"},
    {"net": "ibias", "block": "mb1", "port": "U0_G"},
)

#: the plane each net starts on (gf180mcuD 5LM: metal2=36 metal3=42 metal4=46
#: top_metal=81). n1 and n2 change plane mid-leg, see build_routed_request.
NET_PLANE = {
    "vdd": "metal2", "vss": "metal2", "tail": "metal2", "ibias": "metal2",
    "vinn": "metal3", "vinp": "metal4", "vout": "metal3",
    "n1": "metal3", "n2": "metal3", "nz": "metal4",
}

#: route widths (um) above the 0.28 um default. The rails and the output
#: carry the output-stage current. n2's metal5 run needs 0.44 for the PDK
#: deck's MT.1; the curated deck grades that layer at 0.28.
RAIL_WIDTH_UM = 1.0
SUPPLY_WIDTH_UM = 0.42
TOP_METAL_WIDTH_UM = 0.44
NET_WIDTH_UM = {"vout": 0.6}

#: provenance note cut_ref writes into the reference netlist header
REF_NOTE = ("issue #241; every device card of the schematic, with its own port list;",
            "ad/as/pd/ps and nrd/nrs are carried verbatim.")

COMPARE_PARAMETERS = output_stage.COMPARE_PARAMETERS
EXTRA_DEVICE_COUNTS = output_stage.EXTRA_DEVICE_COUNTS
DECK_OPTIONS = output_stage.DECK_OPTIONS

#: LVS negative control: XM5's width in the reference only. The sub-blocks'
#: controls cover an input device and the MIM; this one covers the bias
#: mirror, whose W ratio is what the grouped placement is for.
NEG_CONTROL = {"instance": "XM5", "param": "w", "wrong": "12u"}


def build_blocks(cards):
    """The two sub-block tools' own blocks, with this floorplan's ids and
    orientations. Every parameter is theirs, derived from the cards."""
    blocks = []
    for b in first_stage.build_groups(cards) + output_stage.build_blocks(cards):
        bid = BLOCK_IDS.get(b["id"], b["id"])
        b = dict(b, id=bid)
        if bid in ORIENTATION:
            b["orientation"] = ORIENTATION[bid]
        blocks.append(b)
    placed = [i for b in blocks for i in b["instances"]]
    assert sorted(placed) == sorted(INSTANCES), placed
    return sorted(blocks, key=lambda b: PLACEMENT["order"].index(b["id"]))


def build_routed_request(placed_req, placed, gen_reports):
    """Add the explicit-leg routing plan to the placed request.

    Planes: metal2 carries the rails, the sources and the bias lines; metal3
    and metal4 carry the signals that cross them; metal5 only n2's run to the
    MIM top plate. Every coordinate derives from the placed ports and boxes;
    the constants are clearances against the deck's 0.28 um spacing and the
    router's 0.42 um via pads. A port's approach stub is one route width
    long, so a lane beside a port sits at the stub's end (S), not on the pin.
    """
    ports = stage.placed_ports(placed, gen_reports)
    box = {b["id"]: b["bbox_um"] for b in placed["blocks"]}
    S = 0.28

    def X(b, p):
        return ports[(b, p)][0]

    def Y(b, p):
        return ports[(b, p)][1]

    def leg(a, b, wps, width=None, plane=None):
        out = stage.format_leg(a, b, [w[:2] for w in wps], ndigits=4)
        for got, w in zip(out["waypoints_um"], wps):
            got.extend(w[2:])           # a third element names the plane from there on
        if width is not None:
            out["width_um"] = width
        if plane is not None:
            out["layer_role"] = plane
        return out

    y_vss = box["in"]["y0"] - 0.7       # the two supply rails, outside the rows
    y_vdd = box["load"]["y1"] + 0.7

    # --- first stage: the pair and the load share their column pitch ----------
    xl_s, xr_s = X("in", "Q1_1_S") - S, X("in", "Q2_1_S") - S      # source lanes
    xr_vdd = X("load", "TAP_S") + 0.33  # vdd's right lane overlaps the tap's via pad:
    # on the stub end it would leave a 0.03 um same-net notch beside it
    xl_d, xr_d = X("in", "Q2_2_D") + S, X("in", "Q1_2_D") + S      # inner drain lanes
    x_n1 = box["in"]["x0"] + 0.3        # n1's outer lane, west of both blocks' columns
    x_n2 = xr_d + 0.7                   # n2's outer lane, east of them
    y_mid = Y("in", "Q1_1_G") + 0.76    # between the pair's two device rows
    y_n2 = (box["in"]["y1"] + box["load"]["y0"]) / 2     # n2's crossing, between the blocks
    y_glo = Y("load", "M2_2_G") - S     # the load's lower and upper gate rows
    y_ghi = Y("load", "M1_1_G") - S
    x_tail = (box["in"]["x1"] + box["m5"]["x0"]) / 2

    # --- bias and output stage --------------------------------------------------
    y_bias = Y("mb1", "U0_G") + 0.75    # above the NMOS gates
    x_out = box["m7"]["x1"] + 1.0       # vout, between the MOS rows and the passives
    x_top = x_out + 2.6                 # n2 climbs to metal5 here
    y_top = box["cc"]["y0"] - 0.9       # metal5 lane below the MIM's south edge
    x_nz = box["cc"]["x1"] + 1.4        # nz, 1.26 um clear of the MIM's bottom plate
    # (the PDK deck's MIMTM.1 wants 1.2 um there even on the plate's own net)

    legs = {
        "vdd": [
            leg(("load", "TAP_S"), ("m6", "TAP_S"),
                [[X("load", "TAP_S"), y_vdd], [X("m6", "TAP_S"), y_vdd]], RAIL_WIDTH_UM),
            leg(("load", "M1_1_S"), ("load", "M2_2_S"),
                [[xl_s, Y("load", "M1_1_S")], [xl_s, Y("load", "M2_2_S")]]),
            leg(("load", "M2_1_S"), ("load", "M1_2_S"),
                [[xr_vdd, Y("load", "M2_1_S")], [xr_vdd, Y("load", "M1_2_S")]]),
            leg(("load", "M1_1_S"), ("load", "TAP_S"),
                [[xl_s, y_vdd], [X("load", "TAP_S"), y_vdd]]),
            leg(("load", "M2_1_S"), ("load", "TAP_S"),
                [[xr_vdd, y_vdd], [X("load", "TAP_S"), y_vdd]]),
            leg(("m6", "U0_S"), ("m6", "TAP_S"),
                [[X("m6", "U0_S") - SUPPLY_WIDTH_UM, y_vdd], [X("m6", "TAP_S"), y_vdd]],
                SUPPLY_WIDTH_UM),
        ],
        "vss": [
            leg((a, "TAP_S"), (b, "TAP_S"),
                [[X(a, "TAP_S"), y_vss], [X(b, "TAP_S"), y_vss]], RAIL_WIDTH_UM)
            for a, b in (("in", "m5"), ("m5", "mb1"), ("mb1", "m7"))
        ] + [
            leg((b, "U0_S"), (b, "TAP_S"),
                [[X(b, "U0_S") - SUPPLY_WIDTH_UM, y_vss], [X(b, "TAP_S"), y_vss]],
                SUPPLY_WIDTH_UM)
            for b in ("m5", "mb1", "m7")
        ],
        # both inputs cross the pair once, between its two rows, on their own planes
        "vinn": [leg(("in", "Q1_1_G"), ("in", "Q1_2_G"),
                     [[X("in", "Q1_1_G"), y_mid], [X("in", "Q1_2_G"), y_mid]])],
        "vinp": [leg(("in", "Q2_1_G"), ("in", "Q2_2_G"),
                     [[X("in", "Q2_1_G"), y_mid], [X("in", "Q2_2_G"), y_mid]])],
        # an H: one source lane per column, joined between the rows
        "tail": [
            leg(("in", "Q1_1_S"), ("in", "Q2_2_S"),
                [[xl_s, Y("in", "Q1_1_S")], [xl_s, Y("in", "Q2_2_S")]]),
            leg(("in", "Q2_1_S"), ("in", "Q1_2_S"),
                [[xr_s, Y("in", "Q2_1_S")], [xr_s, Y("in", "Q1_2_S")]]),
            leg(("in", "Q1_1_S"), ("in", "Q2_1_S"),
                [[xl_s, y_mid], [xr_s, y_mid]]),
            leg(("in", "Q2_1_S"), ("m5", "U0_D"),
                [[xr_s, y_mid], [x_tail, y_mid], [x_tail, Y("m5", "U0_D")],
                 [X("m5", "U0_D") - S, Y("m5", "U0_D")]]),
        ],
        # XM1's inner drain goes straight up to the load, its outer drain
        # round the west side; the four load gates hang off those two lanes
        "n1": [
            leg(("in", "Q1_1_D"), ("load", "M1_1_D"),
                [[x_n1, Y("in", "Q1_1_D")], [x_n1, Y("load", "M1_1_D")]]),
            leg(("in", "Q1_2_D"), ("load", "M1_2_D"),
                [[xr_d, Y("in", "Q1_2_D")], [xr_d, Y("load", "M1_2_D")]]),
            leg(("load", "M1_1_G"), ("load", "M2_1_G"),
                [[X("load", "M1_1_G"), y_ghi], [X("load", "M2_1_G"), y_ghi]]),
            leg(("load", "M1_1_G"), ("load", "M1_1_D"),
                [[X("load", "M1_1_G"), y_ghi], [x_n1, y_ghi], [x_n1, Y("load", "M1_1_D")]]),
            leg(("load", "M2_2_G"), ("load", "M1_2_G"),
                [[X("load", "M2_2_G"), y_glo], [X("load", "M1_2_G"), y_glo]], plane="metal2"),
            leg(("load", "M2_2_G"), ("load", "M1_1_D"),
                [[X("load", "M2_2_G"), y_glo], [x_n1, y_glo, "metal3"],
                 [x_n1, Y("load", "M1_1_D")]], plane="metal2"),
            leg(("load", "M1_2_G"), ("load", "M1_2_D"),
                [[X("load", "M1_2_G"), y_glo], [xr_d, y_glo, "metal3"],
                 [xr_d, Y("load", "M1_2_D")]], plane="metal2"),
        ],
        # the mirror image for XM2, plus the metal4 run to XM6's gate and on
        # to the MIM's top plate
        "n2": [
            leg(("in", "Q2_2_D"), ("load", "M2_2_D"),
                [[xl_d, Y("in", "Q2_2_D")], [xl_d, Y("load", "M2_2_D")]]),
            leg(("in", "Q2_1_D"), ("load", "M2_1_D"),
                [[x_n2, Y("in", "Q2_1_D")], [x_n2, Y("load", "M2_1_D")]]),
            leg(("in", "Q2_2_D"), ("m6", "U0_G"),
                [[xl_d, y_n2, "metal4"], [X("m6", "U0_G"), y_n2]]),
            leg(("in", "Q2_1_D"), ("m6", "U0_G"),
                [[x_n2, Y("in", "Q2_1_D")], [x_n2, y_n2, "metal4"], [X("m6", "U0_G"), y_n2]]),
            leg(("m6", "U0_G"), ("cc", "C0_TOP"),
                [[X("m6", "U0_G"), y_n2], [x_top, y_n2, "top_metal"], [x_top, y_top],
                 [X("cc", "C0_TOP"), y_top]], TOP_METAL_WIDTH_UM, "metal4"),
        ],
        "nz": [leg(("rz", "R0_B"), ("cc", "C0_BOT"),
                   [[x_nz, Y("rz", "R0_B")], [x_nz, Y("cc", "C0_BOT")]])],
        "vout": [
            leg(("m6", "U0_D"), ("m7", "U0_D"),
                [[x_out, Y("m6", "U0_D")], [x_out, Y("m7", "U0_D")]]),
            leg(("m7", "U0_D"), ("rz", "R0_A"),
                [[x_out, Y("m7", "U0_D")], [x_out, Y("rz", "R0_A")]]),
        ],
        "ibias": [
            leg(("m5", "U0_G"), ("mb1", "U0_G"),
                [[X("m5", "U0_G"), y_bias], [X("mb1", "U0_G"), y_bias]]),
            leg(("mb1", "U0_G"), ("m7", "U0_G"),
                [[X("mb1", "U0_G"), y_bias], [X("m7", "U0_G"), y_bias]]),
            leg(("mb1", "U0_D"), ("mb1", "U0_G"),
                [[X("mb1", "U0_D") + S, y_bias], [X("mb1", "U0_G"), y_bias]]),
        ],
    }
    routed = stage.routed_request(placed_req, NET_PLANE, legs)
    for c in routed["connectivity"]:
        if c["net"] in NET_WIDTH_UM:
            c["width_um"] = NET_WIDTH_UM[c["net"]]
    return routed


def check_block_gen(block, rep, entry):
    """on_block_gen hook: the first stage's own diff_pair pitch checks."""
    return first_stage.check_group_gen(block, rep, entry)


def build_neg_control(cards, true_ref):
    """build_neg_control hook: XM5's width wrong in the reference copy only
    (see NEG_CONTROL); the GDS is never touched."""
    nc = NEG_CONTROL
    true_value = cards[nc["instance"]][2][nc["param"]]
    assert true_value != nc["wrong"], nc
    text = ("* NEGATIVE CONTROL for %s -- %s %s deliberately %s (schematic %s).\n"
            "* klt lvs must report a mismatch with a device.property error against\n"
            "* the unchanged gds/%s.gds; a match would mean the (W, L) compare is\n"
            "* insensitive to the bias mirror's width ratio.\n%s"
            % (CELL, nc["instance"], nc["param"].upper(), nc["wrong"], true_value, CELL,
               pilot.replace_card_param(true_ref, nc["instance"], nc["param"],
                                        true_value, nc["wrong"])))
    return text, {"altered_instance": nc["instance"], "altered_parameter": nc["param"],
                  "schematic_value": true_value, "control_value": nc["wrong"],
                  "parameters_compared": COMPARE_PARAMETERS}


# --- checks on the verified GDS (check_core) -----------------------------------

GDS = "gds/%s.gds" % CELL

#: XCC's plates in the layout, in klt's (BOT, TOP) terminal order (DR-0011)
MIM_PLATES = {"bottom": "nz", "top": "n2"}
MIM_MODEL = "cap_mim_2f0_m4m5_noshield"

#: the ERC supply spec: the deck's own poly-to-metal5 stack, both supplies,
#: and one tie per bulk. A tap is active outside the opposite implant, so
#: each tie names the implant that makes it a tap and not a source/drain.
#: `roles` are the layers the supplies are drawn on: klt counts only labelled
#: islands, and reports an unlabelled piece of conductor on these layers. Every
#: net of this cell is labelled, so such a piece can only be a severed one.
SUPPLY_SPEC = {
    "stackup": [
        {"name": "poly", "layer": "30/0", "role": "gate", "active_layer": "22/0"},
        {"name": "metal1", "layer": "34/0", "label_layer": "34/10"},
        {"name": "metal2", "layer": "36/0", "label_layer": "36/10"},
        {"name": "metal3", "layer": "42/0", "label_layer": "42/10"},
        {"name": "metal4", "layer": "46/0", "label_layer": "46/10"},
        {"name": "metal5", "layer": "81/0", "label_layer": "81/10"},
    ],
    "vias": [
        {"name": "contact", "layer": "33/0", "between": ["poly", "metal1"]},
        {"name": "via1", "layer": "35/0", "between": ["metal1", "metal2"]},
        {"name": "via2", "layer": "38/0", "between": ["metal2", "metal3"]},
        {"name": "via3", "layer": "40/0", "between": ["metal3", "metal4"]},
        {"name": "via4", "layer": "41/0", "between": ["metal4", "metal5"]},
    ],
    "nets": [{"name": "vdd", "kind": "supply", "roles": ["metal1", "metal2"]},
             {"name": "vss", "kind": "supply", "roles": ["metal1", "metal2"]}],
    "ties": [
        {"name": "nwell", "well_layer": "21/0", "tap_layer": "22/0",
         "tap_requires": ["32/0"], "connect_to": "metal1", "through": "contact",
         "net": "vdd"},
        {"name": "substrate", "well_layer": None, "well_complement_of": "21/0",
         "tap_layer": "22/0", "tap_requires": ["31/0"], "connect_to": "metal1",
         "through": "contact", "net": "vss"},
    ],
}

#: severed-rail control: a window (um) across the vss rail (metal2), in the gap
#: between the guard rings of XM5 and XMB1, where nothing else is drawn
VSS_CUT_UM = (TARGET_BBOX_UM["mb1"][0] - 1.03, -1.3, TARGET_BBOX_UM["mb1"][0] - 0.53, 0.0)
METAL2 = (36, 0)

#: the PDK's own decks, relative to the variant's install under ~/.ciel
PDK_ROOT = os.path.join(os.path.expanduser("~"), ".ciel", pilot.PDK)
PDK_DRC_DECK = "libs.tech/klayout/tech/drc/gf180mcu.drc"
PDK_LVS_DECK = "libs.tech/klayout/tech/lvs/gf180mcu.lvs"
PDK_DRC_VARS = {"variant": "D", "thr": "2"}
PDK_LVS_VARS = {"metal_top": "11K", "mim_option": "B", "metal_level": "5LM",
                "poly_res": "1k", "combine": "true", "schematic_translate": "true"}
#: the PDK runset's name for the schematic's MIM model
PDK_MIM_MODEL = "cap_mim_2f0fF"

#: the only PDK-deck rules allowed to report: minimum coverage over a whole
#: die (dummy active, poly, metal1-5 and top-metal density). A core without
#: fill cannot meet them, and fill is a chip-level step. PL.8 is listed
#: because it is the same class of rule; this floorplan passes it today.
PDK_DRC_EXPECTED = ("DCF.1b", "PL.8", "M1.4", "M2.4", "M3.4", "M4.4", "M5.4", "MT.3")


def read_text(rel):
    with open(os.path.join(CORE, rel)) as f:
        return f.read()


def dump_json(rel, obj):
    with open(os.path.join(CORE, rel), "w") as f:
        json.dump(obj, f, indent=2)


def portable(obj):
    """A PDK-deck report with the host-specific content removed: the home
    directory becomes `~`, the stage directory `.`, and the deck's own console
    output (time stamps and memory use on every line) is dropped."""
    text = json.dumps({k: v for k, v in obj.items() if k != "deck_output"})
    return json.loads(text.replace(CORE, ".").replace(os.path.expanduser("~"), "~"))


def check_mim_plates():
    """The extracted MIM's (BOT, TOP) nets must be MIM_PLATES: LVS treats the
    two terminals as interchangeable, so a swapped plate still matches."""
    caps = re.findall(r"^X\S+ (\S+) (\S+) %s\b" % MIM_MODEL,
                      read_text("extracted/%s.klt.spice" % CELL), re.MULTILINE)
    want = (MIM_PLATES["bottom"], MIM_PLATES["top"])
    if caps != [want]:
        raise SystemExit("MIM plates (BOT, TOP) are %s, want [%s] (DR-0011)" % (caps, want))
    return dict(MIM_PLATES, model=MIM_MODEL,
                source="extracted/%s.klt.spice, terminals in (BOT, TOP) order" % CELL)


def require(ok, what, got):
    """One gate: stop the regeneration, naming the check and what it saw."""
    if not ok:
        raise SystemExit("%s: got %s" % (what, json.dumps(got)[:2000]))


def bind_layout(name, rep, gds_sha):
    """The report must describe the GDS this run produced, made by the pinned
    KLayout (the PDK decks run in the standalone application, not in klt)."""
    prov = rep.get("provenance") or {}
    require(prov.get("input") == {"content_hash": "sha256:" + gds_sha, "role": "layout"},
            "%s: report is not of the routed GDS" % name, prov.get("input"))
    require(pilot.KLAYOUT_PIN in (None, prov.get("klayout_version")),
            "%s: want KLayout %s" % (name, pilot.KLAYOUT_PIN), prov.get("klayout_version"))


def run_erc(name, spec, gds_sha):
    """`klt erc --findings-only` with `spec`, written beside its report. The
    run is made from evidence/ so that the report names the spec by its bare
    file name: the signoff grader looks for it beside the report and hashes it."""
    spec_name, out_name = ("%s.%s.%s.json" % (CELL, name, k) for k in ("spec", "klt"))
    spec_rel, out_rel = "evidence/" + spec_name, "evidence/" + out_name
    dump_json(spec_rel, spec)
    # a clean findings-only run exits 4 (antenna not checked): gate on erc_status
    rep, rc = pilot.klt(["erc", "../" + GDS, spec_name, "--top", CELL, "--deck", stage.DECK,
                         "--findings-only"], os.path.join(CORE, "evidence"), out_name,
                        ok_rc=(0, 3, 4))
    bind_layout(name, rep, gds_sha)
    return rep, {"spec": spec_rel, "evidence": out_rel, "erc_status": rep["erc_status"],
                 "findings": sorted(f["rule"] for f in rep["erc_findings"]),
                 "klt_exit_code": rc}


def check_severed_rail():
    """The supply spec against a scratch copy with the vss rail cut. LVS cannot
    see such a cut (the two pieces still meet through the substrate) and only
    one piece keeps the label, so it must report erc.unlabelled_conductor."""
    import klayout.db as kdb
    layout = kdb.Layout()
    layout.read(os.path.join(CORE, GDS))
    top = layout.top_cell()
    top.flatten(True)
    metal2 = layout.layer(*METAL2)
    drawn = kdb.Region(top.shapes(metal2))
    cut = drawn - kdb.Region(kdb.DBox(*VSS_CUT_UM).to_itype(layout.dbu))
    require(cut.area() < drawn.area(), "severed-rail control: the window cuts no metal",
            VSS_CUT_UM)
    top.shapes(metal2).clear()
    top.shapes(metal2).insert(cut)
    with tempfile.TemporaryDirectory() as d:
        layout.write(os.path.join(d, "cut.gds"))
        with open(os.path.join(d, "spec.json"), "w") as f:
            json.dump(SUPPLY_SPEC, f)
        rep, rc = pilot.klt(["erc", "cut.gds", "spec.json", "--top", CELL, "--deck", stage.DECK,
                             "--findings-only"], d, ok_rc=(0, 3, 4))
    ctl = {"altered": "the vss rail cut on metal2, in a scratch copy of the GDS",
           "cut_window_um": [round(v, 4) for v in VSS_CUT_UM], "erc_status": rep["erc_status"],
           "findings": sorted(f["rule"] for f in rep["erc_findings"]), "klt_exit_code": rc}
    require(set(ctl["findings"]) == {"erc.unlabelled_conductor"},
            "severed-rail control did not report erc.unlabelled_conductor", ctl)
    return ctl


def check_erc(gds_sha):
    """The supply run and its two controls. One declares the n-well tie on vss
    against the same GDS, so a tie check that cannot fail is caught; the other
    is check_severed_rail."""
    rep, out = run_erc("erc-supply", SUPPLY_SPEC, gds_sha)
    cov = rep["erc_coverage"]
    out["islands"] = {n["name"]: n["matched_islands"] for n in rep["nets"]}
    out["unlabelled_islands"] = {n["name"]: n["unlabelled_islands"] for n in rep["nets"]}
    out["ties_checked"] = [c for c in cov["checked"] if c.startswith("erc.missing_tie")]
    out["skipped"] = cov["skipped"]
    out["layers_in_stream_without_declaration"] = cov["layers_in_stream_without_declaration"]
    require(out["erc_status"] == "clean" and not out["findings"], "erc is not clean",
            rep["erc_findings"])
    require(out["islands"] == {"vdd": 1, "vss": 1}, "erc: want one island per supply",
            out["islands"])
    require(out["unlabelled_islands"] == {"vdd": 0, "vss": 0},
            "erc: want no unlabelled conductor on the supply layers", out["unlabelled_islands"])
    require(out["ties_checked"] == ['erc.missing_tie:["%s"]' % t["name"]
                                    for t in SUPPLY_SPEC["ties"]] and not out["skipped"],
            "erc: want every tie checked and nothing skipped", cov)

    wrong = json.loads(json.dumps(SUPPLY_SPEC))
    wrong["ties"][0]["net"] = "vss"
    _, ctl = run_erc("erc-supply.negctl-nwell-net", wrong, gds_sha)
    ctl["altered"] = "ties[nwell].net: vdd -> vss"
    require(ctl["erc_status"] == "violations" and set(ctl["findings"]) == {"erc.missing_tie"},
            "erc negative control did not report erc.missing_tie", ctl)
    print("erc %s, islands %s, ties checked %d; control %s %s" % (
        out["erc_status"], out["islands"], len(out["ties_checked"]), ctl["erc_status"],
        ctl["findings"]), flush=True)
    severed = check_severed_rail()
    print("erc severed-rail control %s %s" % (severed["erc_status"], severed["findings"]),
          flush=True)
    return dict(out, negative_control=ctl, severed_rail_control=severed)


def check_pdk_drc(gds_sha):
    """The PDK's DRC deck, recorded beside the curated one."""
    args = ["drc", GDS, "--engine", "klayout", "--deck-file",
            os.path.join(PDK_ROOT, PDK_DRC_DECK), "--top", CELL, "--pdk", pilot.PDK]
    for k, v in PDK_DRC_VARS.items():
        args += ["--deck-var", "%s=%s" % (k, v)]
    rep, _ = pilot.klt(args, CORE, ok_rc=(0, 3))
    bind_layout("pdk drc", rep, gds_sha)
    out_rel = "evidence/%s.drc.pdk.json" % CELL
    dump_json(out_rel, portable(rep))
    require(rep["status"] in ("clean", "violations"), "pdk drc did not complete", rep["status"])
    other = {r: n for r, n in rep["rule_counts"].items() if r not in PDK_DRC_EXPECTED}
    require(not other, "pdk drc: violations outside the coverage rules", other)
    print("pdk drc: only whole-die coverage rules report, %s" % rep["rule_counts"], flush=True)
    return {"evidence": out_rel, "status": rep["status"], "rule_counts": rep["rule_counts"],
            "rule_categories": len(rep["coverage"]["rule_categories"]),
            "deck_content_hash": rep["provenance"]["deck"]["content_hash"],
            "deck_vars": PDK_DRC_VARS}


def check_pdk_lvs(gds_sha):
    """The PDK's LVS runset as a second engine. Its reference is the first
    one's with the MIM model renamed to the runset's name for it. The runset
    reports no layout pins, so pin matching rests on klt's own engine."""
    ref = read_text("ref/%s.klt.spice" % CELL)
    require(ref.count(MIM_MODEL) == 1, "want one MIM card in the reference", ref.count(MIM_MODEL))
    ref_rel = "ref/%s.pdk.spice" % CELL
    with open(os.path.join(CORE, ref_rel), "w") as f:
        f.write(ref.replace(MIM_MODEL, PDK_MIM_MODEL))
    req = {"schema": "klt.lvs.request/1", "engine": "klayout-runset",
           "layout": {"file": "../" + GDS, "top": CELL},
           "reference": {"netlist": "../" + ref_rel, "top": CELL},
           "deck_file": os.path.join(PDK_ROOT, PDK_LVS_DECK), "deck_vars": PDK_LVS_VARS}
    req_rel = "evidence/%s.lvs.pdk.request.json" % CELL
    dump_json(req_rel, req)
    rep, _ = pilot.klt(["lvs", req_rel], CORE, ok_rc=(0, 3))
    dump_json(req_rel, portable(req))
    bind_layout("pdk lvs", rep, gds_sha)
    out_rel = "evidence/%s.lvs.pdk.json" % CELL
    dump_json(out_rel, portable(rep))
    require(rep["status"] == "match" and rep["error_count"] == 0, "pdk lvs", rep["mismatches"])
    print("pdk lvs %s, devices %s, nets %s" % (rep["status"], rep["counts"]["devices"],
                                               rep["counts"]["nets"]), flush=True)
    return {"evidence": out_rel, "status": rep["status"], "error_count": rep["error_count"],
            "counts": rep["counts"], "layout_sha256": rep["environment"]["layout_sha256"],
            "deck_content_hash": rep["provenance"]["deck"]["content_hash"],
            "deck_vars": PDK_LVS_VARS}


def check_core(results):
    """on_verified hook: the checks only the full core makes."""
    gds_sha = results["routed"]["layout_sha256"]
    bbox = results["routed"]["bbox_um"]
    results["routed"]["area_mm2"] = round(bbox["width"] * bbox["height"] * 1e-6, 6)
    results["mim_plates"] = check_mim_plates()
    results["erc"] = check_erc(gds_sha)
    results["pdk_drc"] = check_pdk_drc(gds_sha)
    results["pdk_lvs"] = check_pdk_lvs(gds_sha)


def preflight_pdk():
    """The PDK decks and the standalone KLayout that runs them, checked before
    the pipeline replaces any committed output."""
    missing = [p for p in (PDK_DRC_DECK, PDK_LVS_DECK)
               if not os.path.isfile(os.path.join(PDK_ROOT, p))]
    if shutil.which("klayout") is None:
        missing.append("a klayout binary on PATH")
    require(not missing, "the PDK-deck checks need", missing)


def main():
    preflight_pdk()
    stage.run_stage_pipeline(
        stage_dir=CORE, cell=CELL,
        results_schema="gf180-opamp.layout-core.results/1",
        instances=INSTANCES, subnet_ports=SUBNET_PORTS, ref_note=REF_NOTE,
        placement=PLACEMENT, net_pins=NET_PINS, pins=PINS, blocks_key="blocks",
        build_blocks=build_blocks, build_routed_request=build_routed_request,
        build_neg_control=build_neg_control, on_block_gen=check_block_gen,
        net_plane=NET_PLANE, extract_deck_options=DECK_OPTIONS,
        extra_device_counts=EXTRA_DEVICE_COUNTS,
        lvs_compare_parameters=COMPARE_PARAMETERS, lvs_combine_devices=False,
        on_verified=check_core)


if __name__ == "__main__":
    main()
