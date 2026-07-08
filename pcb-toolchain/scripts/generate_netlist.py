"""generate_netlist.py <circuit.py> [--name NAME]

Run a SKiDL circuit file and emit a KiCad-format netlist into
projects/<name>/<name>.net.

Must run under KiCad's bundled Python (the Makefile handles this).
"""

import argparse
import os
import sys

import pcbtc


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("circuit", help="path to a SKiDL circuit .py file")
    ap.add_argument("--name", help="project name (defaults to circuit filename)")
    args = ap.parse_args()

    pcbtc.setup_env()
    name = args.name or os.path.splitext(os.path.basename(args.circuit))[0]
    circuit_abs = os.path.abspath(args.circuit)
    proj = pcbtc.project_dir(name)
    net_path = os.path.join(proj, f"{name}.net")

    pcbtc.banner(f"Generating netlist for '{name}'")
    # chdir before importing skidl: skidl opens its <script>.erc log at import
    # time in the cwd, so we point that at the project dir to avoid litter.
    os.chdir(proj)
    import skidl
    skidl.set_default_tool(pcbtc.SKIDL_TOOL)
    pcbtc.load_circuit(circuit_abs)

    skidl.generate_netlist(file_=net_path, do_backup=False)

    if not os.path.exists(net_path) or os.path.getsize(net_path) == 0:
        sys.exit("ERROR: netlist was not produced.")
    print(f"\nNetlist written: {net_path} ({os.path.getsize(net_path)} bytes)")


if __name__ == "__main__":
    main()
