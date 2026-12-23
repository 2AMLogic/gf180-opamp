#!/usr/bin/env python3
"""The shared seven-step composed-layout stage pipeline (issue #445).

The stage tools (first_stage #328, output_stage #424) each carried a
~210-line copy of the same regeneration orchestration. It lives here once
now, so the full-core slice (#241) gets a tested runner instead of a third
copy:

  0. validate the instance cards, preflight klt's klayout engine, wipe and
     recreate gds/ ref/ evidence/ extracted/
  1. per-block `klt gen` (+ check_engine, gds_path rewrite, evidence dump)
  2. the cut reference sub-netlist (pilot.cut_ref)
  3. placed `klt gen-compose` (rc 3, every net open: the declare-only
     connectivity validation)
  4. routed `klt gen-compose` (rc 0, every leg routed, pins labelled exactly
     the declared interface, routed-GDS bbox measured from the file)
  5. `klt deck rules` + `klt drc` + the provenance hash binding
  6. `klt extract` (device counts, extracted pins) + `klt lvs` (match, zero
     errors, envelope GDS sha equal)
  7. negative-control `klt lvs` (must trip) + results.json

The full core (opamp_two_stage #241) is the third caller. It uses three
optional inputs the sub-blocks do not: a block may carry an `orientation`
(passed to gen-compose and recorded in results.json), `lvs_combine_devices`
(default True) can turn finger folding off, and `on_verified(results)` runs
after step 7, before results.json is written, for checks only that stage
makes (ERC, the PDK's own decks).

A stage tool supplies its declarative topology constants, three hooks
(build_blocks, build_routed_request, build_neg_control) and the optional
on_block_gen per-block generation check, plus the small per-stage knobs
(blocks_key, preflight_first_block, record_placed, net_plane,
extract_deck_options, extra_device_counts, lvs_compare_parameters). The
pipeline preserves each stage's results.json schema and reference SPICE
bytes byte-for-byte: a future regeneration must reproduce the committed
evidence unchanged.

The compose-request mechanics a build_routed_request hook needs live here
too (issue #542), so a change to the request format or the port transform
is one edit, not one per stage: placed_ports (the generator ports
translated by the placed block offsets), format_leg (one explicit route
leg, rounded to the precision the stage passes) and routed_request (the
placed request copied -- it stays intact -- and given each net's plane and
legs, in the order the stage names or the placed request's own). The
routing plan itself stays in the stage hook: layer assignments, lanes,
waypoint math and the rounding of intermediate pin coordinates.

The KLayout LVS request of step 6 comes from the pilot's own builder,
pilot.lvs_request (issue #565), given the stage's declared pins and the deck
options it extracted with; the comparison options stay with the caller
(lvs_compare_parameters). The negative control is written and run from that
request by the pilot's shared runner, pilot.run_neg_control (issue #569):
a copy with only the reference netlist changed, so the layout, pins, deck
and comparison options are the positive's own.

Offline tests: layout/pilot/tools/test_pilot.py (stubbed klt, stubbed
measure_bbox_um). Do not call directly -- a stage tool's regen.sh pins the
tool environment and checks the tool/PDK identities before the tool is
allowed to run.
"""
import json
import os
import shutil

import pilot

DECK = "gf180mcu"


#: gen-compose block orientation -> the (x, y) signs it applies about the
#: block's own origin, before the placement offset translates it
ORIENTATION_SIGNS = {"none": (1, 1), "mirror_x": (-1, 1), "mirror_y": (1, -1),
                     "rotate_180": (-1, -1)}


def placed_ports(placed, gen_reports):
    """(block id, port name) -> the port's (x, y) in composed coordinates:
    each generator report's port, oriented as its block was placed and then
    translated by the block's placed offset."""
    blocks = {b["id"]: b for b in placed["blocks"]}
    ports = {}
    for bid, rep in gen_reports.items():
        offset = blocks[bid]["offset_um"]
        sx, sy = ORIENTATION_SIGNS[blocks[bid].get("orientation", "none")]
        for p in rep["ports"]:
            ports[(bid, p["name"])] = (sx * p["x_um"] + offset["x"],
                                       sy * p["y_um"] + offset["y"])
    return ports


