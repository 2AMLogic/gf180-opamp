#!/usr/bin/env python3
"""Offset closure study, step S0: the per-group mismatch selector and an offline
preview of the S1 requests (issue #652; spec/offset-closure-plan.md Sec. 4.3, 8).

NOTHING HERE SIMULATES OR SUBMITS. S1 is not authorized; this module has no
submit path, and `--dry-run` is its only mode. It writes the files S1 would
hand to `klt sim` into a scratch directory and prints the accounting.

Selector. The pinned deck gates every MOSFET's mismatch with one global,
`sw_stat_mismatch`, read by name inside the `nfet_03v3` / `pfet_03v3`
subcircuits. ngspice resolves that name through the calling scopes, innermost
first, so a wrapper subcircuit that sets its own `sw_stat_mismatch` overrides
the global for the one device inside it. `select_dut` edits an in-memory COPY
of the DUT: each of the eight MOSFETs calls its flavor's wrapper with `mm=1`
or `mm=0`. Geometry, nodes and device order are unchanged; the committed
netlist, the testbench (global switch on) and the PDK are not touched.

    python3 sim/offset-mc/closure_s1.py --dry-run [--out NEW_DIR]

The rule, thresholds and estimate are in `closure-study-preregistration.md`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run_offset_mc as r  # noqa: E402
from harness import find_pdk, logical_lines, sha256_text, stage_client_models  # noqa: E402

GROUPS = {"pair": ("xm1", "xm2"), "mirror": ("xm3", "xm4"), "rest": ("xm5", "xm6", "xm7", "xmb1")}
MOSFETS = tuple(d for g in GROUPS.values() for d in g)
#: selection -> (devices with mismatch on, Monte Carlo samples), plan Sec. 8 row S1
SELECTIONS = {**{g: (devs, r.MC_N) for g, devs in GROUPS.items()},
              "all-on": (MOSFETS, r.MC_N), "all-off": ((), r.CONTROL_N)}

FLAVORS = ("nfet_03v3", "pfet_03v3")
WRAP_SUFFIX = "_mmsel"
#: Every parameter the committed export sets on a MOSFET (forwarded verbatim).
FORWARDED = ("l", "w", "nf", "ad", "as", "pd", "ps", "nrd", "nrs", "sa", "sb", "sd", "m")
WRAP_MARK = "* ---- per-device mismatch gate (in-memory DUT copy; closure study S1) ----"

#: Sensitivity cross-check: W of each MOSFET, one at a time, by +/- 10 %.
SENS_STEPS = {"p10": 1.1, "m10": 0.9}
CAPACITY_WAIT_S = 600

#: Pre-submit estimate (plan Sec. 8 figures; arithmetic in the pre-registration).
RATE_LOW_S = 3688 / 13500  # unsharded grid, wall per unit
RATE_MID_S = 1600 / 4500  # "~ 1 600 s +/- 50 % scaled for 4 500 units"
RATE_HIGH_S = 1.5 * RATE_MID_S
REQUEST_OVERHEAD_S = 44  # launch + collection, record 20261018-130136-fbdbf60


# --------------------------------------------------------------------------
# Selector
# --------------------------------------------------------------------------


def wrapper_text() -> str:
    L = [WRAP_MARK]
    for f in FLAVORS:
        L += [f".subckt {f}{WRAP_SUFFIX} d g s b mm=0 " + " ".join(f"{p}={1 if p in ('nf', 'm') else 0}" for p in FORWARDED),
              ".param sw_stat_mismatch='mm'",
              f"x{f[0]}gate d g s b {f} " + " ".join(f"{p}={p}" for p in FORWARDED),
              f".ends {f}{WRAP_SUFFIX}"]
    return "\n".join(L) + "\n"


_MOS_LINE = re.compile(rf"^(X\S+)((?:\s+\S+){{4}})\s+({'|'.join(FLAVORS)}) ", re.I)


def select_dut(dut_text: str, enabled: tuple[str, ...]) -> str:
    """A COPY of the DUT with every MOSFET behind the gate: `mm=1` for `enabled`."""
    unknown = set(enabled) - set(MOSFETS)
    if unknown:
        raise ValueError(f"unknown device(s): {', '.join(sorted(unknown))}")
    out, seen = [], []
    for line in dut_text.split("\n"):
        m = _MOS_LINE.match(line)
        if m:
            dev = m.group(1).lower()
            seen.append(dev)
            line = f"{m.group(1)}{m.group(2)} {m.group(3)}{WRAP_SUFFIX} mm={int(dev in enabled)} {line[m.end():]}"
        out.append(line)
    if sorted(seen) != sorted(MOSFETS):
        raise RuntimeError(f"the DUT's MOSFETs {sorted(seen)} are not the eight the groups cover")
    return "\n".join(out) + "\n" + wrapper_text()


def unselect_dut(text: str) -> str:
    """The inverse edit: what `select_dut` was given, or something else if more than the gate changed."""
    body, mark, wrap = text.partition(WRAP_MARK)
    if mark + wrap != wrapper_text():
        raise RuntimeError("the mismatch gate definitions were altered")
    return re.sub(rf"{WRAP_SUFFIX} mm=[01] ", " ", body[:-1])  # the newline `select_dut` put before the gate


def width_dut(dut_text: str, device: str, scale: float) -> str:
    """A COPY of the DUT with one MOSFET's W scaled (the imbalance control's method, no gate)."""
    out, hits = [], 0
    for line in dut_text.split("\n"):
        if line.lower().startswith(device + " "):
            line, n = re.subn(r"(?<= W=)([\d.]+)u(?= )", lambda m: f"{float(m.group(1)) * scale:.6g}u", line)
            hits += n
        out.append(line)
    if hits != 1:
        raise RuntimeError(f"expected exactly one W on {device}, found {hits}")
    return "\n".join(out)


def effective_switch(tb_text: str, dut_text: str) -> dict[str, float]:
    """`sw_stat_mismatch` as each MOSFET of the DUT sees it, read from the written
    files: the innermost calling scope that sets it, else the testbench's value."""
    subs: dict[str, dict] = {}
    cur = None
    for ln in logical_lines(dut_text):
        low = ln.lower()
        if low.startswith(".subckt"):
            tok = low.split()
            cur = subs.setdefault(tok[1], {"defaults": dict(t.split("=") for t in tok[2:] if "=" in t), "local": None, "inst": []})
        elif low.startswith(".ends"):
            cur = None
        elif cur is not None and low.startswith(".param") and "sw_stat_mismatch" in low:
            cur["local"] = low.split("=", 1)[1].strip(" '\"")
        elif cur is not None and low.startswith("x"):
            cur["inst"].append(low)
    top = [ln for ln in logical_lines(tb_text) if re.match(r"\.param\s+sw_stat_mismatch\s*=", ln, re.I)]
    if len(top) != 1:
        raise RuntimeError("expected one global sw_stat_mismatch in the testbench")
    found: dict[str, float] = {}

    def walk(sub: str, params: dict[str, str], outer: str, path: tuple[str, ...]) -> None:
        d = subs[sub]
        value = outer if d["local"] is None else {**d["defaults"], **params}.get(d["local"], d["local"])
        for ln in d["inst"]:
            name = ln.split()[0]
            model = next((t for t in ln.split()[1:] if t in subs or t in FLAVORS), None)
            if model in FLAVORS:
                found[(path + (name,))[0]] = float(value)
            elif model:
                walk(model, dict(re.findall(r"(\w+)=(\S+)", ln)), value, path + (name,))

    walk("opamp_two_stage", {}, top[0].split("=", 1)[1].strip(), ())
    return found


