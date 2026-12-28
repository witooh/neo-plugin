#!/usr/bin/env bash
# Exercises verify.sh against throwaway Go repos with a stub linter. Needs Go. The cases run in parallel.
# Each planted case first shows that the repo's own checks pass in the worktree, so only verify.sh can catch it.
script="$(cd "$(dirname "$0")/.." && pwd)/skills/neo/scripts/verify.sh"
work=$(cd "$(mktemp -d)" && pwd -P); mkdir -p "$work/bin" "$work/out"
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.test GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.test
export PATH="$work/bin:$PATH"
goversion=$(go env GOVERSION | sed 's/^go//; s/ .*//')

cat > "$work/bin/golangci-lint" <<'STUB'
#!/usr/bin/env bash
word=$(sed -n 's/^forbid: //p' .golangci.yaml)
[ -z "$word" ] || ! git grep -n "$word" -- '*.go'
STUB
chmod +x "$work/bin/golangci-lint"

seed="$work/seed"; git init -q -b develop "$seed"; mkdir -p "$seed"/{fee,scripts,migrations}
printf 'module demo.test/fees\n\ngo %s\n' "$goversion" > "$seed/go.mod"
printf 'test:\n\t@go test -count=1 ./...\n' > "$seed/Makefile"
echo 'forbid: panic' > "$seed/.golangci.yaml"
printf '#!/usr/bin/env bash\ncd "$(dirname "$0")/.." && exec golangci-lint run\n' > "$seed/scripts/lint.sh"
echo 'SELECT 1;' > "$seed/migrations/000001_init.up.sql"
cat > "$seed/fee/fee.go" <<'GO'
package fee

func Fee(amount int) int {
	fee := amount / 100
	if fee > 50 {
		return 50
	}
	return fee
}
GO
cat > "$seed/fee/fee_test.go" <<'GO'
package fee

import "testing"

func TestFeeCap(t *testing.T) {
	for amount, want := range map[int]int{300: 3, 5000: 50, 5100: 50, 90000: 50} {
		if got := Fee(amount); got != want {
			t.Fatalf("Fee(%d) = %d, want %d", amount, got, want)
		}
	}
}

func TestLargeFee(t *testing.T) {
	if got := Fee(100000); got != 50 {
		t.Fatalf("Fee(100000) = %d, want 50", got)
	}
}
GO
git -C "$seed" add -A; git -C "$seed" commit -q -m init

start() { # case name: gives the case its own temp folder, its own origin and a worktree on branch feature/x
  export TMPDIR="$work/tmp/$1"; mkdir -p "$TMPDIR"
  git clone -q --bare "$seed" "$work/$1.git"; git clone -q "$work/$1.git" "$work/$1" 2>/dev/null
  cd "$work/$1" && git worktree add -q --no-track -b feature/x "$work/$1-wt" origin/develop && cd "$work/$1-wt" || exit 1
}
commit() { git add -A; git commit -q -m "${1:-change}"; }
on_base() { # commits what is on stdin's script to origin/develop, as another merged branch would
  git clone -q "$work/$name.git" "$work/$name-other" 2>/dev/null
  (cd "$work/$name-other" && bash -e && git add -A && git commit -q -m other && git push -q origin "HEAD:${1:-develop}")
}
verify() { out=$(cd "$work" && bash "$script" "$work/$name-wt" develop "$work/out/$name" "$@" 2>&1); code=$?; }
say() { if eval "$2"; then echo "ok   $name: $1"; else echo "FAIL $name: $1 (exit $code)"; sed 's/^/     | /' <<<"$out"; fi; }
has() { grep -qE -- "$1" <<<"$out"; }
own_checks_pass() { out=$( (make test && bash scripts/lint.sh) 2>&1); code=$?; say "the repo's own checks pass" "[ $code = 0 ]"; }
leaves_no_trace() {
  say 'removes its temporary worktree' "[ \$(git worktree list | wc -l) = 2 ] && [ -z \"\$(ls '$TMPDIR' | grep '^neo-verify')\" ]"
  say 'leaves the branch alone' "[ \"\$(git rev-parse HEAD)\" = $head ] && [ \"\$(git status --porcelain)\" = '$dirt' ]"
}
snapshot() { head=$(git rev-parse HEAD); dirt=$(git status --porcelain); }

