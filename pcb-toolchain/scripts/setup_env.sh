#!/usr/bin/env bash
# setup_env.sh — install & configure the PCB toolchain (idempotent).
#
# Windows (run in Git Bash as Administrator). Installs KiCad 10, Python, and a
# JDK via winget, downloads the Freerouting jar, installs SKiDL into KiCad's
# bundled Python, and applies two compatibility fixes needed for KiCad 10 +
# kinet2pcb (see below). Re-running is safe.
#
# For macOS/Linux the tool names differ (brew/apt); the Python and config steps
# are the same idea. This script targets the environment this toolchain was
# built and validated on: Windows 10 + KiCad 10.0.3.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENDOR="$REPO/scripts/vendor"
FREEROUTING_VER="1.9.0"   # runs on Java 11+; 2.x needs Java 25

log() { echo -e "\n=== $* ==="; }

detect_kicad_root() {
  local lad
  lad="$(cygpath -u "${LOCALAPPDATA:-}" 2>/dev/null || echo "${LOCALAPPDATA:-}")"
  for c in "D:/Apps/KiCad" "C:/Program Files/KiCad/10.0" "C:/Program Files/KiCad/9.0" \
           "$lad/Programs/KiCad/10.0" "$lad/Programs/KiCad/9.0"; do
    [ -n "$c" ] && [ -x "$c/bin/python.exe" ] && { echo "$c"; return; }
  done
  return 1
}

log "Installing KiCad / Python / JDK via winget (skips if present)"
if command -v winget >/dev/null 2>&1; then
  winget list --id KiCad.KiCad         >/dev/null 2>&1 || winget install --id KiCad.KiCad         -e --accept-source-agreements --accept-package-agreements --disable-interactivity || true
  winget list --id Python.Python.3.12  >/dev/null 2>&1 || winget install --id Python.Python.3.12  -e --scope machine --accept-source-agreements --accept-package-agreements --disable-interactivity || true
  winget list --id Microsoft.OpenJDK.21>/dev/null 2>&1 || winget install --id Microsoft.OpenJDK.21 -e --scope machine --accept-source-agreements --accept-package-agreements --disable-interactivity || true
else
  echo "winget not found — install KiCad 10, Python 3.10+, and a JDK 11+ manually."
fi

KICAD_ROOT="${KICAD_ROOT:-$(detect_kicad_root || true)}"
[ -n "${KICAD_ROOT:-}" ] || { echo "ERROR: KiCad not found; set KICAD_ROOT."; exit 1; }
KPY="$KICAD_ROOT/bin/python.exe"
log "Using KiCad at: $KICAD_ROOT"

log "Installing SKiDL (+ kinet2pcb, hierplace) into KiCad's Python"
"$KPY" -m pip install --no-warn-script-location --upgrade pip
"$KPY" -m pip install --no-warn-script-location skidl

log "Downloading Freerouting $FREEROUTING_VER jar"
mkdir -p "$VENDOR"
if [ ! -f "$VENDOR/freerouting.jar" ]; then
  URL="https://github.com/freerouting/freerouting/releases/download/v${FREEROUTING_VER}/freerouting-${FREEROUTING_VER}.jar"
  curl -L -o "$VENDOR/freerouting.jar" "$URL"
fi
echo "freerouting.jar: $(du -h "$VENDOR/freerouting.jar" | cut -f1)"

# FIX 1: kinet2pcb hardcodes C:\Program Files\KiCad\<ver> to locate pcbnew and
# only knows versions 5.0-9.0. A junction named 9.0 -> our KiCad lets it find
# pcbnew (which is already importable under KiCad's own Python). Requires
# write access to C:\Program Files, i.e. an admin shell -- on a non-admin
# machine this best-effort attempt is expected to fail silently and that's
# fine: pcbtc.setup_env()'s os.path.isdir shim covers the same case without
# needing the junction (see TRUTH.md's 2026-07-11 entry).
if [ "$(uname -o 2>/dev/null || echo)" = "Msys" ] || [[ "${OS:-}" == Windows* ]]; then
  LINK="C:/Program Files/KiCad/9.0"
  if [ ! -e "$LINK" ]; then
    log "Creating junction $LINK -> $KICAD_ROOT (for kinet2pcb; best-effort, needs admin)"
    ( cmd //c mklink //J "C:\\Program Files\\KiCad\\9.0" "$(cygpath -w "$KICAD_ROOT")" || \
      powershell -NoProfile -Command "New-Item -ItemType Junction -Path 'C:\\Program Files\\KiCad\\9.0' -Target '$(cygpath -w "$KICAD_ROOT")'" ) || \
      echo "  (skipped: no write access to C:\\Program Files -- not fatal, pcbtc.py has a fallback)"
  fi
fi

# FIX 2: write a kinet2pcb-parseable global fp-lib-table (unquoted type,
# absolute URIs) into the KiCad config dirs it searches.
log "Generating kinet2pcb-friendly fp-lib-table"
"$KPY" "$REPO/scripts/gen_fp_lib_table.py"

# Also install a sym-lib-table so the KiCad GUI resolves symbols if opened.
if [ -n "${APPDATA:-}" ] && [ -f "$KICAD_ROOT/share/kicad/template/sym-lib-table" ]; then
  for ver in 9.0 10.0; do
    mkdir -p "$APPDATA/kicad/$ver"
    cp -f "$KICAD_ROOT/share/kicad/template/sym-lib-table" "$APPDATA/kicad/$ver/sym-lib-table"
  done
fi

log "Verifying installs"
"$KICAD_ROOT/bin/kicad-cli.exe" version
"$KPY" -c "import skidl, pcbnew, kinet2pcb, hierplace; print('skidl', skidl.__version__, '| pcbnew', pcbnew.Version())"
JAVA="$(ls 'C:/Program Files/Microsoft'/jdk*/bin/java.exe 2>/dev/null | head -1 || echo java)"
"$JAVA" -jar "$VENDOR/freerouting.jar" --help >/dev/null 2>&1 && echo "freerouting: OK" || echo "freerouting: check Java version"

log "Setup complete. Try:  ./pcb.ps1 all example_blinky"
