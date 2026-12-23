# Apenas no ensaio PITR. A Maré já tem uma devolução sem resposta no ponto recuperável.
# O aviso de timeout identifica o movimento, mas não confirma o seu desfecho.
finance_target="SELECT o.store_id,o.order_id,t.id AS attempt,a.id AS claim,
        t.state AS status,b.state AS queue,e.account,e.event_id AS timeout_id,
        jsonb_build_object('environment',e.environment,'provider',e.provider,
            'account',e.account,'store',o.store_id,'order',o.order_id,'claim',a.id,
            'attempt',t.id,'movement',e.movement_id,'currency',o.currency,'amount',a.amount,
            'action','refund') AS request
    FROM payment_orders o JOIN store_hosts h USING(store_id)
    JOIN payment_adjustments a USING(store_id,order_id)
    JOIN payment_attempts t ON (t.store_id,t.order_id,t.adjustment_id)=(o.store_id,o.order_id,a.id)
    JOIN payment_outbox b ON (b.store_id,b.order_id,b.attempt_id)=(o.store_id,o.order_id,t.id)
    JOIN payment_events e ON (e.store_id,e.order_id,e.attempt_id)=(o.store_id,o.order_id,t.id)
    WHERE h.host='mare.localhost' AND o.total_cents=10000 AND o.currency='BRL'
      AND a.amount=3000 AND a.reason='discount' AND e.action='refund_timeout'
      AND e.environment='sandbox' AND e.provider='grade' AND e.amount=a.amount"

# Conferir obrigação, tentativa, caixa de saída, avisos e lançamento separadamente.
# O segundo argumento é o número de avisos distintos da confirmação.
finance_check() (
    set -eu
    test "$("$1" "WITH item AS ($finance_target)
        SELECT request=pg_read_file('$work/finance-request')::jsonb
          AND (SELECT count(*)=1 FROM payment_attempts t
               WHERE (t.store_id,t.order_id,t.adjustment_id)=(i.store_id,i.order_id,i.claim))
          AND (SELECT count(*)=$2 FROM payment_events e
               WHERE (e.store_id,e.order_id,e.attempt_id)=(i.store_id,i.order_id,i.attempt)
                 AND e.action='refund' AND e.amount=3000
                 AND e.movement_id=(request->>'movement')::uuid)
          AND (SELECT count(*)=1+$2 FROM payment_events e
               WHERE (e.store_id,e.order_id,e.attempt_id)=(i.store_id,i.order_id,i.attempt))
          AND CASE WHEN $2=0 THEN status='uncertain' AND queue='uncertain'
              AND NOT EXISTS (SELECT FROM payment_movements m
                   WHERE (m.store_id,m.order_id,m.attempt_id)=(i.store_id,i.order_id,i.attempt))
              ELSE status='refunded' AND queue='closed'
              AND (SELECT count(*)=1 AND bool_and(m.action='refund' AND m.amount=3000
                        AND m.movement_id=(request->>'movement')::uuid)
                   FROM payment_movements m
                   WHERE (m.store_id,m.order_id,m.attempt_id)=(i.store_id,i.order_id,i.attempt))
              END
        FROM item i")" = t
)

finance_before() (
    set -eu
    umask 077
    source_sql "SELECT request FROM ($finance_target) q" > "$work/finance-request"
    test "$(wc -l < "$work/finance-request")" -eq 1
    finance_check source_sql 0
    echo 'Financeiro · Maré. Venda de R$ 100,00 e abatimento de R$ 30,00 sem resposta.'
)

