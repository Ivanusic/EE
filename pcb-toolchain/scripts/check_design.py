"""check_design.py <name> [--circuit path]

Verify a design:
  * DRC on projects/<name>/<name>.kicad_pcb via kicad-cli (JSON report).
    Errors (including unconnected items) fail the pipeline; warnings are
    reported but non-blocking.
  * ERC on the SKiDL circuit (netlist side), if circuits/<name>.py exists or
    --circuit is given. Reported but non-blocking.

Report is written to projects/<name>/<name>-drc.json.
Must run under KiCad's bundled Python (the Makefile handles this).
"""

import argparse
import json
import os
import subprocess
import sys

import pcbtc


def run_drc(name, proj):
    pcb = os.path.join(proj, f"{name}.kicad_pcb")
    if not os.path.exists(pcb):
        sys.exit(f"ERROR: board not found: {pcb}\nRun 'make board NAME={name}' first.")
    report = os.path.join(proj, f"{name}-drc.json")
    cmd = [pcbtc.KICAD_CLI, "pcb", "drc", "--format", "json",
           "--severity-error", "--severity-warning", "-o", report, pcb]
    subprocess.run(cmd, capture_output=True, text=True)
    if not os.path.exists(report):
        sys.exit("ERROR: kicad-cli produced no DRC report.")
    data = json.load(open(report, encoding="utf-8"))

    def by_sev(items):
        e = sum(1 for v in items if v.get("severity") == "error")
        w = sum(1 for v in items if v.get("severity") == "warning")
        return e, w

    viol = data.get("violations", [])
    unconn = data.get("unconnected_items", [])
    parity = data.get("schematic_parity", [])
    ve, vw = by_sev(viol)
    ue, uw = by_sev(unconn)

    print(f"DRC violations:      {len(viol)}  ({ve} error, {vw} warning)")
    print(f"Unconnected items:   {len(unconn)}  ({ue} error, {uw} warning)")
    print(f"Schematic parity:    {len(parity)}")
    errors = ve + ue
    if errors:
        print("\n-- DRC errors --")
        for v in viol + unconn:
            if v.get("severity") == "error":
                d = v.get("description", v.get("type", "?"))
                print(f"  ERROR: {d}")
    print(f"\nDRC report: {report}")
    return errors


def run_erc(circuit_path):
    pcbtc.banner("ERC (SKiDL netlist rule check)")
    import skidl
    skidl.set_default_tool(pcbtc.SKIDL_TOOL)
    pcbtc.load_circuit(circuit_path)
    try:
        skidl.ERC()
        print("(ERC warnings above, if any, are advisory.)")
    except Exception as e:
        print(f"ERC raised: {e}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("name", help="project name")
    ap.add_argument("--circuit", help="SKiDL circuit file for ERC "
                                       "(defaults to circuits/<name>.py)")
    args = ap.parse_args()

    pcbtc.setup_env()
    proj = pcbtc.project_dir(args.name, create=False)

    pcbtc.banner(f"DRC for '{args.name}'")
    errors = run_drc(args.name, proj)

    circuit = args.circuit or os.path.join(pcbtc.CIRCUITS_DIR, f"{args.name}.py")
    if os.path.exists(circuit):
        circuit = os.path.abspath(circuit)
        os.chdir(proj)  # keep SKiDL's stray *.erc file inside the project
        run_erc(circuit)

    if errors:
        sys.exit(f"\nFAILED: {errors} DRC error(s). Fix before fabrication.")
    print("\nPASSED: no DRC errors.")


if __name__ == "__main__":
    main()
