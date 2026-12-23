#!/bin/sh
# Isolated T11 exercise. Only the destination API and laboratory simulator have traffic.
set -eu
umask 077
cd "$(dirname "$0")/../.."
export MSYS_NO_PATHCONV=1
unset COMPOSE_FILE COMPOSE_ENV_FILES COMPOSE_PROFILES COMPOSE_PROJECT_NAME PREVIOUS_IMAGE
unset TEST_DB TEST_SCHEMA TEST_APP TEST_DEMO TEST_MODERATOR TEST_SUPPORT
unset TEST_DISPATCH TEST_WORKER TEST_REVIEW
previous=4ee31c90f12047344e3389f54056bfd5ff78f399
legacy=aa980bdeb38b71b7b0dea9b002c59239958b7b3b
for revision in "$previous" "$legacy"; do
    git cat-file -e "$revision:api/Dockerfile" || {
        echo 'T11 requer o histórico local até a entrega 02.' >&2
        exit 1
    }
done
test "$#" -le 1 || exit 2
correction=${1:-}
if [ "$#" -eq 1 ]; then
    test "$correction" = "$(git rev-parse --verify HEAD)" &&
    test "$correction" != "$previous" &&
    git merge-base --is-ancestor "$previous" "$correction" &&
    test -z "$(git status --porcelain)" || {
        echo 'T11 · A correção exige o SHA completo do HEAD integrado e os arquivos limpos.' >&2
        exit 2
    }
    # Unlike the local source test, the corrective proof requires both
    # protected runs and the four attested release images.
    sh scripts/recovery/pair.sh "${RELEASE_CURRENT:?}" "${RELEASE_PREVIOUS:?}" rollback
    test "$(jq -er .sha "$RELEASE_PREVIOUS/manifest.json")" = "$previous"
    correction=$(jq -er .sha "$RELEASE_CURRENT/manifest.json")
    test "$correction" != "$previous"
fi
temp=$(mktemp -d /tmp/grade-t11-XXXXXXXXXXXX)
project=$(basename "$temp" | tr '[:upper:]' '[:lower:]')
export T11_PROJECT="$project" T11_IMAGE="$project-a" T11_DB=grade
started=no
ci() {
    if [ -n "${TEST_SUBNET:-}" ]; then
        DEV_SUBNET="$TEST_SUBNET" docker compose --env-file "$temp/lab.env" -p "$project" \
            -f compose.ci.yaml -f compose.subnet.yaml -f "$temp/probe.yaml" "$@"
    else
        docker compose --env-file "$temp/lab.env" -p "$project" \
            -f compose.ci.yaml -f "$temp/probe.yaml" "$@"
    fi
}
cleanup() {
    if [ "$started" = yes ]; then
        ci down --volumes
        for name in "$project-a" "$project-b" "$project-legacy"; do
            if docker image inspect "$name" >/dev/null 2>&1; then
                docker image rm "$name" >/dev/null
            fi
        done
    fi
    rm -rf "$temp"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
for kind in container network volume; do
    test -z "$(docker "$kind" ls -q --filter "label=com.docker.compose.project=$project")"
done
for name in "$project-a" "$project-b" "$project-legacy"; do
    if docker image inspect "$name" >/dev/null 2>&1; then exit 1; fi
done
docker run --rm --network none python:3.15.3-slim-bookworm@sha256:d774b04182cb28e408cc2857045ca7de23fcd4e813e901ea7c7038c0f43c8017 python -c '
import secrets
for name in ("DB","SCHEMA","APP","DEMO","MODERATOR","SUPPORT","DISPATCH","WORKER","REVIEW"):
    print("TEST_"+name+"="+secrets.token_hex(32))' > "$temp/lab.env"
cat > "$temp/probe.yaml" <<'YAML'
networks:
  default:
    internal: true
services:
  prepare:
    image: ${T11_IMAGE:?}
    pull_policy: never
  destination:
    image: ${T11_IMAGE:?}
    pull_policy: never
    command: ["uvicorn","marketplace.bootstrap.api:app","--host","0.0.0.0","--no-access-log","--no-proxy-headers"]
    environment:
      DB_NAME: ${T11_DB:?}
      DB_PASSWORD: ${TEST_APP:?}
      MARKETPLACE_HOST: central.localhost
      ENVIRONMENT: development
    healthcheck:
      test: ["CMD","python","-c","from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/ready',timeout=4)"]
      interval: 1s
      timeout: 6s
      retries: 30
  probe:
    image: ${T11_IMAGE:?}
    pull_policy: never
    environment:
      T11_PROJECT: ${T11_PROJECT:?}
      DEMO_PASSWORD: ${TEST_DEMO:?}
YAML

started=yes
build_revision() {
    git archive "$1" api .dockerignore > "$temp/api.tar"
    docker build -q --target dev -f api/Dockerfile -t "$2" - < "$temp/api.tar"
}
old=$(build_revision "$legacy" "$project-legacy")
if [ -n "$correction" ]; then
    for pair in a b; do
        dir=$RELEASE_CURRENT
        if test "$pair" = a; then dir=$RELEASE_PREVIOUS; fi
        digest=$(jq -er .api "$dir/manifest.json")
        docker tag "$digest" "$project-$pair"
        test "$(docker image inspect -f '{{.Id}}' "$project-$pair")" = "$(docker image inspect -f '{{.Id}}' "$digest")"
        echo "T11 · $pair em $digest"
    done
    a=$(docker image inspect -f '{{.Id}}' "$project-a")
    b=$(docker image inspect -f '{{.Id}}' "$project-b")
else
    a=$(build_revision "$previous" "$project-a")
    b=$(docker build -q --target dev -f api/Dockerfile -t "$project-b" .)
fi
echo "T11 · A $previous em $a"
echo "T11 · B ${correction:-local} em $b"
echo "T11 · Legado $legacy em $old"

sql() {
    ci exec -T db psql -XAtq -U setup -v ON_ERROR_STOP=1 -d "$1" -c "$2"
}
client() {
    ci run --rm -T --no-deps probe python - "$1" < scripts/recovery/order.py
}
activate() {
    # Refuse unsupported operations before attaching the candidate to the network.
    docker run --rm -i --network none -e T11_PROJECT -e ENVIRONMENT=development \
        -e MARKETPLACE_HOST=central.localhost "$2" python - contract \
        < scripts/recovery/order.py || return $?
    T11_IMAGE="$project-$1"
    T11_DB="$3"
    test "$(docker image inspect --format '{{.Id}}' "$T11_IMAGE")" = "$2" || return 1
    ci up --no-build --no-deps -d --wait --force-recreate destination || return 1
    test "$(docker inspect --format '{{.Image}}' "$(ci ps -q destination)")" = "$2"
}
frozen() {
    test "$(ci ps --status running --services)" = db
    test "$(sql grade "$ready")" = t
    test "$(sql grade "$identity")" = "$saved"
}
ready="SELECT (SELECT count(*)=1 FROM direct_orders)
    AND (SELECT count(*)=1 FROM payment_outbox)
    AND (SELECT count(*)=1 FROM payment_attempts)
    AND (SELECT count(*)=1 AND bool_and(b.state='queued' AND t.state='queued'
        AND t.charge_sent_at IS NULL AND p.total_cents=14990)
        FROM payment_outbox b JOIN payment_attempts t ON
        (t.store_id,t.order_id,t.id)=(b.store_id,b.order_id,b.attempt_id)
        JOIN payment_orders p ON (p.store_id,p.order_id)=(b.store_id,b.order_id))
    AND NOT EXISTS(SELECT FROM payment_events)
    AND NOT EXISTS(SELECT FROM payment_movements)"
identity="SELECT encode(sha256(convert_to(jsonb_build_array(
    d.id,d.details,b.attempt_id,b.created_at)::text,'UTF8')),'hex')
    FROM direct_orders d JOIN payment_outbox b
    ON (b.store_id,b.order_id)=(d.store_id,d.id)"
