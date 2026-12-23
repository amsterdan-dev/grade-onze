#!/bin/sh
set -eu
for file in dev scripts/*.sh scripts/recovery/*.sh web/scripts/*.sh api/scripts/*.sh; do
  case "$file" in
    scripts/registry.sh) bash -n "$file" ;;
    *) sh -n "$file" ;;
  esac
done
if ! output=$(sh scripts/test-delivery.sh 2>&1); then
  echo "$output" >&2
  exit 1
fi
sh scripts/test-archive.sh
echo "Contraprovas de entrega aprovadas"
docker run --rm --user "$(id -u):$(id -g)" --network none -v "$PWD:/repo:ro" -w /repo \
  rhysd/actionlint@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667 .github/workflows/*.yml
./dev docs
