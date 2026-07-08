"""gen_fp_lib_table.py

Write a global KiCad fp-lib-table that kinet2pcb (used by SKiDL's
generate_pcb) can actually parse.

Why this exists: KiCad 10's stock fp-lib-table uses quoted tokens like
``(type "KiCad")`` and only lives under the ``kicad/10.0`` config dir.
kinet2pcb (1.1.x) (a) only searches config dirs for versions 9.0..5.0, and
(b) compares the *type* field without stripping quotes, so ``"KiCad"`` never
equals ``kicad`` and it silently drops every library. This script emits a
table with unquoted ``(type KiCad)`` and absolute URIs into the config dirs
kinet2pcb searches, so footprint lookup works.

Run with KiCad's bundled Python.
"""

import glob
import os
import sys

import pcbtc


def build_table(footprint_dir):
    lines = ["(fp_lib_table", "  (version 7)"]
    pretties = sorted(glob.glob(os.path.join(footprint_dir, "*.pretty")))
    for d in pretties:
        name = os.path.basename(d)[: -len(".pretty")]
        uri = d.replace("\\", "/")
        # (type KiCad) UNQUOTED on purpose — see module docstring.
        lines.append(
            f'  (lib (name "{name}")(type KiCad)(uri "{uri}")(options "")(descr ""))'
        )
    lines.append(")")
    return "\n".join(lines) + "\n", len(pretties)


def main():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        sys.exit("ERROR: APPDATA not set (this script targets Windows KiCad config).")

    table, n = build_table(pcbtc.FOOTPRINT_DIR)

    # kinet2pcb searches these version dirs; write to the ones it will find
    # first, plus 10.0 for KiCad's own use.
    targets = []
    for ver in ("9.0", "10.0"):
        d = os.path.join(appdata, "kicad", ver)
        os.makedirs(d, exist_ok=True)
        targets.append(os.path.join(d, "fp-lib-table"))

    for t in targets:
        with open(t, "w", encoding="utf-8") as f:
            f.write(table)
        print(f"wrote {t} ({n} libraries)")


if __name__ == "__main__":
    main()
