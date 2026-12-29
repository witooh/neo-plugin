---
inclusion: fileMatch
fileMatchPattern: ["Makefile", "tools/**", "scripts/**", ".mockery.yaml", ".golangci.yaml", ".golangci.yml", "**/Dockerfile", "docker-compose*.yaml", ".gitlab-ci.yml"]
---

# Tooling

The files show what each target, linter and job does. This guide has the rules for using and changing them.

## Make targets

- `make migration-down` reverts **every** migration. On SIT or UAT run it only when the user asks for it. Never run
  it against Production.
- `make compose-up` deletes `vendor/`, so never run it next to `make test`.
- `make test-e2e` does not rebuild a stack that is already up. Run `make compose-up` first.
- `make gen` deletes the generated folders first, so hand edits are lost.
- When the coverage gate fails, add tests. Never widen the list of excluded files.

## Lint

- `scripts/lint.sh` reports only lines that this branch changed. The pre-push hook and CI run the same script.
- **Lint the whole repo** with `scripts/lint.sh --new-from-merge-base=` after you move a file, remove the last caller
  of a function, or add an enum value.
- `.golangci.yaml` is the machine form of `structure.md`. Change both together, and let the message of a rule say
  what to do instead.
- After you change a rule, write code that breaks it and check that lint reports it. A `deny` path that names no
  package checks nothing and stays green.
- With a config per binary, deny every `cmd/<binary>/config` in the rules `core` and `pkg`.
- Add a linter only when it finds a bug or checks a rule of these guides, and does not flood the existing code.
- A review reads the reason of every `//nolint`: `git grep --untracked -n nolint -- '*.go'`.

## Mocks and tools

- `.mockery.yaml` gets an entry with the first interface of a layer. The mock tree mirrors the source tree.
- Each tool has its own module and version in `tools/<tool>/`. Run it with
  `go tool -modfile=tools/<tool>/go.mod <tool>`, never from a global install.

## GitLab CI

Keep these properties when you change `.gitlab-ci.yml`:

- A branch with an open merge request runs one pipeline, not two.
- A new commit cancels only the running jobs marked `interruptible: true`. `build` is never one of them, so that no
  image is half pushed.
- `prepare-mod` publishes `vendor/`, so that no later job needs access to private modules.
- `lint` runs on merge requests with the full history (`GIT_DEPTH: "0"`).
- `test` runs with `-short` and then the coverage gate.
- `e2e-test` has its Docker-in-Docker variables on the job, never at the top level. From the first table on, it also
  runs the migrations.
- `build` runs on `ec2-shell` with the ECR credential helper. CI never creates an ECR repository.

## Standard images

- Every service uses the image tags of the template of the `init-project` skill. They are in its `Dockerfile`,
  `docker-compose.yaml` and `.gitlab-ci.yml`.
- Never use `latest`, invent a tag or switch to another mirror.
- The cache is `valkey/valkey-bundle`, not plain `valkey` and not `redis`.
