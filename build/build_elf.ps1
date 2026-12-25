<#
.SYNOPSIS
  Builds ZhiThemes-Creator.elf in WSL (Ubuntu-26.04) with the PS5 payload SDK v0.52
  plus the firmware 14.42 (build/make_sdk.sh).

.EXAMPLE
  .\build_elf.ps1
  .\build_elf.ps1 -Editor ..\app\editor.html -Out ..\release\ZhiThemes-Creator.elf -Clean
  .\build_elf.ps1 -Baseline        # unmodified upstream, for comparison with a known ELF
  .\build_elf.ps1 -Diag            # diagnostic build: release\ZhiThemes-Creator-diag.elf
  .\build_elf.ps1 -Sdk /opt/ps5-payload-sdk-0.52 -Work /home/me/zt-build   # another SDK or build folder (WSL paths)
  .\build_elf.ps1 -Epoch 1797580325   # the build time in the ELF (default: BUILD_EPOCH in studio_release.py)

  The same source and the same -Epoch give the same ELF, byte for byte.
#>
param(
  [string]$Editor,
  [string]$ThemeJs,
  [string]$Hsm,
  [string]$Out,
  [switch]$Clean,
  [switch]$Baseline,
  [switch]$Diag,
  [int]$Jobs = 4,
  [string]$Distro = 'Ubuntu-26.04',
  # WSL paths; they win over build\local.env
  [string]$Sdk,
  [string]$Work,
  # seconds since 1970; default: BUILD_EPOCH in build\studio_release.py (the release's own)
  [long]$Epoch = -1
)
$ErrorActionPreference = 'Stop'
if ($Baseline -and $Diag) { throw '-Baseline and -Diag cannot be combined' }

$proj = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $Editor)  { $Editor  = Join-Path $proj 'app\editor.html' }
if (-not $ThemeJs) { $ThemeJs = Join-Path $proj 'app\theme.js' }
if (-not $Out)     { $Out     = Join-Path $proj ($(if ($Baseline) { 'release\baseline-ZhiThemes.elf' } elseif ($Diag) { 'release\ZhiThemes-Creator-diag.elf' } else { 'release\ZhiThemes-Creator.elf' })) }
# relative to the PowerShell location (not the process folder that [IO.Path]::GetFullPath uses)
$Out = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out)

function ConvertTo-WslPath([string]$p, [bool]$mustExist) {
  $full = if ($mustExist) { (Resolve-Path -LiteralPath $p).Path } else { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($p) }
  # forward slashes: wsl.exe hands an argument without spaces to the shell unquoted, which drops backslashes
  $r = (wsl.exe -d $Distro -- wslpath -a ($full -replace '\\', '/')) | Select-Object -First 1
  # a missing distro answers with an error text (UTF-16) and a non-zero exit code
  if ($LASTEXITCODE -ne 0 -or -not $r) { throw "wslpath failed for $full (is the WSL distro '$Distro' installed?)" }
  return $r.Trim()
}

$sh   = ConvertTo-WslPath (Join-Path $PSScriptRoot 'build_elf.sh') $true
$shArgs = @('--jobs', "$Jobs", '--out', (ConvertTo-WslPath $Out $false))
if ($Baseline) { $shArgs += '--baseline' }
else {
  $shArgs += @('--editor', (ConvertTo-WslPath $Editor $true), '--themejs', (ConvertTo-WslPath $ThemeJs $true))
  # Home Screen Manager (lazyboy6791, GPL-3.0) is built from its source and goes into the ELF with LiveShell
  # (ZiZc3, GPL-3.0); build\homescreen_bundle.py fetch puts the source here
  if (-not $Hsm) {
    $hsmVersion = $null
    try { $hsmVersion = & python -I -c "import sys; sys.path.insert(0, r'$PSScriptRoot'); import homescreen_bundle as h; print(h.VERSION)" } catch { }
    if (-not $hsmVersion) { throw "python did not tell the Home Screen Manager version (is Python on the PATH?); or pass -Hsm <folder with its fetched source>" }
    $hsmVersion = "$hsmVersion".Trim()
    $Hsm = Join-Path $HOME ".ps5-theme-studio\homescreenmanager\$hsmVersion"
  }
  if (-not (Test-Path -LiteralPath $Hsm -PathType Container)) { throw "the source of Home Screen Manager is not there: $Hsm (python build\homescreen_bundle.py fetch)" }
  $shArgs += @('--hsm', (ConvertTo-WslPath $Hsm $true))
}
if ($Sdk)  { $shArgs += @('--sdk', $Sdk) }
if ($Work) { $shArgs += @('--work', $Work) }
if ($Epoch -ge 0) { $shArgs += @('--epoch', "$Epoch") }
if ($Clean) { $shArgs += '--clean' }
if ($Diag)  { $shArgs += '--diag' }

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Out) | Out-Null
Write-Host "WSL distro: $Distro"
Write-Host "bash $sh $($shArgs -join ' ')"
wsl.exe -d $Distro -- bash $sh @shArgs
if ($LASTEXITCODE -ne 0) { throw "build failed (exit $LASTEXITCODE)" }
Write-Host "ELF: $Out"
