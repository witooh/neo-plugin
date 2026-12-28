#!/usr/bin/env bash
# Exercises find-existing.sh against throwaway repos and a stub glab.
script="$(cd "$(dirname "$0")/.." && pwd)/skills/neo/scripts/find-existing.sh"
work=$(mktemp -d); mkdir -p "$work/bin" "$work/ws"; fails=0
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=dev GIT_AUTHOR_EMAIL=dev@example.test GIT_COMMITTER_NAME=dev GIT_COMMITTER_EMAIL=dev@example.test
cat > "$work/bin/glab" <<'STUB'
#!/usr/bin/env bash
[ -n "${GLAB_DOWN:-}" ] && exit 1
case "$*" in
  *search=DEMO-1*) echo '[{"web_url":"https://gitlab.example.test/demo/quotes/-/merge_requests/7","iid":7,"state":"merged","source_branch":"fix/DEMO-1","target_branch":"develop","author":{"username":"dev"}}]' ;;
  *) echo '[]' ;;
esac
STUB
chmod +x "$work/bin/glab"
repo() { # name base-branch
  local d="$work/ws/$1"
  git init -q -b "$2" "$d"
  git -C "$d" remote add origin "git@gitlab.example.test:demo/$1.git"
}
clock=1700000000
commit() { # name base-branch message content
  local d="$work/ws/$1"
  clock=$((clock + ${STEP:-60}))
  export GIT_AUTHOR_DATE="$clock +0000" GIT_COMMITTER_DATE="$clock +0000"
  echo "$4" >> "$d/code.go"
  git -C "$d" add -A && git -C "$d" commit -q -m "$3"
  git -C "$d" update-ref "refs/remotes/origin/$2" HEAD
}
check() { # name term want|absent expected_text
  out=$(PATH="$work/bin:$PATH" GIT_SSH_COMMAND=false bash "$script" "$2" "$work/ws" 2>&1)
  if grep -qF -- "$4" <<<"$out"; then found=want; else found=absent; fi
  if [ "$found" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1 $3=[$4] out=[$out]"; fails=$((fails+1)); fi
}
repo quotes develop
commit quotes develop 'feat: quotes' 'type Depot struct {}'
commit quotes develop 'fix: bulk quotes (DEMO-2)' 'IsClosed bool'
for i in 1 2 3 4 5 6 7; do commit quotes develop "chore: band $i" "WeightBand$i"; done
git -C "$work/ws/quotes" branch fix/DEMO-1-quote
git -C "$work/ws/quotes" checkout -q -b local-only
echo 'draftOnly' >> "$work/ws/quotes/code.go"; git -C "$work/ws/quotes" commit -q -am 'wip'
repo depots main
commit depots main 'feat: depot state' 'IsClosed bool'
commit depots main 'feat: open hours' 'OpenHours string'
STEP=0 commit depots main 'fix: closing hours' 'OpenHours time.Time'
repo empty main

check branch_by_key DEMO-1 want 'BRANCH quotes fix/DEMO-1-quote'
check mr_by_key DEMO-1 want 'MR quotes !7 merged fix/DEMO-1 -> develop'
check commit_by_message DEMO-2 want '| fix: bulk quotes (DEMO-2)'
check commit_by_code_under_another_card IsClosed want '| fix: bulk quotes (DEMO-2)'
check commit_on_main_without_develop IsClosed want 'COMMIT depots '
check commit_not_on_base draftOnly absent '| wip'
check commit_term_is_literal 'IsCl.sed' absent COMMIT
check commits_capped WeightBand absent '| chore: band 2'
check commits_capped_newest WeightBand want '| chore: band 7'
check cap_is_visible WeightBand want 'MORE quotes 2 older commits'
check same_second_keeps_first OpenHours want '| feat: open hours'
check same_second_keeps_second OpenHours want '| fix: closing hours'
check no_base_warns IsClosed want 'WARN empty has no origin/develop or origin/main'
check fetch_failure_warns IsClosed want 'WARN quotes fetch failed'
GLAB_DOWN=1 check mr_failure_warns IsClosed want 'WARN merge request lookup failed for group demo'
rm -rf "$work"; echo "failures=$fails"; [ "$fails" = 0 ]
