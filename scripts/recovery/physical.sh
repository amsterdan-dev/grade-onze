#!/bin/sh
# D8. Sourced by restore.sh as postgres in the isolated PITR lab.
# No access tokens, private artwork, names or payment details go on the slips.
physical_before() (
    source_sql "$(cat <<'SQL'
CREATE SCHEMA d8;
REVOKE ALL ON SCHEMA d8 FROM PUBLIC;
CREATE TABLE d8.finish(expected jsonb NOT NULL);
COPY d8.finish FROM '/tmp/rehearsal-finish' WITH CSV;
CREATE VIEW d8.queue AS
SELECT f.store_id, f.campaign_id, f.id AS lot, f.revision, f.grid_revision,
       r.actor, t.order_id, l.id AS line, (p->>'id')::uuid AS piece,
       p->>'component' AS component, p->>'size' AS size, p->>'origin' AS origin,
       p->>'proof_id' AS artwork, p->>'art_revision' AS art_revision,
       p->>'state' AS bench, u.state AS dispatch, u.revision AS dispatch_revision,
       b.materials, b.units, (SELECT count(*) FROM capacity_history h
           WHERE (h.store_id,h.campaign_id)=(f.store_id,f.campaign_id)) AS reservations
FROM factory_orders f
JOIN capacity_reservations b USING(store_id,campaign_id,grid_revision)
JOIN campaigns c ON (c.store_id,c.id,c.grid_revision)=(f.store_id,f.campaign_id,f.grid_revision)
JOIN factory_events r ON (r.store_id,r.campaign_id,r.revision)=(f.store_id,f.campaign_id,f.revision)
    AND r.action='release'
JOIN store_hosts s ON s.store_id=f.store_id AND s.host='aurora.localhost' AND s.active
CROSS JOIN LATERAL jsonb_array_elements(f.pieces) p
JOIN team_lines l ON l.store_id=f.store_id AND l.id=(p->>'line')::uuid
JOIN team_orders t ON (t.store_id,t.order_id,t.campaign_id)=(f.store_id,l.order_id,f.campaign_id)
LEFT JOIN fulfillment_units u ON (u.store_id,u.id)=(f.store_id,(p->>'id')::uuid)
WHERE b.starts_at='2090-06-26 08:00:00-03'::timestamptz
    AND t.paid_at IS NOT NULL AND f.state='authorized' AND c.phase='released'
    AND NOT EXISTS(SELECT FROM team_cancellations x
        WHERE (x.store_id,x.order_id,x.line_id)=(t.store_id,t.order_id,l.id))
    AND (u.id IS NULL OR (u.kind='campaign' AND u.ref=f.campaign_id
        AND (u.order_id,u.line_id)=(l.order_id,l.id)
        AND u.item->>'factory_id'=f.id::text AND u.item->>'factory_revision'=f.revision::text));

CREATE TABLE d8.plan AS
SELECT piece, CASE WHEN bench='pending' THEN 'cut' ELSE 'send' END AS task, to_jsonb(q) AS label
FROM d8.queue q
WHERE (bench='pending' AND dispatch IS NULL OR bench='finished' AND dispatch='checked')
    AND actor IS NOT NULL AND artwork IS NOT NULL AND art_revision IS NOT NULL
    AND units=2 AND materials='{"blue":1,"white":1}' AND reservations=1;
ALTER TABLE d8.plan ADD PRIMARY KEY(piece), ADD UNIQUE(task);
DO $$
BEGIN
    IF (SELECT count(*) FROM d8.finish)<>1 OR (SELECT count(*) FROM d8.plan)<>2
       OR (SELECT count(DISTINCT lot) FROM d8.queue)<>1
       OR (SELECT count(*) FROM d8.queue)<>2 THEN
        RAISE EXCEPTION 'D8: conferir as duas etiquetas antes da cópia';
    END IF;
END $$;

-- Record facts already observed offline. This routine never issues an authorization,
-- consumes material, invokes a carrier or creates a replacement.
CREATE FUNCTION d8.record(slip jsonb) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    q d8.queue%ROWTYPE;
    op uuid := (slip->>'operation')::uuid;
    stamp timestamptz := (slip->>'at')::timestamptz;
    ids jsonb;
    shipping uuid := (slip->>'shipment')::uuid;
    external_ref text := slip->>'proof';
    movement jsonb;
BEGIN
    SELECT * INTO STRICT q FROM d8.queue WHERE piece=(slip#>>'{label,piece}')::uuid;
    IF to_jsonb(q) IS DISTINCT FROM slip->'label' OR op IS NULL OR stamp IS NULL
       OR slip->>'clock' IS DISTINCT FROM '10:08' THEN RAISE check_violation; END IF;
    ids:=jsonb_build_array(q.piece);
    IF q.bench='pending' AND slip->>'task'='cut' AND slip->>'result'='cut_on_bench' THEN
        UPDATE factory_orders f SET pieces=(
            SELECT jsonb_agg(CASE WHEN p->>'id'=q.piece::text
                THEN p||'{"state":"started"}'::jsonb ELSE p END ORDER BY n)
            FROM jsonb_array_elements(f.pieces) WITH ORDINALITY AS parts(p,n))
        WHERE (f.store_id,f.id,f.revision)=(q.store_id,q.lot,q.revision);
        IF NOT FOUND THEN RAISE check_violation; END IF;
        INSERT INTO campaign_commands(store_id,actor,operation,campaign_id,action,digest,happened_at)
        VALUES(q.store_id,q.actor,op,q.campaign_id,'factory_start','offline/'||op,stamp);
        INSERT INTO factory_events(store_id,campaign_id,actor,operation,happened_at,
                                   revision,action,pieces,reason,cents,receipt)
        VALUES(q.store_id,q.campaign_id,q.actor,op,stamp,q.revision,'start',ids,
               'Corte físico conferido',0,jsonb_build_object('action','start','order_id',q.lot,
               'revision',q.revision,'authorized',false,'replay',false,'pieces',ids));
    ELSIF q.dispatch='checked' AND slip->>'task'='send' AND slip->>'result'='carrier_accepted'
       AND shipping IS NOT NULL AND external_ref ~ '^D8-[A-F0-9]{32}$' THEN
        movement:=jsonb_build_object('action','ship','revision',q.dispatch_revision+1,
            'pieces',ids,'shipment',shipping,'proof',external_ref,'replay',false);
        INSERT INTO fulfillment_events(store_id,kind,ref,revision,actor,operation,
                                       digest,receipt,proof,happened_at)
        VALUES(q.store_id,'campaign',q.campaign_id,q.dispatch_revision+1,q.actor,op,
               'offline/'||op,movement,external_ref,stamp);
        UPDATE fulfillment_units SET state='transit',revision=revision+1,
            item=item||jsonb_build_object('state','transit','shipment',shipping)
        WHERE (store_id,id,revision,state)=(q.store_id,q.piece,q.dispatch_revision,'checked');
        IF NOT FOUND THEN RAISE check_violation; END IF;
    ELSE RAISE check_violation;
    END IF;
END $$;
-- Compare the visible queue, material history, original operation keys, actor,
-- timestamps and the shipment against the pre-loss observations. Compare the single
-- independent finish separately, including the exact resulting lot and command.
CREATE FUNCTION d8.checkpoint() RETURNS text LANGUAGE sql STABLE AS $$
    SELECT encode(sha256(convert_to(jsonb_agg(jsonb_build_object(
        'work',CASE WHEN p.task='cut' AND q.bench='finished'
            THEN to_jsonb(q)||'{"bench":"started"}'::jsonb ELSE to_jsonb(q) END,
        'bench',(SELECT jsonb_agg(to_jsonb(f)-'seq' ORDER BY f.seq) FROM factory_events f
            WHERE (f.store_id,f.campaign_id)=(q.store_id,q.campaign_id)
                AND NOT (f.action='finish' AND f.operation=(expected->>'key')::uuid)
                AND f.pieces ? q.piece::text),
        'carrier',(SELECT jsonb_agg(to_jsonb(e) ORDER BY e.revision) FROM fulfillment_events e
            WHERE (e.store_id,e.ref)=(q.store_id,q.campaign_id)
                AND e.receipt->'pieces' ? q.piece::text),
        'shipment',(SELECT u.item->'shipment' FROM fulfillment_units u
            WHERE (u.store_id,u.id)=(q.store_id,q.piece))
        ) ORDER BY q.piece)::text,'UTF8')),'hex') FROM d8.queue q
        JOIN d8.plan p USING(piece) CROSS JOIN d8.finish
$$;
SQL
)"
)

