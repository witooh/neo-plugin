# AGENTS.md

Canonical repository guidance for AI coding harnesses working on this repo. Root `CLAUDE.md` imports it with `@AGENTS.md`.

## Repository Overview

neo is a skill pack of 18 org domain skills for AI coding agents (HTTP/API/e2e, Jira/GitLab, Go scaffold, SIT/UAT, card delivery). It is not a router. The host agent loads matching skills; developers can also pick a skill themselves. Only the `neo` skill orchestrates work: from a workspace folder of Neo repos it confirms a card's scope with the user, then runs one headless `claude` or `omp` worker per repo and reviews their work before they open merge requests. No other skill orchestrates ingest → spec → implement.

The 18 skills live in `skills/`:

- **User-invoked:** `advice-mode`
- **Model-invoked:** `markitdown`, `atlassian`, `gitlab`, `bruno`, `explain-neo`, `e2e-playwright`, `http-audit-log`, `falsifying`, `bug-hunter`, `attack-test`, `init-project`, `migrate-project`, `neo-core-sit`, `neo-aux-sit`, `neo-core-uat`, `neo-aux-uat`, `neo`

`falsifying`, `bug-hunter`, and `attack-test` all start from an all-green (or happy-path) state and differ by target: `falsifying` audits the measuring apparatus (can this gate go red at all?), `bug-hunter` hunts the product in code for what the acceptance criteria never asked — its first ground compares the code against the ingested originals in `docs/knowledge/` — and `attack-test` fires abuse paths over live HTTP against a running stack. All three stop at a confirmed symptom; none fixes in place.

There are no personas and no phase-contract files. Domain skills are edited in place.

## Project Structure

```text
skills/            the 18 org domain skills
hooks/             Claude Code PreToolUse guard for shell commands
scripts/           Validators
docs/              Setup guides
.claude-plugin/    Claude Code plugin + marketplace manifests
.antigravity-plugin/ Antigravity plugin manifest (takes precedence over root plugin.json for agy)
.codex-plugin/     Codex compatibility manifest (shared root plugin.json + skills/)
.agents/plugins/   Codex marketplace catalog
.cursor-plugin/    Cursor plugin + marketplace manifests (GitHub Add)
.grok-plugin/      Grok Build marketplace index + plugin manifest
.omp-plugin/       omp marketplace index
.plugin/           Generic plugin manifest mirror
.pi/               pi discovery symlink (`skills` → `../skills`)
.agents/skills/    Repo-local maintainer skill (`ship`); omp discovers via `.omp/config.yml` → `skills.customDirectories`
.omp/              Project omp settings (`config.yml`: customDirectories for `.agents/skills`)
```

`ship` is maintainer-only and is not one of the shipped 18.

## Harness Channels

Eight supported channels. Each discovers skills; Claude Code also runs one hook. There is no SessionStart injection.

- **Codex**: `.agents/plugins/marketplace.json` + root `plugin.json`, with `.codex-plugin/plugin.json` supplying OpenAI-specific settings; skills from `skills/`. See `docs/codex-setup.md`.
- **Claude Code**: plugin install; skills from `skills/`, plus the command guard in `hooks/`.
- **Grok Build**: `.grok-plugin/` + `skills/`. See `docs/grok-setup.md`.
- **Antigravity**: `.antigravity-plugin/plugin.json` + `skills/`; it takes precedence over root `plugin.json`, which stays the omp / Codex manifest. See `docs/antigravity-setup.md`.
- **pi**: `package.json` `pi.skills: ["./skills"]`; `.pi/skills` symlink for a project-local checkout. See `docs/pi-setup.md`.
- **omp**: `package.json` `"omp": {}` (harness discovery); skills from `skills/`. See `docs/omp-setup.md`.
- **Cursor**: `.cursor-plugin/marketplace.json` + `.cursor-plugin/plugin.json`; skills from `skills/`. Add the repo from GitHub in Customize. Cloud Agent snapshot install is `scripts/install-cursor-cloud.sh` (`install`, not `start`).
- **Kiro**: `./kiro.sh` copies **skills only**.

Do not fork skill content per harness.

## Command Guard

`hooks/guard.js` reads each Bash and Monitor command before Claude Code runs it, in every permission mode, in the `claude` workers too. It needs `node` on PATH; without it the command runs unguarded.

- **Deny**: a push to `develop`/`main`/`master`, to every branch at once, or to a destination it cannot read, in a repo under `libero-engineering/` or `auxiliary-systems/`; and any Production write, including a migration in either direction.
- **Ask**: a command that the guard fails to read. A headless worker has nobody to ask, so it is refused.

