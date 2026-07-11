# What Went Wrong — board-quality feature attempt (2026-07-07)

A session that implemented four board-quality features on branch
`feature/board-quality-4steps` was **fully reverted to `master`** after the test
harness appeared to hang. This file records what happened, the real root cause,
the diagnostic dead-ends, and what to try next time.

---

## TL;DR

- **The feature code worked.** All four features were implemented and verified on
  a new test circuit end to end (0 ratsnest, 0 DRC errors, filled GND pours,
  0.25 mm fab-rule traces, ERC drive-current warnings silenced).
- **What broke was the *test harness runtime*, and the cause is environmental,
  not the feature code.** `skidl.generate_pcb` (kinet2pcb) intermittently stalls
  for minutes on the long-known-harmless pcbnew assert
  `assert "PgmOrNull()" failed in register_action()`.
- The stall is **context-dependent**: foreground a build was ~50 s; run
  **detached as a background task**, one 8-part board build took **577 s**. The
  harness runs ~20 stage-invocations, so the stall multiplied until it looked
  like a hang.
- Everything was reverted; nothing was committed, so there is no history to
  unwind.

---

## What was being built (now reverted)

Four features from `alternate_next_steps.md`:

1. **Test harness** (`scripts/run_tests.py`, `test` target) — run every circuit
   through `build → route → pour → check`, assert 0 ratsnest / 0 DRC errors.
2. **GND copper pours** (`scripts/add_pours.py`, `pour` target) — filled GND
   zones on F.Cu + B.Cu after routing.
3. **Fab-matched design rules** (`scripts/design_rules.py`) — a JLCPCB-matched
   default netclass + DRC minimums applied in `build_board.py`.
4. **Power-net flags** (`scripts/skidl_power.py`, `mark_power_nets()`) — tag
   supply rails as power sources (`net.drive = skidl.POWER`) to silence SKiDL
   ERC "insufficient drive current" warnings.

A new test design, `circuits/sensor_node.py` (ATtiny85 I2C node with an on-board
3.3 V regulator), exercised all four and **passed end to end** when run manually:

- Freerouting routed to **0 ratsnest**; DRC reported **0 errors / 0 warnings**.
- All 99 routed tracks came out at **0.25 mm** (the fab netclass width, vs
  KiCad's 0.2 mm default) — proving Freerouting honored the design rules from the
  exported DSN.
- Both GND pours (F.Cu + B.Cu) filled correctly on save/reload.
- ERC dropped from 13 warnings to 1 (the remaining one a genuinely unused GPIO
  pin) — the six VCC/VEE/GND drive-current warnings were gone.

So the features were correct. The problem surfaced only when the **harness** ran
many pipeline stages back-to-back.

---

## The real root cause: a headless pcbnew assert that blocks

pcbnew prints this on headless import (documented in `TRUTH.md` §2 as harmless):

```
...action_plugin.cpp(163): assert "PgmOrNull()" failed in register_action().
```

It fires because pcbnew tries to register GUI action plugins with no program
(`Pgm()`) context. Normally it **prints to stderr and continues**. But that
assert is a **wxWidgets assert**, and when a `wxApp` exists to service it, it
routes to a modal assert **dialog**. In a **non-interactive window station**
(a detached background task, or an agent-spawned subprocess with no console)
there is nobody and no message pump to dismiss that dialog, so the process
**blocks** — apparently until some long internal timeout.

Evidence collected:

| Run context | Board | `generate_pcb` time |
|---|---|---|
| Foreground (Bash tool) | example_blinky (8 parts) | ~50 s |
| Detached background task | example_blinky (8 parts) | **577 s** (completed, 0 errors) |
| Harness (bg) per-circuit, 4 stages | attiny85_breakout | ~250 s |

The ~250 s per circuit ≈ 4 stages × ~60 s: **every** stage that imports pcbnew
paid the stall. Across 5 circuits that is ~15–20 min, which is why the harness
looked hung.

### Why the usual fix didn't work

`SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX)` was added to
`setup_env()`. It suppresses the **OS** fault/error box but **not** the
**wxWidgets** assert dialog — so the stall persisted. A real fix has to stop the
wx assert itself (e.g. prevent the action-plugin scan that triggers
`register_action`, or install a no-op wx assert handler), not just the OS box.

---

## Diagnostic dead-ends (self-inflicted; not real pipeline bugs)

Two detours wasted time and briefly looked like pipeline failures:

1. **`timeit.py` name collision.** A scratch timing script was named
   `timeit.py` and lived in `%TEMP%` (= `/tmp`). Because the script's own
   directory is `sys.path[0]`, `import timeit` inside `fontTools`/`matplotlib`
   (pulled in by SKiDL's spice tool) imported **the scratch file** instead of the
   stdlib module → a spurious "circular import" / `AttributeError`. Renaming the
   file fixed it. *Nothing wrong with the pipeline.*

2. **Cross-drive `relpath` crash on `C:`.** A probe script placed in the
   scratchpad on `C:` tripped the already-documented SKiDL netlister crash
   (`ValueError: path is on mount 'D:', start on mount 'C:'`, `TRUTH.md` §2 #3).
   The real scripts live on `D:` and are unaffected. *A test-file placement
   mistake, not a regression.*

A third confusion: `multiprocessing` on Windows spawns children by re-importing
`__main__`. An unguarded scratch script (no `if __name__ == "__main__":`) got
re-executed by a child, which compounded the two issues above. The real pipeline
scripts are all guarded, so this never affected them.

---

## What to try next time (if re-attempting)

1. **Kill the assert stall at the source.** Options, roughly in order:
   - Prevent pcbnew from scanning/registering action plugins on import (point the
     scripting/plugins search path at an empty dir, or find the env var that
     disables the scan) so `register_action` never fires.
   - Install a no-op wxWidgets assert handler before the first heavy pcbnew call.
   - As a fallback, run every stage in a context that has a console/interactive
     window station, never as a fully detached background task.
2. **Time `generate_pcb` in isolation first** on this exact machine/context
   before building a harness on top of it — the per-stage cost is the whole
   budget.
3. **Run harness stages in the foreground** (or with a console allocated), and
   set a realistic timeout (minutes per board, not seconds).
4. Keep scratch/probe scripts **on the same drive as the repo** and **never name
   them after stdlib modules**; always include a `__main__` guard.

---

## Final state

- Branch `feature/board-quality-4steps` working tree reverted to `master`
  (commit `6592982`); `git diff` is empty. Nothing committed.
- The five new files were deleted; the eleven modified tracked files were
  restored.
- Stalled project output cleared: `projects/example_blinky/` and the orphaned
  `projects/_phase/` scratch dir. The other designs' `projects/` output was left
  intact.
