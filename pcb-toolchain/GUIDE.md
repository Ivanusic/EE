# System Guide — Code-First PCB & Schematic Design with Claude

This document explains **how the whole system works end to end** and **what you
do to interact with it**. The goal: turn a plain-language request (or hand-written
Python) into a fabricable printed-circuit board — netlist, placed & routed PCB,
and Gerbers — without ever drawing a schematic by hand.

> **Scope note on "schematic".** In this toolchain the *schematic is the code*.
> You describe the circuit in Python (SKiDL): parts, pins, and the nets that
> connect them. That description is the single source of truth. The system
> produces a KiCad **netlist** and a **board**, and a rendered board image for
> quick visual review.
>
> **As of 2026-07-06 you can also generate a viewable, editable KiCad schematic
> sheet** (`.kicad_sch`) from the same code — see §9 below. It's a *labels-only*
> sheet (symbols connected by named net-labels, not drawn wires) and a
> read-derived *view* of the code, not a second source you author by hand. It is
> not yet a `pcb.ps1` target; §9 shows the one-script recipe. `TRUTH.md` §8 has
> the full rationale and gotchas.

---

## 1. The big picture

```
  You (in Claude)                         The toolchain (local)
  ──────────────                          ─────────────────────
  "Make a 555 LED blinker"
        │
        ▼
  Claude writes  circuits/<name>.py  ──►  SKiDL circuit (parts + nets)
        │                                        │  generate_netlist
        │                                        ▼
        │                                   <name>.net  (KiCad netlist)
        │                                        │  generate_pcb (kinet2pcb + hierplace)
        │                                        ▼
        │                                   <name>.kicad_pcb  (footprints placed,
        │                                        │             board outline drawn)
        │                                        │  autoroute (Specctra DSN → Freerouting → SES)
        │                                        ▼
        │                                   routed board (copper traces + vias)
        │                                        │  check (kicad-cli DRC + SKiDL ERC)
        │                                        ▼
        │                                   pass/fail report
        │                                        │  fab + preview
        ▼                                        ▼
  Claude reports results              fab/ (Gerbers, drill, BOM, pick&place, zip)
  and shows the board image           <name>-board.svg / .png
```

Everything is **files on disk in a normal KiCad project**, so at any point you
can open `projects/<name>/<name>.kicad_pcb` in the KiCad GUI and take over by
hand.

---

## 2. What each piece is

| Layer | Tool | What it does |
|---|---|---|
| Circuit description | **SKiDL** (Python) | You write parts/pins/nets as code |
| Parts & footprints | **KiCad standard libraries** | Where symbols and footprints come from |
| Netlist → board + placement | **kinet2pcb + hierplace** (via SKiDL `generate_pcb`) | Builds the `.kicad_pcb`, drops & spreads footprints |
| Board API / DRC / export | **KiCad `pcbnew` + `kicad-cli`** | Outline, DSN/SES, DRC, Gerbers, SVG/PNG |
| Autorouting | **Freerouting 1.9.0** | Turns airwires into copper traces/vias |
| Runtime | **KiCad's bundled Python 3.11 / JDK 21** | The one interpreter with `pcbnew`; Java runs Freerouting |

---

## 3. The end-to-end flow, stage by stage

Each stage is a script in `scripts/`, run by the `pcb.ps1` / `make` driver.
**All scripts run under KiCad's bundled Python** (the only one that can
`import pcbnew`); the driver handles that for you.

1. **Circuit → netlist** — `generate_netlist.py`
   Executes `circuits/<name>.py` so SKiDL builds the circuit, then writes
   `projects/<name>/<name>.net`.

2. **Netlist → placed board** — `build_board.py`
   Runs SKiDL `generate_pcb` (kinet2pcb imports the footprints, hierplace
   spreads them), then draws a rectangular `Edge.Cuts` outline around the parts
   (`--margin` mm, or a fixed `--size WxH`). Output: `<name>.kicad_pcb`.

3. **Placed → routed board** — `autoroute.py`
   Exports the board to Specctra **DSN**, runs **Freerouting** headless
   (`--passes N` optimization passes), imports the resulting **SES** back as
   real copper. Reports ratsnest before/after; exits non-zero if any net is
   left unrouted (so you notice).

