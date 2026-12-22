#!/usr/bin/env python3
"""Regenerate the device-pilot layout cells and re-run DRC / LVS on each.

Do not call directly -- use layout/pilot/regen.sh, which pins the tool
environment (klayout python for cell labelling) and checks the
tool/PDK identities before this script is allowed to run.

Per cell:
  1. read the schematic instance card(s) from design/netlist/opamp_two_stage.spice
  2. `klt gen` the device (mos_array / cap_array / res_array) with the
     schematic's dimensions, then add net-name labels at the generator's ports
  3. write the schematic-derived reference netlist (klt form)
  4. DRC: klt's curated gf180mcu deck
  5. LVS: klt extract + klt lvs (with device-parameter compare)
  6. negative control (one cell per device kind): the same unchanged GDS
     re-compared against a reference card with a single dimension
     deliberately wrong.  It must report a `device.property` error; if a
     control reports `match` the regeneration exits non-zero, because then a
     passing LVS would no longer prove the compared dimensions agree.
     The control's request is the positive request with only the reference
     netlist changed (run_neg_control), so it can differ in nothing else.
Outputs are deterministic (no timestamps) and written under layout/pilot/.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile

PILOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.abspath(os.path.join(PILOT, "..", ".."))
PDK = "gf180mcuD"
NETLIST = "design/netlist/opamp_two_stage.spice"
KLAYOUT_PIN = os.environ.get("PILOT_KLAYOUT_PIN")  # exported by regen.sh
DECK_OPTIONS = {"poly_res": "1k"}

MOS_LABELS = {"U0_S": "S", "U0_D": "D", "U0_G": "G", "TAP_*": "B"}
MIM_LABELS = {"C0_BOT": "BOT", "C0_TOP": "TOP"}
RES_LABELS = {"R0_A": "A", "R0_B": "B"}
KIND_LABELS = {"mos": MOS_LABELS, "mim": MIM_LABELS, "res": RES_LABELS}
REF_PINS = {"mos": "D G S B", "mim": "BOT TOP", "res": "A B VSUB"}
MIM_COMPARE_MODEL = "cap_mim_2f0_m4m5_noshield"

# One negative control per device kind, run on the small cell of that kind so
# the control set stays three `klt lvs` calls (~0.4 s each).  `param` is a key
# of the schematic instance card; `wrong` is the value written into the
# control's *reference* netlist only -- the generated GDS is never touched.
NEG_CONTROLS = {
    "pilot_nfet_mb1_m5": {"param": "w", "wrong": "12u"},         # MOS: wrong W
    "pilot_mim_cc": {"param": "c_width", "wrong": "20u"},        # MIM: wrong plate width
    "pilot_rpoly_rz": {"param": "r_length", "wrong": "30u"},     # res: wrong length
}


def control_tripped(ctl):
    """The negative-control gate: the control must report a non-match status
    with at least one device.property error, against a layout hash that is
    present in both envelopes and equal to the positive run's -- a missing
    hash must fail the conjunct, not compare None to None."""
    return bool(ctl["status"] != "match" and ctl["device_property_errors"] >= 1
                and ctl["layout_sha256_matches_positive"])


def layout_sha256_matches(nc_env, pos_env):
    """Presence-and-equality of the layout hash across the two klt evidence
    envelopes (issue #338): a missing or empty hash must fail the conjunct,
    not compare None to None. `main()` records this as the control's
    `layout_sha256_matches_positive` field and `control_tripped` consumes it;
    the tests call this function directly, so the hardening cannot regress
    while the suite stays green."""
    nc_sha, pos_sha = nc_env.get("layout_sha256"), pos_env.get("layout_sha256")
    return bool(nc_sha) and nc_sha == pos_sha


def num_um(tok):
    """'3.6u' -> 3.6 (micrometres)."""
    m = re.fullmatch(r"([0-9.]+)u", tok)
    if not m:
        raise ValueError("unsupported value " + tok)
    return float(m.group(1))


# Match on the original source so token spans can also be used to edit it.
CARD = re.compile(r"^[ \t]*(?P<name>\S+)[^\r\n]*(?:\r?\n\+[^\r\n]*)*", re.MULTILINE)
CARD_TOKEN = re.compile(r"""
    \r?\n\+ | (?:[$;]|//)[^\r\n]*        # continuation prefix or end-of-line comment
    | (?P<token>
        (?:[^\s=;/]|/(?!/))+ = '[^']*'    # assignment with a quoted expression
        | (?:[^\s;/]|/(?!/))+            # bare word or assignment, up to ; or //
    )
""", re.VERBOSE)


def card_tokens(card):
    """Yield tokens after the instance name with their original source spans.
    A quoted value can cover several physical lines. Read each continuation
    as one space, while keeping the span of the entire value for replacement."""
    for match in CARD_TOKEN.finditer(card.string, card.end("name"), card.end()):
        if match["token"] is not None:
            yield re.sub(r"\r?\n\+", " ", match["token"]), match.start(), match.end()


def schematic_cards(text=None):
    """Instance name -> (nodes, model, params) from the sizing netlist.
    `text` defaults to the committed netlist for offline checks."""
    if text is None:
        text = open(os.path.join(REPO, NETLIST)).read()
    cards = {}
    for card in CARD.finditer(text):
        name = card["name"]
        if not name.startswith("X"):
            continue
        params = {}
        pos = []
        for token, _, _ in card_tokens(card):
            if "=" in token:
                k, v = token.split("=", 1)
                params[k.lower()] = v
            else:
                pos.append(token)
        cards[name] = (pos[:-1], pos[-1], params)
    return cards


def mos_array_params(prm, flavor):
    """mos_array gen params from a schematic MOS card (its params and flavor):
    one unit of fingers = nf at the per-finger width W/nf (six decimals), L,
    with a gate contact and a guard ring. The extractor reports nf devices of
    W/nf and lvs folds them to the card's total W (see pilot_nfet_mb1_m5)."""
    nf = int(prm["nf"])
    w_tot, l_um = num_um(prm["w"]), num_um(prm["l"])
    return {"w_um": round(w_tot / nf, 6), "l_um": l_um, "fingers": nf, "rows": 1,
            "cols": 1, "dummy": 0, "flavor": flavor, "gate_contact": True,
            "add_guard_ring": True}


def cap_array_params(prm):
    """cap_array gen params from a schematic MIM card: one square plate."""
    w, l = num_um(prm["c_width"]), num_um(prm["c_length"])
    assert w == l, "cap_array generates square plates"
    return {"plate_w_um": w, "plate_h_um": l, "num": 1}


def res_array_params(prm, model):
    """res_array gen params from a schematic resistor card: one unit, flavor
    taken from the model name's suffix (ppolyf_u_1k -> 1k)."""
    return {"length_um": num_um(prm["r_length"]), "width_um": num_um(prm["r_width"]),
            "num": 1, "dummy": 0, "flavor": model.split("_")[-1]}


def unshared_instances(cards, insts, dim_keys=("l", "w", "nf")):
    """Instances of one cell that are not interchangeable for the generator:
    neither the same card (model and parameters) nor the same dimensions."""
    first = cards[insts[0]]
    return [other for other in insts[1:]
            if not (cards[other][1:] == first[1:]
                    or all(cards[other][2][k] == first[2][k] for k in dim_keys))]


def compare_parameters(kind, flavor, model):
    """The lvs compare_parameters dict of a cell of `kind`."""
    if kind == "mos":
        return {flavor: ["W", "L"]}
    if kind == "mim":
        return {MIM_COMPARE_MODEL: ["C", "A"]}
    return {model: ["L", "W"]}


def cell_derivation(spec, cards):
    """What one cell takes from its schematic cards: the generator and its
    parameters, the label map, the reference pin order, the mapping from
    schematic nets to cell pins, and the lvs compare parameters."""
    kind = spec["kind"]
    nodes, model, prm = cards[spec["schematic_instances"][0]]
    if kind == "mos":
        params, gen, labels, ref_pins = (mos_array_params(prm, spec["flavor"]), "mos_array",
                                         MOS_LABELS, REF_PINS["mos"])
    elif kind == "mim":
        params, gen, labels, ref_pins = cap_array_params(prm), "cap_array", MIM_LABELS, REF_PINS["mim"]
    else:
        params, gen, labels, ref_pins = (res_array_params(prm, model), "res_array",
                                         RES_LABELS, REF_PINS["res"])
    return {"params": params, "gen": gen, "labels": labels, "ref_pins": ref_pins,
            "sch_to_pins": dict(zip(ref_pins.split(), nodes)),
            "compare": compare_parameters(kind, spec.get("flavor"), model)}


def ref_card_of(kind, model, prm, nf=None):
    """The one device card of a cell's reference netlist. `nf` pins the MOS
    finger count, so a negative control keeps the unmutated card's value."""
    if kind == "mos":
        if nf is None:
            nf = int(prm["nf"])
        return "XM1 D G S B %s L=%s W=%s nf=%d m=1" % (model, prm["l"], prm["w"], nf)
    if kind == "mim":
        return "XCC BOT TOP %s c_width=%s c_length=%s m=1" % (model, prm["c_width"], prm["c_length"])
    return "XRZ A B VSUB %s r_width=%s r_length=%s m=1" % (model, prm["r_width"], prm["r_length"])


def ref_netlist_text(cell, insts, kind, model, prm):
    """ref/<cell>.klt.spice: the schematic-derived reference subckt."""
    return ("* schematic-derived reference for %s (dimensions from %s; ad/as/pd/ps omitted)\n"
            ".subckt %s %s\n%s\n.ends\n"
            % (cell, "+".join(insts), cell, REF_PINS[kind], ref_card_of(kind, model, prm)))


def negctl_ref_text(cell, kind, model, prm, param, wrong):
    """ref/<cell>.negctl-<param>.klt.spice: the reference with one card
    parameter deliberately wrong; the MOS finger count stays the card's."""
    nf = int(prm["nf"]) if kind == "mos" else None
    return ("* NEGATIVE CONTROL for %s -- %s is deliberately %s (schematic value %s).\n"
            "* klt lvs must report a mismatch with a device.property error against the\n"
            "* unchanged gds/%s.gds; a match here would mean the device-parameter\n"
            "* compare is insensitive to the dimensions this pilot claims it checks,\n"
            "* and tools/pilot.py exits non-zero.\n"
            ".subckt %s %s\n%s\n.ends\n"
            % (cell, param, wrong, prm[param], cell, cell, REF_PINS[kind],
               ref_card_of(kind, model, dict(prm, **{param: wrong}), nf=nf)))


def run(cmd, cwd, out_path=None, ok_rc=(0,)):
    """Run a klt command line in `cwd`; optionally store stdout verbatim under
    `cwd`; return (parsed stdout, rc).  A run outside ok_rc with no stdout to
    parse exits, reporting the verb, rc, and the stderr tail."""
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if out_path is not None:
        open(os.path.join(cwd, out_path), "w").write(r.stdout)
    if r.returncode not in ok_rc and not r.stdout.strip():
        raise SystemExit("klt %s failed (rc %d): %s" % (cmd[1], r.returncode, r.stderr[-800:]))
    return json.loads(r.stdout), r.returncode


def klt(args, cwd, out_path=None, ok_rc=(0,)):
    """Run a klt verb with --format json via run()."""
    return run(["klt"] + args + ["--format", "json"], cwd, out_path, ok_rc)


def klt_json(args, out_path, ok_rc=(0,)):
    """Run a klt verb with --format json, store stdout verbatim, return parsed."""
    return klt(args, PILOT, out_path, ok_rc)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def cut_ref(instances, cell, ports, note_lines):
    """Cut the instance cards verbatim (continuation lines included) and wrap
    them in a .subckt; `note_lines` parameterises the per-slice provenance
    comment in the header."""
    text = open(os.path.join(REPO, NETLIST)).read()
    lines = text.splitlines()
    out = []
    for inst in instances:
        for i, line in enumerate(lines):
            if line.split() and line.split()[0] == inst:
                out.append(line)
                j = i + 1
                while j < len(lines) and lines[j].startswith("+"):
                    out.append(lines[j])
                    j += 1
                break
        else:
            raise SystemExit("instance %s not found in %s" % (inst, NETLIST))
    header = ("* schematic-derived sub-netlist for %s: %s cut mechanically from\n"
              "* %s -- the %s instance cards, unchanged.\n* (%s)\n"
              % (cell, "+".join(instances), NETLIST,
                 "five" if len(instances) == 5 else str(len(instances)),
                 "\n* ".join(note_lines)))
    body = "\n".join([".subckt %s %s" % (cell, ports)] + out + [".ends"]) + "\n"
    return header + body


def replace_card_param(ref_text, instance, param, original, wrong):
    """Replace one active param=original value on the named reference card.

    Match the key case-insensitively and the parsed value exactly, including
    quoted expressions that span continuations. Preserve the source outside
    that value. Missing or ambiguous cards and matches raise ValueError."""
    cards = [card for card in CARD.finditer(ref_text) if card["name"] == instance]
    if not cards:
        raise ValueError("%s card not found in the reference" % instance)
    if len(cards) > 1:
        raise ValueError("ambiguous target: %d %s cards in the reference"
                         % (len(cards), instance))
    hits = []
    for token, start, end in card_tokens(cards[0]):
        key, eq, value = token.partition("=")
        if eq and key.lower() == param.lower() and value == original:
            hits.append((start + len(key) + 1, end))
    if not hits:
        raise ValueError("%s=%s not found on the %s card"
                         % (param, original, instance))
    if len(hits) > 1:
        raise ValueError("ambiguous target: %s=%s appears %d times on the %s card"
                         % (param, original, len(hits), instance))
    start, end = hits[0]
    return ref_text[:start] + wrong + ref_text[end:]


def check_engine(rep):
    """Refuse the run unless klt's own klayout engine is the pinned one.

    regen.sh pins the klayout it imports for cell labelling, but `klt` is a
    separate process that resolves its own klayout dependency -- installing
    klayout-tools alone picks up whatever klayout is newest.  A different engine
    rewrites the GDS timestamp records and therefore every layout content hash
    in evidence/, which makes a regeneration unreproducible for no visible
    reason (klt itself only flags it, as `klayout_version_mismatch`).  Catch it
    on the first generated cell rather than after a full run.
    """
    got = (rep.get("provenance") or {}).get("klayout_version")
    if KLAYOUT_PIN and got != KLAYOUT_PIN:
        raise SystemExit(
            "klt's klayout engine is %s, want %s: install klayout==%s into the same "
            "environment as the klt on PATH (regen.sh pins it as KLAYOUT_PIN)."
            % (got, KLAYOUT_PIN, KLAYOUT_PIN))


def preflight_engine(cwd, generator="mos_array", params=None):
    """Check klt's klayout engine in scratch, before any output is replaced.

    A rejected run must leave the previous gds/ ref/ extracted/ evidence/ and
    results.json untouched, so the identity check cannot wait for the first
    real `klt gen` (which only runs after those directories are wiped).  With
    no explicit probe the scratch probe is the pilot's one-unit mos_array;
    the output stage passes its first block's own generator and params.
    """
    if params is None:
        params = {"w_um": 1.0, "l_um": 1.0, "fingers": 1}
    with tempfile.TemporaryDirectory() as tmp:
        rep, rc = klt(["gen", generator, "--pdk", PDK,
                       "--params", json.dumps(params),
                       "--cell-name", "preflight",
                       "-o", os.path.join(tmp, "preflight.gds")], cwd)
        assert rc == 0, rep
        check_engine(rep)


def measure_bbox_um(gds_path):
    """Routed footprint: the committed GDS's own top-cell bounding box (um)."""
    import klayout.db as kdb
    ly = kdb.Layout()
    ly.read(gds_path)
    b = ly.top_cell().dbbox()
    return {"x0": b.left, "y0": b.bottom, "x1": b.right, "y1": b.top,
            "width": round(b.width(), 2), "height": round(b.height(), 2)}


def extracted_pins(path):
    """Terminal list of the extracted top .subckt (continuations joined)."""
    with open(path) as f:
        lines = f.read().splitlines()
    toks = []
    in_card = False
    for line in lines:
        if not in_card:
            t = line.split()
            if t and t[0].lower() == ".subckt":
                toks, in_card = t[2:], True
        elif line.startswith("+"):
            toks += line[1:].split()
        else:
            break
    return toks


def lvs_request(cell, gds, ref_path, opts, deck_options=None, declared_pins=None):
    """A klt lvs request comparing `gds` against the reference netlist `ref_path`,
    both relative to the evidence/ directory the request is written to. The
    layout entry carries `deck_options` and `declared_pins` only when the
    caller passes them, after the top and in that order: the pilot passes its
    DECK_OPTIONS and no pins, a routed stage its declared pins and the deck
    options it extracted with. `opts`, the comparison options, is the
    caller's and is passed through as given."""
    layout = {"file": "../" + gds, "deck": "gf180mcu", "top": cell}
    if deck_options is not None:
        layout["deck_options"] = dict(deck_options)
    if declared_pins is not None:
        layout["declared_pins"] = list(declared_pins)
    return {"schema": "klt.lvs.request/1", "engine": "klayout",
            "layout": layout,
            "reference": {"netlist": "../" + ref_path, "top": cell, "form": "subckt-call"},
            "options": opts}


def run_neg_control(cell, param, nc_text, lvs_req, cwd):
    """Write and run one LVS negative control (issue #569) from the positive
    request `lvs_req`: the caller's reference `nc_text` goes to
    ref/<cell>.negctl-<param>.klt.spice, the control's request is a copy of
    `lvs_req` with only the reference netlist changed, and `klt lvs` runs on
    that copy with the positive run's accepted exit codes. The layout, pins,
    deck and comparison options are read from the positive request itself,
    never assembled a second time, so a control cannot vary the comparison
    setup along with the reference. Returns (the klt evidence envelope, rc,
    the reference netlist path, the request path, the evidence path), the
    paths relative to `cwd`."""
    stem = "%s.negctl-%s" % (cell, param)
    nc_ref = "ref/%s.klt.spice" % stem
    nc_req = "evidence/%s.lvs.klt.request.json" % stem
    nc_out = "evidence/%s.lvs.klt.json" % stem
    with open(os.path.join(cwd, nc_ref), "w") as f:
        f.write(nc_text)
    with open(os.path.join(cwd, nc_req), "w") as f:
        json.dump(dict(lvs_req, reference=dict(lvs_req["reference"], netlist="../" + nc_ref)),
                  f, indent=2)
    env, rc = klt(["lvs", nc_req], cwd, nc_out, ok_rc=(0, 3))
    return env, rc, nc_ref, nc_req, nc_out


def port_label(name, mapping):
    """The label `mapping` gives a generator port: an exact key match, or a
    prefix match for a key ending in '*'; None when no key applies. The last
    matching key wins."""
    name = str(name)
    label = None
    for k, v in mapping.items():
        if name == k or (k.endswith("*") and name.startswith(k[:-1])):
            label = v
    return label


def count_labels(port_names, mapping):
    """How many generator ports `add_labels` labels."""
    return sum(1 for name in port_names if port_label(name, mapping) is not None)


def add_labels(gds_in, report, gds_out, top, mapping):
    import klayout.db as db

    ly = db.Layout()
    ly.read(gds_in)
    c = ly.cell(top)
    n = 0
    for p in report["ports"]:
        name = port_label(p["name"], mapping)
        if name is None:
            continue
        li = ly.layer(p["layer"]["layer"], 10)  # label purpose of the port's layer
        c.shapes(li).insert(db.Text(name, db.Trans(int(round(p["x_um"] / ly.dbu)),
                                                   int(round(p["y_um"] / ly.dbu)))))
        n += 1
    ly.write(gds_out)
    return n


def main():
    cells = json.load(open(os.path.join(PILOT, "cells.json")))
    cards = schematic_cards()
    for d in ("gds", "ref", "extracted", "evidence"):
        shutil.rmtree(os.path.join(PILOT, d), ignore_errors=True)
        os.makedirs(os.path.join(PILOT, d))
    results = []
    controls = []

    for spec in cells["cells"]:
        cell, kind = spec["cell"], spec["kind"]
        insts = spec["schematic_instances"]
        unshared = unshared_instances(cards, insts)
        assert not unshared, "instances of one cell must share dimensions"
        _nodes, model, prm = cards[insts[0]]
        derived = cell_derivation(spec, cards)
        params, gen, labels = derived["params"], derived["gen"], derived["labels"]
        sch_to_pins, compare = derived["sch_to_pins"], derived["compare"]
        gds0 = "gds/%s.raw.gds" % cell
        gds = "gds/%s.gds" % cell
        gen_rep = "evidence/%s.gen.json" % cell

        rep, rc = klt_json(["gen", gen, "--pdk", PDK, "--params", json.dumps(params),
                            "--cell-name", cell, "-o", gds0], gen_rep)
        assert rc == 0, rep
        check_engine(rep)
        nlab = add_labels(os.path.join(PILOT, gds0), rep, os.path.join(PILOT, gds), cell, labels)
        os.remove(os.path.join(PILOT, gds0))
        # the generator report's absolute output path is not stable; keep a relative one
        rep["gds_path"] = gds
        json.dump(rep, open(os.path.join(PILOT, gen_rep), "w"), indent=2)
        bbox = rep["bbox_um"]

        ref_k = "ref/%s.klt.spice" % cell
        open(os.path.join(PILOT, ref_k), "w").write(ref_netlist_text(cell, insts, kind, model, prm))

        ev = {"cell": cell, "kind": kind, "schematic_instances": insts, "model": model,
              "gen_params": params, "labels_added": nlab,
              "terminal_mapping_schematic_net_to_cell_pin": sch_to_pins,
              "bbox_um": [round(bbox["x1"] - bbox["x0"], 3), round(bbox["y1"] - bbox["y0"], 3)]}

        # --- DRC: klt curated deck -----------------------------------------------
        d, rc = klt_json(["drc", gds, "--deck", "gf180mcu", "--pdk", PDK], "evidence/%s.drc.klt.json" % cell,
                         ok_rc=(0, 3))
        ev["drc_klt_curated"] = {"status": d.get("status"), "violations": d.get("violation_count"),
                                 "rules_checked": len(d.get("coverage", {}).get("rules_checked", [])),
                                 "rules_skipped": len(d.get("coverage", {}).get("rules_skipped", []))}

        # --- extraction + LVS: klt -------------------------------------------------
        d, rc = klt_json(["extract", gds, "--deck", "gf180mcu", "--pdk", PDK,
                          "--deck-option", "poly_res=1k", "-o", "extracted/%s.klt.spice" % cell],
                         "evidence/%s.extract.klt.json" % cell)
        ev["extract_klt"] = {"status": d.get("status"), "device_counts": d.get("device_counts"),
                             "warnings": d.get("warnings", [])}
        opts = {"combine_devices": True}
        if compare:
            opts["compare_parameters"] = compare
        lvs_req = lvs_request(cell, gds, ref_k, opts, deck_options=DECK_OPTIONS)
        json.dump(lvs_req, open(os.path.join(PILOT, "evidence/%s.lvs.klt.request.json" % cell), "w"),
                  indent=2)
        d, rc = klt_json(["lvs", "evidence/%s.lvs.klt.request.json" % cell],
                         "evidence/%s.lvs.klt.json" % cell, ok_rc=(0, 3))
        ev["lvs_klt"] = {"status": d.get("status"), "mismatch_count": d.get("mismatch_count"),
                         "errors": d.get("error_count"), "counts": d.get("counts"),
                         "parameters_compared": compare}
        pos_env = d.get("environment") or {}

        # --- negative control: same GDS, one reference dimension wrong on purpose --
        nc = NEG_CONTROLS.get(cell)
        if nc:
            param, wrong = nc["param"], nc["wrong"]
            true_value = prm[param]
            d, rc, nc_ref, nc_req, nc_out = run_neg_control(
                cell, param, negctl_ref_text(cell, kind, model, prm, param, wrong), lvs_req, PILOT)
            nc_env = d.get("environment") or {}
            cec = d.get("category_error_counts") or {}
            nc_sha = nc_env.get("layout_sha256")
            ctl = {"cell": cell, "kind": kind, "altered_parameter": param,
                   "schematic_value": true_value, "control_value": wrong,
                   "parameters_compared": compare,
                   "status": d.get("status"), "error_count": d.get("error_count"),
                   "mismatch_count": d.get("mismatch_count"),
                   "category_error_counts": cec,
                   "device_property_errors": cec.get("device.property", 0),
                   "klt_exit_code": rc,
                   "reference_netlist": nc_ref, "request": nc_req, "evidence": nc_out,
                   "layout_sha256": nc_sha,
                   "layout_sha256_matches_positive": layout_sha256_matches(nc_env, pos_env),
                   "reference_sha256": nc_env.get("reference_sha256"),
                   "positive_reference_sha256": pos_env.get("reference_sha256")}
            ctl["tripped"] = control_tripped(ctl)
            controls.append(ctl)

        results.append(ev)
        line = [cell, ev["drc_klt_curated"]["status"], ev["lvs_klt"]["status"]]
        if nc:
            line.append("negctl(%s=%s) %s device.property=%d"
                        % (param, wrong, ctl["status"], ctl["device_property_errors"]))
        print(*line, flush=True)

    json.dump({"schema": "gf180-opamp.layout-pilot.results/2", "cells": results,
               "negative_controls": controls},
              open(os.path.join(PILOT, "results.json"), "w"), indent=2)

    # The gate: a passing LVS only means something if a wrong dimension fails.
    # The control's klt call tolerates rc 0 (ok_rc 0 or 3, as the positive's),
    # so a control that wrongly matched would otherwise pass unnoticed -- and
    # "some mismatch appeared" is too weak, because the perturbation also
    # raises device.unmatched / net.unmatched entries.  Require a
    # device.property error specifically, against a byte-identical layout.
    not_run = [c for c in sorted(NEG_CONTROLS) if c not in {x["cell"] for x in controls}]
    failed = [c for c in controls if not c["tripped"]]
    for c in failed:
        print("NEGATIVE CONTROL DID NOT TRIP: %s with %s=%s (schematic %s): status=%s, "
              "device.property errors=%d, layout unchanged=%s -- see %s"
              % (c["cell"], c["altered_parameter"], c["control_value"], c["schematic_value"],
                 c["status"], c["device_property_errors"], c["layout_sha256_matches_positive"],
                 c["evidence"]), flush=True)
    for cell in not_run:
        print("NEGATIVE CONTROL DID NOT RUN: %s (not in cells.json?)" % cell, flush=True)
    if failed or not_run:
        raise SystemExit(
            "negative controls failed (%d of %d did not trip, %d did not run): the klt lvs "
            "device-parameter compare no longer proves the pilot cells match the schematic "
            "dimensions, so the 'match' verdicts above cannot be relied on."
            % (len(failed), len(controls), len(not_run)))


if __name__ == "__main__":
    main()
