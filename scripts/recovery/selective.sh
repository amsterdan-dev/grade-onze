#!/bin/sh
# Fault injection and repair are only defined on the temporary cluster of restore-test.
set -eu
work=/tmp/grade-restore
test -s "$work/latest"
test -s "$work/base/PG_VERSION"
umask 077
current() { psql -XqAt -v ON_ERROR_STOP=1 -U setup -d grade -c "$1"; }
test "$(current 'SELECT count(*) FROM rehearsal_log.marker')" = 1
shop=00000000-0000-0000-0000-000000000001
other=00000000-0000-0000-0000-000000000002
audit="SELECT encode(sha256(convert_to(jsonb_agg(p ORDER BY store_id,campaign_id,revision)::text,
    'UTF8')),'hex') FROM campaign_proposals p"
related="SELECT encode(sha256(convert_to(jsonb_build_array(
    (SELECT jsonb_agg(r ORDER BY store_id,id) FROM campaigns r),
    (SELECT jsonb_agg(r ORDER BY store_id,seq) FROM artwork_records r),
    (SELECT jsonb_agg(r ORDER BY store_id,campaign_id,id) FROM campaign_members r),
    (SELECT jsonb_agg(r ORDER BY store_id,id) FROM direct_orders r),
    (SELECT jsonb_agg(r ORDER BY store_id,order_id) FROM team_orders r),
    (SELECT jsonb_agg(r ORDER BY store_id,actor) FROM members r),
    (SELECT jsonb_agg(r ORDER BY store_id,order_id,line_id) FROM stock_allocations r),
    (SELECT jsonb_agg(r ORDER BY store_id,order_id) FROM payment_orders r),
    (SELECT jsonb_agg(r ORDER BY store_id,movement_id) FROM payment_movements r),
    (SELECT jsonb_agg(r ORDER BY store_id,order_id,attempt_id) FROM payment_outbox r),
    (SELECT jsonb_agg(r ORDER BY store_id,id) FROM platform_tasks r),
    (SELECT jsonb_agg(r ORDER BY store_id,order_id,sequence_no) FROM settlement_events r)
    )::text,'UTF8')),'hex')"
if [ "$1" = gap ]; then
    test "$(current "SELECT count(*) FROM direct_orders WHERE store_id='$other'")" = 0
    pg_ctl -w -t 45 -D "$work/base" -l "$work/aux.log" start
    trap 'pg_ctl -w -D "$work/base" -m fast stop' EXIT
    # The auxiliary database is never installed on top of a selling store.
    psql -XqAt -p 55432 -h "$work" -U setup -d grade -v ON_ERROR_STOP=1 -c "
        SET default_transaction_read_only=on;
        COPY (SELECT p.* FROM campaign_proposals p
          JOIN campaigns c ON (c.store_id,c.id)=(p.store_id,p.campaign_id)
          WHERE p.store_id='$shop' AND EXISTS (
            SELECT FROM artwork_records a WHERE (a.store_id,a.campaign_id)=(p.store_id,p.campaign_id))
          ORDER BY p.campaign_id,p.revision LIMIT 1) TO STDOUT WITH CSV" >"$work/proposal.csv"
    test -s "$work/proposal.csv"
    current "$audit" > "$work/expected-proposals"
    current "BEGIN;
        CREATE TABLE rehearsal_log.candidate (LIKE campaign_proposals INCLUDING ALL);
        COPY rehearsal_log.candidate FROM '$work/proposal.csv' WITH CSV;
        CREATE TABLE rehearsal_log.ticket AS SELECT p.store_id,p.campaign_id,p.revision,
            c.revision AS latest,sha256(convert_to(to_jsonb(p)::text,'UTF8')) AS original
        FROM campaign_proposals p JOIN rehearsal_log.candidate b USING(store_id,campaign_id,revision)
        JOIN campaigns c ON (c.store_id,c.id)=(p.store_id,p.campaign_id)
        WHERE p.store_id='$shop' AND to_jsonb(p)=to_jsonb(b);
        CREATE TABLE rehearsal_log.repaired (
            store_id uuid, campaign_id uuid, revision bigint, original bytea,
            operator text NOT NULL, at timestamptz DEFAULT clock_timestamp(),
            PRIMARY KEY(store_id,campaign_id,revision));
        DELETE FROM campaign_proposals p USING rehearsal_log.ticket t
        WHERE (p.store_id,p.campaign_id,p.revision)=(t.store_id,t.campaign_id,t.revision);
        COMMIT"
    test "$(current 'SELECT count(*) FROM rehearsal_log.ticket')" = 1
    test "$(current "$audit")" != "$(cat "$work/expected-proposals")"
    echo "Aurora · uma revisão de campanha ausente. A venda da Maré continua habilitada."
    exit 0
fi
test "$1" = repair
# The purchase arrived after the fault. Do not overwrite or replay it.
test "$(current "SELECT count(*) FROM direct_orders o JOIN payment_movements m
    ON (o.store_id,o.id)=(m.store_id,m.order_id)
    JOIN payment_orders p USING (order_id)
    WHERE o.store_id='$other' AND p.store_id=o.store_id AND m.action='capture'
    AND p.total_cents=m.amount")" = 1
before=$(current "$related")
test -n "$before"
current "$(cat <<'SQL'
CREATE FUNCTION rehearsal_log.repair() RETURNS void LANGUAGE plpgsql AS $$
DECLARE t rehearsal_log.ticket%ROWTYPE;
BEGIN
    SELECT * INTO STRICT t FROM rehearsal_log.ticket FOR UPDATE;
    PERFORM FROM campaigns c JOIN members m ON c.store_id=m.store_id
        JOIN rehearsal_log.candidate p ON (p.store_id,p.campaign_id,p.publisher)
            =(c.store_id,c.id,m.actor)
        WHERE (p.store_id,p.campaign_id,p.revision)=(t.store_id,t.campaign_id,t.revision)
          AND c.revision=t.latest AND c.revision>=p.revision
          AND sha256(convert_to(to_jsonb(p)::text,'UTF8'))=t.original FOR SHARE OF c,m,p;
    IF NOT FOUND THEN RAISE check_violation; END IF;
    IF EXISTS (SELECT FROM rehearsal_log.repaired) THEN
        IF NOT EXISTS (SELECT FROM campaign_proposals p
            WHERE (p.store_id,p.campaign_id,p.revision)=(t.store_id,t.campaign_id,t.revision)
              AND sha256(convert_to(to_jsonb(p)::text,'UTF8'))=t.original)
            THEN RAISE check_violation; END IF;
        RETURN;
    END IF;
    INSERT INTO campaign_proposals SELECT * FROM rehearsal_log.candidate p
        WHERE (p.store_id,p.campaign_id,p.revision)=(t.store_id,t.campaign_id,t.revision);
    INSERT INTO rehearsal_log.repaired(store_id,campaign_id,revision,original,operator)
        VALUES(t.store_id,t.campaign_id,t.revision,t.original,session_user);
END $$;
DO $$
BEGIN
    BEGIN
        UPDATE rehearsal_log.candidate SET rules='{}';
        PERFORM rehearsal_log.repair();
        RAISE EXCEPTION 'Altered approval accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;
SELECT rehearsal_log.repair();
SELECT rehearsal_log.repair();
SQL
)" >/dev/null
test "$(current 'SELECT count(*) FROM rehearsal_log.repaired')" = 1
test "$(current "$audit")" = "$(cat "$work/expected-proposals")"
test "$(current "$related")" = "$before"
echo "Recuperação seletiva · proposta exata recuperada uma vez. Venda posterior, acessos, filas, artes e saldos preservados."
