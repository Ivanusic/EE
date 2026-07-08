# pcb-toolchain — code-first schematic & PCB design

Describe circuits in Python (SKiDL), and this pipeline produces a netlist, a
placed and autorouted KiCad PCB, verification reports, and fab-ready Gerbers —
all scriptable and re-runnable.

```
circuit.py ──SKiDL──▶ netlist ──kinet2pcb──▶ placed board ──Freerouting──▶ routed board
                                                   │                             │
                                                   └──────────── DRC/ERC, Gerbers, BOM, SVG
```

**Docs:** [GUIDE.md](GUIDE.md) — full end-to-end walkthrough & how to interact
with it. [TRUTH.md](TRUTH.md) — honest engineering log: what works, limitations,
gotchas, and roadmap (kept updated after major changes).

## Stack (validated versions)

| Stage | Tool | Version |
|---|---|---|
| Schematic capture (code) | [SKiDL](https://github.com/devbisme/skidl) | 2.2.3 |
| Symbols / footprints | KiCad standard libraries | 10.0.3 |
| Netlist → PCB + placement | `kinet2pcb` + `hierplace` (via SKiDL `generate_pcb`) | 1.1.4 / 1.1.0 |
| Board API, DSN/SES, DRC, export | KiCad `pcbnew` + `kicad-cli` | 10.0.3 |
| Autorouting | [Freerouting](https://github.com/freerouting/freerouting) | 1.9.0 |
| Runtime | KiCad's bundled Python / Java | 3.11 / JDK 21 |

> **Pinned to KiCad 10.** `pcbnew`'s Python API changes across major versions;
> this toolchain was built and validated on KiCad 10.0.3.

## Layout

```
circuits/     SKiDL circuit definitions (one .py per design)
projects/     generated per-design output (netlist, board, fab/, previews)
scripts/      pipeline stages + pcbtc.py (shared config) + vendor/freerouting.jar
libs/         optional custom symbol/footprint libraries
Makefile      make <target> NAME=foo         (GNU make)
pcb.ps1       ./pcb.ps1 <target> foo          (Windows, no make needed)
```

## Requirements & setup

Run once (Git Bash, as Administrator on Windows):

```bash
bash scripts/setup_env.sh
```

This installs KiCad 10, Python, and a JDK; downloads the Freerouting jar;
installs SKiDL into KiCad's bundled Python; and applies two KiCad-10
compatibility fixes (see **Notes** below). It is idempotent.

## Everyday workflow

Every stage runs under **KiCad's bundled Python** (the only interpreter with
`pcbnew`). The driver scripts handle that for you.

```powershell
# Windows
./pcb.ps1 new blinker2        # scaffold circuits/blinker2.py, then edit it
./pcb.ps1 all example_blinky  # board -> route -> check -> fab -> preview
./pcb.ps1 route example_blinky -Passes 50
./pcb.ps1 board example_blinky -Size 50x40
```

```bash
# with GNU make (any OS)
make all NAME=example_blinky
make board NAME=example_blinky SIZE=50x40
make route NAME=example_blinky PASSES=50
```

Individual targets: `new`, `netlist`, `board`, `route`, `check`, `fab`,
`preview`, `all`, `clean`.

### Outputs (per design, under `projects/<name>/`)

| File | Made by | Contents |
|---|---|---|
| `<name>.net` | netlist/board | KiCad netlist |
| `<name>.kicad_pcb` | board → route | placed & routed board (open in KiCad) |
| `<name>.dsn` / `.ses` | route | Specctra exchange files |
| `<name>-drc.json` | check | DRC report |
| `<name>-board.svg` | preview | layered 2D board image |
| `fab/gerbers/` | fab | Gerbers + Excellon drill |
| `fab/<name>-bom.csv` | fab | grouped bill of materials |
| `fab/<name>-pos.csv` | fab | pick-and-place positions |
| `fab/<name>-gerbers.zip` | fab | upload to JLCPCB / PCBWay |

### Optional: a viewable schematic sheet

Besides the netlist and board, you can generate an **editable KiCad schematic**
(`.kicad_sch`) from the same SKiDL code — for human review, PDF printing, or
KiCad ERC. It's a labels-only sheet (symbols connected by named net-labels, not
drawn wires) and a read-derived view of the code, not a second source of truth.
There is no `pcb.ps1` target for it yet; the one-script recipe and the
open/validate commands are in **[GUIDE.md](GUIDE.md) §9** (rationale and gotchas
in **[TRUTH.md](TRUTH.md) §8**).

## Worked example: `example_blinky`

A 555-timer astable LED blinker (~1 Hz): `circuits/example_blinky.py`.
`./pcb.ps1 all example_blinky` yields a fully routed 2-layer board (0 ratsnest,
0 DRC errors) and a `fab/` folder. The two ERC warnings ("insufficient drive
current on VCC/GND") are advisory — they come from a plain 2-pin power header
not being flagged as a power source, and don't affect the board.

## Writing a circuit

```python
from skidl import Part, Net

vcc, gnd = Net("VCC"), Net("GND")
r = Part("Device", "R", ref="R1", value="330",
         footprint="Resistor_SMD:R_0805_2012Metric")
d = Part("Device", "LED", ref="D1",
         footprint="LED_SMD:LED_0805_2012Metric")
r[1] += vcc; r[2] += d[1]; d[2] += gnd
```

- Parts come from KiCad libraries: `Part("<Library>", "<Symbol>", ...)`.
- Give every part a `footprint="Lib:Footprint"` — it's required for the board.
- Connect pins by number (`u[3]`) or name (`u["OUT"]`) with `+=` onto `Net`s.
- Don't call `generate_netlist()` yourself; the driver scripts do that.

## Notes / gotchas (why the setup does extra work)

Two issues arise from pairing brand-new KiCad 10 with the current `kinet2pcb`:

1. **pcbnew discovery.** `kinet2pcb` looks for KiCad only under
   `C:\Program Files\KiCad\<5.0..9.0>` and errors on a KiCad-10 / non-C: install.
   Fix: a directory junction `C:\Program Files\KiCad\9.0 → <KiCad root>`. Since
   the scripts already run under KiCad's Python, `import pcbnew` then succeeds.
2. **Footprint table parsing.** KiCad 10's `fp-lib-table` uses quoted
   `(type "KiCad")`; `kinet2pcb` compares the type without stripping quotes and
   drops every library. Fix: `scripts/gen_fp_lib_table.py` writes a table with
   unquoted `(type KiCad)` and absolute URIs into the config dirs it searches.

Other notes:
- Keep the repo on the **same drive** you run from; SKiDL's netlist writer uses
  `os.path.relpath`, which raises across Windows drive letters.
- The out-of-GUI `pcbnew` assert `PgmOrNull() failed in register_action()` is
  harmless — it's `pcbnew` trying to register GUI action plugins headless.
- Freerouting quality varies with density; the `.kicad_pcb` is a normal KiCad
  file, so open it in the GUI for manual touch-up when needed.
- Freerouting 2.x needs Java 25; this toolchain pins 1.9.0 (Java 11+).
