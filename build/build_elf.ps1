<#
.SYNOPSIS
  Builds ZhiThemes-Creator.elf in WSL (Ubuntu-26.04) with the PS5 payload SDK v0.50.

.EXAMPLE
  .\build_elf.ps1
  .\build_elf.ps1 -Editor ..\dist\editor.html -Out ..\release\ZhiThemes-Creator.elf -Clean
  .\build_elf.ps1 -Baseline        # unmodified upstream, for comparison with a known ELF
#>
param(
  [string]$Editor,
  [string]$ThemeJs,
  [string]$Out,
  [switch]$Clean,
  [switch]$Baseline,
  [int]$Jobs = 4,
  [string]$Distro = 'Ubuntu-26.04'
)
$ErrorActionPreference = 'Stop'

$proj = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $Editor)  { $Editor  = Join-Path $proj 'app\editor.html' }
if (-not $ThemeJs) { $ThemeJs = Join-Path $proj 'app\theme.js' }
if (-not $Out)     { $Out     = Join-Path $proj ($(if ($Baseline) { 'release\baseline-ZhiThemes.elf' } else { 'release\ZhiThemes-Creator.elf' })) }

function ConvertTo-WslPath([string]$p, [bool]$mustExist) {
  $full = if ($mustExist) { (Resolve-Path -LiteralPath $p).Path } else { [System.IO.Path]::GetFullPath($p) }
  $r = (wsl.exe -d $Distro -- wslpath -a $full) | Select-Object -First 1
  if (-not $r) { throw "wslpath failed for $full" }
  return $r.Trim()
}

$sh   = ConvertTo-WslPath (Join-Path $PSScriptRoot 'build_elf.sh') $true
$shArgs = @('--jobs', "$Jobs", '--out', (ConvertTo-WslPath $Out $false))
if ($Baseline) { $shArgs += '--baseline' }
else {
  $shArgs += @('--editor', (ConvertTo-WslPath $Editor $true), '--themejs', (ConvertTo-WslPath $ThemeJs $true))
}
if ($Clean) { $shArgs += '--clean' }

New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Out) | Out-Null
Write-Host "WSL distro: $Distro"
Write-Host "bash $sh $($shArgs -join ' ')"
wsl.exe -d $Distro -- bash $sh @shArgs
if ($LASTEXITCODE -ne 0) { throw "build failed (exit $LASTEXITCODE)" }
Write-Host "ELF: $Out"
