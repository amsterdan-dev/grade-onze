#!/bin/sh
# A unique project with no host ports, development volumes or external route.
set -eu
case "${1:-full}" in
  pilot) seconds=45 ;;
  full) seconds=1800 ;;
  *) echo 'Use load ou load pilot.' >&2; exit 2 ;;
esac
test "$#" -le 1 || exit 2
umask 077
unset PREVIOUS_IMAGE TEST_DB TEST_APP TEST_SCHEMA TEST_WORKER TEST_DISPATCH TEST_DEMO TEST_SUPPORT TEST_REVIEW TEST_MODERATOR
base=python:3.15.3-slim-bookworm@sha256:d774b04182cb28e408cc2857045ca7de23fcd4e813e901ea7c7038c0f43c8017
subnet=${LOAD_SUBNET:-10.253.114.96/28}
project="grade-load-$(docker run --rm --network none "$base" python -c '
import ipaddress, secrets, sys
try:
    value = ipaddress.IPv4Network(sys.argv[1])
except ValueError:
    raise SystemExit("LOAD_SUBNET exige uma rede IPv4 em CIDR") from None
private = ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")
if value.prefixlen>28 or not any(value.subnet_of(ipaddress.IPv4Network(r)) for r in private):
    raise SystemExit("Use uma rede privada livre com pelo menos 16 endereços")
print(secrets.token_hex(6))' "$subnet")"
temp=$(mktemp .env.ci.XXXXXX)
overlay=$(mktemp .env.ci.XXXXXX)
report=$(mktemp .env.ci.XXXXXX)
ci() {
  DEV_SUBNET="$subnet" docker compose --env-file "$temp" -p "$project" \
    -f compose.ci.yaml -f compose.subnet.yaml -f "$overlay" "$@"
}
cleanup() {
  ci down --volumes --remove-orphans --rmi local >/dev/null || true
  rm -f "$temp" "$overlay" "$report"
}
trap cleanup EXIT
trap 'exit 1' INT TERM
docker run --rm --network none "$base" python -c '
import secrets
for k in ("TEST_DB","TEST_SCHEMA","TEST_APP","TEST_DEMO","TEST_MODERATOR","TEST_SUPPORT","TEST_DISPATCH","TEST_WORKER","TEST_REVIEW"):
    print(k+"="+secrets.token_hex(32))' > "$temp"
cat > "$overlay" <<'YAML'
services:
  db:
    cpus: 2
    mem_limit: 1600m
    command: ["postgres"]
    tmpfs: !override
      - /var/lib/postgresql:size=1024m
  api:
    environment:
      GRADE_SIGNALS: stdout
    cpus: 2
    mem_limit: 1024m
  prepare:
    cpus: 1
    mem_limit: 512m
    environment:
      GRADE_LOAD: isolated
  audience:
    image: ${COMPOSE_PROJECT_NAME}-api
    pull_policy: never
    cpus: 1
    mem_limit: 512m
    environment:
      DEMO_PASSWORD: ${TEST_DEMO:?}
      GRADE_LOAD: isolated
      ENVIRONMENT: test
networks:
  default:
    internal: true
YAML
ci build -q api prepare
ci up -d --wait --no-build db
ci run --rm -T --no-deps prepare python scripts/load_fixture.py
ci up -d --no-deps --wait --no-build api
# Read both the command status and the expected count without depending on pipefail.
{ ci run --rm -T --no-deps audience python -m scripts.load_http "$seconds" || echo FAILED; } | tee "$report"
if grep -q '^FAILED' "$report"; then exit 1; fi
expected=$(sed -n 's/^PEDIDOS \([0-9][0-9]*\)$/\1/p' "$report")
test -n "$expected"
ci run --rm -T --no-deps prepare python scripts/load_fixture.py audit "$expected"
if [ "$seconds" = 1800 ] && ! grep -q '^ALVOS OK$' "$report"; then
  echo 'Os percentis excederam os limites do ensaio.' >&2
  exit 1
fi
