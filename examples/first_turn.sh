#!/usr/bin/env bash
# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
# One-shot demo turn against a running gateway / local install.
set -euo pipefail

MSG=${1:-"Buy \$500 of the top gainer and show my portfolio"}

echo "→ remy agent -m \"$MSG\""
remy agent -m "$MSG"
