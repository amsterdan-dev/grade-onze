#!/bin/sh
# Runs as postgres inside the isolated integration container, on local sockets only.
set -eu
test -n "$POSTGRES_DB"
work="$(mktemp -d)"
data="$work/base"
source_sql() { psql -XqAt -U setup -d grade -v ON_ERROR_STOP=1 -c "$1"; }
restored() { psql -XqAt -p 55432 -h "$work" -U setup -d grade -v ON_ERROR_STOP=1 -c "$1"; }

test "$(source_sql 'SHOW archive_mode')" = on
test "$(source_sql 'SELECT count(*) FROM stores')" = 13
decision="SELECT count(*) FROM moderation_receipts r
    JOIN store_hosts h USING (store_id)
    JOIN moderators m ON m.actor=r.actor
    JOIN stores s ON s.store_id=r.store_id
    WHERE h.host='campo.localhost' AND NOT h.active AND r.host=h.host
        AND r.name=s.name AND r.revision=s.revision AND r.reason='commercial'
        AND h.suspension_reason=r.reason AND m.credential IS NOT NULL"
pending_review="SELECT count(*) FROM moderation_trials t
    JOIN store_hosts h USING (store_id)
    WHERE h.host='campo-sul.localhost' AND h.active AND t.reason='security'
        AND t.challenge IS NOT NULL"
test "$(source_sql "$decision")" = 1
test "$(source_sql "$pending_review")" = 1
panel="SELECT count(*) FROM team_changes c
    JOIN store_hosts h USING(store_id)
    JOIN members m ON m.store_id=c.store_id AND m.actor=c.member_id
    WHERE h.host='centelha.localhost' AND c.operator='grade_app'
        AND c.prior='reader' AND c.result='editor' AND m.active AND m.can_edit"
transfer="SELECT count(*) FROM team_previews p
    JOIN team_key_trials t USING(store_id,token,trial_id)
    WHERE p.desired='owner' AND t.challenge IS NOT NULL"
test "$(source_sql "$panel")" = 1
test "$(source_sql "$transfer")" = 1
trial="SELECT count(*) FROM team_key_trials WHERE challenge IS NOT NULL"
test "$(source_sql "$trial")" = 2
keys="SELECT count(*) FROM team_passkeys k
    JOIN members m USING(store_id,actor)
    JOIN store_hosts h USING(store_id)
    WHERE k.host=h.host"
original_key="$keys AND k.host='nascente.localhost' AND m.email='dona@example.test' AND k.counter=2"
panel_key="$keys AND k.host='centelha.localhost' AND m.email='centelha@example.test' AND k.counter=0"
test "$(source_sql "$original_key")" = 1
test "$(source_sql "$panel_key")" = 1
ownership="SELECT count(*) FROM store_owners o
    JOIN members m USING(store_id,actor)
    JOIN seller_reviews r USING(store_id)
    JOIN store_hosts h USING(store_id)
    WHERE h.host='aurora-norte.localhost' AND h.active AND NOT m.active
      AND NOT m.can_edit AND r.verdict='approved'"
test "$(source_sql "$ownership")" = 1
changes="SELECT count(*) FROM team_changes WHERE operator='grade_review'"
removed="SELECT count(*) FROM team_changes c
    JOIN members m ON m.store_id=c.store_id AND m.actor=c.member_id
    JOIN store_owners o ON o.store_id=c.store_id AND o.actor=c.owner_id
    WHERE c.result='inactive' AND NOT m.active AND NOT m.can_edit"
test "$(source_sql "$removed AND c.operator='grade_app'")" = 1
test "$(source_sql "$removed AND c.operator='grade_review'")" = 1
test "$(source_sql "$changes")" = 7
test "$(source_sql "$removed")" = 2
# One operation was deliberately reused in two shops. The eleven additional
# purchases exceed the ten receipts visible in the buyer's recent history.
purchases="SELECT count(*)=13 AND count(DISTINCT p.id)=13 AND count(DISTINCT p.offer_id)=2
    AND count(DISTINCT p.operation)=12
    AND count(DISTINCT p.operation) FILTER (WHERE p.size IN ('M','G'))=1
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND p.size='M'
        AND p.quantity=2 AND p.unit_cents=14990)=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND p.size='G'
        AND p.quantity=1 AND p.unit_cents=15990)=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND p.size='P'
        AND p.quantity=3 AND p.unit_cents=15990)=11
    AND bool_and(p.sku='ORLA-27' AND p.currency='BRL' AND m.email='lia@example.test' AND b.active)
    FROM demo_purchases p JOIN store_hosts h USING(store_id)
    JOIN members m USING(store_id,actor) JOIN demo_buyers b USING(store_id,actor)"
