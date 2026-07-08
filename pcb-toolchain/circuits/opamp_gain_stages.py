"""opamp_gain_stages - three non-inverting op-amp amplifiers (gain 1, 2, 4).

Three independent TL071 (single JFET-input op-amp) stages sharing common
dual-supply rails (VCC / VEE) and a GND reference.

Non-inverting gain = 1 + Rf/Rg:
    Stage A  gain 1 : voltage follower (OUT tied to IN-, no Rf/Rg)
    Stage B  gain 2 : Rf = 10k, Rg = 10k     -> 1 + 10/10 = 2
    Stage C  gain 4 : Rf = 30k, Rg = 10k     -> 1 + 30/10 = 4

Each stage:
      IN+ o---------------|+\
                          |  >---+----o OUT
              +-----------|-/    |
              |                  |
             [Rg]              [Rf]     (Rg omitted on the gain-1 buffer;
              |                  |        Rf becomes a direct short)
             GND <--------------+

Signal I/O on pin headers; 100nF decoupling on each supply pin per op-amp.
"""

from skidl import Part, Net

# ---- shared power rails -------------------------------------------------
vcc = Net("VCC")     # positive supply (e.g. +12 V)
vee = Net("VEE")     # negative supply (e.g. -12 V)
gnd = Net("GND")     # signal ground / reference

OPAMP_FP = "Package_DIP:DIP-8_W7.62mm"
R_FP     = "Resistor_SMD:R_0805_2012Metric"
C_FP     = "Capacitor_SMD:C_0805_2012Metric"

_opamp_n = 0
_cap_n = 0
_res_n = 0


def _decouple(vplus_pin, vminus_pin):
    """Add 100nF from each supply pin to GND for one op-amp."""
    global _cap_n
    _cap_n += 1
    cp = Part("Device", "C", ref=f"C{_cap_n}", value="100nF", footprint=C_FP)
    _cap_n += 1
    cm = Part("Device", "C", ref=f"C{_cap_n}", value="100nF", footprint=C_FP)
    cp[1] += vplus_pin; cp[2] += gnd
    cm[1] += vminus_pin; cm[2] += gnd


def non_inverting_stage(sig_in, sig_out, rf=None, rg=None):
    """Build one non-inverting op-amp stage.

    rf/rg in ohms; if both None -> unity-gain buffer (OUT -> IN- direct).
    TL071 pins: 2=IN-, 3=IN+, 4=V-, 6=OUT, 7=V+.
    """
    global _opamp_n, _res_n
    _opamp_n += 1
    u = Part("Amplifier_Operational", "TL071", ref=f"U{_opamp_n}",
             value="TL071", footprint=OPAMP_FP)

    u[3] += sig_in          # non-inverting input <- signal
    u[6] += sig_out         # output
    u[7] += vcc             # V+
    u[4] += vee             # V-
    _decouple(u[7], u[4])

    inv = Net(f"U{_opamp_n}_INV")   # inverting-input node
    u[2] += inv

    if rf is None and rg is None:
        # Unity-gain follower: feedback is a direct wire OUT -> IN-.
        inv += sig_out
    else:
        _res_n += 1
        Rf = Part("Device", "R", ref=f"R{_res_n}", value=_ohm(rf), footprint=R_FP)
        _res_n += 1
        Rg = Part("Device", "R", ref=f"R{_res_n}", value=_ohm(rg), footprint=R_FP)
        # Rf: OUT -> inverting node ; Rg: inverting node -> GND
        Rf[1] += sig_out; Rf[2] += inv
        Rg[1] += inv;     Rg[2] += gnd
    return u


def _ohm(v):
    return f"{v//1000}k" if v >= 1000 and v % 1000 == 0 else str(v)


# ---- connectors ---------------------------------------------------------
# Power in: VCC / GND / VEE
J_PWR = Part("Connector_Generic", "Conn_01x03", ref="J1", value="PWR",
             footprint="Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical")
J_PWR[1] += vcc
J_PWR[2] += gnd
J_PWR[3] += vee

# Signal inputs: IN_A / IN_B / IN_C / GND
J_IN = Part("Connector_Generic", "Conn_01x04", ref="J2", value="IN",
            footprint="Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical")
in_a, in_b, in_c = Net("IN_A"), Net("IN_B"), Net("IN_C")
J_IN[1] += in_a
J_IN[2] += in_b
J_IN[3] += in_c
J_IN[4] += gnd

# Signal outputs: OUT_A / OUT_B / OUT_C / GND
J_OUT = Part("Connector_Generic", "Conn_01x04", ref="J3", value="OUT",
             footprint="Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical")
out_a, out_b, out_c = Net("OUT_A"), Net("OUT_B"), Net("OUT_C")
J_OUT[1] += out_a
J_OUT[2] += out_b
J_OUT[3] += out_c
J_OUT[4] += gnd

# ---- the three stages ---------------------------------------------------
non_inverting_stage(in_a, out_a)                       # gain 1 (buffer)
non_inverting_stage(in_b, out_b, rf=10000, rg=10000)   # gain 2
non_inverting_stage(in_c, out_c, rf=30000, rg=10000)   # gain 4