4. **Verify** — `check_design.py`
   Runs **DRC** via `kicad-cli` (errors, including unconnected items, **fail
   the pipeline**; warnings are advisory) and **ERC** on the SKiDL netlist
   (advisory). Writes `<name>-drc.json`.

5. **Fabrication export** — `export_fab.py`
   `fab/gerbers/` (all copper/mask/silk/edge layers + Excellon drill),
   `<name>-bom.csv` (grouped by value+footprint), `<name>-pos.csv`
   (pick-and-place), and `<name>-gerbers.zip` ready to upload to JLCPCB/PCBWay.

6. **Preview** — `render_preview.py`
   `<name>-board.svg` (layered 2D view) and, with `--png`, a 3D raytraced PNG —
   so results can be viewed inline in a Claude conversation.

`all` chains steps 2→6.

---

## 4. How you interact with it

### A. The Claude-driven loop (the intended experience)

1. **Describe the circuit** in chat: *"Design a 3.3 V regulator board from 5 V
   with input/output caps and a power LED."*
2. **Claude writes** `circuits/<name>.py` (a SKiDL description).
3. **Claude runs** `./pcb.ps1 all <name>`.
4. **Claude reports** the DRC/ERC result and shows the rendered board image.
5. **You iterate**: *"add a second GPIO header"*, *"make the board 40×30 mm"* —
   Claude edits the `.py` and re-runs. The pipeline is idempotent and fast for
   small boards.
6. When happy, the `projects/<name>/fab/` folder is ready to send to a board
   house.

### B. Driving it yourself

```powershell
# Windows (no 'make' required)
./pcb.ps1 new my_design          # scaffold circuits/my_design.py, then edit it
./pcb.ps1 all my_design          # board → route → check → fab → preview
./pcb.ps1 board my_design -Size 50x40
./pcb.ps1 route my_design -Passes 100
./pcb.ps1 preview my_design -Png
./pcb.ps1 clean my_design
```

```bash
# Any OS with GNU make
make all NAME=my_design
make board NAME=my_design SIZE=50x40
make route NAME=my_design PASSES=100
```

Targets: `new`, `netlist`, `board`, `route`, `check`, `fab`, `preview`, `all`,
`clean`.

---

## 5. Writing a circuit (what Claude generates)

```python
from skidl import Part, Net

vcc, gnd = Net("VCC"), Net("GND")

# Part("<KiCad library>", "<symbol>", ref=..., value=..., footprint="Lib:Footprint")
U1 = Part("Timer", "NE555P", ref="U1",
          footprint="Package_DIP:DIP-8_W7.62mm")
R1 = Part("Device", "R", ref="R1", value="10k",
          footprint="Resistor_SMD:R_0805_2012Metric")

U1[8] += vcc          # connect pin 8 (VCC) to the VCC net
U1[1] += gnd          # pin by number
U1["OUT"] += Net("OUT")   # or pin by name
R1[1] += vcc; R1[2] += U1[7]
```

Rules that make it work:
- **Every part needs a `footprint="Lib:Footprint"`** — it's required to build a board.
- Connect pins with `+=` onto `Net` objects; reference pins by number (`U1[3]`)
  or name (`U1["OUT"]`).
- **Don't call `generate_netlist()` yourself** — the driver scripts do that.
- Parts come from the installed KiCad libraries; if a part/footprint name is
  wrong you'll get a clear "Unable to find part…" error.

Three worked examples live in `circuits/`: `example_blinky.py` (555 timer),
`regulator_3v3.py` (linear regulator), `attiny85_breakout.py` (MCU breakout).

---

## 6. Outputs (per design, under `projects/<name>/`)

| File / folder | Stage | Contents |
|---|---|---|
| `<name>.net` | netlist/board | KiCad netlist |
| `<name>.kicad_pcb` | board → route | placed & routed board (open in KiCad) |
| `<name>.dsn` / `.ses` | route | Specctra exchange files |
| `<name>-drc.json` | check | DRC report |
| `<name>-board.svg` / `.png` | preview | 2D layered / 3D board image |
| `fab/gerbers/` | fab | Gerbers + Excellon drill |
| `fab/<name>-bom.csv` | fab | bill of materials |
| `fab/<name>-pos.csv` | fab | pick-and-place positions |
| `fab/<name>-gerbers.zip` | fab | upload to a fab house |

