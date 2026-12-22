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
# A pipe or process substitution could hide a failed or incomplete diff.
git diff --no-ext-diff --no-renames --raw -z "$base" "$head" -- > "$changes" || full
[[ -s $changes ]] || full
while IFS= read -r -d '' metadata; do
  IFS= read -r -d '' path || full
  case "$metadata" in
    ":100644 100644 "*" M"|":000000 100644 "*" A") ;;
    *) full ;;
  esac
  [[ $path == README.md || $path =~ ^docs/[a-zA-Z0-9_-]+\.md$ ]] || full
done < "$changes"
echo docs
