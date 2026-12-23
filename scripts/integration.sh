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
if [ "$1" = acceptance ] || [ "$1" = restore-test ]; then
  # A fresh template keeps demonstration orders out of the recovery inventory.
  ci exec -T db psql -Xq -U setup -d postgres -v ON_ERROR_STOP=1 \
    -c 'CREATE DATABASE grade_acceptance TEMPLATE grade'
  ci run --rm -T --no-deps -e DB_NAME=grade_acceptance integration \
    pytest -q -s --tb=short -m integration tests/last_stock.py tests/acceptance.py
  ci exec -T db psql -Xq -U setup -d postgres -v ON_ERROR_STOP=1 \
    -c 'DROP DATABASE grade_acceptance'
  if [ "$1" = acceptance ]; then exit 0; fi
fi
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
if [ "$1" = restore-test ]; then
  ci exec -T --user postgres db sh -s -- seed < scripts/restore.sh
fi
ci run --rm -T --no-deps integration
if [ "$1" = restore-test ]; then
  ci run --rm -T --no-deps integration python - < scripts/recovery/physical.py |
    ci exec -T --user postgres db sh -eu -c 'umask 077; cat > /tmp/rehearsal-finish; test -s /tmp/rehearsal-finish'
  ci run --rm -T --no-deps integration python - < scripts/recovery/access-fixture.py |
    ci exec -T --user postgres db sh -eu -c 'umask 077; cat > /tmp/rehearsal-access; test -s /tmp/rehearsal-access'
  ci exec -T --user postgres db psql -XqAt -U setup -d grade -v ON_ERROR_STOP=1 -f /opt/grade-recovery/proofs.sql |
    ci run --rm -T --no-deps integration python scripts/render_archive.py |
    ci exec -T --user postgres db sh -eu -c 'umask 077; cat > /tmp/grade-proofs; test -s /tmp/grade-proofs'
  ci exec -T --user postgres db psql -Xq -U setup -d grade -v ON_ERROR_STOP=1 -f /opt/grade-recovery/queue.sql
  started=$(date +%s)
  sh scripts/recovery/fence.sh
  echo "I4 · isolamento verificado em $(( $(date +%s) - started )) s."
  ci exec -T --user postgres db sh -s < scripts/restore.sh
  ci run --rm -T --no-deps -e PYTHONPATH=src:tests -e DB_NAME=grade_resumed integration python - < scripts/recovery/sale.py
  echo "Jornadas · compra em banco restaurado confirmada em $(( $(date +%s) - started )) s."
  ci exec -T --user postgres db sh /opt/grade-recovery/selective.sh gap
  ci run --rm -T --no-deps -e PYTHONPATH=src:tests integration python - < scripts/recovery/sale.py
  ci exec -T --user postgres db sh /opt/grade-recovery/selective.sh repair
  elapsed=$(( $(date +%s) - started ))
  echo "Operação · isolamento, recuperação, reconciliação e reparo seletivo em $elapsed s de laboratório."
  test "$elapsed" -le 7200
fi