def format_leg(a, b, wps, ndigits):
    """One explicit route leg from pin `a` to pin `b` -- (block, port) pairs
    -- through the waypoints `wps`, each coordinate rounded to `ndigits`
    places."""
    return {"from_pin": {"block": a[0], "port": a[1]},
            "to_pin": {"block": b[0], "port": b[1]},
            "waypoints_um": [[round(x, ndigits), round(y, ndigits)]
                             for x, y in wps]}


def routed_request(placed_req, planes, legs, nets=None):
    """The routed compose request: a copy of `placed_req` (which stays
    intact) with the routing defaults added, and each net's connectivity
    entry given its plane `planes[net]` and explicit `legs[net]`. The
    entries follow `nets`; by default the placed request's own order."""
    routed = json.loads(json.dumps(placed_req))
    routed["routing"] = {"layer_role": "metal2", "width_um": 0.28}
    if nets is None:
        nets = [c["net"] for c in routed["connectivity"]]
    out = []
    for net in nets:
        c = next(c for c in routed["connectivity"] if c["net"] == net)
        c["layer_role"] = planes[net]
        c["legs"] = legs[net]
        out.append(c)
    routed["connectivity"] = out
    return routed


def run_stage_pipeline(stage_dir, cell, results_schema, instances, subnet_ports,
                       ref_note, placement, net_pins, pins, blocks_key,
                       build_blocks, build_routed_request, build_neg_control,
                       preflight_first_block=False, on_block_gen=None,
                       record_placed=False, net_plane=None,
                       extract_deck_options=(), extra_device_counts=None,
                       lvs_compare_parameters=None, lvs_combine_devices=True,
                       on_verified=None):
    """Regenerate one composed-layout stage under `stage_dir` and return the
    results dict written to its results.json (see the module docstring for
    the seven steps and the hook contracts)."""
    interface_pins = subnet_ports.split()

    cards = pilot.schematic_cards()
    for inst in instances:
        if inst not in cards:
            raise SystemExit("instance %s not found in %s" % (inst, pilot.NETLIST))

    blocks = build_blocks(cards)
    if preflight_first_block:
        pilot.preflight_engine(stage_dir, blocks[0]["generator"],
                               blocks[0]["params"])
    else:
        pilot.preflight_engine(stage_dir)

    for d in ("gds", "ref", "evidence", "extracted"):
        shutil.rmtree(os.path.join(stage_dir, d), ignore_errors=True)
        os.makedirs(os.path.join(stage_dir, d))

    results = {"schema": results_schema, "netlist": pilot.NETLIST,
               "pdk": pilot.PDK, "deck": DECK, "instances": list(instances),
               blocks_key: []}

    # --- 1. per-block generation ---------------------------------------------
    gen_reports = {}
    for g in blocks:
        gds = "gds/%s.gds" % g["id"]
        rep, rc = pilot.klt(["gen", g["generator"], "--pdk", pilot.PDK,
                             "--params", json.dumps(g["params"]),
                             "--cell-name", "%s_%s" % (cell, g["id"]),
                             "-o", gds], stage_dir, "evidence/%s.gen.json" % g["id"])
        assert rc == 0, rep
        pilot.check_engine(rep)
        rep["gds_path"] = gds  # the report's absolute path is not stable
        with open(os.path.join(stage_dir, "evidence/%s.gen.json" % g["id"]), "w") as f:
            json.dump(rep, f, indent=2)
        gen_reports[g["id"]] = rep
        entry = {"id": g["id"], "generator": g["generator"], "instances": g["instances"],
                 "params": g["params"], "bbox_um": rep["bbox_um"], "ports": len(rep["ports"])}
        if "orientation" in g:
            entry["orientation"] = g["orientation"]
        suffix = on_block_gen(g, rep, entry) if on_block_gen else ""
        results[blocks_key].append(entry)
        print("gen %-5s %-10s bbox %s%s" % (g["id"], g["generator"],
              [round(rep["bbox_um"][k], 2) for k in ("x0", "y0", "x1", "y1")],
              suffix or ""), flush=True)

    # --- 2. reference sub-netlist ---------------------------------------------
    true_ref = pilot.cut_ref(instances, cell, subnet_ports, ref_note)
    with open(os.path.join(stage_dir, "ref/%s.klt.spice" % cell), "w") as f:
        f.write(true_ref)

    # --- 3. placed composition (connectivity validation; offsets feed routing) -
    connectivity = [{"net": net, "pins": [{"block": b, "port": p} for b, p in npins]}
                    for net, npins in sorted(net_pins.items())]
    placed_req = {
        "schema": "klt.gen_compose.request/1",
        "pdk": {"variant": pilot.PDK},
        "blocks": [dict({"id": g["id"], "generator_report": "%s.gen.json" % g["id"]},
                        **{k: g[k] for k in ("orientation",) if k in g})
                   for g in blocks],
        "placement": placement,
        "connectivity": connectivity,
        "pins": [dict(p) for p in pins],
        "options": {"cell_name": cell, "output": "gds/%s.gds" % cell},
    }
    with open(os.path.join(stage_dir, "evidence/%s.placed.request.json" % cell), "w") as f:
        json.dump(placed_req, f, indent=2)
    placed, rc = pilot.klt(["gen-compose", "evidence/%s.placed.request.json" % cell],
                           stage_dir, "evidence/%s.placed.json" % cell, ok_rc=(0, 3))
    assert rc == 3, "placed compose: expected exit 3 (placed, nets open), got %d" % rc
    assert placed["unrouted_nets"] == sorted(net_pins), placed["unrouted_nets"]
    for net in placed["nets"]:
        assert net["legs"][0].get("reason") == "routing not requested", net
    if record_placed:
        results["placed"] = {
            "note": "declare-only connectivity validation (routing omitted): every "
                    "multi-terminal net is validated and reported open, as expected",
            "bbox_um": placed["bbox_um"],
            "unrouted_nets": placed["unrouted_nets"],
            "pins_labelled": [p["net"] for p in placed["pins"]],
        }
    print("compose placed  bbox %s  (%d nets validated, routing not requested)" %
          ([round(placed["bbox_um"][k], 2) for k in ("x0", "y0", "x1", "y1")],
           len(placed["nets"])), flush=True)

    # --- 4. routed composition (the deliverable) -------------------------------
    routed_req = build_routed_request(placed_req, placed, gen_reports)
    with open(os.path.join(stage_dir, "evidence/%s.compose.request.json" % cell), "w") as f:
        json.dump(routed_req, f, indent=2)
    routed, rc = pilot.klt(["gen-compose", "evidence/%s.compose.request.json" % cell],
                           stage_dir, "evidence/%s.compose.json" % cell, ok_rc=(0, 3))
    assert rc == 0, "routed compose rc %d: unrouted %s, error %s" % (
        rc, routed.get("unrouted_nets"), routed.get("error"))
    assert routed["unrouted_nets"] == [], routed["unrouted_nets"]
    for net in routed["nets"]:
        assert net["status"] == "routed", net
        for l in net["legs"]:
            assert l.get("routed") is True, l
    pins_labelled = [p["net"] for p in routed["pins"]]
    nets_record = {}
    for n in routed["nets"]:
        rec = {"status": n["status"]}
        if net_plane is not None:
            rec["plane"] = net_plane[n["net"]]
        rec["route_length_um"] = round(sum(l["route_length_um"] for l in n["legs"]), 2)
        rec["legs"] = len(n["legs"])
        nets_record[n["net"]] = rec
    results["routed"] = {
        "cell": cell,
        # gen-compose's bbox is the placement bounds only; the routed
        # footprint is measured from the GDS after the compose (below)
        "placement_bbox_um": routed["bbox_um"],
        "unrouted_nets": routed["unrouted_nets"],
        "pins_labelled": pins_labelled,
        "nets": nets_record,
    }
    # the routed interface must carry exactly the declared pin set (the
    # check output_stage omitted when it cloned first_stage; #445 unifies it)
    assert sorted(set(pins_labelled)) == sorted(interface_pins), pins_labelled
    assert len(pins_labelled) == len(interface_pins), pins_labelled
    rb = pilot.measure_bbox_um(os.path.join(stage_dir, "gds/%s.gds" % cell))
    results["routed"]["bbox_um"] = rb
    print("compose routed  placement bbox %s, routed GDS bbox %.2f x %.2f um  all %d nets routed, pins %s" %
          ([round(routed["bbox_um"][k], 2) for k in ("x0", "y0", "x1", "y1")],
           rb["width"], rb["height"], len(routed["nets"]), pins_labelled), flush=True)

    # --- 5. DRC (the AC gate) --------------------------------------------------
    deck, _ = pilot.klt(["deck", "rules", "--deck", DECK], stage_dir, "evidence/deck.rules.json")
    drc, rc = pilot.klt(["drc", "gds/%s.gds" % cell, "--deck", DECK, "--pdk", pilot.PDK],
                        stage_dir, "evidence/%s.drc.klt.json" % cell, ok_rc=(0, 3))
    cov = drc.get("coverage", {})
    gds_sha = pilot.sha256_file(os.path.join(stage_dir, "gds/%s.gds" % cell))
    results["routed"]["drc"] = {
        "status": drc.get("status"), "violations": drc.get("violation_count"),
        "rules_checked": len(cov.get("rules_checked", [])),
        "rules_skipped": len(cov.get("rules_skipped", [])),
        "layers_in_stream_without_rules": cov.get("layers_in_stream_without_rules"),
        "deck_content_hash": deck.get("content_hash"),
    }
    results["routed"]["layout_sha256"] = gds_sha
    if not (drc.get("status") == "clean" and drc.get("violation_count") == 0):
        for v in (drc.get("violations") or [])[:12]:
            print("DRC %s: %s" % (v.get("rule"), json.dumps(v)[:400]), flush=True)
    assert drc.get("status") == "clean" and drc.get("violation_count") == 0, drc.get("status")
    assert (drc.get("provenance") or {}).get("input") == {
        "content_hash": "sha256:" + gds_sha, "role": "layout"}, drc.get("provenance")
    print("drc clean: %d rules checked, %d skipped (%s)" %
          (results["routed"]["drc"]["rules_checked"],
           results["routed"]["drc"]["rules_skipped"],
           deck.get("content_hash", "")[:22]), flush=True)

    # --- 6. extract + LVS against the cut sub-netlist --------------------------
    extract_args = ["extract", "gds/%s.gds" % cell, "--deck", DECK, "--pdk", pilot.PDK]
    for opt in extract_deck_options:
        extract_args += ["--deck-option", opt]
    extract_args += ["--pins", ",".join(interface_pins),
                     "-o", "extracted/%s.klt.spice" % cell]
    ext, rc = pilot.klt(extract_args, stage_dir, "evidence/%s.extract.klt.json" % cell,
                        ok_rc=(0, 3))
    assert ext.get("status") == "extracted", ext.get("status")
    # expected device counts derive from the cards: fingers sum per bare MOS
    # flavor, plus the stage's declared non-MOS devices
    want = dict(extra_device_counts or {})
    for inst in instances:
        model = cards[inst][1]
        if model.startswith(("nfet", "pfet")):
            key = model.split("_")[0]  # the extractor reports the bare flavor
            want[key] = want.get(key, 0) + int(cards[inst][2]["nf"])
    assert ext.get("device_counts") == want, (ext.get("device_counts"), want)
    got_pins = pilot.extracted_pins(os.path.join(stage_dir, "extracted/%s.klt.spice" % cell))
    assert sorted(got_pins) == sorted(interface_pins), (got_pins, interface_pins)
    results["extract"] = {"status": ext.get("status"), "device_counts": ext.get("device_counts"),
                          "pins": got_pins}

    lvs_req = pilot.lvs_request(
        cell, "gds/%s.gds" % cell, "ref/%s.klt.spice" % cell,
        {"combine_devices": lvs_combine_devices, "compare_parameters": lvs_compare_parameters},
        deck_options=dict(o.split("=", 1) for o in extract_deck_options) or None,
        declared_pins=interface_pins)
    with open(os.path.join(stage_dir, "evidence/%s.lvs.klt.request.json" % cell), "w") as f:
        json.dump(lvs_req, f, indent=2)
    lvs, rc = pilot.klt(["lvs", "evidence/%s.lvs.klt.request.json" % cell],
                        stage_dir, "evidence/%s.lvs.klt.json" % cell, ok_rc=(0, 3))
    results["lvs"] = {
        "status": lvs.get("status"), "error_count": lvs.get("error_count"),
        "mismatch_count": lvs.get("mismatch_count"),
        "counts": lvs.get("counts"),
        "category_error_counts": lvs.get("category_error_counts"),
        "layout_sha256": (lvs.get("environment") or {}).get("layout_sha256"),
    }
    if not (lvs.get("status") == "match" and lvs.get("error_count") == 0):
        for m in (lvs.get("mismatches") or [])[:12]:
            print("LVS %s: %s" % (m.get("category"), json.dumps(m)[:400]), flush=True)
    assert lvs.get("status") == "match" and lvs.get("error_count") == 0, lvs.get("status")
    assert results["lvs"]["layout_sha256"] == gds_sha, "lvs envelope GDS sha mismatch"
    print("lvs %s (errors %d, counts %s)" % (lvs.get("status"), lvs.get("error_count"),
                                             lvs.get("counts")), flush=True)

    # --- 7. negative control: same GDS, one reference parameter wrong ----------
    nc_text, ctl_fields = build_neg_control(cards, true_ref)
    ncenv, rc, nc_ref, nc_req, nc_out = pilot.run_neg_control(
        cell, ctl_fields["altered_parameter"], nc_text, lvs_req, stage_dir)
    cec = ncenv.get("category_error_counts") or {}
    ctl = dict(ctl_fields)
    ctl.update({
        "status": ncenv.get("status"), "error_count": ncenv.get("error_count"),
        "category_error_counts": cec,
        "device_property_errors": cec.get("device.property", 0),
        "klt_exit_code": rc,
        "layout_sha256": (ncenv.get("environment") or {}).get("layout_sha256"),
        "layout_sha256_matches_positive":
            pilot.layout_sha256_matches(ncenv.get("environment") or {},
                                        lvs.get("environment") or {}),
        "reference_netlist": nc_ref, "request": nc_req, "evidence": nc_out})
    ctl["tripped"] = pilot.control_tripped(ctl)
    results["negative_control"] = ctl
    if not ctl["tripped"]:
        raise SystemExit("negative control did not trip: %s=%s gave status=%s, "
                         "device.property errors=%d, layout unchanged=%s"
                         % (ctl["altered_parameter"], ctl["control_value"], ctl["status"],
                            ctl["device_property_errors"],
                            ctl["layout_sha256_matches_positive"]))
    print("negctl %s=%s: %s, device.property=%d, layout unchanged=%s"
          % (ctl["altered_parameter"], ctl["control_value"], ctl["status"],
             ctl["device_property_errors"], ctl["layout_sha256_matches_positive"]), flush=True)

    # --- 8. the stage's own further checks on the same, now verified, GDS -----
    if on_verified is not None:
        on_verified(results)

    with open(os.path.join(stage_dir, "results.json"), "w") as f:
        json.dump(results, f, indent=2)
    print("results.json written", flush=True)
    return results