# --------------------------------------------------------------------------
# The S1 inputs, written to scratch
# --------------------------------------------------------------------------


def _request(req: dict) -> dict:
    """Both request kinds: the host rule's capacity wait (2am#6872); the backend stays klt's decision."""
    return {**req, "batch": {"capacity_wait_s": CAPACITY_WAIT_S}}


def write_selection(out: Path, pdk, name: str) -> dict:
    """One selection's bench (global switch on, as committed) and its Monte Carlo request."""
    enabled, n = SELECTIONS[name]
    committed = r.load_dut_text()
    dut = select_dut(committed, enabled)
    if unselect_dut(dut) != committed:
        raise RuntimeError("the gated copy differs from the committed DUT by more than the gate")
    tb = r.materialise(out / name, pdk, dut_text=dut, mismatch=1, allow_changed=MOSFETS)
    return stage_client_models(_request(r.mc_request(tb, pdk, ["typical"], n, r.MC_SEED, r.MC_VARY)))


def write_sensitivity(out: Path, pdk) -> dict:
    """16 deterministic decks (8 MOSFETs x W +/- 10 %), mismatch off, no gate: one
    deck-list request. klt ships a deck verbatim, so its includes are relative and
    the model library is the executing host's `$PDK_ROOT` copy (as in Stage B)."""
    lib = f'"$PDK_ROOT/{pdk.variant}/{r.MODEL_LIB}"'
    decks = []
    for dev in MOSFETS:
        for step, scale in SENS_STEPS.items():
            uid = f"{dev}-w-{step}"
            work = out / "sensitivity" / uid
            tb = r.materialise(work, pdk, dut_text=width_dut(r.load_dut_text(), dev, scale), mismatch=0, allow_changed=(dev,))
            deck = [f"* offset closure S1 sensitivity: {uid}",
                    *(f".lib {lib} {s}" for s in ("typical", *r.PASSIVE_SECTIONS)),
                    f".temp {r.TEMP_C:g}", tb.read_text().replace(f"{work}/", "").rstrip("\n"), f".dc {r.SIM_ARGS}",
                    *(m["spice"] for m in r.MEASUREMENTS), ".end"]
            (work / "deck.cir").write_text("\n".join(deck) + "\n")
            decks.append({"id": uid, "deck": str(work / "deck.cir"), "outputs": []})
    return _request({"engine": "ngspice", "models": {"pdk": pdk.variant}, "decks": decks, "options": {"timeout_s": 300}})


