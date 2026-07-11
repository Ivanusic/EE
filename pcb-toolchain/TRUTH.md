# TRUTH.md — What actually happened, and what's actually true

**This is the honest engineering log.** Not marketing, not the plan's
aspirations — what really works, what doesn't, what fought back, and what a
future maintainer (human or Claude) needs to know before touching this.

> **Maintenance rule:** update this file after every major code change. Add a
> dated entry to the Changelog at the bottom and revise any section that is no
> longer true. If you remove a workaround, delete its warning here too.

---

## 0. One-paragraph status

A code-first PCB toolchain (SKiDL → KiCad 10 → Freerouting) is **installed and
working end to end** on this Windows 10 machine. Three designs of increasing
complexity (555 blinker, linear regulator, ATtiny85 breakout) each go from
Python to a fully routed, DRC-clean board with Gerbers, BOM, and pick-and-place,
in seconds. It required three non-obvious fixes that the original plan did not
anticipate. The word "schematic" was aspirational for the first build — but as
of **2026-07-06 a viewable, editable KiCad `.kicad_sch` schematic can now be
generated** from the SKiDL code (labels-only style; see §8). We still don't
*author* by drawing; the code remains the source of truth.

---

## 1. Reality vs. what the plan assumed

| The plan said | What was actually true |
|---|---|
| "Install KiCad 8+" | winget installs **KiCad 10.0.3**. Its `fp-lib-table` format and env-var names (`KICAD10_*`) broke assumptions in `kinet2pcb`. |
| "`pip install skidl`" then use it | SKiDL's `generate_pcb` needs `pcbnew`, which only exists in **KiCad's bundled Python 3.11**, not a standalone Python. The whole pipeline has to run under that interpreter. |
| "Download Freerouting's latest jar" | Latest (2.2.4) needs **Java 25**; we have JDK 21. Pinned to **Freerouting 1.9.0** (Java 11+), which also has the simpler, stable `-de/-do` CLI. |
| "`build_board.py` uses pcbnew or `kicad-cli pcb`" | There is **no clean netlist→board loader** in the pcbnew API or `kicad-cli`. SKiDL's `generate_pcb` (via `kinet2pcb`) is the real path, and it needed patching-by-environment (see §2). |
| Netlist generation "just works" | SKiDL's KiCad-9 netlister calls `os.path.relpath` between the circuit file and the script dir, which **throws across Windows drive letters**. |
| ERC on "the schematic side" | There is no schematic. ERC = SKiDL's `circuit.ERC()` on the netlist. DRC = `kicad-cli`. |

