# layout/opamp_two_stage — the full op-amp core (issue #241)

All ten devices of `design/netlist/opamp_two_stage.spice` in one placed, routed
and labelled cell: DRC clean, LVS matched and ERC clean. The signoff record
cites these reports for T1 items 2, 3, 4 and 11
([`manifests/README.md`](../../manifests/README.md)).

**What this does not show.**

- Parasitic extraction and post-layout simulation are not here: they are
  [`sim/post-layout/`](../../sim/post-layout/README.md) (issue #279), which
  extracts this GDS and re-runs the ratified-row benches. Nothing in this
  directory depends on them.
- There is no density fill, and the density rules fail without it.
- There is no electromigration or IR-drop analysis.
- Antenna rules are covered only by the PDK's DRC deck, on this cell alone. It
  reports no antenna violation. The nets that leave the cell need checking again
  at chip level.
- The Area row in `spec/target-spec.md` is still `[TBD]`. The size below is a
  measurement, not a ratified area.

## Regenerate

Follow the [shared regeneration setup](../README.md#regeneration-setup), then
run this command from the repository root:

```
layout/opamp_two_stage/regen.sh
```

It takes about 15 seconds and runs no simulation. It rebuilds `gds/`, `ref/`,
`extracted/`, `evidence/` and `results.json`, and stops at the first check that
fails. Besides the shared setup it needs a `klayout` 0.30.12 binary on `PATH`,
which runs the PDK's own decks from `~/.ciel/gf180mcuD/libs.tech/klayout/tech/`.

Two runs from a clean checkout gave the same GDS (sha256
`723c0fdd22de040eba0096c76c94b0638675413f5b696f5eccf967b4395ed46c`) and the
same `results.json`. Only the wall-clock `timing` block in
`evidence/opamp_two_stage.extract.klt.json` changes between runs.

## Results

| Check | Result |
|---|---|
| Routing | 10 of 10 nets routed, 6 pins labelled |
| Size | 88.98 x 25.48 µm bounding box, 0.002267 mm² |
| DRC, klt curated deck | **clean**; 80 rules checked, 47 skipped |
| LVS, klt's engine | **match**, 0 errors: 10/10 nets, 50/50 devices (counted per finger), 6/6 pins |
| LVS control: XM5 `W` 6u → 12u in the reference only | **mismatch**, 2 `device.property` errors on the same GDS |
| ERC, supplies and ties | **clean**: 1 island each for `vdd` and `vss`, no unlabelled Metal1 or Metal2, n-well and substrate ties both checked, nothing skipped |
| ERC control: n-well tie declared on `vss` | **violations**: 2 `erc.missing_tie`, one per n-well |
| ERC control: `vss` rail cut in a scratch copy | **violations**: `erc.unlabelled_conductor`, reported under both supplies |
| DRC, PDK deck | only the seven density rules explained below |
| LVS, PDK deck | **match**, 0 errors: 10/10 nets, 10/10 devices |
| MIM plates, from the extracted netlist | bottom `nz`, top `n2`, as [DR-0011](../../spec/decision-records/0011-metal-stack-and-mim-orientation.md) requires |

The curated deck is the pass/fail gate, by the operator's ruling on #282. The
regeneration also stops if the PDK deck reports any rule outside the density
list.

### What the curated DRC deck does not cover

From `evidence/opamp_two_stage.drc.klt.json`:

- **47 rules skipped**, all because the layout has no shapes they apply to, such
  as 5 V/6 V devices, deep n-well, BJTs, fuses, ESD, pads, the 6-metal
  `MetalTop` layer and the guard-ring marker.
- **`layers_in_stream_without_rules`** is `36/10`, `42/10` and `46/10`. These
  hold the pin labels.
- **Two gaps the PDK deck covers.** The curated deck checks Metal5 as an inner
  metal at 0.28 µm
  ([klayout-tools#10758](https://github.com/2AMLogic/klayout-tools/issues/10758)),
  and it misses a lead that runs too close to its own MIM plate
  ([klayout-tools#10759](https://github.com/2AMLogic/klayout-tools/issues/10759)).
  This layout is drawn to the PDK's limits for both: 0.44 µm wide on Metal5, and
  1.2 µm from the MIM's bottom plate.

### PDK deck: the density rules

`DCF.1b` (active), `M1.4` to `M5.4` and `MT.3` (Metal1 to Metal5 and top metal)
each report once. They set a minimum coverage, 25% for active and 30% for metal,
over the whole die. A core without fill cannot meet them. Fill is added at chip
level, so it is out of scope here. The poly density rule `PL.8` passes, and the
regeneration would accept it if a later floorplan failed it.

### LVS settings

- **Fingers are compared one by one** (`combine_devices: false`). With folding
  on, the pinned klt sometimes left the fingers unfolded: 2 of 24 trial runs on
  the same input gave 50 devices instead of 10. Without folding, 24 of 24 runs
  were identical. The PDK deck folds them and matches the ten schematic devices.
- **`mismatch_count` is 6 on the matching run.** All six are warnings, for
  parameters the engine does not compare and an unused device class. The check
  is `status: match` with `error_count: 0`.
- **Compared parameters** are W and L for the MOS devices, plate area for the MIM,
  and L and W for the resistor. The MIM's `C` and the resistor's `R` are not
  verified, because the reference carries only placeholders for them.
- **The PDK deck reports no layout pins**, so the pin match rests on klt's own
  engine. Its reference is the same netlist with the MIM model renamed to
  `cap_mim_2f0fF`, the deck's name for it.

## Placement

The block parameters come from the two sub-block tools
([`first_stage`](../first_stage/README.md), [`output_stage`](../output_stage/README.md)),
which derive them from the schematic. This directory adds the floorplan and the
routing.

| Block | Devices | Position | Orientation |
|---|---|---|---|
| `in` | XM1, XM2 | bottom left | as generated |
| `load` | XM3, XM4 | above `in`, on the same columns | flipped, sources up |
| `m5`, `mb1`, `m7` | XM5, XMB1, XM7 | bottom row, in that order | as generated |
| `m6` | XM6 | above `m7`, right edges aligned | flipped, sources up |
| `cc` | XCC | right | rotated 180° |
| `rz` | XRZ | right, below `cc` | as generated |

The `vss` rail runs below the NMOS row and the `vdd` rail above the PMOS row.

### Matching the placement supports

- **Input pair XM1/XM2 and load XM3/XM4**: each is a common-centroid cross-quad,
  drawn by the `diff_pair` generator.
- **Bias mirror XM5/XMB1/XM7**: the three are adjacent, in the same orientation,
  with the diode XMB1 in the middle and equal 1.56 µm gaps. All fingers have the
  same W (3 µm) and L (2 µm), so the 1:1:6 ratio is a finger count.

The mirror is **not** common-centroid, has no dummy fingers and is not
interdigitated. No mismatch figure is claimed for any of these groups.

## Routing

| Net | Layers | Width (µm) |
|---|---|---|
| `vdd`, `vss` | Metal2 | 1.0 rails, 0.42 to XM5, XMB1, XM6 and XM7, 0.28 inside the load |
| `vout` | Metal3 | 0.6 |
| `n2` | Metal3, Metal4, then Metal5 to the MIM's top plate | 0.28; 0.44 from XM6's gate to the MIM |
| `n1` | Metal3, Metal2 | 0.28 |
| `nz` | Metal4 | 0.28 |
| `tail`, `ibias` | Metal2 | 0.28 |
| `vinn`, `vinp` | Metal3, Metal4 | 0.28 |

Each routed terminal is contacted at one port, so all of a device's source or
drain current enters through one via stack. Nothing here checks that against a
current limit.

## ERC setup

`evidence/opamp_two_stage.erc-supply.spec.json` declares the conductor stack
from poly to Metal5, both supplies, and one tie per bulk: n-well to `vdd` and
substrate to `vss`. The deck has no p-well layer, so the substrate is declared
as everything outside the n-well.

`klt erc` counts only islands that carry a supply's label, so by itself "one
island" would miss a severed, unlabelled piece of a rail. LVS misses it too,
because the pieces of `vss` still meet through the substrate. Both supplies
therefore declare `roles` on Metal1 and Metal2, the layers they are drawn on,
which makes any unlabelled conductor there a finding. All ten nets are labelled,
so only a severed piece can trigger it.

Two controls must fail on every regeneration:

- The n-well tie is declared on `vss`, against the same GDS.
- The `vss` rail is cut between XM5 and XMB1 in a scratch copy. Its result is in
  `results.json` under `erc.severed_rail_control`; the cut copy is not kept.

`klt erc` exits with 4 on the clean run because `--findings-only` leaves klt's
own antenna check out.

## Files

- `regen.sh`, `tools/opamp_two_stage.py`: the recipe. It uses the shared
  pipeline in `layout/pilot/tools/stage.py`.
- `tools/test_opamp_two_stage.py`: offline tests. They replay the recipe on the
  committed reports and check that each of its checks can fail.
- `gds/`: the eight generated blocks and the composed `opamp_two_stage.gds`.
- `ref/`: the schematic's ten device cards, the LVS control's copy
  (`.negctl-w`) and the PDK deck's copy (`.pdk`).
- `extracted/`: the netlist klt extracts from the layout.
- `evidence/`: every request and report behind the table above.
- `results.json`: the summary the regeneration writes.

CI cannot rerun the regeneration. It runs `layout/check_stage_evidence.py`,
which checks that every report describes the committed GDS, that the ERC specs
and the LVS reference are the ones the reports used, and that the reference
still has the schematic's device cards.
