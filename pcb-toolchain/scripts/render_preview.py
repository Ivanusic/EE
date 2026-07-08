"""render_preview.py <name> [--png]

Render quick-look images of a board so results can be viewed inline (e.g. in a
Claude conversation) without opening KiCad:
  * projects/<name>/<name>-board.svg   - 2D layered board view (always)
  * projects/<name>/<name>-board.png   - 3D raytraced top view (with --png)

Must run under KiCad's bundled Python (the Makefile handles this).
"""

import argparse
import os
import subprocess
import sys

import pcbtc

# Copper + silkscreen + edge + mask, front and back, overlaid in one SVG.
SVG_LAYERS = "F.Cu,B.Cu,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr)
        sys.exit(f"ERROR: command failed: {' '.join(cmd)}")
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", help="project name")
    ap.add_argument("--png", action="store_true",
                    help="also render a 3D PNG (slower, uses the raytracer)")
    args = ap.parse_args()

    pcbtc.setup_env()
    proj = pcbtc.project_dir(args.name, create=False)
    pcb = os.path.join(proj, f"{args.name}.kicad_pcb")
    if not os.path.exists(pcb):
        sys.exit(f"ERROR: board not found: {pcb}\nRun 'make board NAME={args.name}' first.")

    pcbtc.banner(f"Rendering preview for '{args.name}'")

    svg = os.path.join(proj, f"{args.name}-board.svg")
    _run([pcbtc.KICAD_CLI, "pcb", "export", "svg",
          "--layers", SVG_LAYERS, "--page-size-mode", "2",
          "--exclude-drawing-sheet", "-o", svg, pcb])
    print(f"SVG: {svg}")

    if args.png:
        png = os.path.join(proj, f"{args.name}-board.png")
        _run([pcbtc.KICAD_CLI, "pcb", "render", "--side", "top",
              "--quality", "high", "-o", png, pcb])
        print(f"PNG: {png}")


if __name__ == "__main__":
    main()
