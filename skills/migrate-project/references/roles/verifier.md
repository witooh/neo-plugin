# Role: Verifier (role-id: verifier)

Read first: `<MIGRATE_DIR>/references/preamble.md`. You are **read-only**: you run the gates and
report; you do not fix (the Migrator fixes on your findings).

## Scope
Run the per-slice gate on the target and report pass/fail with evidence. This is the **L1** of the
migration: deterministic, no judgment. A slice is `done` only when **every** gate below is green.

## The gate (run at the target root; capture the result, not the whole log)
1. `go build ./...`: compiles.
2. `go vet ./internal/... ./cmd/... ./config/...`: clean.
3. `go test ./...`: the **existing** tests stay green. This is the behavior-preservation proof: a
   refactor that breaks (or needs deleting) a test changed behavior. A disabled / removed test to
   make this pass is a FAIL: report it. The one exception: a test / e2e spec whose only change is
   the expected error body + status moving to `{ responseCode, errorCode, errorMessage }` (the S1
   error-code step `plan.md` declares `BREAKING`, `preamble.md` §3).
4. `golangci-lint run ./internal/... ./cmd/... ./config/...` (pinned `go tool -modfile=tools/golangci-lint/go.mod …` form if `tools/golangci-lint/` exists), the depguard / forbidigo **architecture
   contract**. A cross-layer import or an ambient call (`time.Now` / `uuid.New` / `rand` / `os.Getenv`) inside core **fails**
   here: that is the conformance signal, not a style nit. Compare to the pre-migration baseline: a
   refactor may not *increase* the issue count. A new `//nolint` or a loosened `.golangci.yaml` that
   makes this pass is a FAIL: report it.
5. Optional (slice touched the composition root / boot): build `./cmd/api`, boot it on an ephemeral
   port with no infra, and confirm `GET /health` returns 200 with no panic (best-effort boot, like
   `init-project`'s `initcheck.py` probe).
6. **Final mode, or any slice touching `Dockerfile` / `Makefile` / `docker-compose*` / build
   tooling:** build the Docker image (`docker compose build <svc>`, or `make compose-up` if present).
   `go build ./...` compiles by **package** and never exercises the Dockerfile's explicit entrypoint
   path or its `COPY` lines, so a relocated `cmd/main.go` or a deleted-fixture `COPY` stays invisible
   until the image is built: and that is deployment-blocking. Must be green before the migration is
   `done`.
7. **S1 and final mode:** `python3 <MIGRATE_DIR>/assets/structurecheck.py --target-dir <target>`. After S1
   no DRIFT may be left under `(contract)`: steering index, lint contract, and `AGENTS.md` as
   the one rule file. In final mode no DRIFT at all.

## Output
Per gate: PASS / FAIL. On FAIL, list the **full failure-set** as enumerable items (not just the
first, not the whole log) so the orchestrator can compare it across rounds to detect a stuck slice:
- failing **test** names (`Pkg/TestName`),
- golangci findings as **`linter:code file:line`**,
- build / vet errors as the **error headline + `file:line`**.
A one-line verdict: green (slice may be marked `done`) or the failure-set the Migrator must fix.
Pointers, not payload (names + `file:line`, never raw logs). Status line per preamble.
