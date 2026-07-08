"""regulator_3v3 - 5V -> 3.3V linear regulator board (AMS1117-3.3).

Tests power/ground handling: bulk input/output capacitors, a shared GND net
across many pins, and a power-on LED. ~9 parts.

    VIN(5V) --[C1]--+--> AMS1117 VI
                    |
    AMS1117 VO --+--[C2]--+--> VOUT(3.3V)
                 |        |
                 +--[R1]-[D1]--> GND (power LED)
"""

from skidl import Part, Net

vin = Net("VIN_5V")
v3 = Net("+3V3")
gnd = Net("GND")

J1 = Part("Connector_Generic", "Conn_01x02", ref="J1", value="5V IN",
          footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")
J2 = Part("Connector_Generic", "Conn_01x02", ref="J2", value="3V3 OUT",
          footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")

U1 = Part("Regulator_Linear", "AMS1117-3.3", ref="U1", value="AMS1117-3.3",
          footprint="Package_TO_SOT_SMD:SOT-223-3_TabPin2")

C1 = Part("Device", "C", ref="C1", value="10uF",
          footprint="Capacitor_SMD:C_0805_2012Metric")   # input bulk
C2 = Part("Device", "C", ref="C2", value="22uF",
          footprint="Capacitor_SMD:C_0805_2012Metric")   # output bulk
C3 = Part("Device", "C", ref="C3", value="100nF",
          footprint="Capacitor_SMD:C_0805_2012Metric")   # output decoupling

R1 = Part("Device", "R", ref="R1", value="1k",
          footprint="Resistor_SMD:R_0805_2012Metric")
D1 = Part("Device", "LED", ref="D1", value="PWR",
          footprint="LED_SMD:LED_0805_2012Metric")

# Power in / out
J1[1] += vin
J1[2] += gnd
J2[1] += v3
J2[2] += gnd

# Regulator: pin1 GND, pin2 VO, pin3 VI
U1[3] += vin
U1[2] += v3
U1[1] += gnd

# Caps
C1[1] += vin;  C1[2] += gnd
C2[1] += v3;   C2[2] += gnd
C3[1] += v3;   C3[2] += gnd

# Power LED on the 3V3 rail
R1[1] += v3
R1[2] += D1[1]
D1[2] += gnd
