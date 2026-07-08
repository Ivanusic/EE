# Plan: Add an Editable Graphical Schematic to the Pipeline

**Goal:** let a user open, edit, and own a real graphical **schematic** in a
free open-source tool, as a first-class stage of the pipeline — while keeping
the Claude/code-first authoring that already works.

**Status:** design only for the *pipeline integration* (source-mode switching,
`pcb.ps1` targets — none of that is implemented yet). **But the hard spike is
done (2026-07-06):** SKiDL's `generate_schematic()` *does* produce a usable,
editable `.kicad_sch`, so Phase 2's "the hard problem" is largely retired. See
the **Spike result** box below and §7. Load-bearing tool capabilities were
verified against the installed toolchain (see §4).

> ### ✅ Spike result (2026-07-06) — code → editable schematic WORKS
> Ran `skidl.generate_schematic()` (skidl 2.2.3, KiCad-10 bundled Python) on
> `opamp_gain_stages`. Findings:
> - It emits **modern S-expr `.kicad_sch`** (format 20230409, KiCad 7/8) with
>   embedded `lib_symbols` and per-symbol **Footprint** fields — no legacy `.sch`,
>   no `kicad-cli sch upgrade` needed. Opens in Eeschema; round-trips to the
>   **exact same netlist** as SKiDL's own (verified: same 11 nets, 16 refs).
> - **The wire autorouter is unusable**: it crashes with `KeyError: 'pop from an
>   empty set'` in `schematics/route.py` `create_switchboxes → coalesce` (both
>   default and `auto_stub=True`), and the crash escapes `auto_stub_fallback`.
> - **The label-based generator this plan recommended (§7) is the answer, and
>   it's trivial to trigger:** set `net.stub = True` on every net before calling
>   `generate_schematic()`. That yields a correct, always-valid, editable
>   labels-only sheet without ever invoking the broken router. No custom S-expr
>   writer or `kicad-skip` needed — SKiDL's own generator suffices.
> - Reach the circuit via `builtins.default_circuit` (there is no
>   `skidl.default_circuit`); call the **module-level** `skidl.generate_schematic`.
>
> **Net effect on this plan:** Phase 2 is no longer "80% of the risk." The
> remaining work is the cheap plumbing (Phase 1 + a `schematic`/`edit` target),
> not building a generator. See `GUIDE.md` §9 for the runnable recipe and
> `TRUTH.md` §8 for the engineering log.

---

## 1. The core tension (read this first)

Today the **SKiDL Python code is the single source of truth**. It generates the
netlist and the board. There is no graphical schematic.

A graphical schematic introduces a hard question: **who owns the electrical
intent?** The problem is that graphical edits — dragging symbols, drawing wires,
adding a part in Eeschema — **cannot be losslessly pushed back into Python**.
Placement and wire geometry have no representation in SKiDL. So:

> You cannot have SKiDL code *and* a hand-edited schematic both be "live"
> sources at the same time without a full bidirectional round-trip engine
> (a research-grade problem we are explicitly **not** solving).

Every viable design is really a choice about **ownership and handoff**. That is
the heart of this plan.

---

## 2. Tool choice: KiCad Eeschema

**Recommendation: use KiCad's Eeschema** (already installed with KiCad 10).

Why it wins:
- **Native interop** with everything downstream — `.kicad_sch` ↔ netlist ↔ board
  all speak the same KiCad formats; no lossy conversions.
- **Already scriptable headless**: `kicad-cli sch export {netlist,pdf,svg,bom}`,
  `kicad-cli sch erc`. Verified present (§4).
- **Symbol libraries already configured** (sym-lib-table, 222 libs) from the
  current setup.
- **Real ERC** — pin-type/power-flag checking, strictly better than SKiDL's ERC.

