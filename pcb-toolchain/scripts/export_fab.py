"""export_fab.py <name>

Produce a fabrication package for projects/<name>/<name>.kicad_pcb into
projects/<name>/fab/:
  * gerbers/         - Gerber copper/mask/silk/edge layers + Excellon drill
  * <name>-pos.csv   - pick-and-place (component positions)
  * <name>-bom.csv   - bill of materials (grouped by value+footprint)
  * <name>-gerbers.zip - zipped gerbers+drill, ready to upload to a fab house

Must run under KiCad's bundled Python (the Makefile handles this).
"""

import argparse
import csv
import os
import shutil
import subprocess
import sys
import zipfile

import pcbtc


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr)
        sys.exit(f"ERROR: command failed: {' '.join(cmd)}")
    return r


def export_gerbers(pcb, gdir):
    os.makedirs(gdir, exist_ok=True)
    _run([pcbtc.KICAD_CLI, "pcb", "export", "gerbers", "-o", gdir + os.sep, pcb])
    _run([pcbtc.KICAD_CLI, "pcb", "export", "drill", "-o", gdir + os.sep, pcb])
    n = len([f for f in os.listdir(gdir) if not f.endswith(".zip")])
    print(f"Gerbers + drill: {gdir} ({n} files)")


def export_pos(pcb, out):
    _run([pcbtc.KICAD_CLI, "pcb", "export", "pos", "--format", "csv",
          "--units", "mm", "--side", "both", "-o", out, pcb])
    print(f"Pick-and-place: {out}")


def export_bom(pcb, out):
    import pcbnew
    board = pcbnew.LoadBoard(pcb)
    groups = {}
    for fp in board.GetFootprints():
        ref = fp.GetReference()
        val = fp.GetValue()
        fpid = fp.GetFPID().GetLibItemName().wx_str()
        key = (val, fpid)
        groups.setdefault(key, []).append(ref)

    def refsort(r):
        import re
        m = re.match(r"([A-Za-z]+)(\d+)", r)
        return (m.group(1), int(m.group(2))) if m else (r, 0)

    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Item", "Qty", "Value", "Footprint", "References"])
        for i, ((val, fpid), refs) in enumerate(
                sorted(groups.items(), key=lambda kv: kv[0]), start=1):
            refs = sorted(refs, key=refsort)
            w.writerow([i, len(refs), val, fpid, ",".join(refs)])
    print(f"BOM: {out} ({len(groups)} line items)")


def zip_gerbers(gdir, out):
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(os.listdir(gdir)):
            if f.endswith(".zip"):
                continue
            z.write(os.path.join(gdir, f), arcname=f)
    print(f"Zipped gerbers: {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", help="project name")
    args = ap.parse_args()

    pcbtc.setup_env()
    proj = pcbtc.project_dir(args.name, create=False)
    pcb = os.path.join(proj, f"{args.name}.kicad_pcb")
    if not os.path.exists(pcb):
        sys.exit(f"ERROR: board not found: {pcb}\nRun 'make board NAME={args.name}' first.")

    fab = os.path.join(proj, "fab")
    if os.path.isdir(fab):
        shutil.rmtree(fab)
    gdir = os.path.join(fab, "gerbers")
    os.makedirs(gdir, exist_ok=True)

    pcbtc.banner(f"Fabrication export for '{args.name}'")
    export_gerbers(pcb, gdir)
    export_pos(pcb, os.path.join(fab, f"{args.name}-pos.csv"))
    export_bom(pcb, os.path.join(fab, f"{args.name}-bom.csv"))
    zip_gerbers(gdir, os.path.join(fab, f"{args.name}-gerbers.zip"))
    print(f"\nFab package ready: {fab}")


if __name__ == "__main__":
    main()
