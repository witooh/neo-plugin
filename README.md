# neo

Org domain skills for AI coding agents (HTTP/API/e2e, Jira/GitLab, Go scaffold, SIT/UAT). No router, no bundled workflow.

neo is a skill pack: 18 skills in `skills/`. The host agent loads matching skills; developers can also pick a skill themselves. Only the `neo` skill orchestrates work across repos; no other skill orchestrates ingest → spec → implement.

- **advice-mode** is user-invoked. The other 17 are model-invoked.
- **Your git stays yours.** Commit / push only when you ask, through `gitlab`, or when you confirm a card at the `neo` skill's Gate.

## Install

**Codex**

Add the marketplace, then install the plugin. See [docs/codex-setup.md](docs/codex-setup.md) for desktop and local checkout setup.

```bash
codex plugin marketplace add witooh/neo-plugin
codex plugin add neo@neo
```

Start a new Codex session after installing. Skills load from the same `skills/` directory as the other channels.

**Claude Code**

```
/plugin marketplace add witooh/neo-plugin
/plugin install neo@neo
```

**Grok Build**

Native Grok plugin: `.grok-plugin/marketplace.json` plus `.grok-plugin/plugin.json`, skills from `skills/`. See [docs/grok-setup.md](docs/grok-setup.md).

```bash
grok plugin install witooh/neo-plugin --trust
grok plugin enable neo
```

Or add this repo as a marketplace, then install by catalog name:

```bash
grok plugin marketplace add witooh/neo-plugin
grok plugin install neo --trust
grok plugin enable neo
```

**Antigravity**

Native Antigravity plugin: `.antigravity-plugin/plugin.json`, skills from `skills/`. See [docs/antigravity-setup.md](docs/antigravity-setup.md).

```bash
agy plugin install https://github.com/witooh/neo-plugin
```

Run the same command again to update. Start a new session after installing.

**omp**

Native omp package: the `omp` block in `package.json` and `skills/` discovered as-is. See [docs/omp-setup.md](docs/omp-setup.md).

```bash
# install
omp plugin install github:witooh/neo-plugin

# update (same command + --force — pulls latest tip / release)
omp plugin install github:witooh/neo-plugin --force

# uninstall
omp plugin uninstall neo
```

Lists under **npm Plugins** as `neo@<version>`. Do **not** use `omp plugin marketplace` or
`omp plugin upgrade` for neo — those are marketplace-only and will not track this install.

Dev against a working tree: `omp plugin link <path-to-local-clone>`.

**pi**

Installs as a native pi package; skills load from `skills/`. See [docs/pi-setup.md](docs/pi-setup.md).

Install from the repo:

```bash
pi install git:github.com/witooh/neo-plugin
```

Install from a local clone:

```bash
git clone https://github.com/witooh/neo-plugin.git
pi install ./neo-plugin
```

**Cursor**

In Customize, add this repo from GitHub. Cursor reads `.cursor-plugin/marketplace.json` and loads skills from `skills/`.

```text
https://github.com/witooh/neo-plugin
```

**Kiro**

```bash
./kiro.sh --project      # or --global → ~/.kiro
```

Copies **skills only**.

**Cursor Cloud Agent.** `scripts/install-cursor-cloud.sh` copies the pack into `~/.cursor/skills` during `install`, which is what the Build snapshots. Do not `curl | bash`. Do not put it in `start`. Pin a tag when the script is vendored outside this repo:

```bash
NEO_REF=v5.0.1 ./scripts/install-cursor-cloud.sh
```

From a neo-plugin checkout the script installs that tree and ignores `NEO_REF`. It does not modify the service working tree.

## Skills

**Session / ingest / trackers**

| Skill          | Purpose                                                                         |
| -------------- | ------------------------------------------------------------------------------- |
| `advice-mode`  | Pick omp session mode (plan / vibe / goal / none) — user-invoked                |
| `markitdown`   | Ingest JIRA, Confluence, URLs, and files into `docs/knowledge/` with provenance |
| `atlassian`    | JIRA / Confluence operations via `acli`                                         |
| `gitlab`       | GitLab MR operations via `glab`                                                 |

**Delivering a card**

| Skill     | Purpose                                                                                                                    |
| --------- | -------------------------------------------------------------------------------------------------------------------------- |
| `neo`     | From a workspace folder of Neo repos: confirm a card's scope and contract, run one headless `claude` / `omp` worker per repo, review, then MR and CI |

