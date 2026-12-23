#!/bin/sh
# All resources are owned by this single rehearsal. No ingress or persistent data.
set -eu
umask 077
temp=$(mktemp .env.smoke.XXXXXX)
project="grade-smoke-$(echo "$temp" | tr '[:upper:]' '[:lower:]' | tr -d .)"
smoke() {
  docker compose --env-file "$temp" -p "$project" -f compose.yaml -f compose.prod.yaml -f compose.smoke.yaml \
    ${SMOKE_DATA_SUBNET:+-f compose.smoke-subnet.yaml} "$@"
}
cleanup() {
  smoke down -v --remove-orphans
  rm -f "$temp"
}
# Do not accept credentials inherited from a development or live environment.
unset SETUP_PASSWORD APP_PASSWORD MIGRATION_PASSWORD DEMO_PASSWORD DISPATCH_PASSWORD WORKER_PASSWORD
export MARKETPLACE_HOST=central.localhost
export STORE_HOSTS=aurora.localhost,mare.localhost
docker run --rm --network none "$API_IMAGE" python -c '
import secrets
for k in ("SETUP_PASSWORD","MIGRATION_PASSWORD","APP_PASSWORD","DEMO_PASSWORD","DISPATCH_PASSWORD","WORKER_PASSWORD"):
    print(k+"="+secrets.token_hex(32))' > "$temp"
trap cleanup EXIT
trap 'exit 1' INT TERM
docker run --rm -i --network none --add-host api:127.0.0.1 -e STORE_HOSTS -e MARKETPLACE_HOST \
  "$WEB_IMAGE" node --input-type=module - < web/scripts/test-public-status.mjs
sql() {
  smoke exec -T db psql -XAtq -U setup -d grade -v ON_ERROR_STOP=1 "$@"
}
prepare() {
  smoke run --rm -T --no-deps prepare python - "$1" < api/scripts/provision.py
}
smoke up -d --wait db
prepare roles
# Kill the initial upgrade just before commit. Neither schema nor consumers may survive.
code=0
smoke run --rm -T --no-deps migrate python - <<'PY' || code=$?
import os, signal
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, event
event.listen(Engine, "commit", lambda connection: os.kill(os.getpid(), signal.SIGKILL))
command.upgrade(Config("alembic.ini"), "head")
PY
test "$code" = 137
test "$(sql -c "SELECT count(*) FROM pg_tables WHERE schemaname='public'")" = 0
test "$(smoke ps --services --status running)" = db
echo 'Migração interrompida. Transação revertida, somente banco em execução.'
smoke up -d --no-deps migrate
migration=$(smoke ps -aq migrate)
test "$(docker wait "$migration")" = 0
test "$(sql -c 'SELECT version_num FROM alembic_version')" = "$SCHEMA_HEAD"
prepare seed
sql <<'SQL'
INSERT INTO sessions(store_id,actor,token,csrf,started,last_seen)
SELECT store_id,actor,kind,'fixture',now()-age,now()-idle
FROM members CROSS JOIN (VALUES
    ('fresh',interval '0',interval '0'),('idle',interval '31 minutes',interval '30 minutes'),
    ('expired',interval '8 hours',interval '0')
) v(kind,age,idle);
SQL
smoke up -d --no-deps --wait --wait-timeout 90 api worker
smoke up -d --no-deps --wait --wait-timeout 90 web
test "$(smoke ps -aq migrate)" = "$migration"
test "$(sql -c "SELECT count(*) FROM sessions WHERE token='fresh'")" = 3
test "$(sql -c "SELECT count(*) FROM sessions JOIN active_hosts USING(store_id)")" = 2
test "$(sql -c "SELECT count(*) FROM sessions")" = 5
test "$(sql -c "SELECT count(*) FROM platform_tasks JOIN active_hosts USING(store_id)
    WHERE kind='cleanup' AND generation>0 AND state='pending' AND holder IS NULL")" = 2
echo 'Duas lojas com limpeza concluída e nova execução agendada.'
smoke exec -T api python - <<'PY'
import http.client, json
for host,name in [('aurora.localhost','Aurora'),('mare.localhost','Maré')]:
    for address, path, status in [('api:8000','/api/storefront',200),('web:3000','/',200),
                                  ('api:8000','/api/store',401),('web:3000','/painel',200)]:
        client = http.client.HTTPConnection(address, timeout=8)
        client.request("GET",path,headers={"Host":host})
        reply = client.getresponse()
        data = reply.read().decode()
        assert reply.status == status, (host, path, reply.status)
        if path == '/api/storefront':
            assert json.loads(data)['name'] == name
        if path == '/':
            assert name in data
        client.close()
        print(host,path,status)
for service, path in [('api:8000','/api/seller-intake'), ('web:3000','/')]:
    client = http.client.HTTPConnection(service, timeout=8)
    client.request("GET", path, headers={"Host": "central.localhost"})
    reply = client.getresponse()
    data = reply.read().decode()
    assert reply.status == 200, (service, path, reply.status)
    if path == '/':
        assert "Nome da confecção" in data
    else:
        assert json.loads(data) == {"suffix": "localhost"}
    client.close()
    print("central.localhost",path,reply.status)
PY
for service in api worker migrate web; do
  image=$API_IMAGE
  if [ "$service" = web ]; then image=$WEB_IMAGE; fi
  id=$(smoke ps -aq "$service")
  test "$(docker inspect -f '{{.Image}}' "$id")" = "$(docker image inspect -f '{{.Id}}' "$image")"
  test "$(docker inspect -f '{{.RestartCount}}' "$id")" = 0
  echo "$service $image $(docker inspect -f '{{.Image}}' "$id")"
done
smoke stop web worker api db
smoke logs --no-color api 2>&1 | grep -F 'Application shutdown complete.'
for service in web worker api db; do
  status=$(docker inspect -f '{{.State.ExitCode}}' "$(smoke ps -aq "$service")")
  echo "$service TERM $status"
  case "$service:$status" in *:0|api:143) ;; *) exit 1 ;; esac
done
