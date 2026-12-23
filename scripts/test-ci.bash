#!/usr/bin/env bash
# Fixtures run with Git, Bash and jq from the unprivileged Linux runner.
set -euo pipefail
root=$PWD
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
(
  cd "$tmp"
  git init -q
  git config user.name Fixture
  git config user.email fixture@example.invalid
  git config commit.gpgsign false
  git config core.filemode true
  mkdir -p docs api .github/workflows
  echo first > README.md
  echo old > docs/guide.md
  echo app > api/app.py
  git add .
  git commit -qm base
  base=$(git rev-parse HEAD)

  expect_scope() {
    local expected=$1 label=$2 actual
    git add -A
    git commit --allow-empty -qm "$label"
    actual=$(bash "$root/scripts/ci-scope.bash" "${3-$base}" "$(git rev-parse HEAD)")
    if [[ $actual != "$expected" ]]; then
      echo "$label expected $expected, got $actual" >&2
      exit 1
    fi
    base=$(git rev-parse HEAD)
  }

  expect_scope full empty
  released=$base
  echo change >> README.md
  expect_scope docs readme
  [[ $(bash "$root/scripts/ci-scope.bash" "$released" "$base" release) == docs ]]
  echo change >> docs/guide.md
  echo new > docs/guide-2.md
  expect_scope docs guides
  [[ $(bash "$root/scripts/ci-scope.bash" "$released" "$base" release) == docs ]]
  [[ $(bash "$root/scripts/ci-scope.bash" "$base" "$released" release) == full ]]
  . "$root/scripts/guard.sh"
  gh() { echo "$tip"; }
  tip=$base
  require_tip "$base" fixture
  tip=$released
  if require_tip "$base" fixture 2>/dev/null; then exit 1; fi
  if require_tip "$released" fixture 2>/dev/null; then exit 1; fi
  tip=$base
  # A net documentation diff can conceal a code change followed by its reversal.
  echo change >> api/app.py
  if require_tip "$base" fixture 2>/dev/null; then exit 1; fi
  expect_scope full code
  echo app > api/app.py
  expect_scope full undo-code
  [[ $(bash "$root/scripts/ci-scope.bash" "$released" "$base") == docs ]]
  [[ $(bash "$root/scripts/ci-scope.bash" "$released" "$base" release) == full ]]
  echo change >> docs/guide.md
  expect_scope full missing-base ""
  echo change >> README.md
  expect_scope full invalid-base 0000000000000000000000000000000000000000
  before=$base
  echo change >> api/app.py
  echo change >> README.md
  expect_scope full mixed
  echo change >> README.md
  expect_scope full multi-commit "$before"
  echo ci > .github/workflows/test.yml
  expect_scope full workflow
  echo policy > DESIGN.md
  expect_scope full other-markdown
  mv api/app.py docs/moved.md
  expect_scope full rename
  chmod +x docs/moved.md
  expect_scope full executable
  ln -s ../README.md docs/pointer.md
  expect_scope full symlink
  echo strange > $'docs/unusual\nfile.md'
  expect_scope full newline
  git rm -q docs/guide.md
  expect_scope full deletion
)
echo "CI scope OK"

check() {
  local event=$1 expected=$2 result=fail
  if jq -e --arg event "$event" -f scripts/ci-required.jq <<< "$3" >/dev/null; then
    result=pass
  fi
  if [[ $result != "$expected" ]]; then
    echo "Unexpected $result on $event for fixture $3" >&2
    exit 1
  fi
}
full=$(jq -cn '["scope","quality","unit","contract","integration","ui","e2e","build"]
  | map({key:.,value:{result:"success",outputs:{proof:"success"}}}) | from_entries
  | .scope.outputs.mode = "full" | .quality.outputs.validated = "full"')
docs=$(jq -c '(.unit,.contract,.integration,.ui,.e2e,.build) = {result:"skipped",outputs:{}}
  | .scope.outputs.mode = "docs" | .quality.outputs.validated = "docs"' <<< "$full")
check pull_request pass "$full"
check push fail "$full"
check push pass "$(jq '.build.outputs += {artifact:"123",checksum:("b"*64)}' <<< "$full")"
check pull_request pass "$docs"
check push pass "$docs"
check push pass "$(jq '.build.outputs={artifact:"",checksum:"",proof:""}' <<< "$docs")"
for job in unit contract integration ui e2e build; do
  check pull_request fail "$(jq --arg job "$job" '.[$job].result="skipped"' <<< "$full")"
  check pull_request fail "$(jq --arg job "$job" '.[$job].result="success"' <<< "$docs")"
done
for fixture in "$full" "$docs"; do
  check pull_request fail "$(jq 'del(.scope)' <<< "$fixture")"
  check pull_request fail "$(jq '.scope.result="failure"' <<< "$fixture")"
  check pull_request fail "$(jq '.scope.outputs.proof="skipped"' <<< "$fixture")"
  check pull_request fail "$(jq 'del(.scope.outputs.mode)' <<< "$fixture")"
  check pull_request fail "$(jq '(.scope.outputs.mode,.quality.outputs.validated)="unknown"' <<< "$fixture")"
  check pull_request fail "$(jq 'del(.quality.outputs.validated)' <<< "$fixture")"
  check pull_request fail "$(jq '.quality.outputs.proof="failure"' <<< "$fixture")"
  check pull_request fail "$(jq '.quality.result="failure"' <<< "$fixture")"
done
check pull_request fail "$(jq '.quality.outputs.validated="docs"' <<< "$full")"
check push fail "$(jq '.quality.outputs.validated="full"' <<< "$docs")"
check pull_request fail "$(jq 'del(.unit.outputs.proof)' <<< "$full")"
check push fail "$(jq 'del(.ui)' <<< "$docs")"
check push fail "$(jq '.integration.result="cancelled"' <<< "$docs")"
check push fail "$(jq '.build.outputs.artifact="123"' <<< "$docs")"
echo "CI required OK"
