#!/usr/bin/env bash
# Package the plugin as dist/lit-review.plugin for installing in the Claude desktop app (Cowork).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p dist
rm -f dist/lit-review.plugin
(cd plugins/lit-review && zip -qr ../../dist/lit-review.plugin . -x "*.DS_Store" -x "*__pycache__*")
echo "Built dist/lit-review.plugin (version $(cat plugins/lit-review/scripts/VERSION))"
