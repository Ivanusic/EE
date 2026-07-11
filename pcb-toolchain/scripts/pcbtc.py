"""pcbtc - shared configuration and helpers for the PCB toolchain.

Every pipeline script imports this module *first* and calls ``setup_env()``
before importing ``skidl``/``pcbnew``, because SKiDL reads the KiCad library
environment variables at import time.

All pipeline Python scripts are meant to run under KiCad's *bundled* Python
(``<KICAD_ROOT>/bin/python.exe``), which is the only interpreter that can
``import pcbnew``. The Makefile enforces this.

Paths can be overridden with environment variables (KICAD_ROOT, JAVA_EXE,
FREEROUTING_JAR) so the toolchain is portable to other machines/versions.
"""

import glob
import os
import sys

# --- Locations (overridable via environment) --------------------------------

def _first_existing(*paths):
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(REPO_ROOT, "scripts")
CIRCUITS_DIR = os.path.join(REPO_ROOT, "circuits")
PROJECTS_DIR = os.path.join(REPO_ROOT, "projects")
LIBS_DIR = os.path.join(REPO_ROOT, "libs")

KICAD_ROOT = os.environ.get("KICAD_ROOT") or _first_existing(
    r"D:\Apps\KiCad",
    r"C:\Program Files\KiCad\10.0",
    r"C:\Program Files\KiCad\9.0",
    # Per-user winget install (no admin rights): lands under LOCALAPPDATA
    # instead of Program Files.
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "KiCad", "10.0"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "KiCad", "9.0"),
)
if not KICAD_ROOT:
    sys.exit("ERROR: KiCad install not found. Set KICAD_ROOT to your KiCad folder.")

KICAD_BIN = os.path.join(KICAD_ROOT, "bin")
KICAD_SHARE = os.path.join(KICAD_ROOT, "share", "kicad")
KICAD_CLI = os.path.join(KICAD_BIN, "kicad-cli.exe")
KICAD_PYTHON = os.path.join(KICAD_BIN, "python.exe")
SYMBOL_DIR = os.path.join(KICAD_SHARE, "symbols")
FOOTPRINT_DIR = os.path.join(KICAD_SHARE, "footprints")
MODEL3D_DIR = os.path.join(KICAD_SHARE, "3dmodels")

JAVA_EXE = os.environ.get("JAVA_EXE") or _first_existing(
    *glob.glob(r"C:\Program Files\Microsoft\jdk*\bin\java.exe"),
    *glob.glob(r"C:\Program Files\Eclipse Adoptium\jdk*\bin\java.exe"),
) or "java"

FREEROUTING_JAR = os.environ.get("FREEROUTING_JAR") or os.path.join(
    SCRIPTS_DIR, "vendor", "freerouting.jar"
)

# SKiDL only knows about KiCad tool versions up to 9; KiCad 10's symbol format
# is read fine by the kicad9 reader.
SKIDL_TOOL = "kicad9"


# --- Environment setup ------------------------------------------------------

def setup_env():
    """Point KiCad + SKiDL at the installed libraries and import pcbnew.

    Must be called before ``import skidl``. Importing ``pcbnew`` here (early,
    before kinet2pcb does) makes its harmless out-of-GUI action-plugin assert
    fire once and be cached, so later imports don't re-trigger it.
    """
    for ver in ("6", "7", "8", "9", "10"):
        os.environ[f"KICAD{ver}_SYMBOL_DIR"] = SYMBOL_DIR
        os.environ[f"KICAD{ver}_FOOTPRINT_DIR"] = FOOTPRINT_DIR
        os.environ[f"KICAD{ver}_3DMODEL_DIR"] = MODEL3D_DIR
    os.environ["KICAD_SYMBOL_DIR"] = SYMBOL_DIR
    try:
        # pcbnew's harmless headless action_plugin.cpp assert
        # ("PgmOrNull() failed in register_action()") routes to a modal wx
        # dialog when a wxApp context exists; in a non-interactive window
        # station (this sandbox) nothing services that dialog and the
        # process hangs indefinitely. Disabling wx asserts before the first
        # pcbnew import makes it print-and-continue like it's supposed to.
        import wx
        wx.DisableAsserts()
    except ImportError:
        pass
    try:
        import pcbnew  # noqa: F401  (early import; see docstring)
    except Exception as e:  # pragma: no cover - only under non-KiCad python
        sys.exit(
            "ERROR: could not import pcbnew. Run pipeline scripts with KiCad's "
            f"bundled Python:\n  {KICAD_PYTHON}\n({e})"
        )
    _shim_kinet2pcb_pcbnew_discovery()


def _shim_kinet2pcb_pcbnew_discovery():
    """kinet2pcb hardcodes C:\\Program Files\\KiCad\\<5.0..9.0> to find pcbnew
    and raises *before* even attempting `import pcbnew` if none of those exist.
    On a non-admin / per-user KiCad install (e.g. under %LOCALAPPDATA%) none of
    them do. Since pcbnew is already imported and cached in sys.modules above,
    kinet2pcb's own `import pcbnew` will resolve from that cache regardless of
    sys.path -- we only need its directory-existence probe to pass once. Patch
    os.path.isdir narrowly for that one hardcoded path (process-local, and only
    when the real KiCad-under-Program-Files layout is absent).
    """
    if os.name != "nt" or os.path.isdir(r"C:\Program Files\KiCad"):
        return
    target = os.path.normcase(r"C:\Program Files\KiCad\9.0")
    real_isdir = os.path.isdir

    def _isdir_shim(path):
        if os.path.normcase(str(path)) == target:
            return True
        return real_isdir(path)

    os.path.isdir = _isdir_shim


def project_dir(name, create=True):
    d = os.path.join(PROJECTS_DIR, name)
    if create:
        os.makedirs(d, exist_ok=True)
    return d


def load_circuit(circuit_path):
    """Execute a SKiDL circuit file so it populates the default circuit.

    Returns the circuit's base name (used as the project name).
    """
    import runpy

    circuit_path = os.path.abspath(circuit_path)
    if not os.path.exists(circuit_path):
        sys.exit(f"ERROR: circuit file not found: {circuit_path}")
    runpy.run_path(circuit_path, run_name="__circuit__")
    return os.path.splitext(os.path.basename(circuit_path))[0]


def banner(msg):
    print("\n" + "=" * 70 + f"\n{msg}\n" + "=" * 70, flush=True)
