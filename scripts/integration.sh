#!/bin/sh
# Only project-scoped, fresh resources. Never attach development volumes.
set -eu
if [ "${GRADE_CI_PARTITION+x}" = x ]; then
  case "$1:$GRADE_CI_PARTITION" in
    ui-check:ui|e2e:e2e) ;;
    *) echo 'Partição do navegador incompatível com o comando.' >&2; exit 2 ;;
  esac
fi
run_id="$(docker run --rm --network none python:3.15.3-slim-bookworm@sha256:d774b04182cb28e408cc2857045ca7de23fcd4e813e901ea7c7038c0f43c8017 python -c 'import secrets;print(secrets.token_hex(6))')"
project="grade-test-$run_id"
unset PREVIOUS_IMAGE
if [ "$1" = restore-test ]; then
  revision=f48f790fd4f6cca688c0c3f3504a02795e9f3165
  git cat-file -e "$revision:api/Dockerfile" || {
    echo 'O ensaio I7 precisa do histórico da fundação. Em clone raso, use git fetch --unshallow origin.' >&2
    exit 1
  }
  PREVIOUS_IMAGE=$(git archive "$revision" api .dockerignore |
    docker build -q --target dev -f api/Dockerfile -)
  test -n "$PREVIOUS_IMAGE"
  export PREVIOUS_IMAGE
  echo "I7 · API anterior $revision em $PREVIOUS_IMAGE"
fi
umask 077
temp="$(mktemp .env.ci.XXXXXX)"
ci() {
  if [ -n "${TEST_SUBNET:-}" ]; then
    DEV_SUBNET="$TEST_SUBNET" docker compose --env-file "$temp" -p "$project" -f compose.ci.yaml -f compose.subnet.yaml "$@"
  else
    docker compose --env-file "$temp" -p "$project" -f compose.ci.yaml "$@"
  fi
}
cleanup() {
  ci --profile migration down --volumes --remove-orphans --rmi local
  rm -f "$temp"
}
trap cleanup EXIT
trap 'exit 1' INT TERM
docker run --rm --network none python:3.15.3-slim-bookworm@sha256:d774b04182cb28e408cc2857045ca7de23fcd4e813e901ea7c7038c0f43c8017 python -c '
import secrets
for k in ("TEST_DB","TEST_SCHEMA","TEST_APP","TEST_DEMO","TEST_MODERATOR","TEST_SUPPORT","TEST_DISPATCH","TEST_WORKER","TEST_REVIEW"):
    print(k+"="+secrets.token_hex(32))' > "$temp"
if [ "$1" = e2e ] || [ "$1" = ui-check ] || [ "$1" = contract ]; then
  ci build -q prepare integration api web browser
else
  ci build -q prepare integration
fi
ci up -d --wait db
if [ "$1" = restore-test ]; then
  ci run --rm -T --no-deps prepare python scripts/provision.py previous
  previous=$(ci exec -T db psql -XAtq -U setup -d grade -c 'SELECT version_num FROM alembic_version')
  test "$previous" = "0002_tasks"
  ci up -d --wait --no-deps previous
  test -z "$(ci ps -q api)"
  ci run --rm -T --no-deps integration python scripts/migration_probe.py
  test -z "$(ci ps -q api)"
  ci stop previous
fi
ci run --rm -T --no-deps prepare
if [ "$1" = e2e ] || [ "$1" = ui-check ] || [ "$1" = contract ]; then
  ci up -d --wait mailpit
  ci run --rm -T --no-deps integration python scripts/fixture_review.py
  ci up -d --wait web
  if [ "$1" = ui-check ]; then
    ci run --rm -T --no-deps browser node scripts/review.mjs
  fi
  if [ "$1" = contract ]; then
    ci run --rm -T --no-deps browser playwright test -g "B5 e T2"
  elif [ -n "${GRADE_CI_PARTITION:-}" ]; then
    ci run --rm -T --no-deps -e "GRADE_CI_PARTITION=$GRADE_CI_PARTITION" browser
  else
    ci run --rm -T --no-deps browser
  fi
  exit 0
fi
ci run --rm -T --no-deps integration
if [ "$1" = restore-test ]; then
  ci exec -T --user postgres db sh -s < scripts/restore.sh
fi
