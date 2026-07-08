"""attiny85_breakout - ATtiny85 microcontroller breakout board.

Tests a larger part count, decoupling, a 6-pin AVR ISP programming header, a
reset pull-up, a user LED on PB0, and GPIO breakout headers. ~11 parts.
"""

from skidl import Part, Net

vcc = Net("VCC")
gnd = Net("GND")

# --- Power input ------------------------------------------------------------
J_PWR = Part("Connector_Generic", "Conn_01x02", ref="J1", value="PWR",
             footprint="Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")
J_PWR[1] += vcc
J_PWR[2] += gnd

# --- MCU --------------------------------------------------------------------
U1 = Part("MCU_Microchip_ATtiny", "ATtiny85-20P", ref="U1", value="ATtiny85",
          footprint="Package_DIP:DIP-8_W7.62mm")
# Pins: 1 ~RESET/PB5, 2 PB3, 3 PB4, 4 GND, 5 PB0, 6 PB1, 7 PB2, 8 VCC
U1[8] += vcc
U1[4] += gnd

# --- Decoupling -------------------------------------------------------------
C1 = Part("Device", "C", ref="C1", value="100nF",
          footprint="Capacitor_SMD:C_0805_2012Metric")
C2 = Part("Device", "C", ref="C2", value="10uF",
          footprint="Capacitor_SMD:C_0805_2012Metric")
for c in (C1, C2):
    c[1] += vcc
    c[2] += gnd

# --- Reset pull-up ----------------------------------------------------------
reset = Net("RESET")
R_RST = Part("Device", "R", ref="R1", value="10k",
             footprint="Resistor_SMD:R_0805_2012Metric")
R_RST[1] += vcc
R_RST[2] += reset
U1[1] += reset

# --- AVR ISP programming header --------------------------------------------
# AVR-ISP-6: 1 MISO, 2 VCC, 3 SCK, 4 MOSI, 5 ~RST, 6 GND
ISP = Part("Connector", "AVR-ISP-6", ref="J2", value="ISP",
           footprint="Connector_PinHeader_2.54mm:PinHeader_2x03_P2.54mm_Vertical")
miso = Net("MISO"); sck = Net("SCK"); mosi = Net("MOSI")
ISP["VCC"] += vcc
ISP["GND"] += gnd
ISP["~{RST}"] += reset
ISP["MISO"] += miso
ISP["SCK"] += sck
ISP["MOSI"] += mosi
U1[6] += miso   # PB1 / MISO
U1[7] += sck    # PB2 / SCK
U1[5] += mosi   # PB0 / MOSI

# --- User LED on PB4 --------------------------------------------------------
led_n = Net("LED_PB4")
R_LED = Part("Device", "R", ref="R2", value="330",
             footprint="Resistor_SMD:R_0805_2012Metric")
D1 = Part("Device", "LED", ref="D1", value="USER",
          footprint="LED_SMD:LED_0805_2012Metric")
U1[3] += led_n      # PB4
R_LED[1] += led_n
R_LED[2] += D1[1]
D1[2] += gnd

# --- GPIO breakout header ---------------------------------------------------
J_IO = Part("Connector_Generic", "Conn_01x03", ref="J3", value="GPIO",
            footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical")
J_IO[1] += led_n    # PB4
J_IO[2] += vcc
J_IO[3] += gnd
