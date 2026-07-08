<#
.SYNOPSIS
  Windows driver for the PCB toolchain (equivalent to the Makefile targets).

.EXAMPLE
  ./pcb.ps1 all example_blinky
  ./pcb.ps1 new my_design
  ./pcb.ps1 board example_blinky
  ./pcb.ps1 route example_blinky -Passes 50

.NOTES
  Runs every pipeline script under KiCad's bundled Python (the only interpreter
  that can import pcbnew). Override with -KicadPython or $env:KICAD_PYTHON.
#>
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('new','netlist','board','route','check','fab','preview','all','clean','help')]
    [string]$Target,

    [Parameter(Position = 1)]
    [string]$Name,

    [int]$Passes,
    [string]$Size,
    [switch]$Png,
    [string]$KicadPython
)

# NOTE: deliberately NOT 'Stop'. The pipeline scripts write progress warnings
# to stderr (SKiDL logging, pcbnew notes); under 'Stop', Windows PowerShell
# turns any native-command stderr line into a terminating NativeCommandError.
# We gate success on $LASTEXITCODE in Invoke-Py instead.
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$scripts = Join-Path $root 'scripts'

# Locate KiCad's bundled python.
$py = $KicadPython
if (-not $py) { $py = $env:KICAD_PYTHON }
if (-not $py) {
    foreach ($c in @('D:\Apps\KiCad\bin\python.exe',
                     'C:\Program Files\KiCad\10.0\bin\python.exe',
                     'C:\Program Files\KiCad\9.0\bin\python.exe')) {
        if (Test-Path $c) { $py = $c; break }
    }
}
if (-not $py -or -not (Test-Path $py)) {
    throw "KiCad bundled python not found. Pass -KicadPython <path> or set `$env:KICAD_PYTHON."
}

function Invoke-Py([string]$script, [string[]]$rest) {
    & $py (Join-Path $scripts $script) @rest
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

function Require-Name {
    if (-not $Name) { throw "This target needs a design name, e.g. ./pcb.ps1 $Target my_design" }
}

$circuit = if ($Name) { Join-Path $root "circuits\$Name.py" } else { $null }

switch ($Target) {
    'help' {
        Write-Host "Targets (usage: ./pcb.ps1 <target> <name> [options]):"
        Write-Host "  new       scaffold circuits/<name>.py"
        Write-Host "  netlist   SKiDL circuit -> projects/<name>/<name>.net"
        Write-Host "  board     netlist -> placed .kicad_pcb with outline (-Size 50x40)"
        Write-Host "  route     autoroute with Freerouting (-Passes N)"
        Write-Host "  check     DRC (+ SKiDL ERC); fails on DRC errors"
        Write-Host "  fab       gerbers, drill, BOM, pick-and-place, zip"
        Write-Host "  preview   render board SVG (-Png for 3D png)"
        Write-Host "  all       board -> route -> check -> fab -> preview"
        Write-Host "  clean     remove projects/<name>/"
    }
    'new'     { Require-Name; Invoke-Py 'scaffold_circuit.py' @($Name) }
    'netlist' { Require-Name; Invoke-Py 'generate_netlist.py' @($circuit) }
    'board'   {
        Require-Name
        $a = @($circuit); if ($Size) { $a += @('--size', $Size) }
        Invoke-Py 'build_board.py' $a
    }
    'route'   {
        Require-Name
        $a = @($Name); if ($Passes) { $a += @('--passes', "$Passes") }
        Invoke-Py 'autoroute.py' $a
    }
    'check'   { Require-Name; Invoke-Py 'check_design.py' @($Name) }
    'fab'     { Require-Name; Invoke-Py 'export_fab.py' @($Name) }
    'preview' {
        Require-Name
        $a = @($Name); if ($Png) { $a += '--png' }
        Invoke-Py 'render_preview.py' $a
    }
    'all' {
        Require-Name
        $b = @($circuit); if ($Size) { $b += @('--size', $Size) }
        Invoke-Py 'build_board.py' $b
        $r = @($Name); if ($Passes) { $r += @('--passes', "$Passes") }
        Invoke-Py 'autoroute.py' $r
        Invoke-Py 'check_design.py' @($Name)
        Invoke-Py 'export_fab.py' @($Name)
        $p = @($Name); if ($Png) { $p += '--png' }
        Invoke-Py 'render_preview.py' $p
        Write-Host "`n== all complete for $Name ==" -ForegroundColor Green
    }
    'clean' {
        Require-Name
        $d = Join-Path $root "projects\$Name"
        if (Test-Path $d) { Remove-Item -Recurse -Force $d; Write-Host "Removed $d" }
        else { Write-Host "Nothing to clean at $d" }
    }
}
