---
inclusion: fileMatch
fileMatchPattern: ["**/tests/**", "**/mockoon/**"]
---

# E2E and Upstream Stubs

Black-box tests of the built image, through HTTP or Kafka. The service's own database, cache and broker are real.
Every external system is a stub, never the real one. `mockoon/README.md` and `tests/e2e/README.md` have the ports,
files and commands.

## Stubs

- One file per upstream, on its own port. The adapter's `base_url` points at it.
- A stub answers the body that the real upstream sends, errors included, never this service's body. It changes
  together with the adapter (`integration.md`).
- Fixed ids choose the answer: one id, one path. Keep them equal to the seed data and to `bruno/`.
- After an edit, restart the stub server.

## Specs

- One spec per feature, in `tests/e2e/specs/`. Helpers go in `helpers/`, SQL in `fixtures/`.
- Check the status, the whole body and the side effects: stored rows and published events.
- An error body has exactly its three keys (`errors.md`).
- `.env.test` is committed: only local test values, never a secret.

## When to run e2e locally

CI runs the whole suite on a merge request. Locally run only the specs that cover a risk: money movement, a
migration, authentication, a contract between services, or an aggregate that is newly stored as JSON.

```bash
make compose-up
cd tests/e2e && npm ci && npm test -- specs/<name>.e2e.ts
```

- Rebuild first, always: e2e tests the image, not your files.
- Run the whole suite locally only when CI has no e2e job that starts by itself.
- Never run `make test` while the stack is starting or up.
