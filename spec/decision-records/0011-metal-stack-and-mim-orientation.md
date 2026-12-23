# 0011: Metal stack `gf180mcuD`; the Miller capacitor's bottom plate on `nz`

- **Status**: **proposed** in the PR that closes #241; in force once that PR
  merges. It sets no spec value and changes no `spec/target-spec.md` row.
- **Date**: 2026-12-23
- **Decided by**: Builder, issue #241, which asks for this record. This is not
  an operator ruling.
- **Related**: #241 (the full core layout), #77, #328 and #424 (the pilot and
  the two sub-blocks), #279 (parasitic extraction),
  [`layout/opamp_two_stage/`](../../layout/opamp_two_stage/README.md),
  [2AMLogic/klayout-tools#10758](https://github.com/2AMLogic/klayout-tools/issues/10758)

## Context

The pilot and the two routed sub-blocks used `gf180mcuD` without a record, and
their READMEs left the orientation of the Miller capacitor XCC to #241. This
record settles both for the full core.

XCC sits between `n2` and `nz` in `design/netlist/opamp_two_stage.spice`:

- `n2` is the first stage's output and the gate of the PMOS output device XM6.
- `nz` joins XCC to the series resistor XRZ (`ppolyf_u_1k`, 2 µm x 22 µm),
  whose other end is `vout`.

XCC's card lists `n2` first. klt's extractor lists the plates as (BOT, TOP),
so drawing the card's order as written puts `n2` on the bottom plate, which is
what the pilot and `layout/output_stage/` do.

## Decision

### (a) Metal stack

The layout uses the PDK variant **`gf180mcuD`**: five metal levels (5LM), the
11K top-metal option, and MIM option B.

- The schematic's capacitor model is `cap_mim_2f0_m4m5_noshield`, a MIM between
  Metal4 and Metal5. Option B on a 5-metal stack is the option that draws it.
- `sim/` and `layout/` already pin this variant, so models and geometry come
  from the same one.

Metal5 is therefore the top metal, and the top-metal rules apply to it: at
least 0.44 µm wide (`MT.1`) and 0.46 µm apart (`MT.2a`) in the PDK's deck.
klt's curated deck checks Metal5 at 0.28 µm for both (klayout-tools#10758), so
routes on Metal5 are drawn to the PDK's values and the PDK deck is run to
confirm it.

### (b) MIM plate orientation

**The bottom plate (Metal4) is on `nz` and the top plate (Metal5) is on `n2`.**

The bottom plate lies between the top plate and the substrate, so it carries
most of the capacitor's parasitic capacitance to the substrate, and substrate
noise couples mainly into it. The PDK model `cap_mim_2f0_m4m5_noshield` has two
terminals and does not include that parasitic.

- On `n2`, the parasitic would load the high-impedance output of the first
  stage, and substrate noise would land on XM6's gate, where the second stage
  amplifies it.
- On `nz`, the same parasitic sits behind XRZ on the output side. `nz` is the
  lower-impedance of the two nodes.

The schematic netlist does not change: the model is symmetric in its two
terminals.

LVS cannot check this choice. With XCC's terminals swapped in the reference,
both klt's engine and the PDK's LVS deck still report a match.
`layout/opamp_two_stage/regen.sh` therefore reads the extracted netlist and
stops unless the plates are (BOT = `nz`, TOP = `n2`).

## Alternatives considered

- **Bottom plate on `n2`**, as the pilot and `layout/output_stage/` draw it.
  Rejected for the reasons in (b). Those two layouts stay as they are: they are
  sub-block evidence and make no orientation claim.
- **`gf180mcuC`** (5LM, 9K top metal, option B). It also supports the MIM
  model. Rejected because it gains nothing here and would split the layout from
  the variant `sim/` uses.

## Consequences

- The size of the bottom-plate parasitic, and its effect on phase margin, are
  **not known yet**. The reason in (b) is qualitative. #279 extracts the
  parasitics and measures the change; if that result argues for the other
  orientation, a later record supersedes this one.
- `layout/output_stage/` draws `nz` on Metal5 at 0.28 µm and fails `MT.1` in
  the PDK deck. The full core does not reuse that route.
- The Area row in `spec/target-spec.md` stays `[TBD]`. The core's measured
  bounding box (0.002267 mm²) is an input to ratifying it, not a decision here.
