#!/usr/bin/env bash
# Print only the policy name. An uncertain comparison must never grant an exemption.
set -euo pipefail
export LC_ALL=C
base=${1-}
head=${2-}
full() { echo full; exit 0; }

[[ $base =~ ^[0-9a-f]{40}$ && $head =~ ^[0-9a-f]{40}$ ]] || full
[[ $(git rev-parse HEAD) == "$head" ]] || full
git merge-base --is-ancestor "$base" "$head" 2>/dev/null || full

changes=$(mktemp)
trap 'rm -f "$changes"' EXIT
check_docs() {
  # A pipe or process substitution could hide a failed or incomplete diff.
  git diff --no-ext-diff --no-renames --raw -z "$1" "$2" -- > "$changes" || full
  [[ -s $changes ]] || full
  while IFS= read -r -d '' metadata; do
    IFS= read -r -d '' path || full
    case "$metadata" in
      ":100644 100644 "*" M"|":000000 100644 "*" A") ;;
      *) full ;;
    esac
    [[ $path == README.md || $path =~ ^docs/[a-zA-Z0-9_-]+\.md$ ]] || full
  done < "$changes"
}

if [[ $# == 2 ]]; then
  check_docs "$base" "$head"
elif [[ $# == 3 && $3 == release ]]; then
  # Recovery must also reject reverted code and non-linear history.
  history=$(git rev-list --parents --reverse "$base..$head") || full
  while read -r child parent extra; do
    [[ $parent == "$base" && -z $extra ]] || full
    check_docs "$parent" "$child"
    base=$child
  done <<< "$history"
  [[ $base == "$head" ]] || full
else
  full
fi
echo docs
