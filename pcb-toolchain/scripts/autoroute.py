"""autoroute.py <name> [--passes N] [--layers N]

Autoroute a board with Freerouting via the Specctra DSN/SES exchange:
  1. export projects/<name>/<name>.kicad_pcb  ->  <name>.dsn
  2. run Freerouting headless: DSN -> SES
  3. import SES back, replacing airwires with copper tracks/vias
  4. report any nets that remain unrouted (non-zero exit if so)

Must run under KiCad's bundled Python (the Makefile handles this).
"""

import argparse
import os
import subprocess
import sys

import pcbtc


def unconnected(board):
    conn = board.GetConnectivity()
    conn.RecalculateRatsnest()
    try:
        return conn.GetUnconnectedCount(True)
    except TypeError:
        return conn.GetUnconnectedCount()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", help="project name")
    ap.add_argument("--passes", type=int, default=100,
                    help="Freerouting max optimization passes (default 100)")
    args = ap.parse_args()

    pcbtc.setup_env()
    import pcbnew

    proj = pcbtc.project_dir(args.name, create=False)
    pcb = os.path.join(proj, f"{args.name}.kicad_pcb")
    if not os.path.exists(pcb):
        sys.exit(f"ERROR: board not found: {pcb}\nRun 'make board NAME={args.name}' first.")
    if not os.path.exists(pcbtc.FREEROUTING_JAR):
        sys.exit(f"ERROR: freerouting.jar not found at {pcbtc.FREEROUTING_JAR}")

    dsn = os.path.join(proj, f"{args.name}.dsn")
    ses = os.path.join(proj, f"{args.name}.ses")

    pcbtc.banner(f"Autorouting '{args.name}'")
    board = pcbnew.LoadBoard(pcb)
    before = unconnected(board)
    print(f"Ratsnest (unrouted connections) before: {before}")

    if not pcbnew.ExportSpecctraDSN(board, dsn):
        sys.exit("ERROR: Specctra DSN export failed.")
    print(f"Exported DSN: {dsn} ({os.path.getsize(dsn)} bytes)")

    cmd = [pcbtc.JAVA_EXE, "-jar", pcbtc.FREEROUTING_JAR,
           "-de", dsn, "-do", ses, "-mp", str(args.passes)]
    print("Running Freerouting:", " ".join(f'"{c}"' if " " in c else c for c in cmd))
    # Freerouting drops a freerouting.json in cwd; keep it inside the project.
    r = subprocess.run(cmd, cwd=proj, capture_output=True, text=True)
    for line in (r.stdout + r.stderr).splitlines():
        if "INFO" in line or "ERROR" in line or "WARN" in line:
            print("  [FR]", line.split("] ", 1)[-1])
    if r.returncode != 0 or not os.path.exists(ses):
        sys.exit(f"ERROR: Freerouting failed (exit {r.returncode}); no SES produced.")

    if not pcbnew.ImportSpecctraSES(board, ses):
        sys.exit("ERROR: Specctra SES import failed.")
    after = unconnected(board)
    tracks = len(list(board.GetTracks()))
    pcbnew.SaveBoard(pcb, board)

    print(f"\nImported routes: {tracks} track/via segments.")
    print(f"Ratsnest after: {after}")
    print(f"Board saved: {pcb}")

    if after > 0:
        print(f"\nWARNING: {after} connection(s) remain unrouted. "
              "Open the board in KiCad to finish routing by hand.")
        sys.exit(2)
    print("\nFully routed: zero ratsnest remaining.")


if __name__ == "__main__":
    main()