physical_loss() (
    # Two independent sources in the lab. Files stay outside PGDATA and the base backup.
    # Only fixed paths generated by restore.sh are used for COPY.
    source_sql "
        CREATE TEMP TABLE slips AS
        SELECT task, jsonb_build_object('task',task,'label',label,'clock','10:08',
               'operation',gen_random_uuid(),'at',clock_timestamp()) ||
            CASE WHEN task='cut' THEN jsonb_build_object('result','cut_on_bench')
            ELSE jsonb_build_object('result','carrier_accepted','shipment',gen_random_uuid(),
                'proof','D8-'||upper(replace(gen_random_uuid()::text,'-',''))) END AS note
        FROM d8.plan;
        COPY (SELECT note FROM slips WHERE task='cut') TO '$work/d8-bench.csv' WITH CSV;
        COPY (SELECT note FROM slips WHERE task='send') TO '$work/d8-carrier.csv' WITH CSV;
        SELECT d8.record(note) FROM slips;
    " >/dev/null
    test "$(source_sql "SELECT count(*)=2 AND count(*) FILTER (WHERE bench='started')=1
        AND count(*) FILTER (WHERE bench='finished' AND dispatch='transit')=1 FROM d8.queue")" = t
    source_sql 'SELECT d8.checkpoint()' > "$work/d8-expected"
    test -s "$work/d8-expected"
    (cd "$work" && sha256sum d8-bench.csv > d8-bench.sha &&
        sha256sum d8-carrier.csv > d8-carrier.sha &&
        mv d8-carrier.csv d8-carrier.withheld)
)

