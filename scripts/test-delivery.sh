#!/bin/sh
# No credentials, registry or Docker daemon required by the fixtures.
set -eu
. ./scripts/guard.sh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
reject() {
  field=$1
  shift
  if ("$@") 2>"$work/error"; then
    echo "Faltou recusar $field" >&2
    exit 1
  fi
  grep -Fx "Entrega recusada. Divergência em $field." "$work/error"
}
require_images api-a web-a api-a web-a api-a
reject web require_images api-a web-a api-a web-b api-a
reject worker require_images api-a web-a api-a web-a api-b
reject api require_images api-a web-a api-b web-a api-a
reject manifesto require_same hash-a hash-b manifesto

docker() {
  test "$1" = push
  echo "$2" >> "$work/calls"
  if [ "$(wc -l < "$work/calls")" -lt "$succeed_at" ]; then
    echo "$failure" >&2
    return 1
  fi
  echo "image: digest: sha256:$(printf '%064d' 1) size: 100"
}
sleep() { :; }
failure="unknown blob"
succeed_at=3
push_image image "$work/push"
test "$(wc -l < "$work/calls")" -eq 3
test "$(sort -u "$work/calls")" = image
grep -q '^image: digest: sha256:' "$work/push"
: > "$work/calls"
succeed_at=4
if push_image image "$work/push"; then exit 1; fi
test "$(wc -l < "$work/calls")" -eq 3
: > "$work/calls"
failure="denied"
if push_image image "$work/push"; then exit 1; fi
test "$(wc -l < "$work/calls")" -eq 1
echo "Limite, imagem e interrupção imediata conferidos"
