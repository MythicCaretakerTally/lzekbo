#!/usr/bin/env sh
# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
# Remy one-line installer.
#   curl -LsSf https://useagentos.dev/install.sh | sh
#
# Installs uv (if missing), then installs Remy as an isolated uv tool.
set -eu

GREEN='\033[0;32m'
DIM='\033[2m'
NC='\033[0m'

say() { printf "${GREEN}==>${NC} %s\n" "$1"; }
note() { printf "${DIM}    %s${NC}\n" "$1"; }

if ! command -v uv >/dev/null 2>&1; then
  say "Installing uv (Astral)…"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  # shellcheck disable=SC1090
  . "$HOME/.local/bin/env" 2>/dev/null || export PATH="$HOME/.local/bin:$PATH"
else
  note "uv already installed: $(uv --version)"
fi

SPEC="${REMY_SPEC:-remy[recommended]}"
say "Installing Remy ($SPEC) on Python 3.12…"
uv tool install --python 3.12 "$SPEC"

say "Done. Next steps:"
note "remy onboard        # pick a provider + API key"
note "remy gateway run    # http://127.0.0.1:18792/trade/"
note "remy chat           # talk to the trading agent"
