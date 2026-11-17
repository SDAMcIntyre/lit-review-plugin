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
# Codex reads the portable manifest at the plugin root; keep it in step with the Claude one
c = json.load(open("plugins/lit-review/plugin.json", encoding="utf-8"))
for key in ("name", "version", "description"):
    if c.get(key) != m.get(key):
        sys.exit(f"plugins/lit-review/plugin.json (Codex) {key} differs from .claude-plugin/plugin.json - keep them equal.")
import pathlib, re
for sk in sorted(pathlib.Path("plugins/lit-review/skills").glob("*/SKILL.md")):
    fm = re.match(r"---\n(.*?)\n---\n", sk.read_text(encoding="utf-8"), re.S)
    meta = dict(re.findall(r"^(\w+): (.*)$", fm.group(1), re.M)) if fm else {}
    if meta.get("name") != sk.parent.name or not meta.get("description"):
        sys.exit(f"{sk}: front matter needs name: {sk.parent.name} and a description")
    if len(meta["description"]) > 1024:
        sys.exit(f"{sk}: description is {len(meta['description'])} characters - skills allow at most 1024.")
EOF
mkdir -p dist
rm -f dist/lit-review.plugin
(cd plugins/lit-review && zip -qr ../../dist/lit-review.plugin . -x "*.DS_Store" -x "*__pycache__*" -x "plugin.json")
echo "Built dist/lit-review.plugin (version $(cat plugins/lit-review/scripts/VERSION))"