Alternatives considered and rejected:
| Tool | Why not (for this pipeline) |
|---|---|
| **Xschem** | Excellent for SPICE/analog, but netlist/symbol formats don't match KiCad; heavy bridge work. |
| **gEDA/gschem** | Effectively unmaintained; awkward KiCad interop. |
| **Horizon EDA / LibrePCB** | Good tools, but their own DB/formats — we'd be re-plumbing the *whole* backend, not just adding a schematic. |
| **Raw `.kicad_sch` only (no editor)** | That's just a file format, not a tool the user "edits" — Eeschema *is* the editor for it. |

Using Eeschema means the "free OSS schematic tool I can edit myself" is the same
KiCad the user already uses to view/edit the PCB. One tool, one project.

---

## 3. The unifying mental model: the netlist is the contract

The clean way to think about this: **the KiCad netlist is the universal
interface.** Multiple producers, one consumer.

```
   PRODUCERS of intent                       CONTRACT            CONSUMER
   ───────────────────                       ────────            ────────
   SKiDL code  ──generate_netlist──┐
                                   ├──►   <name>.net   ──kinet2pcb -i──►  board
   Eeschema (.kicad_sch) ──────────┘        (KiCad
     via `kicad-cli sch export netlist`     netlist)
                                                                       │
   SKiDL code ──generate_schematic──►  .kicad_sch  (seed for editing)  │
                                                                       ▼
                                                       autoroute → check → fab
```

Two facts make this work (both **verified**, §4):
1. `kinet2pcb -i <netlist> -o <board>` builds a board from a **netlist file** —
   so anything that can emit a KiCad netlist can drive the board stage.
2. `kicad-cli sch export netlist` emits that netlist from a `.kicad_sch`.

So adding a schematic is mostly about **wiring a second netlist producer**
(Eeschema) into a contract the board stage already understands.

---

## 4. Verified building blocks (what the installed tools already give us)

| Capability | Command / API | Verified |
|---|---|---|
| Netlist from schematic | `kicad-cli sch export netlist <f>.kicad_sch` | ✅ subcommand exists |
| Real ERC on schematic | `kicad-cli sch erc <f>.kicad_sch` | ✅ |
| Printable schematic | `kicad-cli sch export pdf` / `svg` | ✅ |
| **Board from netlist file** | `kinet2pcb -i <f>.net -o <f>.kicad_pcb -w` | ✅ `main()` + `parse_netlist()` + `kinet2pcb.exe` |
| Code → schematic seed | SKiDL `generate_schematic()` (**stub all nets first**) | ✅ **spike done (2026-07-06)** — emits editable KiCad-7/8 `.kicad_sch` with footprints; round-trips to same netlist. Wire autorouter crashes, so use labels-only (see box above / §7). |
| Code → SVG schematic | SKiDL `generate_svg()` | ⚠️ exists; review-only image, not editable |

~~The one **unverified risk** is the quality/format of SKiDL's
`generate_schematic()`~~ — **resolved**: it works (labels-only). The remaining
risk is now only the pipeline plumbing (source-mode switch, targets), not the
generator. See §7.

---

## 5. Recommended architecture: "handoff ownership" (two modes, one switch)

Support **two explicit per-design modes**, with a one-way promotion between them.
This avoids both failure modes (silent clobbering of hand edits, and pretending
we have round-trip sync).

