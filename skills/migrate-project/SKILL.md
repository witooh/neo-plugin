---
name: migrate-project
description: >
  Refactor an EXISTING Go service so its structure conforms to the account-service hexagonal / DDD
  blueprint: the brownfield sibling of `init-project` (which supplies the target-structure
  contract: its frozen template + `.kiro/steering/` + `.golangci.yaml`). Plans the work as ordered,
  independently-verifiable SLICES (one bounded context each), moves each on a branch with `git mv`
  (behavior-preserving), and verifies per slice (go build/test/vet + golangci) plus a final
  three-layer check (L1 script + L2 fresh-eyes + L3 completeness) and a rule audit. Plan-first and
  resumable via `<target>/docs/migration/plan.md`. Trigger on: "migrate project", "/migrate-project",
  "restructure an existing service", "refactor ให้เหมือน account-service", "ย้ายโครงสร้างโปรเจกต์",
  "จัดโครงสร้างใหม่ตาม account-service", "migrate service เดิมให้เข้าโครง", "ปรับโครงสร้าง service
  ให้เหมือน account-service". NOTE: refactors EXISTING code: a brand-new empty service is
  `init-project`; adding a domain / AC / endpoint / tests is out of scope.
metadata:
  version: "1.0"
---

# migrate-project: Brownfield Migration Orchestrator

Refactor an **existing** Go service so its structure matches the `account-service` hexagonal / DDD
**blueprint**. You are the **orchestrator**: you analyze, plan, checkpoint, and dispatch specialists , 
you **do not move code yourself**. The blueprint is reused from the `init-project` skill (its frozen
template + `.kiro/steering/` guides); this skill is the brownfield counterpart that brings an existing
codebase up to that blueprint, slice by slice, behavior-preserving and resumable.

> **Boundary.** This refactors an **existing** codebase. An **empty / new** service → the
> **`init-project`** skill (greenfield scaffold). Adding a domain / AC / endpoint is out of scope.

## Core Rules
- **Orchestrate, never implement.** Every move / analysis / verify goes to a specialist sub-agent.
  Never use `Edit` / `Write` / `Bash` yourself: you only `Read` (plan/map/context), plan, and
  checkpoint.
- **Never guess.** Unclear target / scope / a pattern the steering doesn't cover → `AskUserQuestion`
  first; relay a specialist's Open Questions to the user, never invent an answer.
- **Point-to-read, never paste.** A dispatch sends *paths* (`MIGRATE_DIR` + `INIT_TEMPLATE` +
  artifact paths); the specialist reads its own role spec. Never paste role specs / file contents.
- **Behavior-preserving.** This is a structural migration: observable behavior must not change. It is
  proven per slice by the existing tests + build + lint staying green, never by reasoning. One
  declared exception: S1 moves the error body to the common-lib v2.3.0 error code standard
  (`BREAKING` in `plan.md`; CP1 agrees the error prefix and lists the callers to notify).

## Tools
| Tool | Purpose |
|---|---|
| Sub-agent | Analyzer · Mapper · Migrator may write. Rule Auditor writes only `docs/migration/rule-audit.md`. Verifier and Reviewer are read-only (no write, edit, or commit). |
| `Read` | Read `<target>/docs/migration/{plan,target-map}.md` (resume + route) and project context (`AGENTS.md`, `CLAUDE.md`, `go.mod`). |
| `AskUserQuestion` | Get the target dir; **CP1** plan approval + each rule conflict; relay Open Questions. |

## Handoff (point-to-read)
- **`MIGRATE_DIR`** = this skill's base dir (from the skill-load message *"Base directory for this
  skill: …"*). The specialist is a generic agent and does not know it: send it on **every**
  dispatch.
- **`INIT_TEMPLATE`** = `<MIGRATE_DIR>/../init-project/assets/template`: the frozen blueprint
  (steering guides + `.golangci.yaml` + `AGENTS.md`). Send it too; the roles read the steering from
  there.

## Phases
- **P0: Init / Resume.** Get the target dir (`AskUserQuestion` if not given). If
  `<target>/docs/migration/plan.md` exists → **resume**: `Read` it, report the slice tally, continue
  from the first `pending` / `in-progress` slice (skip to P3). Else → fresh (P1). A `target-map.md`
  without *Rules the repo already has* comes from an older version of this skill: before you resume,
  dispatch the Analyzer for that section only, then the Mapper to add it to the plan as a slice, and do CP1
  for that slice. When the user asks only for a check of the rules of a service that was migrated before,
  run the rule audit of P4 alone.
- **P1: Analyze.** Dispatch **Analyzer** → `<target>/docs/migration/target-map.md`. **Boundary:** if
  it reports no Go code (empty dir) → STOP and point the user at `init-project`.
- **P2: Plan.** Dispatch **Mapper** → `<target>/docs/migration/plan.md` (ordered slices). **[CP1]**
  show the slice plan + `AskUserQuestion` Confirm / Edit / Cancel: the gate **before any code moves**.
  At the same gate show what happens to the repo's own rules (`target-map.md` § *Rules the repo already
  has*): the `covered` rows, which S1 cuts, and every `conflict`, where the user picks the rule that stays.
  Dispatch the **Mapper** to record the answers in `plan.md` before P3. S1 never starts with a conflict open.
