"""example_blinky - a 555-timer astable LED blinker (~1 Hz).

This is a SKiDL circuit description. It is *run*, not imported: a driver
script (scripts/generate_netlist.py or scripts/build_board.py) sets up the
KiCad library environment and the default tool, then executes this file so the
parts/nets register in SKiDL's default circuit.

Astable 555 oscillator:
    f = 1.44 / ((R1 + 2*R2) * C1)
    R1=10k, R2=68k, C1=10uF  ->  ~1 Hz
The OUT pin drives an LED through a current-limiting resistor.
"""

from skidl import Part, Net

# --- Power rails ------------------------------------------------------------
vcc = Net("VCC")
gnd = Net("GND")

# --- Parts ------------------------------------------------------------------
J1 = Part("Connector_Generic", "Conn_01x02", ref="J1", value="PWR 5V",
          footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

U1 = Part("Timer", "NE555P", ref="U1", value="NE555P",
          footprint="Package_DIP:DIP-8_W7.62mm")

R1 = Part("Device", "R", ref="R1", value="10k",
          footprint="Resistor_SMD:R_0805_2012Metric")
R2 = Part("Device", "R", ref="R2", value="68k",
          footprint="Resistor_SMD:R_0805_2012Metric")
Rled = Part("Device", "R", ref="R3", value="330",
            footprint="Resistor_SMD:R_0805_2012Metric")

C1 = Part("Device", "C", ref="C1", value="10uF",
          footprint="Capacitor_SMD:C_0805_2012Metric")
C2 = Part("Device", "C", ref="C2", value="10nF",
          footprint="Capacitor_SMD:C_0805_2012Metric")

D1 = Part("Device", "LED", ref="D1", value="LED",
          footprint="LED_SMD:LED_0805_2012Metric")

# --- Power connector --------------------------------------------------------
J1[1] += vcc
J1[2] += gnd

# --- 555 power + reset ------------------------------------------------------
U1[8] += vcc          # VCC
U1[1] += gnd          # GND
U1[4] += vcc          # ~RST tied high (always enabled)

# --- Timing network ---------------------------------------------------------
trig_thres = Net("TRIG_THRES")   # TRIGGER + THRESHOLD tied together
disch = Net("DISCH")             # DISCHARGE node between R1 and R2

R1[1] += vcc
R1[2] += disch
U1[7] += disch                   # DISCHARGE
R2[1] += disch
R2[2] += trig_thres
U1[2] += trig_thres              # TRIGGER
U1[6] += trig_thres              # THRESHOLD
C1[1] += trig_thres              # timing cap to GND
C1[2] += gnd

# --- Control-voltage decoupling ---------------------------------------------
U1[5] += Net("CTRL")
C2[1] += U1[5]
C2[2] += gnd

# --- Output stage -----------------------------------------------------------
out = Net("OUT")
led_a = Net("LED_A")
U1[3] += out
Rled[1] += out
Rled[2] += led_a
D1[1] += led_a                   # LED anode
D1[2] += gnd                     # LED cathode
