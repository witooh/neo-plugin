#!/usr/bin/env bash
# Reports only the lint issues this branch added since it left its target branch.
# The pre-push hook and the CI lint job both run it.
# Usage: [LINT_BASE=<branch or commit>] scripts/lint.sh [golangci-lint flags]
# An issue on a line this branch did not change stays hidden. To lint the whole repo:
#   scripts/lint.sh --new-from-merge-base=

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

base="${LINT_BASE:-}"
if [[ -z "${base}" ]]; then
	for ref in origin/develop origin/main; do
		if git rev-parse --quiet --verify "${ref}^{commit}" >/dev/null; then
			base="${ref}"
			break
		fi
	done
fi

# No ignore comment can switch this check off. nolintlint cannot report the comments it looks for.
# It reads files that are not in git yet, but not the caches CI keeps in dot folders.
if git grep --untracked -nE '//[[:space:]]*(lint:(file-)?ignore|exhaustive:ignore|nolint:.*nolintlint)' -- '*.go' ':!.*/*'; then
	echo "fix the code instead, or write //nolint:<linter> // <reason> for a false alarm (structure.md)" >&2
	exit 1
fi

args=(run --timeout=5m)
if [[ -n "${base}" ]]; then
	if ! git merge-base "${base}" HEAD >/dev/null; then
		echo "no common commit with ${base}: fetch it with its history first" >&2
		exit 2
	fi
	args+=(--new-from-merge-base "${base}")
fi

# A Go newer than go.mod breaks the pinned linter, and an older one cannot read the module.
GOTOOLCHAIN="go$(awk '$1 == "go" { print $2; exit }' go.mod)"
export GOTOOLCHAIN

# `go tool -modfile` fails while vendor/ exists, so resolve the pinned linter from its own module.
linter="$(go -C tools/golangci-lint tool -n golangci-lint)"

exec "${linter}" "${args[@]}" "$@"