physical_recover() (
    started_d8="$(date +%s)"
    restored "$(cat <<'SQL'
CREATE TABLE d8.decisions(
    piece uuid REFERENCES d8.plan, decision text CHECK(decision IN ('held','released')),
    responsible uuid NOT NULL, reason text NOT NULL, evidence jsonb,
    operator name DEFAULT session_user NOT NULL, decided_at timestamptz DEFAULT clock_timestamp(),
    PRIMARY KEY(piece,decision), CHECK((decision='held')=(evidence IS NULL))
);
INSERT INTO d8.decisions(piece,decision,responsible,reason)
SELECT piece,'held',(label->>'actor')::uuid,
    CASE task WHEN 'cut' THEN 'Conferir o corte e a etiqueta da bancada'
              ELSE 'Falta comprovar o despacho à transportadora' END
FROM d8.plan;

-- A stale station must fail at the write boundary even if its screen still says
-- pending/checked. Other units and later work on confirmed pieces remain independent.
CREATE FUNCTION d8.guard() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $$
DECLARE
    ids jsonb;
    verb text;
    op uuid;
BEGIN
    IF TG_TABLE_NAME='factory_events' THEN
        ids:=NEW.pieces; verb:=NEW.action; op:=NEW.operation;
    ELSE
        ids:=NEW.receipt->'pieces'; verb:=NEW.receipt->>'action'; op:=NEW.operation;
    END IF;
    IF EXISTS (SELECT FROM d8.plan p LEFT JOIN d8.decisions a
        ON a.piece=p.piece AND a.decision='released'
        WHERE p.label->>'store_id'=NEW.store_id::text AND ids ? p.piece::text
          AND (a.piece IS NULL OR (
              ((p.task='cut' AND verb='start') OR (p.task='send' AND verb IN ('ship','pickup')))
              AND (NEW.actor,op) IS DISTINCT FROM
                  (a.responsible,(a.evidence->>'operation')::uuid))))
    THEN RAISE EXCEPTION 'D8: ação física retida ou já registrada' USING ERRCODE='P8001'; END IF;
    RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION d8.guard() FROM PUBLIC;
CREATE TRIGGER d8_on_bench BEFORE INSERT ON factory_events FOR EACH ROW EXECUTE FUNCTION d8.guard();
CREATE TRIGGER d8_on_carrier BEFORE INSERT ON fulfillment_events FOR EACH ROW EXECUTE FUNCTION d8.guard();

CREATE TABLE d8.slips(note jsonb NOT NULL);
CREATE FUNCTION d8.reconcile(slip jsonb) RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    p d8.plan%ROWTYPE;
    prior jsonb;
BEGIN
    SELECT * INTO STRICT p FROM d8.plan WHERE task=slip->>'task' FOR UPDATE;
    SELECT evidence INTO prior FROM d8.decisions WHERE piece=p.piece AND decision='released';
    IF FOUND THEN
        IF prior IS DISTINCT FROM slip THEN RAISE check_violation; END IF;
        RETURN;
    END IF;
    IF p.label IS DISTINCT FROM slip->'label' OR NOT EXISTS (
        SELECT FROM members m JOIN catalog_publishers c USING(store_id,actor)
        WHERE m.store_id=(p.label->>'store_id')::uuid AND m.actor=(p.label->>'actor')::uuid
        AND m.active AND m.can_edit)
    THEN RAISE check_violation; END IF;
    INSERT INTO d8.decisions(piece,decision,responsible,reason,evidence)
    VALUES(p.piece,'released',(p.label->>'actor')::uuid,
        CASE p.task WHEN 'cut' THEN 'Corte confirmado, prosseguir apenas com acabamento'
                    ELSE 'Despacho confirmado, acompanhar a mesma remessa' END,slip);
    PERFORM d8.record(slip);
END $$;

-- Use a new operation and a new proof. Refusal must come from the physical guard,
-- not a unique key, a foreign key or the client-side selection.
CREATE FUNCTION d8.probe() RETURNS void LANGUAGE plpgsql AS $$
DECLARE
    q d8.queue%ROWTYPE;
BEGIN
    SELECT target.* INTO STRICT q FROM d8.queue target JOIN d8.plan USING(piece) WHERE task='cut';
    BEGIN
        INSERT INTO factory_events(store_id,campaign_id,actor,operation,revision,
                                    action,pieces,reason,cents,receipt)
        VALUES(q.store_id,q.campaign_id,q.actor,gen_random_uuid(),q.revision,
               'start',jsonb_build_array(q.piece),'Teste',0,'{}');
        RAISE EXCEPTION 'D8: repetição indevida de corte';
    EXCEPTION WHEN SQLSTATE 'P8001' THEN NULL;
    END;
    SELECT target.* INTO STRICT q FROM d8.queue target JOIN d8.plan USING(piece) WHERE task='send';
    BEGIN
        INSERT INTO fulfillment_events(store_id,kind,ref,revision,actor,operation,digest,receipt,proof)
        VALUES(q.store_id,'campaign',q.campaign_id,q.dispatch_revision+1,q.actor,
            gen_random_uuid(),'teste',jsonb_build_object('action','ship',
            'pieces',jsonb_build_array(q.piece)),'D8-REPETICAO');
        RAISE EXCEPTION 'D8: repetição indevida de despacho';
    EXCEPTION WHEN SQLSTATE 'P8001' THEN NULL;
    END;
END $$;
DO $$
BEGIN
    IF (SELECT count(*) FROM d8.plan p JOIN d8.queue q USING(piece) WHERE to_jsonb(q)=p.label)<>2
       THEN RAISE EXCEPTION 'D8: o auxiliar não voltou à fila das 10h00'; END IF;
    PERFORM d8.probe();
END $$;
SQL
)"
    # Withhold the carrier's receipt first. Capture a durable decision only on
    # the matching cut, then prove that the other station cannot repeat the shipment.
    test ! -e "$work/d8-carrier.csv"
    (cd "$work" && sha256sum -c --status d8-bench.sha) || exit 1
    restored "COPY d8.slips FROM '$work/d8-bench.csv' WITH CSV"
    restored "$(cat <<'SQL'
