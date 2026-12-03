# Builds a self-contained Windows portable zip: bundled CPython + Remy,
# runnable without any system Python. Produced by CI on tagged releases.
param(
  [string]$Version = "0.0.0",
  [string]$PyVersion = "3.12.7",
  [string]$OutDir = "dist-portable"
)
$ErrorActionPreference = "Stop"

$stage = Join-Path $OutDir "Remy"
New-Item -ItemType Directory -Force -Path $stage | Out-Null

# 1. Fetch embeddable CPython.
$pyZip = "python-$PyVersion-embed-amd64.zip"
$pyUrl = "https://www.python.org/ftp/python/$PyVersion/$pyZip"
Write-Host "Downloading $pyUrl"
Invoke-WebRequest -Uri $pyUrl -OutFile (Join-Path $OutDir $pyZip)
Expand-Archive -Path (Join-Path $OutDir $pyZip) -DestinationPath (Join-Path $stage "python") -Force

# 2. Enable site-packages in the embeddable distro.
$pth = Get-ChildItem (Join-Path $stage "python") -Filter "python*._pth" | Select-Object -First 1
(Get-Content $pth.FullName) -replace "#import site", "import site" | Set-Content $pth.FullName

# 3. Bootstrap pip and install the built wheel.
Invoke-WebRequest -Uri "https://bootstrap.pypa.io/get-pip.py" -OutFile (Join-Path $OutDir "get-pip.py")
& (Join-Path $stage "python\python.exe") (Join-Path $OutDir "get-pip.py")
& (Join-Path $stage "python\python.exe") -m pip install "remy[recommended]==$Version"

# 4. Launcher.
@"
@echo off
setlocal
set HERE=%~dp0
"%HERE%python\python.exe" -m remy.cli.main gateway run
pause
"@ | Set-Content (Join-Path $stage "Start Remy.cmd")

# 5. Zip it.
$zip = Join-Path $OutDir "remy-$Version-windows-portable.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path $stage -DestinationPath $zip
Write-Host "Portable zip → $zip"