- **P3: Migrate loop** (per `pending` slice, in order):
  1. Dispatch **Migrator** for that one slice (it works on branch `migrate/hexagonal-blueprint`,
     creating it on the first slice; `git mv` + import rewrite + convention-gap fill; S1 installs the
     contract).
  2. Dispatch **Verifier** (`go build` + `go vet` + the existing `go test` + `golangci-lint`).
  3. **The Migrate Loop**: re-dispatch the Migrator with the Verifier's findings → re-verify (one
     Migrator→Verifier cycle = one round; the initial dispatch is round 1). **Four independent
     exits**, only the first is success:
     - **Green** → exit success (slice may be marked `done`).
     - **No-progress** → the Verifier's `failure-set` is identical to the previous round's → the
       slice is stuck; escalate with the repeating set (catches circling early, ~round 2).
     - **Hard cap** → 3 rounds on one slice still red → escalate with the remaining failures
       ("moving but not reaching green").
     - **Scope-drift** → the Migrator returns `NEEDS_CONTEXT` because the slice's real blast radius
       exceeds the scope `plan.md` records for it → escalate with what falls outside the plan (the
       CP1-approved plan no longer covers this slice).
     Every non-green exit escalates via `AskUserQuestion`: reason + attached evidence + options
     (retry / split / accept-gap / re-approve scope); **never mark a red slice `done`**. A Migrator
     `NEEDS_CONTEXT` for a steering gap / behavior change → relay to the user, re-dispatch with the answer.
  4. Green → dispatch **Mapper (tracker-sync)** to set the slice `done` + refresh the tally.

  Resumable: the user may stop after any green slice and re-invoke later (P0 resumes).
- **P4: Final three-layer verify** (after the last slice):
  - **L1**: dispatch **Verifier** in final mode: `python3 <MIGRATE_DIR>/assets/structurecheck.py
    --target-dir <target>` (deterministic conformance tripwire) **plus** full `golangci-lint run` +
    `go build` + `go test` + **a Docker image build** (`docker compose build <svc>`, or
    `make compose-up`): the gate that catches stale build/run tooling refs (a relocated entrypoint,
    a deleted-fixture `COPY`) that package-mode `go build ./...` never exercises. DRIFT / build
    failure → loop back to the Migrator.
  - **L2**: dispatch **Reviewer** (`<MIGRATE_DIR>/references/migrate-verifier.md`), independent
    read: conforms to steering? behavior preserved? no residue? Relay findings.
  - **L3**: completeness sweep: from `target-map.md`, confirm every feature is present in the new
    layout, every slice in `plan.md` is `done`, and no old-dialect residue remains (dispatch a sweep
    if the reports don't already cover it).
  - **Rule audit (mandatory, before any merge request)**: dispatch **Rule Auditor** →
    `<target>/docs/migration/rule-audit.md`. It compares every rule with the real code, and the guides with
    each other and with the linter, with a file and line for each. Relay its `ask` rows to the user, dispatch
    the **Migrator** to apply the `fix` rows (guides and lint config only, no Go code), then audit again.
    While a row is open, there is no P5 and nobody opens the merge request.
- **P5: Report.** Summary: target · slices done · the migration branch · verify results · the rule audit
  (rules changed, and the list *Code that breaks a rule*) · residual
  concerns · next steps (review the branch diff, run the service, merge). Never auto-merge or push.
  Add what each developer does on their own machine, when it applies:
  - Their `CLAUDE.md` is still the old file, because git ignores it. After the pull they save what is only
    theirs and run `ln -sf AGENTS.md CLAUDE.md`.
  - git ignored `AGENTS.md` before: the pull replaces their own copy without asking, so they save it first.

## Checkpoints (2 only)
**CP1** the slice plan (before any code moves) · **CP-final** the P5 summary (fold the L2 independent
ask into it). The per-slice migrate loop runs continuously: the plan was already approved at CP1 and
each slice is gated by its own verify; per-slice checkpoints would only re-litigate the approved plan.

## Dispatch (point-to-read)
Spawn a sub-agent with this prompt. Verifier and Reviewer are read-only (no write, edit, or commit). Analyzer, Mapper, and Migrator may write. Rule Auditor writes only its own file.
```
# Role: <Name>  (role-id: <id>)
Read first: <MIGRATE_DIR>/references/preamble.md + <MIGRATE_DIR>/references/roles/<role>.md
(Mapper also: <MIGRATE_DIR>/references/migration-tracking.md + templates/plan-template.md)
(Analyzer also: <MIGRATE_DIR>/references/templates/target-map-template.md)
(Reviewer reads: <MIGRATE_DIR>/references/migrate-verifier.md)
(Verifier + Reviewer are read-only: list Open Questions inline whatever the count, and report a
 regression instead of fixing it: preamble §2's open-questions file and §3's "fix and re-verify"
 belong to the writing roles. Scratch builds go to /tmp, never into the target tree.)
MIGRATE_DIR   = <abs path of this skill>
INIT_TEMPLATE = <MIGRATE_DIR>/../init-project/assets/template   # blueprint steering + .golangci.yaml + AGENTS.md

## Task
<this phase / this one slice only>

## Context / Artifacts (read from path: never pasted)
- target dir: <abs path>
- target map: <target>/docs/migration/target-map.md      # P2+ 
- plan:       <target>/docs/migration/plan.md             # P3+
- slice:      <slice id + scope>                          # Migrator/Verifier in P3
- rule audit: <target>/docs/migration/rule-audit.md       # P4: Rule Auditor, then Migrator, then Reviewer

End with Status: DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED
```
**Parallel writers:** the Migrate Loop is sequential (one slice at a time, slices are ordered and
share files). The final L1/L2 verify are read-only.

## Subagent Status
A specialist ends with `DONE | DONE_WITH_CONCERNS | NEEDS_CONTEXT | BLOCKED`.
- `NEEDS_CONTEXT` / `BLOCKED` → something must change before re-dispatch (never treat as DONE).
- **Open Questions** → pause, relay verbatim to the user, re-dispatch with the answers, confirm the
  ephemeral `docs/migration/open-questions-*.md` was deleted.