DO $$
DECLARE note jsonb;
BEGIN
    SELECT s.note INTO STRICT note FROM d8.slips s;
    BEGIN
        PERFORM d8.reconcile(jsonb_set(note,'{label,revision}','-1'));
        RAISE EXCEPTION 'D8: revisão errada foi aceita';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    PERFORM d8.reconcile(note);
    PERFORM d8.probe();
    IF NOT EXISTS (SELECT FROM d8.queue q JOIN d8.plan USING(piece)
         WHERE task='cut' AND bench='started')
       OR NOT EXISTS (SELECT FROM d8.queue q JOIN d8.plan USING(piece)
         WHERE task='send' AND dispatch='checked')
       OR (SELECT count(*) FROM d8.decisions WHERE decision='released')<>1
    THEN RAISE EXCEPTION 'D8: retenção seletiva falhou'; END IF;
END $$;
SQL
)"
    # The app preview was derived without a write. On the restored database the same
    # command must pass the editor's actual grants and match every field of the lot.
    restored "$(cat <<'SQL'
DO $$
DECLARE
    q d8.queue%ROWTYPE;
    contract jsonb;
    op uuid;
    session_ref text := encode(sha256(uuid_send(gen_random_uuid())),'hex');
    current_lot jsonb;
    target text[];
