#!/bin/sh
# Run only the local HEAD. All writes, including both Git branches, stay in the disposable clone.
set -eu
umask 077
export MSYS_NO_PATHCONV=1
unset GIT_DIR GIT_COMMON_DIR GIT_INDEX_FILE GIT_WORK_TREE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
unset GIT_CONFIG GIT_CONFIG_COUNT GIT_CONFIG_PARAMETERS GIT_TEMPLATE_DIR
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
unset COMPOSE_FILE COMPOSE_ENV_FILES COMPOSE_PROFILES COMPOSE_PROJECT_NAME COMPOSE_DISABLE_ENV_FILE
unset DEV_DB_PASSWORD APP_PASSWORD MIGRATION_PASSWORD DEMO_PASSWORD MODERATOR_PASSWORD SUPPORT_PASSWORD
unset DISPATCH_PASSWORD WORKER_PASSWORD REVIEW_PASSWORD LOCAL_USER STORE_HOSTS DEV_SUBNET
export WEB_PORT=0 MAIL_PORT=0
if [ -n "${T10_SUBNET:-}" ]; then DEV_SUBNET=$T10_SUBNET; export DEV_SUBNET; fi
case "$(uname -s)" in
  Linux) LOCAL_USER="$(id -u):$(id -g)"; export LOCAL_USER ;;
esac

cd "$(dirname "$0")/.."
source_root=$(git rev-parse --show-toplevel)
head=$(git rev-parse --verify HEAD)
git cat-file -e "$head:api/migrations/versions/0023_stock.py" || {
  echo 'A etapa 03 precisa estar registrada no HEAD local para este ensaio.' >&2
  exit 1
}
temp=$(mktemp -d /tmp/grade-t10-XXXXXXXXXXXX)
project=$(basename "$temp" | tr '[:upper:]' '[:lower:]')
export COMPOSE_PROJECT_NAME=$project
started=no
compose() {
  docker compose -p "$project" -f compose.yaml -f compose.dev.yaml \
    ${DEV_SUBNET:+-f compose.subnet.yaml} "$@"
}
cleanup() {
  if [ "$started" = yes ]; then
    if ! compose down --volumes --rmi local; then
      echo "Confira o projeto $project e o clone descartável em $temp antes de removê-los." >&2
      exit 1
    fi
  fi
  cd /
  rm -rf "$temp"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM

echo "T10 · HEAD $head · projeto $project"
git clone --quiet --local --no-hardlinks "$source_root" "$temp/grade onze"
cd "$temp/grade onze"
git remote remove origin
git switch -q -c codex/t10-a "$head"
test ! -e .env
test ! -L .env
for resource in container volume network image; do
  case "$resource" in container) all=--all ;; *) all= ;; esac
  previous=$(docker "$resource" ls -q $all --filter "label=com.docker.compose.project=$project")
  if [ -n "$previous" ]; then
    echo "O nome $project já está em uso. Interrompendo o ensaio." >&2
    exit 1
  fi
done
docker version --format '{{.Server.Version}}' >/dev/null
docker compose version >/dev/null
started=yes

verify() {
  echo "T10 · $1 · Ruff $2 · clsx $3 · OpenAPI $4"
  ./dev up
  ./dev contract-check
  git diff --quiet HEAD -- api/pyproject.toml api/uv.lock web/package.json web/package-lock.json \
    contracts/openapi.json web/src/api/generated
  compose exec -T api python - "$2" "$4" <<'PY'
import json, sys, tomllib
from importlib.metadata import version
from pathlib import Path
from urllib.request import urlopen

def read(name):
    return tomllib.loads(Path(name).read_text())

ruff, contract = sys.argv[1:]
assert f"ruff=={ruff}" in read("pyproject.toml")["dependency-groups"]["dev"]
assert [p["version"] for p in read("uv.lock")["package"] if p["name"] == "ruff"] == [ruff]
assert version("ruff") == ruff
with urlopen("http://127.0.0.1:8000/openapi.json", timeout=10) as reply:
    schema = json.load(reply)
assert schema["info"]["version"] == contract
assert schema == json.loads(Path("../contracts/openapi.json").read_text())
PY
  compose exec -T web node - "$3" "$4" <<'JS'
const assert = require("node:assert/strict");
const fs = require("node:fs");
const [, , clsx, spec] = process.argv;
const lock = require("./package-lock.json").packages;
assert.equal(require("./package.json").dependencies.clsx, clsx);
assert.equal(lock[""].dependencies.clsx, clsx);
assert.equal(lock["node_modules/clsx"].version, clsx);
assert.equal(require("./node_modules/clsx/package.json").version, clsx);
const client = fs.readFileSync("src/api/generated/platform.ts", "utf8");
assert(client.split("\n").includes(" * OpenAPI spec version: " + spec));
JS
  compose run --rm -T --no-deps -e "T10_PROJECT=$project" prepare \
    python - "$5" < scripts/t10_order.py > "$temp/current"
  test -s "$temp/current"
  if [ "$5" = create ]; then
    cp "$temp/current" "$temp/expected"
  else
    cmp -s "$temp/expected" "$temp/current" || {
      echo 'Loja, revisão ou recibo do pedido divergiram.' >&2
      exit 1
    }
  fi
  echo "T10 · $1 · loja, revisão, pedido pago e estoque comprometido conferidos."
}

spec=$(sed -n 's/^ \* OpenAPI spec version: //p' web/src/api/generated/platform.ts)
test -n "$spec"
verify A 0.17.8 2.1.1 "$spec" create
./dev reconcile aurora.localhost
./dev reconcile mare.localhost 2000-01-01
# Keep the stopped services and their dependency volumes across each switch.
compose stop api worker web
git switch -q -c codex/t10-b
sed 's/ruff==0\.17\.8/ruff==0.17.7/' api/pyproject.toml > "$temp/api"
mv "$temp/api" api/pyproject.toml
compose run --rm --no-deps -T api uv lock
compose run --rm --no-deps -T web npm install --package-lock-only --ignore-scripts \
  --no-audit --no-fund --save-exact clsx@2.1.0
bootstrap=api/src/marketplace/bootstrap/api.py
sed 's/version="\([0-9.]*\)"/version="\1-t10"/' "$bootstrap" > "$temp/bootstrap"
mv "$temp/bootstrap" "$bootstrap"
./dev contract
for path in api/pyproject.toml api/uv.lock web/package.json web/package-lock.json "$bootstrap" \
    contracts/openapi.json web/src/api/generated; do
  if git diff --quiet HEAD -- "$path"; then
    echo "A revisão B deveria ter alterado $path." >&2
    exit 1
  fi
  git add -- "$path"
done
git -c user.name=T10 -c user.email=t10@example.test commit -qm 'test: varie os dois lockfiles e o contrato no ensaio isolado'
verify B 0.17.7 2.1.0 "$spec-t10" read
compose stop api worker web
git switch -q codex/t10-a
test "$(git rev-parse HEAD)" = "$head"
verify A 0.17.8 2.1.1 "$spec" read
