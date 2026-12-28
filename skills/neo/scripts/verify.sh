#!/usr/bin/env bash
# Checks a worker's commit without relying on the worker's own logs. In a temporary worktree it merges the
# commit with the latest base, then runs the tests and the lint with the gate files of the base branch.
# Usage: bash verify.sh <worktree> <base-branch> <out-dir> [accepted skipped test]...
# Pass absolute paths. NEO_MUTATION_SECONDS limits the mutation part (default 120).
# FAIL lines need a fix, JUDGE lines need your decision. Exit: 0 pass, 1 fail, 3 judge.
set -u

worktree=${1:?worktree} base=${2:?base branch} out=${3:?output folder}
shift 3
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out" && rm -f "${out:?}"/{report.txt,test.log,lint.log,old-tests.log,mutation.log}
tmp=$(mktemp -d "${TMPDIR:-/tmp}/neo-verify.XXXXXX") || exit 1
tree=$tmp/tree
trap 'cd /; git -C "$worktree" worktree remove --force "$tree" 2>/dev/null; rm -rf "${tmp:?}"' EXIT
trap 'exit 130' INT TERM

report() { printf '%-6s %s\n' "$1" "$2" | tee -a "$out/report.txt"; }
finish() {
  local failed judged
  failed=$(grep -c '^FAIL' "$out/report.txt") judged=$(grep -c '^JUDGE' "$out/report.txt")
  if [ "$failed" -gt 0 ]; then report RESULT "fail: $failed to fix, $judged to judge"; exit 1; fi
  if [ "$judged" -gt 0 ]; then report RESULT "judge: $judged to judge"; exit 3; fi
  report RESULT pass; exit 0
}
quiet_git() { git -c core.hooksPath=/dev/null -c commit.gpgsign=false -c user.name=neo -c user.email=neo@localhost "$@"; }
in_line() { tr '\n' ' ' | sed 's/ *$//'; }

sha=$(git -C "$worktree" rev-parse HEAD)
branch=$(git -C "$worktree" branch --show-current)
dirt=$(git -C "$worktree" status --porcelain | cut -c4- | in_line)
[ -z "$dirt" ] || report FAIL "commit uncommitted files in the worktree: $dirt"

git -C "$worktree" fetch -q origin 2> "$tmp/fetch" || { report FAIL "fetch cannot get the latest origin/$base: $(in_line < "$tmp/fetch")"; finish; }
quiet_git -C "$worktree" worktree add -q --detach "$tree" "origin/$base" || { report FAIL "merge no origin/$base"; finish; }
cd "$tree" || exit 1
if ! quiet_git merge -q --no-ff --no-edit "$sha" > "$tmp/merge" 2>&1; then
  report FAIL "merge conflicts with origin/$base in: $(git diff --name-only --diff-filter=U | in_line)"
  finish
fi
report COMMIT "$sha merged with origin/$base $(git rev-parse "origin/$base")"
[ -f go.mod ] || { report FAIL "tests not a Go repo, so check it by hand"; finish; }
GOTOOLCHAIN=go$(awk '$1 == "go" { print $2 ($2 ~ /^[0-9]+\.[0-9]+$/ ? ".0" : ""); exit }' go.mod)
export GOTOOLCHAIN