BEGIN
    SELECT target.* INTO STRICT q FROM d8.queue target JOIN d8.plan USING(piece) WHERE task='cut';
    SELECT expected INTO STRICT contract FROM d8.finish;
    op:=(contract->>'key')::uuid;
    IF contract#>>'{command,action}' IS DISTINCT FROM 'finish'
       OR contract#>'{command,pieces}' IS DISTINCT FROM jsonb_build_array(q.piece)
       OR contract#>>'{receipt,authorized}' IS DISTINCT FROM 'false'
       OR contract#>>'{receipt,action}' IS DISTINCT FROM 'finish'
    THEN RAISE EXCEPTION 'D8: decisão inesperada'; END IF;
    -- A fresh lab session is inserted and removed in this transaction. No restored
    -- cookie or copied access material can authorize this change.
    INSERT INTO sessions(store_id,actor,token,csrf)
        VALUES(q.store_id,q.actor,session_ref,encode(sha256(uuid_send(gen_random_uuid())),'hex'));
    PERFORM set_config('app.store_id',q.store_id::text,true);
    PERFORM set_config('app.purchase_session',session_ref,true);
    SET LOCAL ROLE grade_app;
    current_lot:=public.factory_read(q.store_id,q.campaign_id,NULL)->'lot';
    IF current_lot IS DISTINCT FROM contract->'before' OR q.bench<>'started'
    THEN RAISE EXCEPTION 'D8: a ordem diverge da decisão de acabamento'; END IF;
    SELECT ARRAY['pieces',(n-1)::text,'state'] INTO STRICT target
        FROM jsonb_array_elements(current_lot->'pieces') WITH ORDINALITY AS parts(piece,n)
        WHERE piece->>'id'=q.piece::text;
    IF contract->'after' IS DISTINCT FROM jsonb_set(current_lot,target,'"finished"',false)
    THEN RAISE EXCEPTION 'D8: o acabamento alterou outros dados da ordem'; END IF;
    PERFORM public.campaign_record(q.store_id,q.campaign_id,op,contract->>'digest','factory_finish');
    PERFORM public.factory_record(q.store_id,q.campaign_id,op,
        contract->'command',contract->'receipt',contract->'after');
    IF public.factory_read(q.store_id,q.campaign_id,op) IS DISTINCT FROM contract->'receipt'
       OR public.factory_read(q.store_id,q.campaign_id,NULL)->'lot' IS DISTINCT FROM contract->'after'
    THEN RAISE EXCEPTION 'D8: o recibo de conclusão divergiu'; END IF;
    RESET ROLE;
    DELETE FROM sessions WHERE store_id=q.store_id AND token=session_ref;
    IF NOT FOUND THEN RAISE check_violation; END IF;
