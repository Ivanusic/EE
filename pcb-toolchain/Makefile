# PCB toolchain — code-first schematic & PCB flow.
#
# All pipeline scripts must run under KiCad's *bundled* Python (the only
# interpreter that can `import pcbnew`). Override KICAD_PYTHON if your KiCad
# lives elsewhere, e.g.:
#   make board NAME=example_blinky KICAD_PYTHON="/c/Program Files/KiCad/10.0/bin/python.exe"
#
# Windows users without `make`: use ./pcb.ps1 instead (same targets).

KICAD_PYTHON ?= D:/Apps/KiCad/bin/python.exe
PY           := "$(KICAD_PYTHON)"
S            := scripts
CIRCUIT       = circuits/$(NAME).py

.PHONY: help new netlist board route check fab preview all clean

help:
	@echo "Targets (pass NAME=<design>):"
	@echo "  new NAME=foo      scaffold circuits/foo.py from a template"
	@echo "  netlist NAME=foo  SKiDL circuit -> projects/foo/foo.net"
	@echo "  board NAME=foo    netlist -> placed .kicad_pcb with outline"
	@echo "  route NAME=foo    autoroute with Freerouting (DSN/SES)"
	@echo "  check NAME=foo    DRC (+ SKiDL ERC); fails on DRC errors"
	@echo "  fab NAME=foo      gerbers, drill, BOM, pick-and-place, zip"
	@echo "  preview NAME=foo  render board SVG (add PNG=1 for 3D png)"
	@echo "  all NAME=foo      board -> route -> check -> fab -> preview"
	@echo "  clean NAME=foo    remove projects/foo/"

new:
	@test -n "$(NAME)" || (echo "set NAME=<design>"; exit 1)
	$(PY) $(S)/scaffold_circuit.py $(NAME)

netlist:
	$(PY) $(S)/generate_netlist.py $(CIRCUIT)

board:
	$(PY) $(S)/build_board.py $(CIRCUIT) $(if $(SIZE),--size $(SIZE),)

route:
	$(PY) $(S)/autoroute.py $(NAME) $(if $(PASSES),--passes $(PASSES),)

check:
	$(PY) $(S)/check_design.py $(NAME)

fab:
	$(PY) $(S)/export_fab.py $(NAME)

preview:
	$(PY) $(S)/render_preview.py $(NAME) $(if $(PNG),--png,)

all: board route check fab preview
	@echo "== make all complete for $(NAME) =="

clean:
	@test -n "$(NAME)" || (echo "set NAME=<design>"; exit 1)
	rm -rf projects/$(NAME)