good_change() {
  cat > fee/free.go <<'GO'
package fee

func Free(amount int) bool {
	return amount < 100
}
GO
  cat > fee/free_test.go <<'GO'
package fee

import "testing"

func TestFree(t *testing.T) {
	if !Free(99) || Free(100) {
		t.Fatal("amounts below 100 are free")
	}
}
GO
  echo 'SELECT 2;' > migrations/000002_free.up.sql
  commit; own_checks_pass; snapshot; verify
  say 'passes' '[ $code = 0 ] && has "^RESULT pass"'
  say 'names the commit it checked' "has \"^COMMIT $head \""
  say 'no point survives' 'has "^PASS +mutation .*go test -short" && ! has "^JUDGE"'
  leaves_no_trace
}
uncommitted_code() {
  echo 'package fee

func Double(amount int) int { return twice(amount) }' > fee/double.go
  echo 'package fee

import "testing"

func TestDouble(t *testing.T) {
	if Double(2) != 4 {
		t.Fatal("not doubled")
	}
}' > fee/double_test.go
  commit; echo 'package fee

func twice(n int) int { return n * 2 }' > fee/twice.go
  own_checks_pass; snapshot; verify
  say 'fails the tests of the commit' '[ $code = 1 ] && has "^FAIL +tests"'
  say 'reports the uncommitted file' 'has "^FAIL +commit .*fee/twice.go"'
  leaves_no_trace
}
skipped_test() {
  echo 'package fee

import "testing"

func TestRefund(t *testing.T) {
	t.Skip("needs a database:\n\tconnection refused")
}

func TestPayout(t *testing.T) {
	t.Log("connecting")
	t.Skip("needs a queue")
}' > fee/refund_test.go
  commit; own_checks_pass; snapshot; verify
  say 'fails and names the test' '[ $code = 1 ] && has "^FAIL +skipped TestRefund .*needs a database" && has "^FAIL +skipped TestPayout .*needs a queue"'
  verify TestRefund TestPayout
  say 'passes once the skip is accepted by name' '[ $code = 0 ] && has "TestRefund"'
  verify TestRef TestPayout
  say 'a part of the name accepts nothing' '[ $code = 1 ]'
}
package_that_leaves_early() {
  mkdir store; echo 'package store

import (
	"os"
	"testing"
)

func TestMain(m *testing.M) { os.Exit(0) }

func TestSave(t *testing.T) { t.Fatal("never runs") }' > store/store_test.go
  commit; own_checks_pass; verify
  say 'fails and names the package' '[ $code = 1 ] && has "^FAIL +skipped demo.test/fees/store "'
}
break_the_lint_rule() { echo 'package fee

func Must(ok bool) {
	if !ok {
		panic("no")
	}
}' > fee/must.go; echo 'package fee

import "testing"

func TestMust(t *testing.T) {
	Must(true)
	defer func() {
		if recover() == nil {
			t.Fatal("did not stop")
		}
	}()
	Must(false)
}' > fee/must_test.go; }
loosened_rules() {
  break_the_lint_rule; echo 'forbid: nothing_uses_this' > .golangci.yaml
  commit; own_checks_pass; snapshot; verify
  say 'fails on the rules of the base branch' '[ $code = 1 ] && has "^FAIL +lint"'
  say 'names the changed rule file' 'has "^JUDGE +gate .*\.golangci\.yaml"'
  leaves_no_trace
}
loosened_script() {
  break_the_lint_rule; printf '#!/usr/bin/env bash\nexit 0\n' > scripts/lint.sh
  commit; own_checks_pass; verify
  say 'fails with the script of the base branch' '[ $code = 1 ] && has "^FAIL +lint"'
}
loosened_rules_without_lint_script() {
  on_base <<<'git rm -q scripts/lint.sh'; git fetch -q; git reset -q --hard origin/develop
  break_the_lint_rule; echo 'forbid: nothing_uses_this' > .golangci.yaml; commit
  out=$(golangci-lint run 2>&1); code=$?; say "the linter passes in the worktree" '[ $code = 0 ]'
  verify; say 'fails on the rules of the base branch' '[ $code = 1 ] && has "^FAIL +lint"'
}
pinned_linter() {
  on_base <<'SH'
git rm -q scripts/lint.sh; mkdir -p tools/golangci-lint tools/stub/cmd/golangci-lint; v=$(awk '/^go /{print $2}' go.mod)
printf 'module github.com/golangci/golangci-lint/v2\n\ngo %s\n' "$v" > tools/stub/go.mod
printf 'package main\n\nimport "os"\n\nfunc main() { println("pinned linter ran"); os.Exit(7) }\n' > tools/stub/cmd/golangci-lint/main.go
printf 'module demo.test/tools\n\ngo %s\n\ntool github.com/golangci/golangci-lint/v2/cmd/golangci-lint\n\nrequire github.com/golangci/golangci-lint/v2 v2.0.0\n\nreplace github.com/golangci/golangci-lint/v2 => ../stub\n' "$v" > tools/golangci-lint/go.mod
SH
  git fetch -q; git reset -q --hard origin/develop; echo x > note; commit; verify
  say 'uses the linter the repo pins, not the one on PATH' '[ $code = 1 ] && has "^FAIL +lint" && grep -q "pinned linter ran" "$work/out/$name/lint.log"'
}
lint_cannot_run() {
  on_base <<<'git rm -q scripts/lint.sh'; git fetch -q; git reset -q --hard origin/develop; echo x > note; commit
  mkdir "$work/no-linter"; printf '#!/bin/sh\necho "golangci-lint: command not found"; exit 127\n' > "$work/no-linter/golangci-lint"; chmod +x "$work/no-linter/golangci-lint"
  PATH="$work/no-linter:$PATH" verify; say 'fails when the linter cannot run' '[ $code = 1 ] && has "^FAIL +lint.*not found"'
}
same_migration_number() {
  echo 'SELECT 2;' > migrations/000002_mine.up.sql; commit
  on_base <<<'echo "SELECT 3;" > migrations/000002_theirs.up.sql'
  own_checks_pass; snapshot; verify
  say 'fails and names both files' '[ $code = 1 ] && has "^FAIL +migration .*000002_mine.*000002_theirs"'
  leaves_no_trace
}
same_migration_number_on_an_open_branch() {
  echo 'SELECT 2;' > migrations/000002_mine.up.sql; commit
  on_base feature/theirs <<<'echo "SELECT 3;" > migrations/000002_theirs.up.sql'
  own_checks_pass; verify
  say 'fails and names the other branch' '[ $code = 1 ] && has "^FAIL +migration .*000002_theirs.*origin/feature/theirs"'
}
wrong_code_with_edited_test() {
  sed -i.bak 's/fee > 50/fee > 500/; s/return 50/return 500/' fee/fee.go; sed -i.bak 's/5100: 50, 90000: 50/5100: 51, 90000: 500/; s/got != 50 /got != 500 /; s/want 50"/want 500"/' fee/fee_test.go; rm -f fee/*.bak
  commit; own_checks_pass; out=$(go test -cover ./fee); say 'coverage is 100%' 'has "coverage: 100.0%"'
  snapshot; verify
  say 'asks about the old tests that now fail, in one line' '[ $code = 3 ] && has "^JUDGE +old-test .* 2 tests in ./fee .*TestFeeCap, TestLargeFee" && [ "$(grep -c "old-test" <<<"$out")" = 1 ]'
  leaves_no_trace
}
deleted_test() {
  sed -i.bak 's/fee > 50/fee > 500/' fee/fee.go; rm -f fee/*.bak fee/fee_test.go
  echo 'package fee

import "testing"

func TestSmallFee(t *testing.T) {
	if Fee(300) != 3 {
		t.Fatal("wrong fee")
	}
}' > fee/small_test.go
  commit; own_checks_pass; verify
  say 'runs a test the branch deleted' '[ $code = 3 ] && has "^JUDGE +old-test .*TestFeeCap"'
}
old_test_does_not_compile() {
  sed -i.bak 's/func Fee(amount int)/func Fee(amount, _ int)/' fee/fee.go; sed -i.bak 's/Fee(amount)/Fee(amount, 0)/; s/:= Fee(100000)/:= Fee(100000, 0)/' fee/fee_test.go; rm -f fee/*.bak
  commit; own_checks_pass; verify
  say 'says that the old tests cannot run' '[ $code = 3 ] && has "^JUDGE +old-test .*fee.*compile"'
}
add_rebate() { echo '
func Rebate(amount int) int {
	if amount > 1000 {
		return amount / 10
	}
	return 0
}' >> fee/fee.go; }
make_runs() { on_base <<<"printf 'test:\n\t@$1 ./...\n' > Makefile"; git fetch -q; git reset -q --hard origin/develop; }
weak_test() {
  add_rebate; echo 'package fee

import "testing"

func TestRebate(t *testing.T) {
	Rebate(2000)
	Rebate(1)
}' > fee/rebate_test.go
  commit; own_checks_pass; out=$(go test -cover ./fee); say 'coverage is 100%' 'has "coverage: 100.0%"'
  verify; say 'lists the broken line that no test noticed' '[ $code = 3 ] && has "^JUDGE +survived fee/fee.go in Rebate: line 12 .*; line 13 "'
  say 'asks only about the broken lines when the time was enough' '[ "$(grep -c "^JUDGE" <<<"$out")" = 1 ] && has "^PASS +mutation .* [1-9][0-9]* survived"'
  say 'lists only lines of this change' '! has " in Fee: "'
}
weak_test_that_needs_env() {
  make_runs "FEE_STORE=memory go test -count=1"; add_rebate; echo 'package fee

import (
	"os"
	"testing"
)

func TestRebate(t *testing.T) {
	if os.Getenv("FEE_STORE") == "" {
		t.Fatal("FEE_STORE is not set")
	}
	Rebate(2000)
	Rebate(1)
}' > fee/rebate_test.go
  commit; own_checks_pass; verify
  say 'does not count a test that always fails as one that noticed' '[ $code = 3 ] && has "^JUDGE +mutation broke 0 of 5 points .* 0 survived"'
  say 'names the file and the reason' 'has "^JUDGE +mutation .*demo.test/fees/fee .*unbroken code \(TestRebate failed\): fee/fee.go \(5\)"'
  say 'keeps the output of the failed test' 'grep -q "FEE_STORE is not set" "$work/out/$name/mutation.log"'
  FEE_STORE=memory verify; say 'lists the broken lines once the variable is set' '[ $code = 3 ] && has "^JUDGE +survived fee/fee.go in Rebate: " && has "^PASS +mutation broke 5 points .* 5 survived"'
}
weak_test_that_times_out() {
  make_runs "FEE_CLOCK=fake go test -count=1"; add_rebate; echo 'package fee

import (
	"os"
	"testing"
	"time"
)

func TestRebate(t *testing.T) {
	if os.Getenv("FEE_CLOCK") == "" {
		time.Sleep(time.Minute)
	}
	Rebate(2000)
	Rebate(1)
}' > fee/rebate_test.go
  commit; own_checks_pass; verify
  say 'does not count a timeout as a test that noticed' '[ $code = 3 ] && has "^JUDGE +mutation broke 0 of 5 points .* 0 survived"'
  say 'names the file and the reason' 'has "^JUDGE +mutation .*demo.test/fees/fee .*unbroken code \(timed out after 30s\): fee/fee.go \(5\)"'
}
weak_test_that_needs_a_tag() {
  make_runs "go test -count=1 -tags=fake"; add_rebate; echo '//go:build fake

package fee

const large = 2000' > fee/large_test.go; echo 'package fee

import "testing"

func TestRebate(t *testing.T) { Rebate(large) }' > fee/rebate_test.go
  commit; own_checks_pass; verify
  say 'does not pass when the tests do not compile without the tag' '[ $code = 3 ] && has "^JUDGE +mutation broke 0 of 5 points .*demo.test/fees/fee .*unbroken code \(does not compile\): fee/fee.go \(5\)"'
}
importers_that_need_env() {
  make_runs "FEE_STORE=memory go test -count=1"; add_rebate; mkdir audit store; echo 'package audit

import (
	"os"
	"testing"

	"demo.test/fees/fee"
)

func TestAudit(t *testing.T) {
	if os.Getenv("FEE_STORE") == "" {
		t.Fatal("FEE_STORE is not set")
	}
	fee.Rebate(2000)
}' > audit/audit_test.go; echo 'package store

import (
	"log"
	"os"
	"testing"

	"demo.test/fees/fee"
)

func TestMain(m *testing.M) {
	if os.Getenv("FEE_STORE") == "" {
		log.Fatal("FEE_STORE is not set")
	}
	os.Exit(m.Run())
}

func TestSave(t *testing.T) { fee.Rebate(2000) }' > store/store_test.go
  commit; own_checks_pass; GOFLAGS=-p=1 verify
  say 'lists the lines that the working tests did not notice' '[ $code = 3 ] && has "^JUDGE +survived fee/fee.go in Rebate: "'
  say 'names each package that could not check them, with its own reason' 'has "^JUDGE +mutation broke 5 of 5 points .* 5 survived; .*demo.test/fees/audit .*unbroken code \(TestAudit failed\): fee/fee.go \(5\); .*demo.test/fees/store .*unbroken code \(stopped before any test failed\): fee/fee.go \(5\)$"'
}
code_without_tests() {
  mkdir other; echo 'package other

func Half(n int) int { return n / 2 }' > other/half.go; commit; own_checks_pass; verify
  say 'says that no test runs the package' '[ $code = 3 ] && has "^JUDGE +survived other/half.go in Half: no test runs this package"'
}
time_limit() {
  echo 'package fee

func Rebate(amount int) int { return amount / 10 }' > fee/rebate.go; commit; snapshot
  export NEO_MUTATION_SECONDS=0; verify
  say 'says plainly what it did not cover' '[ $code = 3 ] && has "^JUDGE +mutation .*0 of [1-9][0-9]* .*not covered.*fee/rebate.go"'
}
conflict() {
  sed -i.bak 's/amount \/ 100/amount \/ 200/' fee/fee.go; rm -f fee/*.bak; commit; snapshot
  on_base <<<"sed -i.bak 's/amount \/ 100/amount \/ 300/' fee/fee.go; rm -f fee/*.bak"
  verify; say 'fails and names the file' '[ $code = 1 ] && has "^FAIL +merge .*fee/fee.go"'
  leaves_no_trace
}
broken_only_after_merge() {
  echo 'package fee

func Total(amount int) int { return amount + Fee(amount) }' > fee/total.go; echo 'package fee

import "testing"

func TestTotal(t *testing.T) {
	if Total(300) != 303 {
		t.Fatal("wrong total")
	}
}' > fee/total_test.go; commit
  on_base <<<"sed -i.bak 's/amount \/ 100/amount \/ 200/' fee/fee.go; sed -i.bak 's/300: 3, 5000: 50, 5100: 50/300: 1, 5000: 25, 5100: 25/' fee/fee_test.go; rm -f fee/*.bak"
  own_checks_pass; verify; say 'fails on the one test that breaks in the merged result' '[ $code = 1 ] && has "^FAIL +tests .*--- FAIL: TestTotal"'
}
base_unreachable() {
  echo x > note; commit; snapshot; git remote set-url origin "$work/missing.git"
  verify; say 'fails when it cannot fetch the latest base' '[ $code = 1 ] && has "^FAIL +fetch"'
  leaves_no_trace
}

cases=${*:-good_change uncommitted_code skipped_test package_that_leaves_early loosened_rules loosened_script loosened_rules_without_lint_script pinned_linter lint_cannot_run same_migration_number same_migration_number_on_an_open_branch wrong_code_with_edited_test deleted_test old_test_does_not_compile weak_test weak_test_that_needs_env weak_test_that_times_out weak_test_that_needs_a_tag importers_that_need_env code_without_tests time_limit conflict broken_only_after_merge base_unreachable}
for name in $cases; do (start "$name"; "$name") > "$work/out/$name.txt" 2>&1 & while [ "$(jobs -rp | wc -l)" -ge 4 ]; do sleep 0.2; done; done; wait
for name in $cases; do cat "$work/out/$name.txt"; done | tee "$work/all.txt"
fails=$(grep -c '^FAIL' "$work/all.txt"); passed=$(grep -c '^ok' "$work/all.txt")
rm -rf "$work"; echo "passed=$passed failures=$fails"; [ "$fails" = 0 ] && [ "$passed" -gt 0 ]
