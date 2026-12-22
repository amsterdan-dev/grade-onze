#!/bin/sh
set -eu
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cp contracts/openapi.json "$temp/current.json"
oas() {
  docker run --rm --network none -v "$temp:/spec:ro" tufin/oasdiff@sha256:d3c202f2b65da0019a5132d4398f91ad393bd9c6aabf701601c1adc886150cdb "$@"
}
oas validate /spec/current.json
base=${CONTRACT_BASE:-origin/main}
git rev-parse --verify "$base^{commit}" >/dev/null
if git cat-file -e "$base:contracts/openapi.json" 2>/dev/null; then
  git show "$base:contracts/openapi.json" > "$temp/previous.json"
  oas breaking /spec/previous.json /spec/current.json --fail-on ERR
elif [ -n "$(git ls-tree "$base")" ]; then
  echo "A base não é vazia e não possui o contrato esperado." >&2
  exit 1
else
  echo "Primeiro contrato sobre a base vazia."
fi