Run it from the folder that holds the repos, for example `/neo:neo GI-1234` in Claude Code. It needs `git`, `jq`, `glab` (logged in), `docker`, and the `claude` or `omp` CLI; `acli` is needed only to read Jira cards. The skill's `scripts/preflight.sh` checks them. Run state goes to `.neo/runs/<KEY>/` in that folder.

**Proving it works**

| Skill            | Purpose                                                     |
| ---------------- | ----------------------------------------------------------- |
| `e2e-playwright` | AC-driven HTTP e2e tests (Jest + Playwright request)        |
| `falsifying`     | Attack a green gate: can it go red?                         |
| `bug-hunter`     | Latent defects no gate covers                               |
| `attack-test`    | Live HTTP abuse paths after happy path                      |

**The API contract**

| Skill                | Purpose                                                          |
| -------------------- | ---------------------------------------------------------------- |
| `bruno`              | Bruno collection at `bruno/`, generated from Go code; format and drift checks |

**Understanding a service**

| Skill         | Purpose                                                                                                  |
| ------------- | -------------------------------------------------------------------------------------------------------- |
| `explain-neo` | One local interactive HTML page (Thai) explaining a Neo service from its code; needs `node` and `docker` |

**Shaping a service**

| Skill             | Purpose                                                                      |
| ----------------- | ---------------------------------------------------------------------------- |
| `init-project`    | Scaffold a Go hexagonal / DDD service from a frozen template                 |
| `migrate-project` | Restructure an existing Go service to that blueprint                         |
| `http-audit-log`  | Per-request HTTP audit logging (table + gin middleware + sqlc)               |

**SIT / UAT**

| Skill          | Required profile env       | Purpose |
| -------------- | -------------------------- | ------- |
| `neo-core-sit` | `NEO_SIT_CORE_AWS_PROFILE` | Core SIT kubectl / ArgoCD / logs / secrets / Kafka / tracing |
| `neo-aux-sit`  | `NEO_SIT_AUX_AWS_PROFILE`  | Auxiliary SIT kubectl / ArgoCD / logs / secrets / Kafka / tracing |
| `neo-core-uat` | `NEO_UAT_CORE_AWS_PROFILE` | Core UAT kubectl / ArgoCD / logs / secrets / Kafka / tracing |
| `neo-aux-uat`  | `NEO_UAT_AUX_AWS_PROFILE`  | Auxiliary UAT kubectl / ArgoCD / logs / secrets / Kafka / tracing |

All four reuse one [inspection procedure](skills/neo-core-sit/references/cluster-inspection.md),
[OpenSearch recipe](skills/neo-core-sit/references/opensearch.md),
[Kafka recipe](skills/neo-core-sit/references/kafka.md),
[tracing recipe](skills/neo-core-sit/references/tracing.md), and
[Postgres helper](skills/neo-core-sit/scripts/pg-from-secret). Each skill owns only its environment
bindings and profile example. UAT targets are discovered and verified, not copied from SIT; where UAT
differs (read-only with no write exception, kubectl blocked for the UAT role, Argo and OpenSearch via
the browser session, Postgres via RDS IAM tokens) is in the
[UAT access notes](skills/neo-core-uat/references/uat-access.md).

## Maintaining

Validate before shipping:

```bash
node scripts/validate-skills.js       # frontmatter + dead-reference scan
node scripts/validate-pi-package.js   # pi package wiring
node scripts/validate-omp-package.js  # omp package wiring
node scripts/validate-grok-package.js # Grok marketplace + plugin wiring
node scripts/validate-cursor-package.js # Cursor marketplace + plugin wiring
node scripts/validate-codex-package.js # Codex marketplace + plugin wiring
node scripts/validate-antigravity-package.js # Antigravity manifest + agy loader check
node scripts/test-codex-install.js    # Codex install + actual skill discovery
bash scripts/pg-from-secret-test.sh   # Postgres helper reads only the postgres settings
node --test scripts/neo-guard-test.js # command guard against simulated events
bash scripts/neo-worker-test.sh       # neo worker launcher against stub claude / omp
bash scripts/neo-watch-mr-test.sh     # neo CI watcher against a stub glab
claude plugin validate .              # Claude plugin structure
grok plugin validate .                # Grok plugin structure
agy plugin validate .                 # Antigravity plugin structure
```

## License

MIT
