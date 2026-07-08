# Plan: Human-Readable Schematics (drawn wires, not label stubs)

**Goal:** produce a `.kicad_sch` where nets are shown as **drawn wires between
symbols** — a schematic a human can read and trace — instead of the current
*labels-only* "wall of labels" sheet. Keep everything the labels-only path
already earned: same netlist round-trip, editable in Eeschema, code stays the
single source of truth.

**Status:** design only. This is the follow-on to
`SCHEMATIC_INTEGRATION_PLAN.md` §7 — the "hard problem" it deferred. The
labels-only spike (`TRUTH.md` §8, 2026-07-06) is the foundation we build on.

> ### Read this first — "no stubs" is not the real requirement
> The literal ask ("remove the net-label stubs") is easy to state and easy to
> get wrong. Two facts from the spike log constrain the whole plan:
>
> 1. **SKiDL's wire router crashes.** `KeyError: 'pop from an empty set'` in
>    `schematics/route.py` `create_switchboxes → coalesce`, escaping
>    `auto_stub_fallback` (`TRUTH.md` §7). Setting `net.stub = True` on every net
>    is the *only* reason we get a valid sheet today — it bypasses that router.
> 2. **Even when it doesn't crash, its output is "a tangled mess"**
>    (`SCHEMATIC_INTEGRATION_PLAN.md` §4). Drawn wires on a bad layout are
>    *harder* to read than clean labels.
>
> So the goal decomposes into **two independent quality axes**, and you need
> both to get "human-readable":
> - **Connectivity rendering** — labels vs. drawn wires.
> - **Placement** — where symbols sit, how they're oriented, what's near what.
>
> A sheet with drawn wires but grid-dump placement is *less* readable than the
> labels-only sheet we already ship. This plan therefore treats routing and
> placement together, and never tries to draw wires for the nets that shouldn't
> be wires anyway (power/ground).

---

## 1. What we already have (and what's actually missing)

The labels-only generator proved these work end-to-end (`TRUTH.md` §8):

| Already working | Missing for "readable" |
|---|---|
| Symbol placement on a grid | *Good* placement (convention-based) |
| Embedded `lib_symbols` + per-symbol Footprint field | — |
| Reference designators stable across the mode switch | — |
| **Exact netlist round-trip** (`kicad-cli sch export netlist` ↔ SKiDL: same nets/refs) | — |
| Opens/edits in Eeschema; real `kicad-cli sch erc` | — |
| Pin stubs terminated by **net labels** | **Drawn orthogonal wires** between pins |

The problem narrows to: **emit wire geometry for the nets that should be wires,
without invoking the crashing router, and place symbols so the wires read
cleanly.** The netlist round-trip is our safety net — any approach must keep it
exact.

---

## 2. Candidate approaches

### Approach 1 — Fix/monkeypatch SKiDL's built-in router
Patch the crashing `coalesce`/`create_switchboxes` at **runtime** (monkeypatch
the function object after `import skidl`, *not* an on-disk edit — that sidesteps
the site-packages classifier + reinstall problem noted in `TRUTH.md` §2).

- **Pros:** if it worked, SKiDL would do placement *and* routing for us.
- **Cons:** (a) the crash is likely one of several in an effectively-abandoned
  module; (b) *even on success the output is tangled* — it doesn't get us
  "readable," only "wired"; (c) debugging someone else's switchbox algorithm is
  open-ended.
- **Verdict:** **diagnostic spike only, time-boxed.** Understanding *why* it
  crashes may inform Approach 2. Not a production path.

### Approach 2 — Hybrid stubbing (power/GND stay labels, router draws the rest)
Stub only the power/ground (and any very-high-fanout) nets; let SKiDL's router
draw wires for the remaining low-degree signal nets.

- **Rationale:** power rails are the highest-fanout nets — the most likely to
  blow up the switchbox router — *and* the nets that should be power
  symbols/labels in a readable schematic regardless. Removing them may both
  dodge the crash and improve the layout.
- **Pros:** matches real schematic convention; incremental; might just work.
- **Cons:** still leans on SKiDL's router for signal nets — may still crash or
  tangle. Unknown until spiked.
- **Verdict:** **high-value spike**, do early. If it produces clean signal
  wiring, it's a cheap partial win.

### Approach 3 — Our own wire post-processor (recommended backbone)
Ignore SKiDL's router entirely. Take the **placed, correct** labels-only
`.kicad_sch`, parse it (`kicad-skip`), and for each net below a degree
threshold, **draw orthogonal wires between the pin stub endpoints and delete
that net's labels**. Keep power/GND and any high-fanout net as labels/power
symbols.

