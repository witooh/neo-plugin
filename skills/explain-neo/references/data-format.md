# data.json and snippets.txt

`assets/example/` is a complete small instance. `build.py` rejects anything that does not fit this file. HTML fields take `<p>`, `<ul><li>`, `<code>`, `<b>`; use single quotes for attributes. Plain fields are escaped.

## File references

`path`, `path:line` or `path:start-end`, with an optional ` (Symbol)`. The path is relative to the service repo, or starts with a sibling repo's folder name. Cite the narrowest thing that proves the claim: a range for a rule, a symbol for a function. `explaincheck.py` requires the path to exist, the lines to be inside the file, and the symbol to occur in it. A `<code>path:line</code>` in prose is checked the same way.

## Top level

| Key | Type | Notes |
| --- | --- | --- |
| `service`, `branch`, `commit` | plain | shown in the header |
| `lead` | HTML, 1 to 3 sentences | what the service is for and where its data lives |
| `title`, `footer` | optional | |
| `figs` | optional `[[value, label]]`, at most 4 | default: binaries, HTTP routes, tables, flows |
| `arch`, `caps`, `flows` | required | |
| `db`, `glossary` | optional | section is left out when absent |

## `arch`

`{intro, default, nodes, edges}`; `default` is the node whose panel is open first.

Node: `id`, `col`, `t` title (plain), `s` and `s2` short subtitles (plain, optional), `b` panel body (HTML), `f` file references, `db: true` for a cylinder, `dash: true` for "present but unused" (the only node allowed no edge).

| `col` | Holds |
| --- | --- |
| `caller` | people, apps, other services, Kubernetes, ops |
| `gateway` | Kong |
| `service` | one node per binary that runs |
| `dep` | Postgres, Kafka, cache, other services, third parties |

Edge: `from`, `to`, `l` optional short label, `d: true` dashed (a read-back or conditional call). Edges go left to right by column. A topic the service consumes is a `caller` node with an edge into the consuming binary; a topic it publishes is a `dep` node. A system that is both appears in both columns with different ids. Name a consumed topic's producers in that node's `s` or `b`; name anyone who reads the database directly in the Postgres node's `b`.

Order in `nodes` is the order top to bottom in its column. Order `dep` so that nodes used by the first binary come first.

## `db`

`{default, tables, intro}`, with one entry per table in `schema.json`, no more and no fewer. `intro` (HTML, optional) names and explains every view.

Table: `d` purpose (HTML), `w` who writes it (HTML: usecase, job or migration seed), `notes` = `{column: meaning}` (plain).

- Notes are for columns whose meaning the code shows. `created_at`, `created_by`, `updated_at` and `updated_by` get a default note. FK targets and enum labels are added for you.
- For a status column, say what each value means and who sets it.
- A table whose rows are seeded and drive behaviour (parameters, master data): say in `d` which rows matter and what they control.
- `layout` = `[[table, …], …]` (columns of the ER diagram) only when the automatic one draws a line through a table.

## `glossary`

`[[term, HTML meaning]]`. Domain words from the code (types, statuses, abbreviations) that a newcomer cannot guess, with where they live. Ten to twenty is usual. Not general engineering terms.

## `caps`

`{intro, groups: [{g, rows}]}`. Group by what the reader is trying to do; jobs, consumers and CLIs form their own group.

Row: `name` (Thai, starts with a verb), `method` (`GET` … `DELETE`, or `CRON`, `KAFKA`, `CLI`), `path` (the full path the service registers, the topic, or the binary; a public gateway path goes in the Kong node), `uc` usecase package or `—`, one row per event type a consumer handles, `desc` one line (plain), `flows` = list of flow ids, or `[id, label]` when one row links to several.

## `flows`

`{default, lanes: {KEY: label}, list, intro}`; `intro` is optional HTML. Lane labels at most 18 characters.

Flow: `id`, `t` title, `r` route or trigger, `uc`, `lanes` (the keys it uses, in drawing order, at most 6), `sum` (HTML, 2 to 4 sentences: the point of the flow and the order that matters), `steps`, `errs`, `warn`, `note` (HTML, optional).

Step:

| Key | Meaning |
| --- | --- |
| `f`, `t` | from and to lane; the same lane draws a self-arrow for work inside the service |
| `l` | arrow label, about 20 characters |
| `h` | panel heading: what happens, in Thai |
| `file` | references; required unless `d` |
| `b` | panel body (HTML): the rule, the reason, the edge case |
| `c` | one snippet id; two snippets mean two steps |
| `d: true` | a dashed return arrow |

`{"div": "text"}` draws a separator ("per item", "later, when …").

- `errs`: `[[code, http status, when]]`, in the order the flow can hit them. `[]` for none. Status `""` on every row (consumer, job, CLI) drops the HTTP column.
- `warn`: `[{t, b}]`, each with at least one `<code>file:line</code>`.

## snippets.txt

```
@@ <id>
free text: a payload, SQL, config

@@ <id> internal/usecase/x/exec.go:40-52
verbatim lines from that range; leave lines out with a line holding only "// …"
```

Each snippet is used by a step. Keep it under about 25 lines and 56 characters wide; wider lines scroll. Payloads show the fields the flow uses, with invented values. SQL is the query the adapter runs, shortened to the columns that matter; with a source header it must be verbatim.