**Lesson:** a plan that names version-flexible tooling ("KiCad 8+", "latest
Freerouting") hides the real integration risk. The version *combination* is the
system; pin it.

---

## 2. The three fixes that made it work (don't remove blindly)

These are reproduced idempotently by `scripts/setup_env.sh`.

1. **kinet2pcb can't find pcbnew on KiCad 10 / non-C: drives.**
   `kinet2pcb.py` hardcodes `C:\Program Files\KiCad\<5.0..9.0>` and *raises
   before* it ever tries `import pcbnew`. Even though we run under KiCad's own
   Python where `pcbnew` is importable, it aborts.
   **Fix:** a directory **junction** `C:\Program Files\KiCad\9.0 → D:\Apps\KiCad`.
   Then the hardcoded check passes and `import pcbnew` succeeds.
   *Why not patch the file?* Editing bundled site-packages is (a) blocked by the
   environment's safety classifier and (b) wiped on reinstall. The junction is
   external, reversible, and reinstall-proof.

2. **kinet2pcb silently drops every footprint library.**
   KiCad 10's `fp-lib-table` uses quoted tokens `(type "KiCad")`. kinet2pcb's
   parser compares the type field **without stripping quotes**, so
   `'"KiCad"' != 'kicad'` and *every* library is skipped → `KeyError` on the
   first footprint. It also only searches config dirs for versions `9.0..5.0`,
   never `10.0`.
   **Fix:** `scripts/gen_fp_lib_table.py` writes a table with **unquoted**
   `(type KiCad)` and absolute URIs into `%APPDATA%\kicad\9.0` (and `10.0`).
   This cost the most debugging time (~an hour): the symptom was "0 libraries
   loaded" while the same regex matched 155 blocks in isolation — the filter,
   not the parse, was eating them.

3. **Cross-drive `relpath` crash.**
   Keep the repo and the working directory on the **same drive**. SKiDL's
   netlister does `os.path.relpath(circuit_file, script_dir)`, which raises
   `ValueError: path is on mount 'D:', start on mount 'C:'`. Our scripts live on
   D: with the circuits, so it's fine — but a temp file on C: reproduced it
   instantly.

Also benign but alarming: `pcbnew` prints
`assert "PgmOrNull()" failed in register_action()` when imported headless. It's
`pcbnew` trying to register GUI action plugins with no app context. **Harmless**
— it prints and continues. We import `pcbnew` early so it fires once.

---

## 3. What works well

- **The core promise holds.** Python in → routed, fabricable board out, no GUI.
- **Idempotent & fast.** Small boards do the full `all` chain in seconds
  (Freerouting: 0.5–5 s for 8–11 parts).
- **Real KiCad files at every step.** You can bail to the GUI anytime.
- **The DRC gate actually gates.** Verified it fails (exit 1) on an unrouted
  board (15 unconnected = errors). It's not theater.
- **ERC catches real issues.** It flagged an intentionally-unconnected ATtiny
  pin. Good signal.
- **Clean repo.** SKiDL litters `*.erc`, `*.log`, `*_sklib.py`, and a `logs/`
  dir into the CWD at *import time*; scripts `chdir` into the project dir
  **before** `import skidl` and pass `do_backup=False` to contain all of it.

---

## 4. Honest limitations (what NOT to claim)

- **~~No drawn schematic.~~ Partly solved (2026-07-06).** A viewable, editable
  `.kicad_sch` can now be generated from the code — see **§8**. Caveats: it's a
  read-derived *view* (the `.py` is still the source; graphical edits don't flow
  back), SKiDL's schematic **autorouter crashes** so we emit a labels-only sheet
  (no drawn wires), and it is **not yet wired into `pcb.ps1`** as a first-class
  stage. So "we can't produce a schematic" is no longer true, but "the pipeline
  produces one automatically" is not yet true either.
- **Placement is naive.** `hierplace` groups by hierarchy and spreads parts; it
  is not a quality autoplacer. For anything real, expect GUI touch-up. The
  auto-outline is just a bounding rectangle + margin.
- **No ground pours / power planes.** Boards are 2-layer signal routing only.
  No copper zones are added automatically.
- **Default design rules.** DRC runs against KiCad defaults (no custom
  netclasses, trace widths, or clearances). "DRC clean" means "clean against
  defaults," which is lenient.
- **ERC "insufficient drive current" warnings are expected noise** on every
  design — a plain 2-pin power header isn't tagged as a power source. They are
  advisory and were left non-blocking on purpose. A cleaner circuit style would
  add `Part("power","VCC")`-style flags to silence them.
- **Freerouting quality degrades with density.** Fine for these examples; dense,
  high-pin-count boards will leave unrouted nets (the script reports them and
  exits non-zero rather than lying).
- **Windows-specific.** Paths, the junction, and `pcb.ps1` assume Windows +
  KiCad at `D:\Apps\KiCad`. `setup_env.sh` has the shape for other OSes but was
  only validated here. `make` isn't installed on this box — `pcb.ps1` is the
  real entrypoint.

---

## 5. What could be done better (roadmap, roughly prioritized)

1. **Silence ERC power warnings** by giving circuits proper power flags, or add
   a helper (`connect_power(vcc, gnd)`) in a small SKiDL utility module.
2. **Add ground/power pours** in `build_board.py` (pcbnew `ZONE` on B.Cu/F.Cu
   tied to GND) — the single biggest quality gap for real boards.
3. **Custom design rules** — a per-project netclass (trace width, clearance,
   via size) so DRC and routing target a real fab's capabilities (e.g. JLCPCB).
4. **Schematic output** — ~~evaluate~~ **done as a spike (§8)**; now wire it into
   `pcb.ps1` as a `schematic` target (labels-only by default so it can't crash),
   add `kicad-cli sch erc`, and ship the schematic PDF in the fab package. See
   `SCHEMATIC_INTEGRATION_PLAN.md` Phase 1/2 — the code→schematic risk it flagged
   is now retired.
5. **Better placement** — force-directed or SA placer to replace the bounding
   box + hierplace, especially grouping decoupling caps near their IC pins.
6. **Upgrade Freerouting to 2.x** once a JDK 25 is installed; re-validate the
   CLI (it changed) and keep 1.9.0 as fallback.
7. **Portability** — de-hardcode `D:\Apps\KiCad`; discover KiCad root and Java
   robustly; make `pcb.ps1`'s stderr handling quieter (native-command stderr
   shows as PowerShell error records though it's non-fatal).
8. **A tiny test harness** — assert ratsnest==0 and DRC errors==0 for each
   example, so regressions are caught after tooling updates.

---

## 6. Environment snapshot (as validated)

- OS: Windows 10 Home 19045. Ran as Administrator (needed for winget + junction).
- Disk: **C: had ~5 GB free** → everything large went to **D:**. This drove the
  install locations and the cross-drive `relpath` gotcha.
- KiCad **10.0.3** at `D:\Apps\KiCad` (bundled Python **3.11.5**, has `pcbnew`).
- Standalone Python **3.12.10** (C:) — installed per plan, but the pipeline uses
  KiCad's Python, so it's currently just a bystander.
- **Microsoft OpenJDK 21** for Freerouting.
- SKiDL **2.2.3**, kinet2pcb **1.1.4**, hierplace **1.1.0**.
- Freerouting **1.9.0** (`scripts/vendor/freerouting.jar`, 4.8 MB).
- Run the pipeline with: `D:\Apps\KiCad\bin\python.exe` (the drivers enforce this).

---

## 7. Debugging notes worth keeping

- When "0 of N things load" but your isolated repro shows N matching, **suspect a
  downstream filter, not the parser.** (The fp-lib-table type-quote bug.)
- `super(self.__class__, self)` in a base class + subclassing → infinite
  recursion. Don't try to subclass `kinet2pcb.LibURIs` to instrument it.
- PowerShell 5.1: a native program writing to **stderr** becomes an error record;
  with `$ErrorActionPreference='Stop'` it **terminates the script**. Use
  `'Continue'` and gate on `$LASTEXITCODE`. This is why the first `pcb.ps1 all`
  aborted after the first warning.
- `... | Select-Object -Last N` **buffers the whole stream** and can look like a
  hang. Log to a file and `tail` instead of piping through `Select -Last`.
- PowerShell `*>` redirection writes **UTF-16**; `grep` sees it as binary. Pipe
  through `tr -d '\000'` to read it in bash.
- SKiDL's schematic **autorouter** (`skidl/schematics/route.py`) throws
  `KeyError: 'pop from an empty set'` in `create_switchboxes → coalesce` on some
  circuits (reproduced on `opamp_gain_stages`, both default and `auto_stub=True`).
  This is a raw crash, **not** a `RoutingFailure`, so `auto_stub_fallback` never
  catches it. Don't try to make wire-drawing work — stub every net as a label
  instead (§8); that path never touches the switchbox router.
- `Start-Process`'d GUI apps (eeschema/pcbnew) launched from `pcb.ps1` write
  **nothing** to the captured background-task output, so a "0 bytes so far" log
  is not evidence of a hang — check file mtimes under `projects/<name>/` instead.

---

## 8. Viewable schematics — how to generate one (added 2026-07-06)

**You can now produce an editable KiCad schematic (`.kicad_sch`) from the SKiDL
code.** It is a *labels-only* sheet: every symbol sits on a grid with its pins
stubbed to named net-labels (VCC, IN_A, U2_INV, …); connections are by label
name, not drawn wires. Electrically correct, ERC-valid, opens and edits in
Eeschema. This is exactly the fallback `SCHEMATIC_INTEGRATION_PLAN.md` §7
recommended — reached because SKiDL's wire autorouter crashes (§7 note above).

The recipe (run under KiCad's bundled Python, like every stage):

```python
import builtins, skidl
skidl.set_default_tool("kicad9")          # pcbtc.SKIDL_TOOL
# ... load the circuit (pcbtc.load_circuit) so it builds the default circuit ...
for net in builtins.default_circuit.nets: # NB: there is no skidl.default_circuit
    net.stub = True                       # <-- the key line: avoids the router
skidl.generate_schematic(                 # module-level fn; operates on default circuit
    filepath=proj, top_name=name, title="…")
```

Non-obvious facts learned wiring this up:
- Call the **module-level** `skidl.generate_schematic(...)`. `skidl.default_circuit`
  does **not** exist; reach the circuit via `builtins.default_circuit` (or any
  `net.circuit`).
- **Without** `net.stub = True` on every net, generation crashes in the
  switchbox router (§7). Stubbing all nets sidesteps it entirely and is robust.
- SKiDL writes format version 20230409 (KiCad 7/8). KiCad 10 shows a harmless
  *"created by an older version… converted when saved"* banner.
- Validate / round-trip with `kicad-cli sch export {svg,pdf,netlist}` and
  `kicad-cli sch erc`. On `opamp_gain_stages` the netlist exported back from the
  schematic matched the SKiDL netlist **exactly** (same 11 nets, 16 refs) — so no
  electrical drift is introduced by the view.
- Open it: `D:\Apps\KiCad\bin\eeschema.exe <name>.kicad_sch`. **Do not click
  Cancel on KiCad's first-run welcome wizard** — that drops the just-loaded file
  and resets to an untitled sheet; click through it, or reopen the file after.

**To improve next time:** wire this into `pcb.ps1` as a `schematic` target
(defaulting to labels-only so it can never hit the crashing router), and consider
emitting `PWR_FLAG`/power symbols on VCC/VEE/GND to also silence the ERC
"insufficient drive current" warnings at the source.

---

## Changelog

### 2026-07-11 — Repo moved to C:, non-admin re-install, io_controller design
The repo moved from `D:\Claude\EE` to `C:\Claude\EE` on a machine with only a
`C:` drive and no admin rights — none of the tooling from §6/§7 was present.
Re-ran the equivalent of `setup_env.sh` by hand and hit two new failure modes
neither the script nor §2's fixes covered:

1. **Non-admin winget installs land under `%LOCALAPPDATA%\Programs\KiCad`**,
   not `C:\Program Files\KiCad\<ver>`. `pcbtc.KICAD_ROOT` detection now also
   checks `%LOCALAPPDATA%\Programs\KiCad\{10.0,9.0}`. The junction fix in §2
   item 1 needs write access to `C:\Program Files\KiCad\9.0`, which a
   non-admin user doesn't have — `pcbtc._shim_kinet2pcb_pcbnew_discovery()`
   replaces it with an in-process `os.path.isdir` shim scoped to that one
   hardcoded path (pcbnew is already cached in `sys.modules` by the time
   kinet2pcb imports it, so the sys.path additions kinet2pcb makes are moot).
2. **The headless pcbnew assert (§2, last paragraph) actually blocks forever
   in this environment**, confirming `errors/what_went_wrong.md`'s theory:
   a `wxApp` context exists (pulled in somewhere in the skidl/matplotlib
   import chain) so the assert routes to a modal dialog with nobody to
   service it. Tested up to a 10-minute hard hang. **Fix:** `import wx;
   wx.DisableAsserts()` before the first `pcbnew` import, now in
   `pcbtc.setup_env()`. This is the real fix `what_went_wrong.md` was
   looking for — cheaper than avoiding background/detached execution
   contexts, and it's a one-line call, not an environment workaround.

With both fixes, the full chain (netlist → board → route → check → fab →
preview → schematic) ran in the foreground with no special handling needed.

Built `circuits/io_controller.py` from `io_controller_architecture.md`
(ADR-001): NXP S32K344 + FS26 Safety SBC, CAN TVS/choke/termination, a
reusable `universal_gp_channel()` called 8× (PROFET BTS7008-2EPA high-side
outputs, per-channel command + current-sense pins back to the MCU), 24LC256
EEPROM, SWD, status LEDs. S32K344/FS26/BTS7008-2EPA aren't in the stock KiCad
symbol libraries, so `scripts/gen_custom_symbols.py` generates
`libs/io_controller_parts.kicad_sym` (simplified rectangular symbols with only
the pins this design uses — not full vendor pinouts). Result: 38 footprints,
fully routed (656 track/via segments, 0 ratsnest), **0 DRC errors**, 12
advisory ERC warnings (the usual drive-current noise). Also generated the
labels-only `.kicad_sch` (§8) and confirmed it opens/exports/ERCs cleanly —
which surfaced two more gotchas, now fixed:

3. **A raw absolute path as a SKiDL `Part()` lib argument serializes into a
   broken `lib_id`** (`C:\...\io_controller_parts:FS26` — the drive-letter
   colon collides with the nickname separator), which fails `kicad-cli sch
   export`. **Fix:** append the custom lib's directory to
   `skidl.lib_search_paths[tool]` and reference it by short nickname instead,
   same as the stock "Device" / "Power_Protection" libs.
4. **SKiDL's per-library pickle cache is keyed by the resolved absolute file
   path, not by how you referenced it** — a stale pickle from an earlier
   path-based load kept re-serializing the old broken `lib_id` even after
   switching to the nickname. Cache lives at
   `%APPDATA%\skidl\lib_pickle_dir\<libname>_<tool>_<hash>.pkl`; delete it
   after changing how a custom lib is referenced.
5. Registering a custom symbol lib in `%APPDATA%\kicad\{9.0,10.0}\sym-lib-table`
   (copy the KiCad-provided template, which already lists every stock lib via
   `${KICAD10_SYMBOL_DIR}`, and append one more `(lib ...)` entry) drops
   `kicad-cli sch erc` violations on a labels-only sheet from 70 to 40 — the
   remainder (38 "lib_symbol_mismatch" + 2 "power_pin_not_driven") are
   labels-only-sheet noise (embedded vs. table-resolved symbol property
   diffs; an unloaded 5V rail with no PWR_FLAG), not real defects.

### 2026-07-06 — Op-amp design + viewable schematic spike
- Built `circuits/opamp_gain_stages.py`: three non-inverting TL071 stages
  (gains 1/2/4) on shared VCC/VEE/GND rails with per-op-amp 100nF decoupling and
  pin-header I/O. Full `pcb.ps1 all` chain passed: 0 netlist errors, Freerouting
  auto-routed in ~1.4 s (opt +46%), **DRC 0 errors**, fab package emitted
  (26 Gerbers, 7-line BOM, pos, zip). ERC's 13 warnings are the expected advisory
  set (power-flag drive-current on VCC/VEE + TL071 unused offset-null pins 1/5).
- **Discovered SKiDL can emit a viewable, editable `.kicad_sch`** — overturning
  the §4 "no drawn schematic" limitation. Documented the method, the switchbox
  autorouter crash, and the stub-all-nets-as-labels workaround in the new **§8**
  and §7. Verified the generated schematic round-trips to the same netlist and
  opens in Eeschema. Not yet wired into `pcb.ps1` (see §5 item 4).

### 2026-07-05 — Initial build
- Executed the full phased plan (Phases 0–8) from
  `pcb-design-toolchain-plan.md`. Installed KiCad 10.0.3, Python 3.12, OpenJDK
  21, SKiDL 2.2.3, Freerouting 1.9.0 (all to D:, C: nearly full).
- Wrote `scripts/` (pcbtc, generate_netlist, build_board, autoroute,
  check_design, export_fab, render_preview, scaffold_circuit, gen_fp_lib_table,
  setup_env.sh), `Makefile`, `pcb.ps1`, `README.md`, `GUIDE.md`, `TRUTH.md`.
- Discovered & worked around: kinet2pcb pcbnew-discovery (junction), quoted
  `fp-lib-table` type (custom table), cross-drive `relpath` (same-drive rule).
- Validated 3 designs end-to-end: `example_blinky`, `regulator_3v3`,
  `attiny85_breakout` — all route to 0 ratsnest and pass DRC (0 errors).
- Contained SKiDL's CWD litter by `chdir`-ing to the project dir before
  `import skidl` and passing `do_backup=False`.