purchase_rows="SELECT jsonb_agg(p ORDER BY p.store_id,p.id) FROM demo_purchases p"
purchase_access="WITH clients(role_name) AS (
        VALUES ('grade_app'::name),('grade_worker'),('grade_dispatch'),('grade_review')
    )
    SELECT (SELECT count(DISTINCT c.oid)=3 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity
        AND NOT has_table_privilege(role_name,c.oid,
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
        FROM clients CROSS JOIN pg_class c WHERE c.oid IN
        ('demo_offers'::regclass,'demo_buyers'::regclass,'demo_purchases'::regclass))
    AND (SELECT count(DISTINCT p.oid)=4 AND bool_and(has_function_privilege(role_name,p.oid,'EXECUTE')
        = (role_name='grade_app'))
        FROM clients CROSS JOIN pg_proc p WHERE p.pronamespace='public'::regnamespace
        AND p.proname IN ('demo_offer','authorize_demo_buyer','demo_receipts','save_demo_purchase'))"
test "$(source_sql "$purchases")" = t || { echo "Compras de teste inesperadas" >&2; exit 1; }
test "$(source_sql "$purchase_access")" = t || { echo "Acesso indevido às compras" >&2; exit 1; }
expected_purchases="$(source_sql "$purchase_rows")"
pg_basebackup -U setup -D "$data" -X stream -c fast
pg_verifybackup "$data"

# This transaction isn't in the base. Reaching it requires WAL from the archive.
source_sql "UPDATE stores SET name='Litoral', revision=revision+1
            WHERE store_id=(SELECT store_id FROM store_hosts WHERE host='aurora.localhost')"
snapshot="SELECT string_agg(store_id::text || name || revision::text, ',' ORDER BY store_id)
          FROM stores"
expected="$(source_sql "$snapshot")"
receipts="$(source_sql 'SELECT count(*) FROM rename_receipts')"
test "$receipts" -ge 3
source_sql "SELECT pg_create_restore_point('grade_recovery')" >/dev/null
source_sql "UPDATE stores SET name='Depois do ponto',revision=revision+1"
segment="$(source_sql 'SELECT pg_walfile_name(pg_switch_wal())')"
attempt=0
until test -f "$PGDATA/pg_wal/archive_status/$segment.done"; do
  attempt=$((attempt+1))
  test "$attempt" -lt 45 || { echo "WAL não arquivado a tempo" >&2; exit 1; }
  sleep 1
done

start="$(date +%s)"
cat >> "$data/postgresql.auto.conf" <<EOF
listen_addresses = ''
unix_socket_directories = '$work'
port = 55432
archive_mode = off
restore_command = 'cp /tmp/archive/%f %p'
recovery_target_name = 'grade_recovery'
recovery_target_action = 'promote'
EOF
touch "$data/recovery.signal"
pg_ctl -w -t 50 -D "$data" -l "$work/recovery.log" start
trap 'pg_ctl -w -D "$data" -m fast stop' EXIT
# A hot standby can accept connections before it has reached the recovery target.
attempt=0
while [ "$(restored 'SELECT pg_is_in_recovery()')" = t ]; do
  attempt=$((attempt+1))
  test "$attempt" -lt 50 || { echo "O auxiliar ainda está em recuperação" >&2; exit 1; }
  sleep 1
done
test "$(restored 'SELECT pg_is_in_recovery()')" = f
test "$(restored "$ownership")" = 1
test "$(restored "$changes")" = 7
test "$(restored "$removed AND c.operator='grade_app'")" = 1
test "$(restored "$removed AND c.operator='grade_review'")" = 1
test "$(restored "$removed")" = 2
echo "Sete decisões do simulador recuperadas. As duas remoções continuam efetivas."
echo "Vínculo da titular recuperado sem acesso."
test "$(restored "$snapshot")" = "$expected" || { echo "Lojas divergentes" >&2; exit 1; }
test "$(restored 'SELECT count(*) FROM rename_receipts')" = "$receipts" || {
  echo "Quantidade de recibos divergente" >&2
  exit 1
}
test "$(restored "SELECT count(*) FROM stores WHERE name='Litoral'")" = 1
test "$(restored "SELECT count(*) FROM stores WHERE name='Depois do ponto'")" = 0
pending_codes="SELECT count(*) FROM seller_codes WHERE proof IS NOT NULL"
test "$(restored "$pending_codes")" -gt 0
pending_invites="SELECT count(*) FROM owner_invites WHERE proof IS NOT NULL"
test "$(restored "$pending_invites")" = 1
pending_team="SELECT count(*) FROM team_invites WHERE proof IS NOT NULL"
accepted_team="SELECT count(*) FROM team_invites i JOIN members m
    ON m.store_id=i.store_id AND m.actor=i.member_id
    WHERE i.reason='accepted' AND i.proof IS NULL AND m.active AND NOT m.can_edit"
test "$(restored "$pending_team")" = 1
test "$(restored "$accepted_team")" = 2
test "$(restored "$trial")" = 2
test "$(restored "$transfer")" = 1
pending_recovery="SELECT count(*) FROM password_recoveries WHERE proof IS NOT NULL"
test "$(restored "$pending_recovery")" = 1
test "$(restored "$decision")" = 1
test "$(restored "$pending_review")" = 1
restored "BEGIN;
    DELETE FROM moderation_sessions;
    UPDATE password_recoveries SET proof=NULL,closed_at=clock_timestamp(),reason='restored'
        WHERE proof IS NOT NULL;
    UPDATE team_invites SET proof=NULL,closed_at=clock_timestamp(),closed_by=session_user,
        reason='restored' WHERE proof IS NOT NULL;
    DELETE FROM sessions;
    UPDATE seller_codes SET proof=NULL WHERE proof IS NOT NULL;
    UPDATE owner_invites SET proof=NULL,closed_at=clock_timestamp(),closed_by=session_user,
        reason='restored' WHERE proof IS NOT NULL;
    COMMIT"
test "$(restored 'SELECT count(*) FROM moderation_sessions')" = 0
test "$(restored 'SELECT count(*) FROM moderation_trials')" = 0
test "$(restored "$decision")" = 1
test "$(restored "SELECT count(*) FROM store_hosts WHERE host='campo-sul.localhost' AND active")" = 1
echo "Suspensão e recibo preservados. Sessões e confirmações da central invalidadas."
test "$(restored "$pending_recovery")" = 0
test "$(restored "SELECT count(*) FROM password_recoveries WHERE reason='consumed'")" = 1
test "$(restored "SELECT count(*) FROM password_recoveries WHERE reason='restored'")" = 1
echo "Recuperação de acesso pendente invalidada. Consumo preservado."
test "$(restored "$pending_team")" = 0
test "$(restored "$accepted_team")" = 2
test "$(restored "SELECT count(*) FROM team_invites WHERE reason='restored'")" = 1
echo "Convite de equipe pendente invalidado. Vínculo aceito preservado para leitura."
test "$(restored "$pending_invites")" = 0
test "$(restored "SELECT count(*) FROM owner_invites WHERE reason='accepted' AND proof IS NULL")" = 5
test "$(restored "SELECT count(*) FROM owner_invites WHERE reason='restored'")" = 1
echo "Convite restaurado invalidado antes da reabertura."
test "$(restored "$pending_codes")" = 0
echo "Códigos restaurados invalidados antes da reabertura."
test "$(restored 'SELECT count(*) FROM sessions')" = 0
test "$(restored "$purchases")" = t || { echo "Compras recuperadas inválidas" >&2; exit 1; }
test "$(restored "$purchase_access")" = t || { echo "Permissões de compra inválidas" >&2; exit 1; }
test "$(restored "$purchase_rows")" = "$expected_purchases" || {
  echo "Compras divergentes após a recuperação" >&2
  exit 1
}
echo "Treze compras fictícias recuperadas. As duas lojas preservaram preços e referências."
test "$(restored 'SELECT count(*) FROM team_key_trials')" = 0
test "$(restored "$original_key")" = 1
test "$(restored "$panel_key")" = 1
test "$(restored "$panel")" = 1
test "$(restored 'SELECT count(*) FROM team_previews')" = 0
echo "Decisão do painel preservada e transferência pendente descartada."
echo "Desafio invalidado com a sessão e contador da chave preservado."
echo "Recuperação conferida em $(($(date +%s)-start)) s. Base, WAL, 13 lojas e $receipts recibos. Sessões revogadas."
