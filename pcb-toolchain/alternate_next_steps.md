# Alternate Next Steps — where the leverage actually is

> **Companion doc:** this argues the *opposite priority* to
> `HUMAN_READABLE_SCHEMATIC_PLAN.md` — read both before deciding.

**Context:** `HUMAN_READABLE_SCHEMATIC_PLAN.md` lays out how to generate a
drawn-wire, human-readable schematic. This doc is the counter-argument: an honest
assessment of that plan's odds, and a case that **board-quality work should come
first** because that's what this pipeline actually outputs.

**TL;DR:** the readable-schematic plan is *correct* but its real goal ("readable")
is not reliably achievable, and it's off the critical path anyway. Four bounded,
higher-leverage wins on the board itself should come first.

---

## 1. Honest odds on the readable-schematic plan

The correctness of the wiring is very achievable. The *readability* is not — and
readability is the whole point. Split by phase:

| Phase | What it is | Rough odds | Why |
|---|---|---|---|
| A | Spikes (crash diagnosis, hybrid stub, `kicad-skip` write) | high | cheap, bounded, mostly informational |
| B | Draw wires for 2-pin nets, round-trip gate | ~75–80% | bounded; the gate makes correctness objective |
| C | Trunk-and-branch (deg ≤ K) + junctions + power symbols | ~60% | more moving parts, junction/connectivity care |
| **D** | **Convention-based placement (the readability payoff)** | **~30–40%** | **generalizing good placement across arbitrary circuits is the least-bounded, hardest part** |

The risk is not "the wires won't connect" — the round-trip gate guarantees that.
The risk is: **you nail A–C, spend real effort, and still don't have a
human-readable schematic, because readability lives in the placement (Phase D)
you didn't crack.** The complexity you're sensing is real, and it's concentrated
exactly where the payoff is.

> Confidence caveat: these percentages are gut calibration from the failure modes
> already in `TRUTH.md`, not from running the spikes. Phase A is cheap enough that
> if the schematic really matters, running **A3** (`kicad-skip` write + netlist
> round-trip) turns the guess into a fact for ~a day's work.

---

## 2. The reframe: a schematic is a derived-view nicety here

This system is **code-first** — the SKiDL `.py` is the source of truth. The
schematic exists for human review, PDF printing, and ERC. **It is off the
critical path to a fabricated board.**

And if a human genuinely wants a clean schematic for one specific board, the
pragmatic path already exists: generate the labels-only sheet, open it in
**Eeschema** (the actual schematic editor), and hand-draw wires for the nets you
care about. For a small board that's ~15 minutes. Automating that only pays off
if you're producing *many* schematics or need a zero-touch pipeline — which isn't
really what a code-first flow is for.

So the readable schematic is a legitimate want, but it's the **lowest-leverage**
item on the board, and its hardest phase is the one that decides whether it's
worth anything.

---

## 3. What to focus on instead (moves board quality — the actual output)

All four are bounded and target the thing the pipeline actually produces.

1. **A tiny test harness** *(do this first)*.
   Assert `ratsnest == 0` and `DRC errors == 0` for each of the 4 example
   circuits. Dirt cheap, and it's the insurance behind your own stated lesson —
   "the version *combination* is the system" (`TRUTH.md` §1). It catches the
   regression the next time KiCad / Freerouting / SKiDL updates. **Highest
   value-per-hour on the list**, and it protects every other change below.

2. **Ground / power pours.**
   Your own `TRUTH.md` §5 calls this "the single biggest quality gap for real
   boards." Bounded `pcbnew` `ZONE` work on B.Cu / F.Cu tied to GND. High value,
   well-defined effort. **The one I'd do right after the harness.**

3. **Fab-matched design rules / netclasses.**
   Today "DRC clean" means "clean against KiCad *defaults*," which is lenient
   (`TRUTH.md` §4). A per-project netclass with real trace / clearance / via
   targets for an actual fab (e.g. JLCPCB) makes the DRC gate *mean something*.
   Bounded, high value.

4. **Power flags / power symbols to silence ERC noise.**
   Cheap — and it **overlaps with the schematic work**: emitting
   `power:VCC/GND/VEE` + `PWR_FLAG` both cleans the advisory "insufficient drive
   current" warnings *and* makes even the labels-only sheet more readable. If you
   want a down payment on the schematic goal, this is the slice that pays off in
   both places **without** committing to Phase D.

---

## 4. Suggested sequence

```
1. Test harness        ─ protects everything else; cheapest
2. Ground/power pours  ─ biggest board-quality gap (your own words)
3. Fab-matched DRC     ─ makes the DRC gate real
4. Power flags/symbols ─ cleans ERC + down payment on readable schematics
   ─────────────────────────────────────────────────────────────
   (then, if still wanted) readable schematic, capped at
   "power symbols + 2-pin wires, hand-finish the rest in Eeschema"
```

Four bounded, high-leverage wins on what the pipeline is actually for — then, if
the schematic still matters, either run the A3 spike to get real numbers, or cap
the schematic at power-symbols + 2-pin wires and hand-finish in Eeschema rather
than chasing Phase D placement.

*(When any of this is implemented, add a dated entry to `TRUTH.md` per its
maintenance rule.)*
