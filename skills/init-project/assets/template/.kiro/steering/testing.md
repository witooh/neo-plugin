---
inclusion: fileMatch
fileMatchPattern: "**/*_test.go"
---

# Testing

Unit and property tests, next to the code. `e2e.md` has the black-box tests.

## What to test where

| What | Test |
|---|---|
| domain rules, usecase flow, mappers | unit |
| an invariant of an algorithm, such as unique numbers | property test, with `pgregory.net/rapid` |
| wiring, routes, status, JSON round trips | e2e |

## Rules

- **Table-driven**, one `t.Run` per case. Cover every rejection and its error code, not only the success.
- **Mock only ports**, with the generated mockery mock, never a fake written by hand. Test domain logic directly.
- **Expect only the calls that the case makes.** A port that must not be called gets no expectation. Check arguments in
  the expectation.
- **The clock and ids use their stubs** (`clocktest`, `idgentest`), never a mock.
- **Build the unit with its real constructor**, and an aggregate with `New` or `Restore`. Read through getters, with the
  `()`.
- **Test the exported API.** A private function is tested through the exported one that uses it.
- **Never call a real upstream.**
- **Skip only a test that needs Docker**, behind `testing.Short()`, with `t.Skip("needs Docker")`.
- **Never weaken a red test.** Change it only when the requirement changed, and say so in your result.

## Files

- A test file mirrors a source file: `exec.go` → `exec_test.go`. Never name one after a ticket or a concept.
- A test goes to the file that owns the behaviour, even when it runs through `Exec`. One scenario has one test.
- A helper lives in the test file that uses it. When several files of the package use it, it lives in the test of
  the entry point.
- In an operation with sub-packages, each one tests its own exported API with its own helpers. The `exec_test.go` of
  the operation tests only the order of the steps and the choice of the branch.
