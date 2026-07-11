"""gen_schematic.py <name> - generate a viewable, labels-only .kicad_sch.

Run with KiCad's bundled Python. See GUIDE.md §9.
"""
import builtins
import os
import sys

import pcbtc

def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "io_controller"
    pcbtc.setup_env()
    import skidl
    proj = pcbtc.project_dir(name)
    os.chdir(proj)
    skidl.set_default_tool(pcbtc.SKIDL_TOOL)
    pcbtc.load_circuit(os.path.join(pcbtc.CIRCUITS_DIR, f"{name}.py"))
    for net in builtins.default_circuit.nets:
        net.stub = True
    skidl.generate_schematic(filepath=proj, top_name=name, title=name)
    print(f"Schematic written under {proj}")

if __name__ == "__main__":
    main()