**Mode A — Code-owned (default, Claude-first):**
- SKiDL `.py` is the source. Pipeline: `.py` → netlist → board (today's flow).
- `schematic` target *generates* `<name>.kicad_sch` from the code as a
  **read-derived view** for review/printing. Regenerated freely; not edited.

**Mode B — Schematic-owned (after you hand-edit):**
- `<name>.kicad_sch` is the source. Pipeline: `.kicad_sch` →
  `kicad-cli sch export netlist` → `kinet2pcb -i` → board.
- The `.py` is frozen (kept as history). Re-running SKiDL generation is
  refused unless you explicitly reset.

**The switch:** a tiny per-project state file
`projects/<name>/source.json` → `{"source": "skidl" | "schematic"}`.
Every driver reads it and branches. Promotion is explicit:

```
pcb.ps1 schematic <name>     # Mode A: generate .kicad_sch view from code
pcb.ps1 edit <name>          # open .kicad_sch in Eeschema
pcb.ps1 promote <name>       # switch to Mode B: schematic now owns intent
pcb.ps1 reset-source <name>  # (guarded) go back to code-owned, discards sch edits
```

Then `pcb.ps1 all <name>` does the right thing for the current mode.

### Why this over the alternatives
- **Schematic-first-always** (drop SKiDL from authoring): conceptually cleanest
  (one source), but Claude authoring raw `.kicad_sch` S-expressions is far
  harder and more error-prone than authoring SKiDL. We'd lose the tool's best
  feature. *Rejected as default, but Mode B basically is this once promoted.*
- **Dual-live / round-trip**: the holy grail, but requires reconstructing code
  from graphical edits. Out of scope; high risk; not worth it. *Rejected.*

---

## 6. Pipeline changes required

### New scripts
- `scripts/generate_schematic.py` — SKiDL circuit → `<name>.kicad_sch`
  (the hard part; see §7).
- `scripts/schematic_to_board.py` — `.kicad_sch` → netlist (`kicad-cli`) →
  board (`kinet2pcb -i`) → outline (reuse existing `add_board_outline`).
- `scripts/source_state.py` — read/write `projects/<name>/source.json`; helpers
  the drivers use to branch on mode.

### Modified scripts
- `build_board.py` — branch on mode: Mode A = today's `generate_pcb`; Mode B =
  delegate to `schematic_to_board.py`. Keep the outline step shared.
- `check_design.py` — Mode B uses `kicad-cli sch erc` (real ERC) instead of
  SKiDL ERC; Mode A keeps SKiDL ERC. DRC unchanged.
- `export_fab.py` — optionally add `kicad-cli sch export pdf` (schematic PDF) to
  the fab package.
- `render_preview.py` — add a schematic SVG/PDF preview
  (`kicad-cli sch export svg`) so Claude can show the schematic inline, not just
  the board.

### Driver targets (`pcb.ps1` + `Makefile`)
`schematic`, `edit`, `promote`, `reset-source`, and mode-aware `board`/`all`.

### Config plumbing already done that we reuse
- `sym-lib-table` is installed (symbols resolve in Eeschema).
- `fp-lib-table` fix (footprints resolve for netlist→board).
- KiCad-on-D: junction + same-drive rule still apply.

---

## 7. The hard problem: generating an editable `.kicad_sch`

This is where 80% of the risk and effort live. Auto-generating a schematic means
placing symbols **and** connecting them, and connection is the hard part.

**Step 0 — Spike: DONE (2026-07-06), see the Spike-result box at the top.**
Outcome in brief: `generate_schematic()` emits modern S-expr `.kicad_sch` (KiCad
7/8, format 20230409) with embedded `lib_symbols` and Footprint fields, and it
round-trips to the same netlist. The layout is a tangled mess *if* you let it
draw wires — and worse, the wire router **crashes** (`KeyError` in
`create_switchboxes`). So the "if it's poor (likely)" branch below is the one we
take — but SKiDL implements it for us: **set `net.stub = True` on every net**,
and its own generator produces the label-based schematic directly. No custom
writer required.

**The label-based approach (what we use).** The trick that makes this tractable:

> Don't auto-route wires. Place each symbol on a grid, put a short pin stub on
> each pin, and attach a **net label** (local or global) naming the net. KiCad
> connects by label name, not geometry.

Result: an electrically-correct, always-valid, hand-editable schematic. It looks
like a "wall of labels," but the user can then draw real wires and delete labels
incrementally in Eeschema. For a code-first tool this is the pragmatic sweet
spot. Implementation aids:
- **`kicad-skip`** (pip) — read/write `.kicad_sch` objects; or hand-roll the
  S-expr writer (the format is documented and stable in KiCad 7–10).
- Must emit `lib_symbols` (KiCad 7+ embeds symbol defs in the sheet), the
  **Footprint** field per symbol, and reuse SKiDL's reference designators so
  refs stay stable across the mode switch.

**Non-goals for v1:** pretty layout, hierarchical sheets, bus/wire routing,
symbol rotation optimization. Ship "correct and editable" before "beautiful."

---

## 8. Other risks & how to handle them

- **Reference-designator drift.** Refs must match across schematic/netlist/board.
  Reuse SKiDL refs in the generator; in Mode B, let Eeschema's annotation own
  them. Add a check that refs are unique and stable.
- **`.kicad_sch` format churn.** Pin to KiCad 10's schema; use
  `kicad-cli sch upgrade` defensively on any imported/legacy file.
- **Power-flag ERC noise.** With a real schematic we can finally fix the
  "insufficient drive current" warnings properly by placing `PWR_FLAG` symbols
  on supply nets (in the generator, or a helper). Better than suppressing.
- **Footprint fields missing** → netlist has no footprints → `kinet2pcb -i`
  fails. The generator must always write the Footprint field; add an assertion.
- **Two boards diverging.** Only one mode owns a design at a time; the
  `source.json` switch enforces it. Never build from both paths silently.
- **Manual PCB edits vs regeneration** (pre-existing issue) still applies:
  re-running `board` overwrites hand PCB work. Document; consider a `board.lock`.

---

## 9. Phased implementation

**Phase 1 — Schematic-first plumbing (low risk, high value).**
Everything except SKiDL→schematic generation. Lets a user (or Claude writing
`.kicad_sch`) hand-author/edit a schematic and run it through to a board.
- `schematic_to_board.py` (`kicad-cli sch export netlist` → `kinet2pcb -i`).
- `source.json` state + mode branching in `build_board`/`check`.
- Real ERC via `kicad-cli sch erc`; schematic PDF/SVG in preview/fab.
- Driver targets `edit`, `promote`. Validate: hand-draw a 2-part schematic →
  full board + fab.
- *Deliverable:* a design can be built from an edited `.kicad_sch` end-to-end.

**Phase 2 — Code → schematic seed (the hard part).**
- Spike `generate_schematic()`; if inadequate, build the label-based generator
  (`generate_schematic.py`) with embedded `lib_symbols` + Footprint fields.
- Validate on all 3 example circuits: generated schematic → netlist → board must
  match the SKiDL-direct board (same nets, 0 ratsnest).
- *Deliverable:* `pcb.ps1 schematic <name>` produces an editable schematic from
  Claude-authored code; `promote` hands it off.

**Phase 3 — Polish.**
- `PWR_FLAG` injection to clean ERC; nicer grid/grouping (decoupling caps near
  their IC); optional hierarchical sheets for reusable blocks; schematic in the
  fab zip; guardrails (`reset-source`, board lock).

---

## 10. Open decisions for you

1. **Default ownership:** keep **code-first with generated schematic (Mode A
   default) + handoff**? Or go **schematic-first always** (simpler mental model,
   weaker Claude authoring)? *Recommendation: Mode A default + handoff.*
2. **Schematic quality bar for v1:** is a correct-but-ugly **label-based**
   schematic acceptable as the first cut, with drawn wires as a Phase-3 nicety?
   *Recommendation: yes.*
3. **Scope of Phase 1 alone:** would shipping just the schematic-first plumbing
   (edit any `.kicad_sch` → board, real ERC, PDF) already meet your need, before
   investing in code→schematic generation? *Often yes — it's the fast win.*

---

## 11. Bottom line

- **Feasible with tools already installed.** No new backend; the netlist is the
  contract and both bridges (`kicad-cli sch export netlist`, `kinet2pcb -i`)
  exist and are verified.
- **Cheapest high-value slice = Phase 1** (schematic-first plumbing): a real,
  editable KiCad schematic in the loop, real ERC, printable output — days, not
  weeks.
- **The real cost is Phase 2** (turning Claude's code into a *good* editable
  schematic). Start with a spike of SKiDL's generator; fall back to a
  label-based generator, which is robust and correct if unglamorous.
- **Do not attempt bidirectional code↔schematic sync.** Use explicit one-way
  handoff via `source.json`.

*(When any of this is implemented, add a dated entry to `TRUTH.md` per its
maintenance rule.)*
