# Antigravity Setup

neo ships as a native Antigravity plugin for the Antigravity CLI (`agy`), App, and IDE. Skills load from `skills/` by default. The plugin has no rules, agents, hooks, or MCP servers.

## How discovery works

- `.antigravity-plugin/plugin.json` is the Antigravity manifest. Antigravity reads it before root `plugin.json`, so `agy plugin validate .` reports `plugin.json: ignored: .antigravity-plugin/plugin.json takes precedence`. Root `plugin.json` stays the Agent Plugins manifest that omp and Codex read.
- Skills come from the same `skills/` directory every other channel uses. Do not fork `SKILL.md` for Antigravity.
- Root `AGENTS.md` is contributor guidance for this repo. Antigravity loads plugin rules only from `rules/`, so it never reaches end-user sessions. That is intended.

## Install

From GitHub:

```bash
agy plugin install https://github.com/witooh/neo-plugin
```

From a local clone:

```bash
git clone https://github.com/witooh/neo-plugin.git
agy plugin install ./neo-plugin
```

Both copy the plugin to `~/.gemini/config/plugins/neo/` and leave it enabled. Start a new session after installing. Skills load on demand from their descriptions, or run one explicitly as `/<skill-name>` (`/bruno`, `/gitlab`, …).

Check it:

```bash
agy plugin list
```

```text
- neo (enabled, <version>)
    Source:     antigravity
    Components: 18 skills
```

## Update / disable / uninstall

Run the same `install` again to update. It replaces the existing copy (`replaced existing installation`).

```bash
agy plugin disable neo
agy plugin enable neo
agy plugin uninstall neo
```

## Local / development

`agy plugin install <path>` copies the working tree. Re-run it after each change.

## Verify

```bash
node scripts/validate-antigravity-package.js
agy plugin validate .
```

The script checks that `.antigravity-plugin/plugin.json` uses the Antigravity schema and matches `.claude-plugin/plugin.json` (name, version, description, author, homepage, repository, license). When `agy` is on PATH it also runs `agy plugin validate --json`. It asserts that agy loads `.antigravity-plugin/plugin.json` and every skill in `skills/`, and that agy reports no errors and no warnings other than the two expected ones.

`agy plugin validate --strict .` fails on two warnings by design: root `AGENTS.md` and the shadowed root `plugin.json`. Antigravity documents both as expected in a multi-tool repository ([Warnings in multi-tool repositories](https://antigravity.google/docs/build-plugins#warnings-in-multi-tool-repositories)). Neither blocks `agy plugin install`.