def units_of(req: dict) -> int:
    return len(req["decks"]) if "decks" in req else req["monte_carlo"]["n"] * len(req["corners"]["process"])


def estimate(requests: int, units: int) -> dict[str, float]:
    """Wall seconds with the requests run one after another, capacity waits excluded."""
    return {k: units * rate + requests * REQUEST_OVERHEAD_S
            for k, rate in (("low_s", RATE_LOW_S), ("mid_s", RATE_MID_S), ("high_s", RATE_HIGH_S))}


def preview(out: Path, pdk) -> dict:
    """Write every S1 input under `out` (new or empty, outside the repository); returns the accounting."""
    out = out.resolve()
    if out.is_relative_to(r.REPO_ROOT):
        raise ValueError(f"{out} is inside the repository; the preview is scratch, not evidence")
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    reqs = {name: write_selection(out, pdk, name) for name in SELECTIONS}
    reqs["sensitivity"] = write_sensitivity(out, pdk)
    for name, req in reqs.items():
        (out / f"{name}.request.json").write_text(json.dumps(req, indent=2) + "\n")
    units = {name: units_of(req) for name, req in reqs.items()}
    total = sum(units.values())
    summary = {"step": "S1", "authorized": False, "submitted": False, "requests": len(reqs), "units": units,
               "total_units": total, "estimate": estimate(len(reqs), total), "dut_sha256": sha256_text(r.load_dut_text()),
               "pdk": pdk.version}
    (out / "preview.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Offset closure study S1: offline request preview (never simulates or submits).")
    ap.add_argument("--dry-run", action="store_true", help="required: write the proposed S1 inputs to scratch")
    ap.add_argument("--out", type=Path, default=None, help="new or empty directory outside the repository (default: a new temp dir)")
    args = ap.parse_args(argv)
    if not args.dry_run:
        ap.error("S1 is not authorized; only --dry-run exists (spec/offset-closure-plan.md Sec. 8)")
    out = args.out or Path(tempfile.mkdtemp(prefix="offset-closure-s1-"))
    try:
        s = preview(out, find_pdk())
    except ValueError as exc:
        ap.error(str(exc))
    for name, n in s["units"].items():
        print(f"  {name:<12} {n:>5} units  {out / (name + '.request.json')}")
    e = s["estimate"]
    print(f"{s['requests']} requests, {s['total_units']} units; estimated wall {e['low_s']:.0f}-{e['high_s']:.0f} s "
          f"(mid {e['mid_s']:.0f} s), capacity waits excluded; Spot price not recorded in this repo")
    print("PREVIEW ONLY: nothing was simulated or submitted; S1 is not authorized")
    return 0


if __name__ == "__main__":
    sys.exit(main())