# A origem dos dados é um arquivo descartável do simulador, separado do PGDATA e do WAL.
# O operador confere o escopo. Somente grade_worker consome o aviso pela porta existente.
finance_notice() (
    set -eu
    "$1" "BEGIN;
        DO \$\$
        DECLARE
            notice jsonb := pg_read_file('$work/finance-$2',0,8192,true)::jsonb;
            item record;
            event uuid := (notice->>'event')::uuid;
        BEGIN
            SELECT * INTO STRICT item FROM ($finance_target FOR NO KEY UPDATE OF o) q;
            IF event IS NULL OR notice-'event' IS DISTINCT FROM
                item.request || jsonb_build_object('result','confirmed') THEN RETURN; END IF;
            -- Mesmo identificador recebido com outro conteúdo não é uma repetição válida.
            IF EXISTS (SELECT FROM payment_events e
                WHERE e.account=item.account AND e.event_id=event AND
                (e.order_id,e.attempt_id,e.movement_id,e.action,e.amount) IS DISTINCT FROM
                (item.order_id,item.attempt,(notice->>'movement')::uuid,'refund'::text,3000::bigint))
                THEN RETURN; END IF;
            PERFORM set_config('app.store_id',item.store_id::text,true);
            PERFORM set_config('rehearsal.notice',notice::text,true);
        END \$\$;
        SET LOCAL ROLE grade_worker;
        SELECT CASE WHEN n IS NULL THEN 'held'
              WHEN payment_simulate((n->>'store')::uuid,(n->>'order')::uuid,'refund',
                    (n->>'event')::uuid,(n->>'claim')::uuid,(n->>'attempt')::uuid,
                    (n->>'movement')::uuid,(n->>'amount')::bigint) THEN 'recorded'
              ELSE 'held' END
        FROM (SELECT current_setting('rehearsal.notice',true)::jsonb AS n) q;
        COMMIT"
)

finance_loss() (
    set -eu
    umask 077
    # O provedor confirma depois do ponto. O recibo existe antes da baixa na origem.
    source_sql "SELECT pg_read_file('$work/finance-request')::jsonb ||
        jsonb_build_object('event',gen_random_uuid(),'result','confirmed')" > "$work/finance-confirmed"
    test "$(finance_notice source_sql confirmed)" = recorded
    finance_check source_sql 1
    echo 'Financeiro · Devolução confirmada na janela perdida. Recibo preservado fora da cópia.'
)

finance_recover() (
    set -eu
    umask 077
    finance_check restored 0
    receipt="pg_read_file('$work/finance-confirmed')::jsonb"
    restored "SELECT $receipt || jsonb_build_object('amount',3001)" > "$work/finance-divergent"
    restored "SELECT $receipt || jsonb_build_object('event',timeout_id)
        FROM ($finance_target) q" > "$work/finance-collision"
    for probe in missing divergent collision; do
        test "$(finance_notice restored "$probe")" = held
        finance_check restored 0
    done
    echo 'Financeiro · Sem recibo, com diferença de um centavo ou colisão de aviso, estorno retido.'
    test "$(finance_notice restored confirmed)" = recorded
    finance_check restored 1
    test "$(finance_notice restored confirmed)" = recorded
    finance_check restored 1
    restored "SELECT $receipt || jsonb_build_object('event',gen_random_uuid())" > "$work/finance-repeat"
    test "$(finance_notice restored repeat)" = recorded
    finance_check restored 2

    # Somar somente depois de conferir cada movimento nas duas fontes, com o corte UTC.
    test "$(restored "BEGIN;
        DO \$\$ BEGIN PERFORM set_config('rehearsal.notice',($receipt)::text,true);
            PERFORM set_config('app.store_id',($receipt)->>'store',true); END \$\$;
        SET LOCAL ROLE grade_worker;
        WITH entries AS (
            SELECT source,reference,kind,cents
            FROM payment_reconciliation(current_setting('app.store_id')::uuid,
                    (statement_timestamp() AT TIME ZONE 'UTC')::date)
            WHERE receipt=(current_setting('rehearsal.notice')::jsonb->>'order')::uuid
        ), paired AS (
            SELECT reference,kind,cents FROM entries GROUP BY reference,kind,cents
            HAVING count(DISTINCT source)=2
        )
        SELECT (SELECT count(*) FROM entries)=4 AND count(*)=2
          AND count(*) FILTER (WHERE kind='capture' AND cents=10000)=1
          AND count(*) FILTER (WHERE kind='refund' AND cents=3000
            AND reference=(current_setting('rehearsal.notice')::jsonb->>'movement')::uuid)=1
        FROM paired;
        COMMIT")" = t
    echo 'Financeiro · Pagamento de R$ 100,00 e estorno único de R$ 30,00 conciliados. Saldo de R$ 70,00 antes da comissão.'
)
