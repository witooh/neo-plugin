# Getting Started

neo is a bag of org domain skills in `skills/`. One plugin install. Developers pick a skill themselves — there is no router and no bundled workflow.

## Install (Claude Code)

```
/plugin marketplace add witooh/neo-plugin
/plugin install neo@neo
```

For Codex, see [codex-setup.md](codex-setup.md). For Grok Build, see [grok-setup.md](grok-setup.md). For Antigravity, see [antigravity-setup.md](antigravity-setup.md). For pi, see [pi-setup.md](pi-setup.md). For omp, see [omp-setup.md](omp-setup.md). Cursor: add `https://github.com/witooh/neo-plugin` from GitHub in Customize. Kiro: `./kiro.sh`.

## First run

Open a session in your service repo. Invoke a skill (slash command or by name), or state the task and let the host auto-load a matching one. There is no session-start hook.

```
แก้ GET /accounts/{id} ให้คืน 404 ตอนหาไม่เจอ
```

Git is yours — neo never touches branches; commit / push only when you ask, through `gitlab`.

## Skills

Eighteen skills under `skills/`. Full list in the [README](../README.md). Brief map:

- **Ingest / tracker / VCS:** `markitdown`, `atlassian`, `gitlab`
- **API contract:** `bruno`
- **Understanding a service:** `explain-neo`
- **HTTP e2e / audit:** `e2e-playwright`, `http-audit-log`
- **QA probes:** `falsifying`, `bug-hunter`, `attack-test`
- **Go service:** `init-project`, `migrate-project`
- **SIT / UAT:** `neo-core-sit`, `neo-aux-sit`, `neo-core-uat`, `neo-aux-uat`
- **User-invoked:** `advice-mode`