# Two migrations with one number: both merged, or ours and one on a branch that is still open.
migrations() {
  local ref
  git diff --name-only --diff-filter=A "origin/$base" HEAD -- '*.up.sql' | sed 's/^/ours /'
  git ls-files '*.up.sql' | sed 's/^/here /'
  git ls-remote --heads origin | sed 's#.*refs/heads/#origin/#' | sort > "$tmp/open"
  git for-each-ref --no-merged "origin/$base" --format='%(refname:short)' refs/remotes/origin | sort | comm -12 - "$tmp/open" |
    grep -vxF "origin/$branch" | while read -r ref; do git ls-tree -r --name-only "$ref" | grep '\.up\.sql$' | sed "s#^#$ref #"; done
}
migrations | awk '
  { name = $2; sub(/.*\//, "", name); number = name; sub(/_.*/, "", number)
    key = substr($2, 1, length($2) - length(name)) (number + 0) }
  $1 == "ours" { ours[key] = 1; next }
  $1 == "here" { files[key] = files[key] " " name; count[key]++; known[$2] = 1; next }
  !known[$2] && ours[key] { open[key] = open[key] " " name " (" $1 ")" }
  END { for (key in files) if (count[key] > 1 || open[key]) print "migration number used twice:" files[key] open[key] }
' | sort > "$tmp/migrations"
while read -r line; do report FAIL "$line"; done < "$tmp/migrations"
[ -s "$tmp/migrations" ] || report PASS "migration every number is used once"

gate=(Makefile .golangci.yaml .golangci.yml .golangci.toml .golangci.json scripts/lint.sh tools/golangci-lint)
changed=$(git diff --name-only "origin/$base" HEAD -- "${gate[@]}" | in_line)
[ -z "$changed" ] || report JUDGE "gate files changed on this branch, so the version of origin/$base ran: $changed"
for file in "${gate[@]}"; do rm -rf "${tree:?}/${file:?}"; git checkout -q "origin/$base" -- "$file" 2>/dev/null; done

GOFLAGS="${GOFLAGS:-} -v" make test > "$out/test.log" 2>&1
code=$?
passed=$(grep -cE '^--- PASS' "$out/test.log")
tests_pass=
if [ "$code" != 0 ]; then
  report FAIL "tests make test exit=$code: $(grep -E '^(--- FAIL|FAIL.*failed\])' "$out/test.log" | head -5 | in_line) (see $out/test.log)"
elif [ "$passed" = 0 ]; then
  report FAIL "tests make test ran no test (see $out/test.log)"
else
  tests_pass=1; report PASS "tests $passed passed"
fi
awk '
  /^=== RUN/ { ran = 1; reason = "" }
  /^ +[^ ]+\.go:[0-9]+: / { reason = $0; sub(/^ +/, "", reason) }
  /^ *--- SKIP: / { print $3, reason }
  /^ok/ && !ran && !/no tests to run/ { print $2, "ran none of its tests" }
  /^(ok|FAIL|\?)[ \t]/ { ran = 0 }' "$out/test.log" | sort -u > "$tmp/skips"
while read -r name reason; do
  if printf '%s\n' "$@" | grep -qxF -- "$name"; then report PASS "skipped $name was accepted"; else report FAIL "skipped $name $reason"; fi
done < "$tmp/skips"

lint() {
  local linter=golangci-lint
  if [ -f scripts/lint.sh ]; then LINT_BASE="origin/$base" bash scripts/lint.sh
  else
    [ ! -f tools/golangci-lint/go.mod ] || linter=$(go -C tools/golangci-lint tool -n golangci-lint) || return 1
    "$linter" run --new-from-merge-base "origin/$base" --timeout=5m
  fi
}
if lint > "$out/lint.log" 2>&1; then report PASS "lint"; else report FAIL "lint: $(tail -1 "$out/lint.log") (see $out/lint.log)"; fi

# The tests and testdata that existed before, run against the new code.
old=('*_test.go' '*/testdata/*')
git diff --name-only --no-renames --diff-filter=MD "origin/$base" HEAD -- "${old[@]}" > "$tmp/old"
if [ -s "$tmp/old" ]; then
  sed -E 's#(^|/)testdata/.*#\1#; s#[^/]*_test\.go$##; s#^#./#; s#/$##' "$tmp/old" | sort -u > "$tmp/packages"
  git diff --name-only --no-renames --diff-filter=A "origin/$base" HEAD -- "${old[@]}" | while read -r file; do
    grep -qxF "./$(dirname "$file" | sed -E 's#^\.$##; s#(^|/)testdata(/.*)?$##')" "$tmp/packages" && rm -f "${tree:?}/${file:?}"
  done
  xargs git checkout -q "origin/$base" -- < "$tmp/old"
  xargs go test -count=1 -v < "$tmp/packages" > "$out/old-tests.log" 2>&1
  code=$?
  awk -v module="$(awk '$1 == "module" { print $2 }' go.mod)" '
    /^--- FAIL: / { names = names (n++ ? ", " : "") $3 }
    /^(FAIL|ok)\t/ { package = "." substr($2, length(module) + 1)
      if (/(build|setup) failed\]/) print "the tests in", package, "do not compile against the new code"
      else if (n) print n, "tests in", package, "fail on the new code:", names
      n = 0; names = "" }' "$out/old-tests.log" > "$tmp/broken"
  [ "$code" = 0 ] || [ -s "$tmp/broken" ] || echo "run stopped with exit=$code" > "$tmp/broken"
  while read -r line; do report JUDGE "old-test before this branch edited them, $line (see $out/old-tests.log)"; done < "$tmp/broken"
  [ -s "$tmp/broken" ] || report PASS "old-test the edited tests still pass in their old version"
  quiet_git reset -q --hard && git clean -fdq
else
  report PASS "old-test no existing test was edited"
fi

if [ -n "$tests_pass" ]; then
  if go build -o "$tmp/mutate" "$here/mutate.go" 2> "$out/mutation.log"; then
    "$tmp/mutate" "origin/$base" "${NEO_MUTATION_SECONDS:-120}" 2>> "$out/mutation.log" > "$tmp/mutation" || report FAIL "mutation stopped (see $out/mutation.log)"
    while read -r kind line; do report "$kind" "$line"; done < "$tmp/mutation"
  else
    report FAIL "mutation cannot build mutate.go (see $out/mutation.log)"
  fi
fi
finish
