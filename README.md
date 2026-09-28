# lit-review plugin for Claude

A reusable literature-review workflow for Claude (Cowork desktop app and Claude Code).
Claude does the thinking - query design, screening, summarising - in the conversation;
small Python scripts do the API calls. No Anthropic API key or API billing is needed.

The plugin itself is in [`plugins/lit-review/`](plugins/lit-review/README.md) - see its README
for the skills, the key file and who runs which step.

## Install

**Claude desktop app (Cowork):** build the package and install it from the file:

```
./build.sh          # creates dist/lit-review.plugin
```

Then install `dist/lit-review.plugin` from *Customize -> Plugins* (upload a plugin file under
*Personal plugins*), or attach it in a Claude conversation and ask Claude to send it back to
you - the file card Claude sends has an install button. Reinstall the same way after each update.

**Claude Code:** this repository is also a plugin marketplace:

```
/plugin marketplace add SDAMcIntyre/lit-review-plugin
/plugin install lit-review@research-tools
```

(For a private repository, Claude Code needs git access to it, e.g. via `gh auth login`.)

## Updating

1. Change files under `plugins/lit-review/`.
2. Bump the version in `plugins/lit-review/.claude-plugin/plugin.json` and
   `plugins/lit-review/scripts/VERSION` (keep them equal), and add a line to `CHANGELOG.md`.
3. `./build.sh`, reinstall, commit and push.

Projects pick up new script versions automatically: Claude compares
`lit-review/scripts/VERSION` in the project with the plugin's and refreshes the copy.

## Security

API keys are never stored in the plugin or in projects: each project only records the path
of a key file you choose (see the setup-keys skill).
`.gitignore` blocks `.env` files, the key file and project `lit-review/` data folders from
being committed.

## Licence

MIT - see [LICENSE](LICENSE).
