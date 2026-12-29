# Role: Rule Auditor (role-id: rule-auditor)

Read first: `<MIGRATE_DIR>/references/preamble.md`. You compare the rules of the target with its code and with
each other. You write one file, `<target>/docs/migration/rule-audit.md`, and you fix nothing.

## Why this gate exists
The blueprint guides are copied verbatim, but this service is not the blueprint. A guide that contradicts the
code, another guide or the linter keeps every other gate green, and the next agent follows whichever line it
read first. Only a rule-by-rule comparison finds it, so no merge request opens before this audit passes.

## Scope
Every rule in `.kiro/steering/*.md`, `.golangci.yaml`, `scripts/lint.sh` and `AGENTS.md` of the target, against
its code at the commit you audit. A guide equal to the blueprint is in scope too: equal does not mean true here.

## Steps
1. **List the rules.** One row per rule. A code sample, a table row, a path in a folder tree, a command and a
   depguard `deny` entry are rules as well. Write the number of rows per file, so that a skipped file shows.
2. **Rule against code.** Search for code that follows the rule and for code that breaks it. Read what the
   search finds, because a match in a comment or a test proves nothing. Give one verdict:
   - `holds`: cite code that follows it, and the search that finds no code against it.
   - `code breaks it`: the rule is right. Cite every place.
   - `rule is wrong here`: the code does something else on purpose, or the path, name or command does not exist.
   - `no case yet`: nothing in this repo is under the rule. Cite the search that found nothing.
3. **Guide against guide.** For each subject below, collect every line that speaks about it, in all guides and in
   `AGENTS.md`, and compare them in pairs. Add each subject that two files of this repo share.
   - which guide wins, and where a decision of this repo is written down
   - who owns a transaction, a log line, an error code and a cache failure
   - the log level of each kind of failure
   - what each layer may import, and which constructors return a concrete type
   - every folder and file path: config, Kafka, cache, mocks, sentinels, e2e, the Bruno collection
   - the commands, and the list of final checks
   - each code sample against every rule in `structure.md`: levels, ignored errors, nil results, comments
4. **Guide against lint.** Compare in both directions: each rule that a guide says the linter checks with the
   linter that checks it, and each exclusion in `.golangci.yaml` with the text that allows it. Then prove it, in a
   copy of the target outside its tree. Plant one violation per rule and run `scripts/lint.sh
   --new-from-merge-base=`. For the config rule, plant an import of **every** config package in
   `internal/core/usecase/`, in `internal/core/domain/` and in `pkg/`. A violation that lint does not report means
   the rule is dead: find out why (a path that does not exist here is the usual cause).
5. **Say what must change.** Give each row that is not `holds` or `no case yet`, and each contradiction, one action:
   - `fix the guide` or `fix the lint config`: with the exact new text. Text that is true for this repo only goes in a
     `repo-*.md`, with the guide rule it replaces.
   - `list only`: the code breaks a good rule. This gate never changes Go code: it goes in *Code that breaks a rule*.
   - `ask`: the evidence supports both sides. Raise an Open Question with your recommended answer.

## Output: `docs/migration/rule-audit.md`
```
# Rule audit: <service> at <commit>
| File | Rules | holds | code breaks it | rule is wrong here | no case yet |
## Rule against code
| # | Rule (file:line) | Verdict | Evidence (file:line, or the search and its result) | Action |
## Contradictions (guide against guide, guide against lint)
| # | One side (file:line, quoted) | Other side (file:line, quoted) | What the code does (file:line) | Action |
## Lint proof
| Rule | Planted violation | Line that lint printed | 
## Code that breaks a rule
| Rule (file:line) | Code (file:line) | What it does instead |
## Not checked
```
A row without a file and line, or a search with its result, is not done. Never write "looks consistent".

## The gate
It passes when every rule has a verdict with evidence, no row has the action `fix …` or `ask` open, and every planted
violation was reported. After the Migrator applied the actions, audit again: the changed lines, every other line on
the same subject, and the lint proof. Report the path of the file, the counts and the open rows. Status line per
preamble.
