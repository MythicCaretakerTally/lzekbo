# Remy one-line installer for Windows PowerShell.
#   irm https://useagentos.dev/install.ps1 | iex
$ErrorActionPreference = "Stop"

function Say($m) { Write-Host "==> $m" -ForegroundColor Green }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
  Say "Installing uv (Astral)…"
  powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
  $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
} else {
  Write-Host "    uv already installed: $(uv --version)" -ForegroundColor DarkGray
}

$spec = if ($env:REMY_SPEC) { $env:REMY_SPEC } else { "remy[recommended]" }
Say "Installing Remy ($spec) on Python 3.12…"
uv tool install --python 3.12 "$spec"

Say "Done. Next steps:"
Write-Host "    remy onboard" -ForegroundColor DarkGray
Write-Host "    remy gateway run" -ForegroundColor DarkGray
Write-Host "    remy chat" -ForegroundColor DarkGray
