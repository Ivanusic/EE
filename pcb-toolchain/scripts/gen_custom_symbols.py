"""gen_custom_symbols.py - emit libs/io_controller_parts.kicad_sym.

Writes simplified rectangular symbols for parts not in the stock KiCad
libraries (S32K344, FS26, BTS7008-2EPA): a body box + the pins this design
actually uses, laid out evenly on the left/right edges on a 2.54mm grid.
Plain-Python, no pcbnew/skidl dependency, so it can run under any interpreter.
"""

import os

PIN_LEN = 2.54
PIN_PITCH = 2.54
FONT = "(effects (font (size 1.27 1.27)))"


def _r(v):
    return round(v, 3)


def _pin_block(name, number, x, y, angle, ptype="passive"):
    x, y = _r(x), _r(y)
    return (
        f'\t\t\t(pin {ptype} line (at {x} {y} {angle}) (length {PIN_LEN})\n'
        f'\t\t\t\t(name "{name}" {FONT})\n'
        f'\t\t\t\t(number "{number}" {FONT})\n'
        f'\t\t\t)\n'
    )


def make_symbol(name, left_pins, right_pins, ref_prefix="U"):
    """left_pins/right_pins: list of (name, electrical_type)."""
    n = max(len(left_pins), len(right_pins))
    half_h = (n * PIN_PITCH) / 2 + PIN_PITCH / 2
    half_w = 15.24  # wide enough for long channel-pin names
    body = (
        f'\t\t(symbol "{name}_0_1"\n'
        f'\t\t\t(rectangle (start -{half_w} {half_h}) (end {half_w} -{half_h})\n'
        f'\t\t\t\t(stroke (width 0.254) (type default))\n'
        f'\t\t\t\t(fill (type background))\n'
        f'\t\t\t)\n'
        f'\t\t)\n'
    )

    pins = f'\t\t(symbol "{name}_1_1"\n'
    num = 1
    top_y_left = ((len(left_pins) - 1) * PIN_PITCH) / 2
    for i, (pname, ptype) in enumerate(left_pins):
        y = top_y_left - i * PIN_PITCH
        x = -(half_w + PIN_LEN)
        pins += _pin_block(pname, num, x, y, 0, ptype)
        num += 1
    top_y_right = ((len(right_pins) - 1) * PIN_PITCH) / 2
    for i, (pname, ptype) in enumerate(right_pins):
        y = top_y_right - i * PIN_PITCH
        x = half_w + PIN_LEN
        pins += _pin_block(pname, num, x, y, 180, ptype)
        num += 1
    pins += '\t\t)\n'

    sym = (
        f'\t(symbol "{name}"\n'
        f'\t\t(pin_names (offset 1.016))\n'
        f'\t\t(exclude_from_sim no)\n'
        f'\t\t(in_bom yes)\n'
        f'\t\t(on_board yes)\n'
        f'\t\t(property "Reference" "{ref_prefix}" (at -{half_w} {half_h + 2.54} 0)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'\t\t(property "Value" "{name}" (at -{half_w} -{half_h + 2.54} 0)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)))\n'
        f'\t\t)\n'
        f'\t\t(property "Footprint" "" (at 0 0 0)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)) hide)\n'
        f'\t\t)\n'
        f'\t\t(property "Datasheet" "" (at 0 0 0)\n'
        f'\t\t\t(effects (font (size 1.27 1.27)) hide)\n'
        f'\t\t)\n'
        f'{body}{pins}'
        f'\t)\n'
    )
    return sym


def main():
    fs26_left = [
        ("VBAT", "power_in"), ("GND", "power_in"), ("VDD5", "power_out"),
        ("VDD3V3", "power_out"), ("CANH", "passive"), ("CANL", "passive"),
    ]
    fs26_right = [
        ("CAN_TXD", "input"), ("CAN_RXD", "output"), ("WDG_TRIG", "input"),
        ("WDG_ERR", "output"), ("FS0B", "output"), ("FS1B", "output"),
    ]

    s32k_base_left = [
        ("VDD", "power_in"), ("VSS", "power_in"), ("FDCAN_TX", "output"),
        ("FDCAN_RX", "input"), ("WDG_TRIG", "output"), ("WDG_ERR", "input"),
        ("SAFETY_EN1", "input"), ("SAFETY_EN2", "input"), ("I2C_SCL", "bidirectional"),
        ("I2C_SDA", "bidirectional"), ("SWD_CLK", "input"), ("SWD_DIO", "bidirectional"),
        ("SWD_RESET", "input"),
    ]
    ch_pins = []
    for i in range(1, 9):
        ch_pins.append((f"CH{i}_CMD", "bidirectional"))
        ch_pins.append((f"CH{i}_SNS", "input"))
    s32k_left = s32k_base_left + ch_pins[:2]
    s32k_right = ch_pins[2:]

    profet_left = [
        ("VBB", "power_in"), ("GND", "power_in"), ("IN1", "input"), ("IN2", "input"),
    ]
    profet_right = [
        ("OUT1", "output"), ("OUT2", "output"), ("IS1", "output"), ("IS2", "output"),
    ]

    out = (
        '(kicad_symbol_lib\n'
        '\t(version 20231120)\n'
        '\t(generator "io_controller_toolchain")\n'
        '\t(generator_version "1.0")\n'
    )
    out += make_symbol("FS26", fs26_left, fs26_right)
    out += make_symbol("S32K344", s32k_left, s32k_right)
    out += make_symbol("BTS7008-2EPA", profet_left, profet_right)
    out += ')\n'

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_path = os.path.join(repo_root, "libs", "io_controller_parts.kicad_sym")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