SIT and UAT are test environments for dev and QA, so writes and `migration-down` there pass. The team releases by moving the `uat` and `prd` tags, so tag pushes and GitLab API tag calls pass too, although moving `prd` deploys to Production. The guard knows Production only by the name `prd`, `prod`, or `production`: a Production write that shows none of them, for example behind an unresolved variable, passes too.

It is a safety net, not a security boundary. It does not see commands inside a script file, browser actions, or an `omp` worker, so keep the matching rules in the skills and the worker brief.

## Execution Model

There is none. The host agent loads matching skills. neo does not own the work, the edits, or a completeness verdict. Git branching belongs to the user.

The exception is the `neo` skill. After the user confirms a card at its Gate, it creates one worktree per repo, and its workers commit, push, and open merge requests for that card only.

## Skill Authoring Conventions

- Every skill lives in `skills/<kebab-case-name>/SKILL.md` with `name` and `description` YAML frontmatter; description ≤ 1024 characters, third-person "what" first, then "when to use".
- `advice-mode` sets `disable-model-invocation: true` so only the user can invoke it. Validators must allow that frontmatter field.
- Skill-owned assets (templates, verifiers, checkers) live inside that skill's directory. There is no shared `references/` tree.
- Never reference a skill that does not exist in `skills/`. `scripts/validate-skills.js` enforces this (and rejects names of removed skills).

## Validation Commands

- Skills: `node scripts/validate-skills.js`
- pi package: `node scripts/validate-pi-package.js`
- omp package: `node scripts/validate-omp-package.js`
- Grok package: `node scripts/validate-grok-package.js`
- Cursor package: `node scripts/validate-cursor-package.js`
- Codex package: `node scripts/validate-codex-package.js`
- Antigravity package: `node scripts/validate-antigravity-package.js` (runs `agy plugin validate` when `agy` is on PATH)
- Codex installation + skill discovery: `node scripts/test-codex-install.js` (requires Codex CLI)
- Command guard: `node --test scripts/neo-guard-test.js` (feeds it simulated events; runs none of the commands)
- neo worker launcher: `bash scripts/neo-worker-test.sh` (stub `claude` and `omp`)
- neo CI watcher: `bash scripts/neo-watch-mr-test.sh` (stub `glab`)
- neo existing-work scan: `bash scripts/neo-find-existing-test.sh` (throwaway repos, stub `glab`)
- neo commit check: `bash scripts/neo-verify-test.sh [case]...` (throwaway Go repos, stub linter; needs Go)
- One rule file, new service: `python3 skills/init-project/assets/test_rulefiles.py` (scaffolds throwaway projects; needs git, not Go)
- One rule file and the denied config path, migrated service: `python3 skills/migrate-project/assets/test_structurecheck.py` (throwaway repos; needs git)
- Claude plugin structure: `claude plugin validate .`
- Grok plugin structure: `grok plugin validate .`
- Antigravity plugin structure: `agy plugin validate .` (not `--strict`: root `AGENTS.md`, the shadowed root `plugin.json`, and `hooks/hooks.json` are expected warnings)

## Versioning and Releases

When the user asks to bump the version, commit, or cut a release:

1. Bump the canonical `version` in `.claude-plugin/plugin.json` (SemVer: patch for fixes/docs, minor for backward-compatible features or skills, major for breaking changes). Sync the same version to `.plugin/plugin.json`, `.grok-plugin/plugin.json`, `.cursor-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.antigravity-plugin/plugin.json`, root `plugin.json`, and `package.json` in the same bump. Marketplace indexes (`.claude-plugin/marketplace.json`, `.cursor-plugin/marketplace.json`, `.grok-plugin/marketplace.json`, `.omp-plugin/marketplace.json`, `.agents/plugins/marketplace.json`) intentionally have no version field.
2. After the commit lands, create an annotated tag: `git tag -a v<version> -m "neo <version> — <headline>"`, then push the branch and tag.
3. After the tag reaches `origin`, publish a GitHub release with `gh release create v<version> --title "v<version>" --notes-file <tmp.md> --latest`. Headline plus Added / Changed / Removed / Notes sections in the body; the title is the version only.

Do not commit by default. Create a local commit only when the user explicitly requests it or invokes an approved workflow that includes committing (such as `ship`); follow that workflow's confirmation gates exactly. `.agents/skills/ship` is the maintainer-only release skill; it is not shipped in `skills/`.

## Boundaries

- Always run relevant validators before declaring skill work done.
- Never add vague advice as a skill; skills define actionable processes.
- Never duplicate content between skills; reference instead.
- Never duplicate this guidance in `CLAUDE.md` or another adapter file; update this file.
