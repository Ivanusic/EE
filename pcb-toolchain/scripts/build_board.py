"""build_board.py <circuit.py> [--name NAME] [--margin MM] [--size WxH]

Run a SKiDL circuit file and produce a KiCad .kicad_pcb:
  * footprints imported and auto-placed (SKiDL/kinet2pcb -> hierplace),
  * a rectangular Edge.Cuts board outline drawn around them.

Output: projects/<name>/<name>.kicad_pcb
Must run under KiCad's bundled Python (the Makefile handles this).
"""

import argparse
import os
import sys

import pcbtc


def add_board_outline(pcb_path, margin_mm=5.0, fixed_size=None):
    """Add an Edge.Cuts rectangle sized to the placed footprints (+margin),
    or a fixed WxH board centered on the placement."""
    import pcbnew

    board = pcbnew.LoadBoard(pcb_path)
    fps = list(board.GetFootprints())
    if not fps:
        sys.exit("ERROR: board has no footprints; nothing to outline.")

    bbox = fps[0].GetBoundingBox()
    for fp in fps[1:]:
        bbox.Merge(fp.GetBoundingBox())

    margin = pcbnew.FromMM(margin_mm)
    if fixed_size:
        w = pcbnew.FromMM(fixed_size[0])
        h = pcbnew.FromMM(fixed_size[1])
        cx = (bbox.GetLeft() + bbox.GetRight()) // 2
        cy = (bbox.GetTop() + bbox.GetBottom()) // 2
        x0, y0 = cx - w // 2, cy - h // 2
        x1, y1 = cx + w // 2, cy + h // 2
    else:
        x0, y0 = bbox.GetLeft() - margin, bbox.GetTop() - margin
        x1, y1 = bbox.GetRight() + margin, bbox.GetBottom() + margin

    # Remove any pre-existing Edge.Cuts drawings so this is idempotent.
    for d in list(board.GetDrawings()):
        if d.GetLayer() == pcbnew.Edge_Cuts:
            board.Remove(d)

    rect = pcbnew.PCB_SHAPE(board)
    rect.SetShape(pcbnew.SHAPE_T_RECT)
    rect.SetStart(pcbnew.VECTOR2I(x0, y0))
    rect.SetEnd(pcbnew.VECTOR2I(x1, y1))
    rect.SetLayer(pcbnew.Edge_Cuts)
    rect.SetWidth(pcbnew.FromMM(0.15))
    board.Add(rect)

    pcbnew.SaveBoard(pcb_path, board)
    return (pcbnew.ToMM(x1 - x0), pcbnew.ToMM(y1 - y0))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("circuit", help="path to a SKiDL circuit .py file")
    ap.add_argument("--name", help="project name (defaults to circuit filename)")
    ap.add_argument("--margin", type=float, default=5.0,
                    help="outline margin around components in mm (default 5)")
    ap.add_argument("--size", help="fixed board size 'WxH' in mm, e.g. 50x40")
    args = ap.parse_args()

    pcbtc.setup_env()
    name = args.name or os.path.splitext(os.path.basename(args.circuit))[0]
    circuit_abs = os.path.abspath(args.circuit)
    proj = pcbtc.project_dir(name)
    pcb_path = os.path.join(proj, f"{name}.kicad_pcb")

    pcbtc.banner(f"Building board for '{name}'")
    # chdir before importing skidl: skidl opens its <script>.erc log at import
    # time in the cwd, so we point that at the project dir to avoid litter.
    os.chdir(proj)
    import skidl
    skidl.set_default_tool(pcbtc.SKIDL_TOOL)
    pcbtc.load_circuit(circuit_abs)

    # Also drop a netlist next to the board for reference/ERC-parity.
    skidl.generate_netlist(file_=os.path.join(proj, f"{name}.net"), do_backup=False)
    skidl.generate_pcb(file_=pcb_path, do_backup=False)

    if not os.path.exists(pcb_path):
        sys.exit("ERROR: board file was not produced.")

    fixed = None
    if args.size:
        try:
            w, h = args.size.lower().split("x")
            fixed = (float(w), float(h))
        except ValueError:
            sys.exit("ERROR: --size must look like '50x40'")

    w_mm, h_mm = add_board_outline(pcb_path, args.margin, fixed)
    print(f"\nBoard written: {pcb_path}")
    print(f"Outline: {w_mm:.1f} x {h_mm:.1f} mm, "
          f"{len(list(_footprints(pcb_path)))} footprints placed.")


def _footprints(pcb_path):
    import pcbnew
    return pcbnew.LoadBoard(pcb_path).GetFootprints()


if __name__ == "__main__":
    main()
