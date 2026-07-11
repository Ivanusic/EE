"""io_controller - General-Purpose J1939 I/O Controller (ADR-001, 2026-07-11).

Safety-rated (PLr = d / ISO 19014) I/O node: NXP S32K344 lockstep MCU + NXP
FS26 Safety SBC (power + CAN transceiver + ASIL-D watchdog + independent
monitor), 8x Universal GP Channel (protected PROFET high-side output as the
default first-spin personality, per the ADR's "Recommended concrete BOM"),
EEPROM config store, SWD debug, Deutsch-style sealed I/O connectors.

S32K344, FS26, and BTS7008-2EPA are not in the stock KiCad symbol libraries,
so they're defined locally in libs/io_controller_parts.kicad_sym: simplified
rectangular symbols carrying the pins this design actually uses (not the full
vendor pinout). Footprints are the closest standard IPC package.

Mirrors the reusable-function shape of non_inverting_stage() in
circuits/opamp_gain_stages.py: one universal_gp_channel() called 8x.
"""

import os
import skidl
from skidl import Part, Net

# ---- local custom-symbol library (S32K344 / FS26 / BTS7008-2EPA) ----------
# A raw filesystem path as the `lib` arg serializes into a broken lib_id
# (Windows drive-letter colon collides with the "nickname:part" separator),
# which fails kicad-cli's schematic loader. Register libs/ as a search
# directory instead and reference the library by nickname, same as the
# stock "Device" / "Power_Protection" nicknames.
LIBS_DIR = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "libs"))
skidl.lib_search_paths[skidl.get_default_tool()].append(LIBS_DIR)
LOCAL_LIB = "io_controller_parts"

R_FP = "Resistor_SMD:R_0805_2012Metric"
C_FP = "Capacitor_SMD:C_0805_2012Metric"

# ---- rails / backbone -------------------------------------------------------
vbat      = Net("VBAT")        # raw 9-32V vehicle rail
vbat_prot = Net("VBAT_PROT")   # after reverse-polarity FET
gnd       = Net("GND")
v5        = Net("V5")          # FS26 buck output
v3v3      = Net("V3V3")        # FS26 LDO output, powers MCU
can_h_raw = Net("CAN_H")       # bus-side, at the connector
can_l_raw = Net("CAN_L")
can_h_sbc = Net("CAN_H_SBC")   # FS26-side, after TVS + common-mode choke
can_l_sbc = Net("CAN_L_SBC")
fdcan_tx  = Net("FDCAN_TX")
fdcan_rx  = Net("FDCAN_RX")
wdg_trig  = Net("WDG_TRIG")
wdg_err   = Net("WDG_ERR")     # SBC -> MCU safe-state / reset
safety_en1 = Net("SAFETY_EN1")
safety_en2 = Net("SAFETY_EN2")
i2c_scl   = Net("I2C_SCL")
i2c_sda   = Net("I2C_SDA")
swd_clk   = Net("SWD_CLK")
swd_dio   = Net("SWD_DIO")
swd_reset = Net("SWD_RESET")

# =============================================================================
# Power input: reverse-polarity protection
# =============================================================================
Q_RP = Part("Device", "Q_PMOS", ref="Q1", value="SQ4953",
            footprint="Package_TO_SOT_SMD:SOT-23")
D_ZRP = Part("Device", "D_Zener", ref="D1", value="15V",
             footprint="Diode_SMD:D_SOD-123")
# Source tied to raw VBAT, drain feeds the protected rail; gate pulled to
# GND through the zener so the FET only conducts with correct polarity.
Q_RP["S"] += vbat
Q_RP["D"] += vbat_prot
Q_RP["G"] += D_ZRP["A"]
D_ZRP["K"] += vbat

# Bulk input cap
C_BULK = Part("Device", "C", ref="C1", value="47uF",
              footprint="Capacitor_SMD:C_1210_3225Metric")
C_BULK[1] += vbat_prot
C_BULK[2] += gnd

# =============================================================================
# CAN physical-layer protection: TVS + common-mode choke, split termination
# =============================================================================
TVS_CAN = Part("Power_Protection", "NUP2105L", ref="D2", value="NUP2105L",
               footprint="Package_TO_SOT_SMD:SOT-23")
TVS_CAN[1] += can_h_raw
TVS_CAN[2] += can_l_raw
TVS_CAN[3] += gnd

CMC = Part("Device", "L", ref="FB1", value="CM_Choke",
           footprint="Inductor_SMD:L_1210_3225Metric")
# Modeled as two coupled inductors is overkill for netlist purposes here;
# route CAN_H/CAN_L through a 2-terminal common-mode choke placeholder pair.
CMC[1] += can_h_raw
CMC[2] += can_h_sbc
CMC2 = Part("Device", "L", ref="FB2", value="CM_Choke",
            footprint="Inductor_SMD:L_1210_3225Metric")
CMC2[1] += can_l_raw
CMC2[2] += can_l_sbc

