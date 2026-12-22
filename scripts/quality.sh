#!/bin/sh
set -eu
for file in dev scripts/*.sh web/scripts/*.sh api/scripts/*.sh; do
  case "$file" in
    scripts/registry.sh) bash -n "$file" ;;
    *) sh -n "$file" ;;
  esac
done
if ! output=$(sh scripts/test-delivery.sh 2>&1); then
  echo "$output" >&2
  exit 1
fi
echo "Contraprovas de entrega aprovadas"
docker run --rm --user "$(id -u):$(id -g)" --network none -v "$PWD:/repo:ro" -w /repo \
  rhysd/actionlint@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667 .github/workflows/*.yml
docker run --rm --user "$(id -u):$(id -g)" --network none -v "$PWD:/repo:ro" -w /repo \
  python:3.15.3-slim-bookworm@sha256:d774b04182cb28e408cc2857045ca7de23fcd4e813e901ea7c7038c0f43c8017 python scripts/check_docs.py
