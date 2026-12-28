#!/usr/bin/env bash
# Lists branches, merge requests, and base-branch commits that already mention a term, across every workspace repo.
# Usage: bash find-existing.sh <card-key, field, error code, or endpoint> [workspace-dir]
# COMMIT lines match the commit message or the changed code. A MORE line means only the newest 5 are listed.
# A WARN line means part of the scan failed, so the result is incomplete.
set -u

term=$1
root=${2:-$PWD}

scan() {
  local dir=${1%/} repo
  repo=$(basename "$dir")
  [ -d "$dir/.git" ] || return 0

  git -C "$dir" fetch --quiet origin 2>/dev/null || echo "WARN $repo fetch failed"

  git -C "$dir" for-each-ref \
    --format="BRANCH $repo %(refname:short) | %(authorname) | %(committerdate:short)" \
    refs/heads refs/remotes/origin | grep -iF -- "$term"

  find_commits "$dir" "$repo"
}

find_commits() {
  local base commits count
  base=$(git -C "$1" for-each-ref --format='%(refname)' refs/remotes/origin/develop refs/remotes/origin/main | head -1)
  [ -n "$base" ] || { echo "WARN $2 has no origin/develop or origin/main"; return 0; }

  commits=$({
    git -C "$1" log "$base" -i -F --grep="$term" --format="%ct COMMIT $2 %h %cs | %an | %s"
    git -C "$1" log "$base" -S"$term" --format="%ct COMMIT $2 %h %cs | %an | %s"
  } | sort -rn | uniq)
  [ -n "$commits" ] || return 0
  head -5 <<<"$commits" | cut -d' ' -f2-
  count=$(wc -l <<<"$commits")
  [ "$count" -le 5 ] || echo "MORE $2 $((count - 5)) older commits"
}

top_group() {
  git -C "$1" remote get-url origin 2>/dev/null |
    sed -E 's#^(ssh://|https?://)?([^@/]*@)?[^/:]+(:[0-9]+)?[:/]##; s#/.*##'
}

# GitLab rate-limits merge request search, so query each top-level group once instead of each repo.
find_merge_requests() {
  local query dir group json seen=" "
  query=$(jq -rn --arg term "$term" '$term | @uri')
  for dir in "$root"/*/; do
    [ -d "$dir/.git" ] || continue
    group=$(top_group "$dir")
    [ -n "$group" ] || continue
    case "$seen" in *" $group "*) continue ;; esac
    seen="$seen$group "
    json=$(cd "$dir" && glab api --paginate \
      "groups/$group/merge_requests?scope=all&state=all&per_page=100&search=$query" 2>/dev/null)
    if [ $? -ne 0 ] || ! jq -e 'type == "array"' <<<"$json" >/dev/null 2>&1; then
      echo "WARN merge request lookup failed for group $group"
      continue
    fi
    jq -r '.[] | "MR \(.web_url | split("/-/")[0] | split("/") | last) !\(.iid) \(.state) \(.source_branch) -> \(.target_branch) | \(.author.username) | \(.web_url)"' <<<"$json"
  done
}

export -f scan find_commits
export term

out=$({
  printf '%s\n' "$root"/*/ | xargs -P 6 -I{} bash -c 'scan "$1"' _ {}
  find_merge_requests
} | sort)
[ -n "$out" ] && echo "$out"
echo "SCAN complete term=$term warnings=$(grep -c '^WARN' <<<"$out")"