# Split termination (2x60R + cap to GND), DNP-style end-of-bus option —
# populated here for the first-spin default; remove R2/R3/C2 for mid-bus nodes.
R_T1 = Part("Device", "R", ref="R2", value="60",
            footprint=R_FP)
R_T2 = Part("Device", "R", ref="R3", value="60",
            footprint=R_FP)
C_T = Part("Device", "C", ref="C2", value="4.7nF",
           footprint=C_FP)
term_mid = Net("CAN_TERM_MID")
R_T1[1] += can_h_sbc; R_T1[2] += term_mid
R_T2[1] += term_mid; R_T2[2] += can_l_sbc
C_T[1] += term_mid; C_T[2] += gnd

# =============================================================================
# Safety System Basis Chip: NXP FS26 (power + CAN transceiver + WDG + monitor)
# =============================================================================
U_SBC = Part(LOCAL_LIB, "FS26", ref="U1", value="FS26",
             footprint="Package_QFP:LQFP-32_5x5mm_P0.5mm")
U_SBC["VBAT"] += vbat_prot
U_SBC["GND"] += gnd
U_SBC["VDD5"] += v5
U_SBC["VDD3V3"] += v3v3
U_SBC["CANH"] += can_h_sbc
U_SBC["CANL"] += can_l_sbc
U_SBC["CAN_TXD"] += fdcan_tx
U_SBC["CAN_RXD"] += fdcan_rx
U_SBC["WDG_TRIG"] += wdg_trig
U_SBC["WDG_ERR"] += wdg_err
U_SBC["FS0B"] += safety_en1
U_SBC["FS1B"] += safety_en2

# SBC input/output bulk + decoupling
for ref, val, net_p in [("C3", "10uF", v5), ("C4", "1uF", v3v3), ("C5", "100nF", v3v3)]:
    c = Part("Device", "C", ref=ref, value=val, footprint=C_FP)
    c[1] += net_p
    c[2] += gnd

# =============================================================================
# MCU: NXP S32K344 (dual-core lockstep Cortex-M7)
# =============================================================================
U_MCU = Part(LOCAL_LIB, "S32K344", ref="U2", value="S32K344",
             footprint="Package_QFP:LQFP-100_14x14mm_P0.5mm")
U_MCU["VDD"] += v3v3
U_MCU["VSS"] += gnd
U_MCU["FDCAN_TX"] += fdcan_tx
U_MCU["FDCAN_RX"] += fdcan_rx
U_MCU["WDG_TRIG"] += wdg_trig
U_MCU["WDG_ERR"] += wdg_err
U_MCU["SAFETY_EN1"] += safety_en1
U_MCU["SAFETY_EN2"] += safety_en2
U_MCU["I2C_SCL"] += i2c_scl
U_MCU["I2C_SDA"] += i2c_sda
U_MCU["SWD_CLK"] += swd_clk
U_MCU["SWD_DIO"] += swd_dio
U_MCU["SWD_RESET"] += swd_reset

# MCU decoupling
for i, ref in enumerate(["C6", "C7", "C8"], start=1):
    c = Part("Device", "C", ref=ref, value="100nF", footprint=C_FP)
    c[1] += v3v3
    c[2] += gnd

# =============================================================================
# Universal GP Channel — one reusable sub-circuit, called 8x
# =============================================================================
_ch_n = 0
_res_n = 3   # R1..R3 already used above (reverse-polarity load + CAN term)
_cap_n = 8   # C1..C8 already used above
_profet_n = 0

PROFET_FP = "Package_SO:Infineon_PG-DSO-20-30"