paid="SELECT (SELECT count(*)=1 FROM direct_orders)
    AND (SELECT count(*)=1 AND bool_and(state='closed') FROM payment_outbox)
    AND (SELECT count(*)=1 AND bool_and(state='paid') FROM payment_attempts)
    AND (SELECT count(*)=1 AND bool_and(state='committed') FROM stock_allocations)
    AND (SELECT count(*)=1 AND bool_and(action='capture' AND amount=14990) FROM payment_movements)
    AND (SELECT count(*)=1 FROM payment_events WHERE action='issue')
    AND (SELECT count(*)=2 AND count(DISTINCT movement_id)=1 FROM payment_events WHERE action='capture')"
confirm() {
    test "$(sql "$T11_DB" "$ready")" = t
    test "$(sql "$T11_DB" "$identity")" = "$saved"
    client complete
    test "$(sql "$T11_DB" "$paid")" = t
    test "$(sql "$T11_DB" "$identity")" = "$saved"
}

ci up --no-build -d --wait db
git show "$previous:api/scripts/provision.py" > "$temp/provision.py"
ci run --rm -T --no-deps prepare python - < "$temp/provision.py"
version='SELECT version_num FROM alembic_version'
test "$(sql grade "$version")" = 0034_case_payments
activate a "$a" grade
client empty
ci stop destination
echo 'T11 · A leu o esquema 0034_case_payments sem pedidos.'
T11_IMAGE="$project-b"
ci run --rm -T --no-deps prepare python -m marketplace.bootstrap.migrate
test "$(sql grade "$version")" = 0041_movement_identity
activate b "$b" grade
client create
saved=$(sql grade "$identity")
test "${#saved}" -eq 64
ci kill -s SIGKILL destination
frozen
echo 'T11 · B interrompida em 0041_movement_identity. Uma cobrança pendente, saldo capturado zero.'
if activate legacy "$old" grade; then
    echo 'T11 · Uma API sem suporte ao pedido passou pela verificação.' >&2
    exit 1
else
    test "$?" = 42
fi
frozen
echo 'T11 · Incompatível bloqueada antes do acesso aos dados e à fila.'
if [ -n "$correction" ]; then
    sql postgres 'CREATE DATABASE corrected TEMPLATE grade'
    activate b "$b" corrected
    confirm
    ci stop destination
    frozen
    echo "T11 · Correção $correction verificada em cópia independente."
else
    echo 'T11 · A recuperação pela correção aguarda o SHA integrado da main.'
fi

# The isolated copy can exercise the simulator without charging or mutating the source.
sql postgres 'CREATE DATABASE rehearsal TEMPLATE grade'
activate a "$a" rehearsal
confirm
ci stop destination
frozen
echo 'T11 · Operador de ensaio autorizou A após leitura, alteração e repetição em cópia.'
activate a "$a" grade
confirm
test "$(sql grade "$version")" = 0041_movement_identity
echo 'T11 · A compatível reativada. Esquema de B mantido. Nenhuma mensagem pendente.'
echo 'T11 · Saldo de 14990 centavos, comissão de 750 e parcela da loja de 14240. Uma captura.'