- **Why it's tractable — this is not general autorouting:**
  - Placement is *already given* by SKiDL; we only do point-to-point Manhattan
    routing on an open sheet.
  - We *choose* which nets to draw and can **bail to a label** for any net that
    would route ugly. Hard nets never block us.
  - Connectivity is guaranteed by construction + verified by the round-trip.
- **Pros:** never touches the crashing code; **degrades gracefully**;
  deterministic; fully ours.
- **Cons:** we own a (small) router; naive routing can cross; readability still
  capped by placement (→ Approach 4).
- **Verdict:** **the recommended core.** It is literally "labels-only + a
  bounded, controllable wire-drawing pass."

### Approach 4 — Convention-based placement (force multiplier for 2 and 3)
Replace/augment SKiDL's grid with schematic conventions: **power at top, ground
at bottom, signal flow left→right, decoupling caps hugging their IC's power
pins, series parts inline, symbols oriented so pins face their wires.**

- **This is the axis that actually makes a schematic readable.** Clean wires on
  a good placement read well; the same wires on a grid-dump don't.
- **Cons:** general placement is hard — but *heuristic* placement for the common
  cases (decouplers-near-IC, power-up/gnd-down) is achievable, with grid
  fallback.
- **Verdict:** phase it in after the router works; start with the cheap, highest-
  value heuristics.

### Rejected
- **netlistsvg / external "netlist→pretty schematic" tools** — emit their own
  SVG (logic-diagram style), not editable `.kicad_sch`. Fails the "editable in
  Eeschema" requirement. (Could be a *review-only* image later; not the answer.)
- **Full graphical autoplacer + router** — the research-grade problem
  `SCHEMATIC_INTEGRATION_PLAN.md` explicitly declines. Out of scope.

**Recommendation:** Approach **3** as the backbone, seeded by Approach **2**'s
insight (power/GND are *always* labels/symbols), made readable over time by
Approach **4**. Approach **1** only as a throwaway diagnostic.

---

## 3. How the post-processor actually routes (so the plan is credible)

Input: the labels-only `.kicad_sch` — every pin has a short stub ending in a net
label at a known `(x, y)`. For each net we know every pin endpoint.

- **Degree-2 signal net:** draw an L- or Z-shaped orthogonal wire between the two
  pin endpoints; delete both labels. No junction needed.
- **Degree 3…K signal net:** lay a single horizontal **trunk** at a per-net
  `y`-offset, drop vertical **branches** to each pin, add **junctions** only at
  the same-net branch points; delete the net's labels. (A simple comb / single-
  trunk Manhattan tree — not a Steiner optimizer.)
- **Power/GND, or degree > K:** leave as label (Phase C: promote to a proper
  `power:VCC/GND/VEE` symbol + `PWR_FLAG`).

**Connectivity safety (the one real hazard).** KiCad connects by shared
endpoints/junctions. Rules that keep this correct:
- A junction is placed **only** where two segments of the **same** net meet.
- Different nets may **cross** freely — a crossing *without* a junction is not a
  connection and is perfectly readable. Give each net its own trunk `y` so
  same-net tees never accidentally land on another net's wire.
- **Correctness gate:** after post-processing, `kicad-cli sch export netlist`
  must round-trip to the *exact* SKiDL netlist (same nets, same refs). This is
  the identical check the labels-only spike already passed — we reuse the
  harness verbatim. If it drifts, the wire pass is wrong; fail loudly.

`kicad-skip` handles reading positions and, we believe, adding wire/junction
objects; **confirm write support in the spike** and fall back to appending
S-expr `(wire ...)` / `(junction ...)` blocks by hand if needed (the format is
stable in KiCad 7–10).

---

## 4. Scripts & changes

### New
- `scripts/schematic_wire_router.py` — the post-processor. In: labels-only
  `.kicad_sch` + the net→pin map. Out: a wired `.kicad_sch`. Config: degree
  threshold `K`, always-label net-name patterns (`VCC|GND|VEE|+\d|V\d+`).
- `scripts/place_conventions.py` (Phase D) — reorder/orient symbols by
  convention before the wire pass; grid fallback.

### Modified
- `gen_schematic.py` recipe (`GUIDE.md` §9) — after `generate_schematic()` with
  stubs, invoke `schematic_wire_router.py`; add `--labels-only` / `--wires`.
- `render_preview.py` / `export_fab.py` — unchanged interface; they consume
  whatever `.kicad_sch` exists (SVG/PDF review, fab zip).