def universal_gp_channel(personality="output"):
    """Instantiate one Universal GP Channel; default personality = protected
    high-side output (BTS7008-2EPA), matching the ADR's first-spin BOM: 4x
    dual PROFET ICs cover all 8 channels. Every channel pad also routes to
    an MCU pin for command + current-sense/fault readback (Decision 6
    diagnostic cross-check: commanded state vs. sensed state).
    """
    global _ch_n, _res_n, _cap_n, _profet_n
    _ch_n += 1
    n = _ch_n

    ch_cmd = Net(f"CH{n}_CMD")     # MCU GPIO -> PROFET IN (commanded state)
    ch_sns = Net(f"CH{n}_SNS")     # PROFET IS -> MCU ADC (current-sense/fault)
    ch_out = Net(f"CH{n}_OUT")     # protected output to the Deutsch connector

    U_MCU[f"CH{n}_CMD"] += ch_cmd
    U_MCU[f"CH{n}_SNS"] += ch_sns

    if personality == "output":
        # Two channels share one dual PROFET IC.
        if n % 2 == 1:
            _profet_n += 1
            globals()[f"_profet_{_profet_n}"] = Part(
                LOCAL_LIB, "BTS7008-2EPA", ref=f"U{2 + _profet_n}",
                value="BTS7008-2EPA", footprint=PROFET_FP)
        profet = globals()[f"_profet_{_profet_n}"]
        leg = "1" if n % 2 == 1 else "2"
        profet["VBB"] += vbat_prot
        profet["GND"] += gnd
        profet[f"IN{leg}"] += ch_cmd
        profet[f"OUT{leg}"] += ch_out
        profet[f"IS{leg}"] += ch_sns
        if leg == "1":
            # decoupling once per IC
            _cap_n += 1
            c = Part("Device", "C", ref=f"C{_cap_n}", value="100nF", footprint=C_FP)
            c[1] += vbat_prot; c[2] += gnd

    elif personality == "digital_in":
        # DNP-selectable pull network (populated here: switch-to-GND sensing).
        _res_n += 1
        r_pull = Part("Device", "R", ref=f"R{_res_n}", value="10k", footprint=R_FP)
        r_pull[1] += v3v3
        r_pull[2] += ch_cmd
        ch_cmd += ch_out   # external switch contact wired straight to the pad

    elif personality == "analog_in":
        # DNP divider for 0-10V -> 0-3.3V (populated: 3:1 divider).
        _res_n += 1
        r_top = Part("Device", "R", ref=f"R{_res_n}", value="20k", footprint=R_FP)
        _res_n += 1
        r_bot = Part("Device", "R", ref=f"R{_res_n}", value="10k", footprint=R_FP)
        r_top[1] += ch_out
        r_top[2] += ch_cmd
        r_bot[1] += ch_cmd
        r_bot[2] += gnd

    return ch_out


# First-spin default BOM: all 8 channels populated as protected high-side
# outputs (per ADR "Recommended concrete BOM" table).
gp_channel_outs = [universal_gp_channel("output") for _ in range(8)]

# =============================================================================
# EEPROM: NodeID + per-channel personality config
# =============================================================================
U_EE = Part("Memory_EEPROM", "24LC256", ref="U6", value="24LC256",
            footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm")
U_EE["VCC"] += v3v3
U_EE["GND"] += gnd
U_EE["SCL"] += i2c_scl
U_EE["SDA"] += i2c_sda
U_EE["WP"] += gnd
for pin in ("A0", "A1", "A2"):
    U_EE[pin] += gnd
C_EE = Part("Device", "C", ref="C20", value="100nF", footprint=C_FP)
C_EE[1] += v3v3
C_EE[2] += gnd

# I2C pull-ups
R_SCL = Part("Device", "R", ref="R20", value="4.7k", footprint=R_FP)
R_SDA = Part("Device", "R", ref="R21", value="4.7k", footprint=R_FP)
R_SCL[1] += v3v3; R_SCL[2] += i2c_scl
R_SDA[1] += v3v3; R_SDA[2] += i2c_sda

# =============================================================================
# SWD debug header
# =============================================================================
J_SWD = Part("Connector_Generic", "Conn_01x04", ref="J1", value="SWD",
             footprint="Connector_PinHeader_1.27mm:PinHeader_1x04_P1.27mm_Vertical")
J_SWD[1] += v3v3
J_SWD[2] += swd_clk
J_SWD[3] += swd_dio
J_SWD[4] += gnd
J_RST = Part("Connector_Generic", "Conn_01x01", ref="J7", value="SWD_RST",
             footprint="Connector_PinHeader_2.54mm:PinHeader_1x01_P2.54mm_Vertical")
J_RST[1] += swd_reset

# Status/diag LEDs
for i, ref in enumerate(["D10", "D11"], start=1):
    r = Part("Device", "R", ref=f"R{30+i}", value="1k", footprint=R_FP)
    led = Part("Device", "LED", ref=ref, value="STATUS", footprint="LED_SMD:LED_0805_2012Metric")
    r[1] += v3v3
    r[2] += led[1]
    led[2] += gnd

# =============================================================================
# Sealed connectors: power/CAN in, 8x GP channel I/O out
# =============================================================================
# NOTE: represented here with a generic 2.54mm header pending a vendor Deutsch
# DT-series KiCad footprint (Decision 5 calls for sealed Deutsch DT in
# production; not in the stock KiCad footprint libraries).
J_PWR_CAN = Part("Connector_Generic", "Conn_01x04", ref="J2", value="PWR_CAN_DT04",
                  footprint="Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical")
J_PWR_CAN[1] += vbat
J_PWR_CAN[2] += gnd
J_PWR_CAN[3] += can_h_raw
J_PWR_CAN[4] += can_l_raw

J_IO = Part("Connector_Generic", "Conn_01x08", ref="J3", value="GP_IO_DT12",
            footprint="Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical")
for i, net in enumerate(gp_channel_outs, start=1):
    J_IO[i] += net

J_GND_RTN = Part("Connector_Generic", "Conn_01x01", ref="J4", value="CH_GND_RTN",
                  footprint="Connector_PinHeader_2.54mm:PinHeader_1x01_P2.54mm_Vertical")
J_GND_RTN[1] += gnd