END $$;
SQL
)"
    # A new connection must see the committed change, with the parcel still held.
    restored "$(cat <<'SQL'
CREATE FUNCTION d8.finished() RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT count(*)=1 FROM d8.queue q JOIN d8.plan p USING(piece)
    JOIN factory_orders f USING(store_id,campaign_id)
    CROSS JOIN d8.finish e
    JOIN factory_events h ON h.operation=(e.expected->>'key')::uuid
    JOIN campaign_commands c ON (c.store_id,c.campaign_id,c.actor,c.operation)=
        (h.store_id,h.campaign_id,h.actor,h.operation)
    WHERE p.task='cut' AND q.bench='finished'
      AND (h.store_id,h.campaign_id,h.actor,h.revision)=(q.store_id,q.campaign_id,q.actor,q.revision)
      AND h.action='finish' AND h.pieces=jsonb_build_array(q.piece)
      AND h.receipt=e.expected->'receipt' AND f.pieces=e.expected#>'{after,pieces}'
      AND c.action='factory_finish' AND c.digest=e.expected->>'digest'
$$;
DO $$
BEGIN
    IF NOT d8.finished() OR NOT EXISTS (SELECT FROM d8.queue JOIN d8.plan USING(piece)
        WHERE task='send' AND dispatch='checked')
        OR (SELECT count(*) FROM d8.decisions WHERE decision='released')<>1
    THEN RAISE EXCEPTION 'D8: acabamento ou retenção divergente'; END IF;
    PERFORM d8.probe();
END $$;
SQL
)"
    echo "D8 · Acabamento confirmado após $(($(date +%s)-started_d8)) s. Despacho retido até a conferência da transportadora."
    (cd "$work" && mv d8-carrier.withheld d8-carrier.csv &&
        sha256sum -c --status d8-carrier.sha) || exit 1
    restored "COPY d8.slips FROM '$work/d8-carrier.csv' WITH CSV"
    restored "$(cat <<'SQL'
DO $$
BEGIN
    IF (SELECT count(*) FROM d8.slips)<>2 THEN RAISE EXCEPTION 'D8: prova incompleta'; END IF;
    PERFORM d8.reconcile(note) FROM d8.slips;
    PERFORM d8.probe();
END $$;
SQL
)"
    test "$(restored 'SELECT d8.checkpoint()')" = "$(cat "$work/d8-expected")"
    # Reopen a new transaction to prove that replay is durable.
    restored 'SELECT d8.reconcile(note) FROM d8.slips' >/dev/null
    test "$(restored 'SELECT d8.checkpoint()')" = "$(cat "$work/d8-expected")"
    test "$(restored 'SELECT d8.finished()')" = t
    test "$(restored "SELECT count(*)=4 AND count(evidence)=2 FROM d8.decisions")" = t
    echo "D8 · Um corte, uma reserva de material, uma remessa. Repetição recusada. Conferência em $(($(date +%s)-started_d8)) s."
)