### Driver
- Folds into the `schematic` target that `SCHEMATIC_INTEGRATION_PLAN.md`
  Phase 1/2 already specifies — add a `--wires` switch there rather than a new
  target. Default mode is an open decision (§7).

---

## 5. Risks

| Risk | Mitigation |
|---|---|
| **Accidental connection** from a mis-placed junction / overlap | Junction only within a net; per-net trunk offsets; **netlist round-trip gate** catches any drift. |
| `kicad-skip` can't add wires/junctions cleanly | Spike it first; fall back to hand-rolled S-expr append (format is stable). |
| Wires read worse than labels because placement is a grid-dump | Keep `--labels-only` as a first-class, safe mode; land Approach 4 before calling it "readable"; user can always hand-edit. |
| Scope creep into a general autorouter | Hard cap: degree ≤ K only; anything else stays a label. Non-negotiable. |
| ERC "insufficient drive current" noise persists | Phase C emits `power:*` symbols + `PWR_FLAG`, fixing it at the source (`TRUTH.md` §5 item 1). |
| `.kicad_sch` format churn | Pin KiCad 10; SKiDL writes 20230409; "convert on save" banner is benign. |

---

## 6. Phased implementation

**Phase A — Spikes (decide the backbone). Days.**
- **A1** Diagnose the SKiDL router crash via runtime monkeypatch (time-boxed —
  understand, don't fix).
- **A2** Hybrid-stub spike: stub only `VCC/GND/VEE`, let SKiDL route signal nets
  on `opamp_gain_stages`. Does it run? Is it readable?
- **A3** `kicad-skip` write spike: add a wire + junction to a labels-only sheet,
  round-trip the netlist. *Expected outcome: A3 works → Approach 3 backbone.*

**Phase B — Post-processor, degree-2 nets. Days.**
Draw wires for 2-pin signal nets, delete their labels; everything else stays
labels. Round-trip gate on all 4 example circuits (`example_blinky`,
`regulator_3v3`, `attiny85_breakout`, `opamp_gain_stages`). Ship behind
`--wires`.

**Phase C — Degree ≤ K nets + power symbols + clean ERC.**
Trunk-and-branch routing with correct junctions; promote power/GND to `power:*`
symbols + `PWR_FLAG` (kills the advisory ERC warnings); high-fanout stays label.

**Phase D — Placement conventions (the readability payoff).**
Decouplers-near-IC, power-up / ground-down, left→right signal flow, symbol
orientation. Grid fallback for anything unrecognized.

**Phase E — Wire into `pcb.ps1`.**
Merge with `SCHEMATIC_INTEGRATION_PLAN.md` Phase 1/2's `schematic` target; add
`--wires`/`--labels-only`; schematic PDF into the fab package.

---

## 7. Open decisions for you

1. **v1 readability bar:** accept **"drawn wires for simple nets, labels/power
   symbols for power + complex nets"** as "readable," with full drawn wiring as
   a stretch goal? *Recommend: yes — full auto-wiring of arbitrary circuits is
   the research problem we're not solving.*
2. **Router ownership:** build our own post-processor (Approach 3) vs. invest in
   fixing SKiDL's? *Recommend: our own — robust, graceful, deterministic.*
3. **Default mode of the `schematic` target once shipped:** safe `--labels-only`
   default (never crashes, always valid) or `--wires` default (nicer, more
   moving parts)? *Recommend: labels-only default until Phase D lands, then
   flip.*
4. **Degree threshold `K`** for "draw vs. label" (start at 3–4?).
5. **Power rendering:** `power:*` symbols + `PWR_FLAG` (also fixes ERC noise) vs.
   plain global labels? *Recommend: symbols + PWR_FLAG.*

---

## 8. Bottom line

- The labels-only spike already de-risked everything *except* wire geometry and
  placement. Those are the two axes of "readable," and you need both.
- **Don't try to make SKiDL's wire router work** — it crashes, and its clean
  output is still a tangle. Own a small, bounded post-processor instead: it draws
  wires only for the easy nets and **falls back to a label** for anything hard,
  so it can never crash and never lie.
- **Power and ground stay labels/power symbols** — that's not a compromise,
  it's how readable schematics are actually drawn (and it fixes the ERC noise).
- **The netlist round-trip is the contract.** Every wire pass must re-emit the
  exact same netlist; that single check makes the whole thing safe to ship.
- **Placement (Phase D) is where "readable" is really won.** Land the router
  first, then invest there.

*(When any of this is implemented, add a dated entry to `TRUTH.md` per its
maintenance rule, and update `SCHEMATIC_INTEGRATION_PLAN.md` §7 — this plan
supersedes its "labels-only is the answer" conclusion for the readable case.)*
