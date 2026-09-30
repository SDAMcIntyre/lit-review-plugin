#!/usr/bin/env bash
# Package the plugin as dist/lit-review.plugin for installing in the Claude desktop app (Cowork).
set -euo pipefail
cd "$(dirname "$0")"
# Check the manifest before packaging: the desktop app rejects descriptions over 500 characters
python3 - <<'EOF'
import json, sys
m = json.load(open("plugins/lit-review/.claude-plugin/plugin.json", encoding="utf-8"))
n = len(m.get("description", ""))
if n > 500:
    sys.exit(f"plugin.json description is {n} characters - the desktop app allows at most 500.")
v = open("plugins/lit-review/scripts/VERSION", encoding="utf-8").read().strip()
if m.get("version") != v:
    sys.exit(f"plugin.json version {m.get('version')} differs from scripts/VERSION {v} - keep them equal.")
EOF
mkdir -p dist
rm -f dist/lit-review.plugin
(cd plugins/lit-review && zip -qr ../../dist/lit-review.plugin . -x "*.DS_Store" -x "*__pycache__*")
echo "Built dist/lit-review.plugin (version $(cat plugins/lit-review/scripts/VERSION))"
