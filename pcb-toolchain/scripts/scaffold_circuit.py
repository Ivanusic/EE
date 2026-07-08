"""scaffold_circuit.py <name>

Create circuits/<name>.py from a minimal SKiDL template (a resistor + LED)
so a new design has a working starting point. Refuses to overwrite.
"""

import os
import sys

import pcbtc

TEMPLATE = '''\
"""{name} - describe your circuit here.

SKiDL circuit description. Run via the toolchain, e.g.:
    ./pcb.ps1 all {name}          (Windows)
    make all NAME={name}          (with GNU make)
"""

from skidl import Part, Net

vcc = Net("VCC")
gnd = Net("GND")

# Power input header.
J1 = Part("Connector_Generic", "Conn_01x02", ref="J1", value="PWR",
          footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")
J1[1] += vcc
J1[2] += gnd

# Example: a current-limited LED across the rails.
R1 = Part("Device", "R", ref="R1", value="1k",
          footprint="Resistor_SMD:R_0805_2012Metric")
D1 = Part("Device", "LED", ref="D1", value="LED",
          footprint="LED_SMD:LED_0805_2012Metric")

R1[1] += vcc
R1[2] += D1[1]      # anode
D1[2] += gnd        # cathode
'''


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: scaffold_circuit.py <name>")
    name = sys.argv[1]
    os.makedirs(pcbtc.CIRCUITS_DIR, exist_ok=True)
    path = os.path.join(pcbtc.CIRCUITS_DIR, f"{name}.py")
    if os.path.exists(path):
        sys.exit(f"ERROR: {path} already exists; not overwriting.")
    with open(path, "w", encoding="utf-8") as f:
        f.write(TEMPLATE.format(name=name))
    print(f"Created {path}\nEdit it, then run the pipeline for '{name}'.")


if __name__ == "__main__":
    main()
