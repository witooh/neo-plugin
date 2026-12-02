---
name: explain-neo
description: >-
  Builds one local, interactive HTML page in Thai that explains how a Neo service works, from its code:
  an architecture flow diagram, the database design with every column, a glossary, the list of what the
  service can do, and a sequence diagram for each important usecase. The agent writes only the content
  (data.json); bundled scripts read the schema from real migrations in a throwaway Postgres, render the
  page, and check that every cited file, line and symbol exists. Use when the user wants to understand a
  whole Neo service, to onboard someone onto one, or to refresh such a page after the code changed.
  Triggers: "explain-neo", "/explain-neo payment-gateway", "อธิบาย service นี้", "ผมอยากเข้าใจ account-service",
  "ทำหน้าอธิบาย service", "สรุป flow ของ service เป็น html", "service นี้ทำงานยังไงทั้งตัว". Does not answer a question
  about one function or one bug, does not write API contracts (`bruno`), and does not publish anywhere.
---

# Explain Neo

One service in, one HTML file out. The reader is a developer who has never opened the repo. They should learn what the service talks to, what it stores, what it does, and how each important flow moves data, without reading code.

The agent writes **content**. The scripts own everything else:

| Part | Owner |
| --- | --- |
| Facts, Thai prose, which flows matter | you, in `data.json` + `snippets.txt` |
| Tables, columns, keys, constraints, indexes | `schema_dump.py` (real migrations, real Postgres) |
| Layout, diagrams, interaction, dark and mobile view | `build.py` + `template.html` |
| "Does this file, line, symbol, excerpt exist?" and "does every diagram render?" | `explaincheck.py` + `smoke.js` |

Paths and scripts:

- `ASSET_DIR` = `<skill base dir>/assets`, `SKILL_DIR` = `<skill base dir>`. The skill-load message gives the "Base directory for this skill".
- `WORK` = a scratch folder **outside every repo** (the session scratchpad, else `mktemp -d`). All intermediate files go there.
- Needs `python3` (stdlib only), `node`, and a running Docker for the schema. Chrome is used for screenshots when present.

## The page (non-negotiable)

Five sections, in this order, and nothing else:

1. **ภาพรวมระบบ**: a flow diagram of callers → Kong → the service's binaries → Postgres, Kafka, other services, third parties.
2. **database**: an ER diagram, then for every table its purpose, who writes it, and every column with type, null, default and meaning.
3. **คำที่เจอบ่อย**: the domain words a reader meets in the code.
4. **ทำอะไรได้บ้าง**: every route, job, consumer and CLI in one line each, linked to its flow when it has one.
5. **data flow**: a sequence diagram per important usecase, with payload, SQL or code per step, the errors it returns, and warnings.

A section with no content is left out (a service with no database has no section 2). A fact that fits none of the five is left out.

Content rules:

- **Thai prose, short sentences.** Keep identifiers, paths, API names, commands and domain jargon in English as the repo spells them.
- **Every claim traces to a line you read this session.** A README, comment or ticket is a lead, not evidence: when it disagrees with the code, the code wins and the disagreement is a warning.
- **Unknown is an answer.** Leave a column meaning empty, or write "ไม่พบในโค้ด". Do not fill a gap from the name alone.
- **Examples are invented values** (`C001`, `1200`). Never copy a real customer id, account number, token or password. From a secret manifest take only host, base-URL, topic-name and on/off lines.
- **Warnings carry `file:line`.** Non-atomic writes, dead or unwired code, a comment that contradicts the code.
- **Local file only.** Publish or upload the page only when the user asks for that in this conversation.

## Steps

### Step 1 · Locate and snapshot

Service = the one the user names, else the repo at cwd. A workspace of several repos with no name given → ask which one.

Read committed code, never a half-edited checkout. Snapshot the service and its gateway repo now; add a sibling repo the same way when Step 2 shows you will cite it:

```bash
git -C <repo> fetch -q origin
git -C <repo> rev-parse --short origin/develop          # origin/main or origin/master when there is no develop
mkdir -p "$WORK/src/<repo-name>" && git -C <repo> archive origin/develop | tar -x -C "$WORK/src/<repo-name>"
```

- The user asks for a local branch → archive `HEAD` of it, and say that uncommitted changes are not included.
- Fetch fails → archive the last-fetched `origin/<branch>`, never a checkout's `HEAD` (it may be another branch, far behind). Report the failure and that commit's date.
- No remote at all → archive `HEAD` and say so.
- `SRC` = `$WORK/src/<service>`. Never edit, branch or add a worktree in the real repo.

### Step 2 · Inventory

Read [`references/discovery.md`](references/discovery.md). It lists, per repo family, where routes, binaries, adapters, config, migrations, consumers, error codes and deploy manifests live. Write down the lists before any prose:

