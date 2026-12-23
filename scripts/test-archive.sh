#!/bin/sh
set -eu
. ./scripts/recovery/archive.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
mkdir vault
for item in first middle last art-1 art-2; do printf '%s' "$item" >"vault/$item"; done
(cd vault && sha256sum first art-1) >prior
(cd vault && sha256sum first middle last art-1 art-2) >latest
test "$(common_point vault latest prior)" = grade_recovery
mv vault/middle .
test "$(common_point vault latest prior)" = grade_prior
mv middle vault/
mv vault/art-2 .
test "$(common_point vault latest prior)" = grade_prior
cp vault/art-1 vault/art-2
test "$(common_point vault latest prior)" = grade_prior
mv vault/first .
if common_point vault latest prior; then exit 1; fi
if common_point vault /dev/null /dev/null; then exit 1; fi
printf '100\n' > grade_prior.seconds
printf '401\n' > grade_recovery.seconds
test "$(lost_seconds grade_recovery 1301)" = 900
test "$(lost_seconds grade_prior 1301)" = 1201
if lost_seconds grade_recovery 400 || lost_seconds unknown 1301; then exit 1; fi
loss_limit 900
if loss_limit 901 || loss_limit -1; then exit 1; fi
echo 'I6 · cadeia incompleta, arte trocada, nenhum ponto e limite do RPO cobertos.'