`projects/` is disposable — everything regenerates from the `.py` with
`./pcb.ps1 all <name>`.

---

## 7. Requirements & one-time setup

Runs on the machine where this repo lives (Windows 10, KiCad 10). To reproduce
on a fresh machine, run once in Git Bash **as Administrator**:

```bash
bash scripts/setup_env.sh
```

That installs KiCad 10, Python, and a JDK; fetches the Freerouting jar; installs
SKiDL into KiCad's bundled Python; and applies two KiCad-10 compatibility fixes.
It is idempotent. Details and rationale are in `README.md` (Notes section) and
`TRUTH.md`.

---

## 8. When to open the KiCad GUI

The escape hatch is always available and is **not** a failure:
- Manual placement finesse (connector edge placement, thermals, courtyards).
- Manual routing touch-up when Freerouting leaves nets unrouted on dense boards.
- Adding copper pours/ground planes, mounting holes, logos, custom rules.

Open `projects/<name>/<name>.kicad_pcb` in KiCad, edit, save — it's a normal
project. (Re-running `board` will overwrite it, so branch off if you've done
manual work.)

---

## 9. Generating a viewable schematic sheet (`.kicad_sch`)

New in 2026-07-06. The pipeline can turn the SKiDL code into an **editable KiCad
schematic** you open in Eeschema — useful for human review, printing (PDF), and
real KiCad ERC. It's a *labels-only* sheet: each symbol is placed on a grid with
its pins stubbed to named net-labels (VCC, IN_A, …), so connections are by label
name rather than drawn wires. It's electrically identical to the netlist (the
board still builds from the code, which stays the single source of truth).

**Why labels-only?** SKiDL's built-in schematic *wire* autorouter crashes on
real circuits (`KeyError` in its switchbox router). Stubbing every net as a
label avoids that router entirely and always produces a valid sheet. See
`TRUTH.md` §8 for the details.

There is **no `pcb.ps1 schematic` target yet** — run the recipe directly under
KiCad's bundled Python (the only interpreter with `pcbnew`/full SKiDL):

```python
# gen_schematic.py — run with D:\Apps\KiCad\bin\python.exe
import builtins, os, sys, skidl
sys.path.insert(0, r"D:\Claude\EE\pcb-toolchain\scripts")
import pcbtc
pcbtc.setup_env()
name = "opamp_gain_stages"
proj = pcbtc.project_dir(name)
os.chdir(proj)                                   # keep SKiDL litter in the project dir
skidl.set_default_tool(pcbtc.SKIDL_TOOL)         # "kicad9"
pcbtc.load_circuit(os.path.join(pcbtc.CIRCUITS_DIR, f"{name}.py"))
for net in builtins.default_circuit.nets:        # no skidl.default_circuit — use builtins
    net.stub = True                              # the key line: labels-only, no router
skidl.generate_schematic(filepath=proj, top_name=name, title=name)
```

Then, from a normal shell:

```powershell
# validate / export / review
& "D:\Apps\KiCad\bin\kicad-cli.exe" sch export pdf -o "$proj\$name.pdf" "$proj\$name.kicad_sch"
& "D:\Apps\KiCad\bin\kicad-cli.exe" sch erc "$proj\$name.kicad_sch"
& "D:\Apps\KiCad\bin\eeschema.exe" "$proj\$name.kicad_sch"     # open in the GUI
```

Gotchas:
- **Don't click Cancel** on KiCad's first-run welcome wizard — it discards the
  just-opened file and drops you on an untitled sheet. Click through it (or
  reopen the file).
- KiCad shows a harmless *"created by an older version… will be converted when
  saved"* banner (SKiDL writes KiCad-7/8 format).
- The layout is functional, not pretty ("wall of labels"). Draw real wires and
  delete labels incrementally in Eeschema if you want a cleaner sheet.
