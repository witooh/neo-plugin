---
inclusion: fileMatch
fileMatchPattern: "**/internal/core/usecase/**"
---

# Usecase Layer

One operation: it asks the ports, lets the domain decide, and turns every failure into a coded error.

## Shape

- The package is `internal/core/usecase/<context>/<operation>/`, and its name is the folder name, underscores
  included.
- `usecase.go` is the contract: the interface `<Op>Usecase` with the single method `Exec`, the `Params` struct with
  the ports, the unexported `usecase` struct, and `New(Params)`, which returns the interface.
- `exec.go` is the flow. The input, the result and the private helpers of the operation live in the same package.
- `ctx` is the first parameter and goes into every port call.
- When the operation needs one method of a wide port, declare a narrow interface in `usecase.go` and take that.
- A helper that several operations of one context need goes in `<context>/shared/`.

## Rules

- **Business decisions belong to the domain.** The usecase orders the steps.
- **Never** a second exported method, an HTTP status, a gin type or SQL here.
- **A response-only value**, resolved during the operation and not stored, is returned next to the aggregate. Never
  put it on the aggregate.
- **Every failure gets its code here** (`errors.md`) and is logged here, once (`structure.md`).

## Splitting a large operation

- Split `exec.go` only for a step that a reader would look for by name, or for a mechanism that hides the flow,
  such as idempotency. A file with one helper and one caller folds back into its caller.
- When the struct holds many ports, the flow branches per variant, or a test needs a dozen mocks for one concern,
  move the steps into sub-packages, and record the split in `repo-instance.md`:
  - Each sub-package has one component with only the ports it uses, built by a constructor.
  - The operation's own struct holds only components. `Exec` reads as the flow: gate, validate, dispatch.
  - A sub-package never imports its parent. What several branches need becomes a sub-package of its own.
  - `<Op>Usecase` and `New(Params)` stay as they were, so the wiring does not change.
- When a change leaves a port unused, remove it from `Params`, the struct and `cmd`.