- binaries and how each is started;
- every route (method + full path) and its usecase;
- every consumer, cron job and CLI command;
- every outbound system, proven by an adapter that `cmd/` actually wires;
- every caller you can prove (gateway route, another repo's adapter).

### Step 3 · Schema

```bash
python3 "$ASSET_DIR/schema_dump.py" --migrations "$SRC/<migrations dir>" --repo "$SRC" --out "$WORK/schema.json"
```

It starts a container with no published port, applies every `*.up.sql`, dumps the catalog, and removes the container. Never count or describe tables by reading migration files: later files drop and alter earlier ones.

- exit 1 → a migration failed. Report the file and message; do not hand-write a schema.
- exit 2 → Docker or the path. Fix it and re-run. Still no Docker → ask whether to continue without section 2, and say it is missing in the report.
- No migrations at all → no `db` in `data.json`, no `--schema`.
- Views are listed by name only; explain each in `db.intro`.

### Step 4 · Choose the flows

A usecase **gets a diagram** when at least one holds:

| Predicate | Example |
| --- | --- |
| it writes more than one table, or more than a single-column update | create, approve, settle |
| it calls another system (HTTP upstream, core banking, Kafka, S3, email, cache as a store) | verify, notify |
| it runs outside HTTP and changes something | CronJob, consumer, CLI |
| it is a read that combines two or more upstreams, or an upstream and the DB | eligibility, summary |

A read of the service's own DB, a health check, or a thin list **never** gets one. It still has its row in section 4. One usecase reached from several routes is one flow; a usecase whose branches differ in steps (approve create vs approve update) may be two.

Print the plan before authoring, then go on without waiting: `N routes · M jobs · K flows`, the chosen flows with the predicate that chose each, and the ones left out.

### Step 5 · Author

Read [`references/data-format.md`](references/data-format.md) and open `assets/example/` (a small complete instance). Then write `$WORK/data.json` and `$WORK/snippets.txt`. Generating `data.json` from a small script in `WORK` avoids hand-escaping Thai HTML in JSON.

- Follow one usecase end to end before the next: handler → usecase → domain → adapter → SQL. One step per message that crosses a lane, plus a self-arrow for each decision that changes the outcome.
- `errs` lists only errors this usecase can reach, with the HTTP status the error handler really maps. A consumer, job or CLI has no status: leave it `""` and say what happens instead.
- Column notes say what the value means or who sets it. `schema.json` already gives type, null, default, PK, FK target and enum labels: leave those out of the notes.
- A code excerpt gets its source in the `@@` header, so the checker can prove it is verbatim. Payload and SQL examples have no source.
- Labels on arrows are short (about 20 characters); detail goes in the step's body.

### Step 6 · Build and check (L1)

```bash
python3 "$ASSET_DIR/build.py" "$WORK/data.json" --schema "$WORK/schema.json" --snippets "$WORK/snippets.txt" --out "$WORK/page.html"
python3 "$ASSET_DIR/explaincheck.py" "$WORK/page.html" --repo "$SRC" --workspace "$WORK/src"
```

- `build.py` exit 1 → fix every ERROR in `data.json` or `snippets.txt`, re-run. The template is not edited per service.
- `explaincheck.py` exit 1 → open the cited file and fix the claim. A wrong line number usually means a wrong claim nearby: re-read before correcting the number.
- `WARN layout` → shorten the label, reorder `arch.nodes`, or set `db.layout`.
- `NOTE` → settle each one by reading the code; the ones you cannot settle go to L2.
- exit 2 → no result yet; fix the cause. Stop after 3 rounds with no progress and report it. Never call a red run green.

### Step 7 · Look at it

```bash
python3 "$ASSET_DIR/screenshot.py" "$WORK/page.html" --out "$WORK/shots"
```

Open every light image, one dark and one mobile. Look for clipped text, arrows through boxes, overlapping labels, an empty panel, an ER diagram wider than the page (set `db.layout`). Fix and rebuild. The images open each flow on its first step; the other step panels are checked by `smoke.js` only, so report the visual check as partial unless you looked at them in a browser. Exit 2 (no Chrome) → report "not checked visually".

### Step 8 · Verify, then deliver

Run L1.5, L2 and L3 below, rebuild after any fix, then copy `page.html` to the output path:

- default `~/Downloads/<service>-explainer.html`; the user's path wins;
- a file already there that holds `id="explain-data"` came from this skill → overwrite it. Any other file → write `<service>-explainer-<commit>.html` and say so.

## Three-layer verify

- **L1 · scripts (always):** Step 6. A tripwire: it proves that references exist, not that sentences are true.
- **L1.5 · offer (default yes):** ask once via `AskUserQuestion`: *"Run an independent fresh-eyes verify? (default: yes)"*. No way to ask (headless) → run it. **no** → mark L2 "skipped by user".
- **L2 · fresh eyes:** spawn a read-only sub-agent that did not write the content:

```
# Role: Explainer Verifier
Read first: <SKILL_DIR>/references/explain-verifier.md
SKILL_DIR = <skill base dir>

## Task
Verify that the explainer content says what the code does. Read the code yourself.

## Under review
<WORK>/data.json · <WORK>/snippets.txt · <WORK>/schema.json

## Code
Service: <SRC>   Siblings: <WORK>/src

## NOTEs to settle
<every NOTE line from explaincheck.py>

End with Status: DONE | DONE_WITH_CONCERNS | BLOCKED
```

  Confirm each finding against the code, fix the real ones, rebuild, re-run L1. A sub-agent that is not available → say L2 was not run.
- **L3 · completeness sweep (you):** your Step 2 lists against the page. Every route, job, consumer and CLI has a section 4 row; every usecase that meets a Step 4 predicate has a flow; every wired adapter has a node; every table is described; nothing on the page lacks a source.

## Output

```
explain-neo: <service> @ <branch> <commit>
File:     <absolute path>
Contents: <binaries> binaries · <routes> routes · <jobs> jobs · <tables> tables · <flows> flows
L1: PASS (<n> references, <n> excerpts) · visual: checked | partial (first step of each flow) | not checked
L2: DONE | DONE_WITH_CONCERNS | BLOCKED | skipped by user | not run
L3: complete | gaps: <list>
Findings: <warnings worth the reader's attention, file:line>
Not verified: <what the code could not answer>
```

Write the report in the user's language.

## What this skill is NOT

- Not a place to fix what it finds. Findings are reported; code is not touched.
- Not an API contract: request and response field tables live in `bruno/` (`bruno`).
- Not a defect hunt (`bug-hunter`): warnings are only what reading the flows turned up.
- Not a cross-service map. One page is one service; its neighbours appear as boxes.
