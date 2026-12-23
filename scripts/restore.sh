#!/bin/sh
# Runs as postgres inside the isolated integration container, on local sockets only.
set -eu
test -n "$POSTGRES_DB"
umask 077
work=/tmp/grade-restore
. /opt/grade-recovery/archive.sh
data="$work/base"
source_sql() { psql -XqAt -U setup -d grade -v ON_ERROR_STOP=1 -c "$1"; }
restored() { psql -XqAt -p 55432 -h "$work" -U setup -d grade -v ON_ERROR_STOP=1 -c "$1"; }

test "$(source_sql 'SHOW archive_mode')" = on
if [ "${1:-}" = seed ]; then
  archive_seed
  exit 0
fi
. /opt/grade-recovery/access.sh
. /opt/grade-recovery/finance.sh
. /opt/grade-recovery/physical.sh
test "$(source_sql 'SELECT count(*) FROM stores')" = 15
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
purchases="SELECT count(*)=16 AND count(DISTINCT p.id)=16 AND count(DISTINCT p.offer_id)=4
    AND count(DISTINCT p.operation)=15
    AND count(DISTINCT p.operation) FILTER (WHERE p.size IN ('M','G'))=1
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND p.size='M'
        AND p.quantity=2 AND p.unit_cents=14990)=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND p.size='G'
        AND p.quantity=1 AND p.unit_cents=15990)=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND p.size='P'
        AND p.quantity=3 AND p.unit_cents=15990)=11
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND p.size='GG'
        AND p.quantity=4 AND p.unit_cents=15990 AND p.name='Camisa titular Orla 2027')=1
    AND count(*) FILTER (WHERE p.sku='ORLA-27')=14
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND p.sku='TRAMA-27'
        AND p.size='P' AND p.quantity=1 AND p.unit_cents=17990)=1
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND p.sku='MANTO-27'
        AND p.size='GG' AND p.quantity=2 AND p.unit_cents=14300 AND p.name='Camisa de viagem')=1
    AND bool_and(p.currency='BRL' AND m.email='lia@example.test' AND b.active)
    FROM demo_purchases p JOIN store_hosts h USING(store_id)
    JOIN members m USING(store_id,actor) JOIN demo_buyers b USING(store_id,actor)"
purchase_rows="SELECT jsonb_agg(p ORDER BY p.store_id,p.id) FROM demo_purchases p"
# The featured shirts retain their prices. The Aurora seller also has a private
# draft of ORLA-27. Maintenance can advance its revision again.
catalog="SELECT count(*)=2 AND bool_and(o.active AND o.sizes=ARRAY['P','M','G','GG']
        AND o.name='Camisa titular Orla 2027' AND p.active AND m.active AND m.can_edit)
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND m.email='lia@example.test'
        AND o.unit_cents=14990 AND (i.draft_name,i.draft_cents) IN
        (('Camisa do litoral',15001),('Camisa das ondas',15002)))=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND m.email='rita@example.test'
        AND o.unit_cents=15990 AND i.draft_name IS NULL AND i.draft_cents IS NULL)=1
    FROM catalog_items i JOIN store_hosts h USING(store_id)
    JOIN catalog_publishers p USING(store_id) JOIN members m USING(store_id,actor)
    JOIN demo_offers o ON (o.store_id,o.id)=(i.store_id,i.offer_id)
    WHERE o.sku='ORLA-27'"
publications="SELECT count(*)=8
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND c.action='save')=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND c.action='publish'
        AND c.published_cents=18990 AND c.draft_name IS NULL)=2
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND c.action='withdraw'
        AND c.published_name IS NULL AND c.draft_cents=15990)=1
    FROM catalog_changes c JOIN store_hosts h USING(store_id) WHERE c.sku='ORLA-27'"
products="SELECT count(*)=18 AND count(DISTINCT o.id)=18
    AND count(*) FILTER (WHERE o.active)=16
    AND count(*) FILTER (WHERE NOT o.active AND i.draft_name IS NOT NULL
        AND o.sku IN ('GRADE-04A','RIVAL-03'))=2
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND o.sku='TRAMA-27'
        AND o.unit_cents=19990 AND o.active)=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND o.sku='TRAMA-27'
        AND o.unit_cents=18490 AND o.active)=1
    AND bool_and(o.sizes=ARRAY['P','M','GG'] AND i.revision=c.revision AND c.sizes=o.sizes)
    FROM catalog_items i JOIN store_hosts h USING(store_id)
    JOIN demo_offers o ON (o.store_id,o.id)=(i.store_id,i.offer_id)
    JOIN catalog_changes c ON (c.store_id,c.sku,c.revision)=(i.store_id,o.sku,i.revision)
    WHERE o.sku NOT IN ('ORLA-27','MANTO-27')"
product_changes="SELECT count(*)=38 AND count(*) FILTER (WHERE action='create')=18
    AND count(*) FILTER (WHERE action='publish')=18
    AND count(*) FILTER (WHERE action='save')=1
    AND count(*) FILTER (WHERE action='withdraw')=1
    FROM catalog_changes WHERE sku NOT IN ('ORLA-27','MANTO-27')"
# Both shops published the same model. A release keeps the private draft in Aurora.
# Maré still has a hold and a pending release which recovery must invalidate.
listings="SELECT count(*)=2 AND bool_and(NOT o.active AND o.sizes=ARRAY['M','GG'])
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND NOT o.held
        AND o.unit_cents=14300 AND i.draft_name='Rascunho reservado ao vendedor'
        AND i.draft_cents=12345 AND i.revision=7)=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND o.held
        AND o.unit_cents=13500 AND o.hold_reason='identity' AND o.hold_receipt=r.id
        AND i.draft_name=o.name AND i.draft_cents=o.unit_cents AND i.revision=3)=1
    AND (SELECT count(*)=7 FROM catalog_changes WHERE sku='MANTO-27')
    FROM demo_offers o JOIN store_hosts h USING(store_id)
    JOIN catalog_items i ON (i.store_id,i.offer_id)=(o.store_id,o.id)
    LEFT JOIN listing_receipts r ON (r.store_id,r.offer_id,r.id)=(o.store_id,o.id,o.hold_receipt)
    WHERE o.sku='MANTO-27'"
listing_history="SELECT count(*)=3
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND r.action='hold'
        AND r.reason='description' AND r.revision=o.revision-2)=1
    AND count(*) FILTER (WHERE h.host='aurora.localhost' AND r.action='release'
        AND r.reason='resolved' AND r.revision=o.revision-1)=1
    AND count(*) FILTER (WHERE h.host='mare.localhost' AND r.action='hold'
        AND r.reason='identity' AND r.revision=o.revision-1)=1
    AND bool_and(m.email='catalogo@example.test' AND m.credential IS NOT NULL
        AND r.target->>'sku'='MANTO-27' AND r.target->>'name'='Camisa de viagem'
        AND r.target->>'id'=o.id::text AND r.target#>>'{store,host}'=h.host)
    FROM listing_receipts r JOIN store_hosts h USING(store_id)
    JOIN moderators m USING(actor) JOIN listing_scope a USING(actor,store_id)
    JOIN demo_offers o ON (r.store_id,r.offer_id)=(o.store_id,o.id)"
pending_listing="SELECT count(*) FROM listing_trials t
    JOIN moderation_sessions s USING(token)
    JOIN moderators m USING(actor)
    WHERE m.email='catalogo@example.test' AND t.challenge IS NOT NULL
        AND t.intent#>>'{decision,action}'='release'
        AND t.intent#>>'{decision,target,sku}'='MANTO-27'
        AND t.intent#>>'{decision,target,store,host}'='mare.localhost'"
listing_rows="SELECT jsonb_build_object(
    'scope',(SELECT jsonb_agg(a ORDER BY actor,store_id) FROM listing_scope a),
    'receipts',(SELECT jsonb_agg(r ORDER BY id) FROM listing_receipts r))"
catalog_rows="SELECT jsonb_build_object(
    'publishers',(SELECT jsonb_agg(p ORDER BY store_id,actor) FROM catalog_publishers p),
    'drafts',(SELECT jsonb_agg(i ORDER BY store_id,offer_id) FROM catalog_items i),
    'offers',(SELECT jsonb_agg(o ORDER BY store_id,id) FROM demo_offers o),
    'changes',(SELECT jsonb_agg(c ORDER BY store_id,sku,revision) FROM catalog_changes c))"
# Checkout clears the active lines. The snapshots in the command journal must still
# identify the exact personalization and the price reviewed before each conversion.
cart_history="SELECT EXISTS (SELECT 1 FROM carts)
    AND EXISTS (SELECT 1 FROM cart_changes c WHERE jsonb_array_length(c.result->'lines')>0)
    AND NOT EXISTS (SELECT 1 FROM cart_changes c
        WHERE (c.result->>'revision')::bigint IS DISTINCT FROM
            (c.request->>'revision')::bigint+1
        OR c.result->>'intent' IS NOT DISTINCT FROM c.request->>'intent')"
cart_digest="SELECT encode(sha256(convert_to(jsonb_build_object(
    'active',(SELECT jsonb_agg(c ORDER BY store_id,actor) FROM carts c),
    'journal',(SELECT jsonb_agg(h ORDER BY store_id,actor,operation) FROM cart_changes h)
    )::text,'UTF8')),'hex')"
cart_access="WITH clients(role_name) AS (
        VALUES ('grade_app'::name),('grade_worker'),('grade_dispatch'),('grade_review')
    )
    SELECT (SELECT count(DISTINCT c.oid)=2 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity
        AND NOT has_table_privilege(role_name,c.oid,
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
        FROM clients CROSS JOIN pg_class c
        WHERE c.oid IN ('carts'::regclass,'cart_changes'::regclass))
    AND (SELECT count(DISTINCT p.oid)=6 AND bool_and(p.prosecdef AND
        has_function_privilege(role_name,p.oid,'EXECUTE')
            = (role_name='grade_app' AND p.proname<>'stock_free'))
        FROM clients CROSS JOIN pg_proc p
        WHERE p.pronamespace='public'::regnamespace
        AND p.proname IN ('cart_shop','cart_lock','cart_write','cart_replay','cart_record',
                          'stock_free'))"
storefront_access="WITH clients(role_name) AS (
        VALUES ('grade_app'::name),('grade_worker'),('grade_dispatch'),('grade_review')
    )
    SELECT (SELECT count(DISTINCT c.oid)=9 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity
        AND NOT has_table_privilege(role_name,c.oid,
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
        FROM clients CROSS JOIN pg_class c WHERE c.oid IN
        ('demo_offers'::regclass,'demo_buyers'::regclass,'demo_purchases'::regclass,
         'catalog_items'::regclass,'catalog_publishers'::regclass,'catalog_changes'::regclass,
         'listing_scope'::regclass,'listing_receipts'::regclass,'listing_trials'::regclass))
    AND (SELECT count(DISTINCT p.oid)=18 AND bool_and(has_function_privilege(role_name,p.oid,'EXECUTE')
        = (role_name='grade_app'))
        FROM clients CROSS JOIN pg_proc p WHERE p.pronamespace='public'::regnamespace
        AND p.proname IN ('demo_offer','authorize_demo_buyer','demo_receipts','save_demo_purchase',
                          'lock_catalog','catalog_receipt','change_catalog',
                          'demo_product','demo_products','catalog_products',
                          'lock_product','product_receipt','change_product','product_held',
                          'catalog_listing_page','issue_listing','take_listing','finish_listing'))
    AND (SELECT count(DISTINCT p.oid)=3 AND bool_and(NOT has_function_privilege(
            role_name,p.oid,'EXECUTE'))
        FROM clients CROSS JOIN pg_proc p WHERE p.pronamespace='public'::regnamespace
        AND p.proname IN ('listing_page','listing_target','listing_document'))"
test "$(source_sql "$purchases")" = t || { echo "Compras de teste inesperadas" >&2; exit 1; }
test "$(source_sql "$catalog")" = t || { echo "Catálogo de teste inesperado" >&2; exit 1; }
test "$(source_sql "$publications")" = t || { echo "Histórico de publicação inválido" >&2; exit 1; }
test "$(source_sql "$products")" = t || { echo "Modelos ou tamanhos inválidos" >&2; exit 1; }
test "$(source_sql "$product_changes")" = t || { echo "Decisões por SKU inválidas" >&2; exit 1; }
test "$(source_sql "$listings")" = t || { echo "Retenções do catálogo inválidas" >&2; exit 1; }
test "$(source_sql "$listing_history")" = t || { echo "Recibos de retenção inválidos" >&2; exit 1; }
test "$(source_sql "$pending_listing")" = 1
expected_listings="$(source_sql "$listing_rows")"
test "$(source_sql "$storefront_access")" = t || { echo "Acesso indevido à vitrine" >&2; exit 1; }
expected_purchases="$(source_sql "$purchase_rows")"
expected_catalog="$(source_sql "$catalog_rows")"
test "$(source_sql "$cart_access")" = t || { echo "Acesso indevido ao carrinho" >&2; exit 1; }
test "$(source_sql "$cart_history")" = t || { echo "Histórico do carrinho inválido" >&2; exit 1; }
expected_cart="$(source_sql "$cart_digest")"
test -n "$expected_cart"
# Every accepted line has one physical allocation, even after a partial cancellation.
# Compare persisted facts rather than the wall clock as a deadline can pass mid-restore.
direct_history="WITH lines AS (
        SELECT o.store_id,o.id AS order_id,(item->>'id')::uuid AS line_id,
            item->>'sku' AS sku,item->>'size' AS size,(item->>'quantity')::integer AS quantity
        FROM direct_orders o CROSS JOIN LATERAL jsonb_array_elements(o.details->'lines') item
    )
    SELECT EXISTS (SELECT FROM stock_allocations WHERE state='committed' AND cancelled>0)
    AND EXISTS (SELECT FROM stock_allocations WHERE state='released')
    AND NOT EXISTS (
        SELECT FROM lines l FULL JOIN stock_allocations a USING(store_id,order_id,line_id)
        WHERE (l.sku,l.size,l.quantity) IS DISTINCT FROM (a.sku,a.size,a.quantity)
            OR a.cancelled IS DISTINCT FROM coalesce((
                SELECT sum(c.quantity) FROM direct_cancellations c
                WHERE (c.store_id,c.order_id,c.line_id)=(a.store_id,a.order_id,a.line_id)
            ),0)
    )
    AND NOT EXISTS (
        SELECT FROM direct_orders o LEFT JOIN payment_orders p
            ON (p.store_id,p.order_id,p.actor)=(o.store_id,o.id,o.actor)
        WHERE p.total_cents IS DISTINCT FROM (o.details->>'total_cents')::bigint
            OR NOT EXISTS (SELECT FROM direct_operations d WHERE d.store_id=o.store_id
                AND d.order_id=o.id AND d.actor=o.actor AND d.verb='checkout')
    )"
direct_digest="SELECT encode(sha256(convert_to(jsonb_build_object(
    'orders',(SELECT jsonb_agg(o ORDER BY store_id,id) FROM direct_orders o),
    'operations',(SELECT jsonb_agg(p ORDER BY store_id,actor,verb,operation) FROM direct_operations p),
    'cancelled',(SELECT jsonb_agg(c ORDER BY store_id,order_id,operation) FROM direct_cancellations c),
    'stock',(SELECT jsonb_agg(a ORDER BY store_id,order_id,line_id) FROM stock_allocations a)
    )::text,'UTF8')),'hex')"
direct_access="WITH clients(role_name) AS (
        VALUES ('grade_app'::name),('grade_worker'),('grade_dispatch'),('grade_review')
    )
    SELECT (SELECT count(DISTINCT c.oid)=4 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity
        AND NOT has_table_privilege(role_name,c.oid,
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
        FROM clients CROSS JOIN pg_class c WHERE c.oid IN
        ('direct_orders'::regclass,'direct_operations'::regclass,
         'direct_cancellations'::regclass,'stock_allocations'::regclass))
    AND (SELECT count(DISTINCT p.oid)=11 AND bool_and(p.prosecdef AND
        has_function_privilege(role_name,p.oid,'EXECUTE') = (role_name='grade_app'
            AND p.proname IN ('order_operation','order_record','create_direct_order',
                              'order_page','cancel_direct_units','stock_reserve')))
        FROM clients CROSS JOIN pg_proc p WHERE p.pronamespace='public'::regnamespace
        AND p.proname IN ('require_order_access','order_operation','order_record',
            'create_direct_order','order_page','cancel_direct_units','stock_reserve',
            'stock_state','stock_lock','stock_settle','stock_cancel'))
    AND (SELECT count(*)=2 AND bool_and(tgenabled IN ('O','A')) FROM pg_trigger
        WHERE (tgrelid='payment_attempts'::regclass AND tgname='stock_settle')
            OR (tgrelid='direct_cancellations'::regclass AND tgname='stock_cancel'))"
test "$(source_sql "$direct_access")" = t || { echo "Acesso indevido ao pedido" >&2; exit 1; }
test "$(source_sql "$direct_history")" = t || { echo "Reserva ou pedido inválido" >&2; exit 1; }
expected_direct="$(source_sql "$direct_digest")"
test -n "$expected_direct"
# Confirm protected operation records and durable grants independently of active sessions.
operation_access="WITH clients(role_name) AS (
        VALUES ('grade_app'::name),('grade_worker'),('grade_dispatch'),('grade_review')
    ) SELECT (SELECT count(DISTINCT c.oid)=6 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity
        AND NOT has_table_privilege(role_name,c.oid,
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
        FROM clients CROSS JOIN pg_class c WHERE c.oid IN (
            'artwork_creators'::regclass,'sales_exports'::regclass,'store_ratings'::regclass,
            'rating_receipts'::regclass,'rating_scope'::regclass,'rating_trials'::regclass))
    AND (SELECT count(DISTINCT p.oid)=12 AND bool_and(
        p.prosecdef=(p.proname<>'score_document') AND
        has_function_privilege(role_name,p.oid,'EXECUTE')=(role_name='grade_app'
            AND p.proname IN ('artwork_context','sales_report','public_scores',
                'issue_rating','take_rating','finish_rating')))
        FROM clients CROSS JOIN pg_proc p WHERE p.pronamespace='public'::regnamespace
            AND p.proname IN ('artwork_context','artwork_creator','art_is_captain','sales_report',
                'public_scores','issue_rating','take_rating','finish_rating','submit_score',
                'score_document','rating_page','rating_target'))"
operation_history="SELECT EXISTS(SELECT FROM artwork_creators)
    AND EXISTS(SELECT FROM sales_exports)
    AND EXISTS(SELECT FROM store_ratings r JOIN rating_receipts p
        ON r.id=p.rating AND r.revision=p.revision+1 AND r.store_id=p.store_id
        WHERE r.status='held' AND p.decision->>'action'='hold')
    AND NOT EXISTS(SELECT FROM store_ratings r WHERE r.revision-1<>(
        SELECT count(*) FROM rating_receipts p WHERE p.store_id=r.store_id AND p.rating=r.id
            AND p.revision BETWEEN 1 AND r.revision-1))
    AND NOT EXISTS(SELECT FROM store_ratings r WHERE NOT EXISTS(
        SELECT FROM support_events e WHERE e.store_id=r.store_id AND e.order_id=r.order_id
            AND e.action='rate' AND e.details->'share'='true'::jsonb))"
operation_digest="SELECT encode(sha256(convert_to(jsonb_build_object(
    'creators',(SELECT jsonb_agg(c ORDER BY store_id,actor) FROM artwork_creators c),
    'exports',(SELECT jsonb_agg(x ORDER BY store_id,actor,operation) FROM sales_exports x),
    'ratings',(SELECT jsonb_agg(r ORDER BY id) FROM store_ratings r),
    'scope',(SELECT jsonb_agg(a ORDER BY store_id,actor) FROM rating_scope a),
    'decisions',(SELECT jsonb_agg(d ORDER BY id) FROM rating_receipts d)
    )::text,'UTF8')),'hex')"
test "$(source_sql "$operation_access")" = t || { echo "Acesso à operação inválido" >&2; exit 1; }
test "$(source_sql "$operation_history")" = t || { echo "Operação sem lastro" >&2; exit 1; }
expected_operation="$(source_sql "$operation_digest")"
test -n "$expected_operation"

# Keep invitations, accepted choices and released numbers with their original sales.
# Compare durable state. The clock may pass a campaign's deadline during recovery.
factory_digest="SELECT encode(sha256(convert_to(jsonb_build_object(
    'acceptance',(SELECT jsonb_agg(a ORDER BY store_id,campaign_id,seq) FROM artwork_records a),
    'orders',(SELECT jsonb_agg(o ORDER BY store_id,campaign_id) FROM factory_orders o),
    'history',(SELECT jsonb_agg(e ORDER BY store_id,campaign_id,seq) FROM factory_events e),
    'calendar',(SELECT jsonb_agg(r ORDER BY store_id,campaign_id) FROM capacity_reservations r),
    'usage',(SELECT jsonb_agg(h ORDER BY store_id,campaign_id,sequence_no) FROM capacity_history h)
    )::text,'UTF8')),'hex')"
factory_history="SELECT EXISTS (SELECT FROM artwork_records WHERE receipt->>'action'='approve')
    AND EXISTS (SELECT FROM factory_events WHERE action='remake' AND cents>0)
    AND EXISTS (SELECT FROM factory_events WHERE action='start' AND actor IS NOT NULL)
    AND EXISTS (SELECT FROM factory_orders WHERE compensated AND state='suspended')
    AND EXISTS (SELECT FROM factory_orders o, jsonb_array_elements(o.pieces) piece
        WHERE piece->>'source' IS NOT NULL AND piece->>'origin'='2')
    AND NOT EXISTS (
        SELECT FROM factory_orders o LEFT JOIN capacity_reservations r USING(store_id,campaign_id)
        WHERE o.compensated IS DISTINCT FROM (r.campaign_id IS NULL)
        OR NOT EXISTS (SELECT FROM factory_events e WHERE e.store_id=o.store_id
            AND e.campaign_id=o.campaign_id AND e.revision=o.revision
            AND e.action IN ('release','resume') AND e.snapshot->>'order_id'=o.id::text))"
test "$(source_sql "$factory_history")" = t || { echo "Ordem sem lastro" >&2; exit 1; }
expected_factory="$(source_sql "$factory_digest")"
test -n "$expected_factory"

campaign_digest="SELECT encode(sha256(convert_to(jsonb_build_object(
    'campaigns',(SELECT jsonb_agg(c ORDER BY store_id,id) FROM campaigns c),
    'proposals',(SELECT jsonb_agg(p ORDER BY store_id,campaign_id,revision) FROM campaign_proposals p),
    'members',(SELECT jsonb_agg(m ORDER BY store_id,campaign_id,id) FROM campaign_members m),
    'invites',(SELECT jsonb_agg(i ORDER BY store_id,campaign_id,id) FROM campaign_invitations i),
    'commands',(SELECT jsonb_agg(a ORDER BY store_id,actor,operation) FROM campaign_commands a),
    'numbers',(SELECT jsonb_agg(r ORDER BY store_id,campaign_id,id) FROM roster_assignments r),
    'orders',(SELECT jsonb_agg(o ORDER BY store_id,order_id) FROM team_orders o),
    'lines',(SELECT jsonb_agg(l ORDER BY store_id,order_id,id) FROM team_lines l),
    'cancelled',(SELECT jsonb_agg(v ORDER BY store_id,order_id,line_id) FROM team_cancellations v)
    )::text,'UTF8')),'hex')"
campaign_history="SELECT EXISTS (SELECT FROM roster_assignments WHERE released_at IS NULL)
    AND EXISTS (SELECT FROM roster_assignments WHERE released_at IS NOT NULL)
    AND EXISTS (SELECT FROM team_orders WHERE paid_at IS NOT NULL)
    AND EXISTS (SELECT FROM team_cancellations WHERE joint AND adjustment_id IS NOT NULL)
    AND EXISTS (SELECT FROM team_cancellations WHERE NOT joint)
    AND NOT EXISTS (
        SELECT FROM team_orders o JOIN campaign_members m
            ON (m.store_id,m.campaign_id,m.id)=(o.store_id,o.campaign_id,o.member_id)
        LEFT JOIN payment_orders p ON (p.store_id,p.order_id)=(o.store_id,o.order_id)
        WHERE m.actor IS DISTINCT FROM p.actor OR p.total_cents IS DISTINCT FROM (
            SELECT sum(l.unit_cents) FROM team_lines l
            WHERE (l.store_id,l.order_id)=(o.store_id,o.order_id)
        ) OR (o.paid_at IS NOT NULL AND NOT EXISTS (
            SELECT FROM payment_movements x
            WHERE (x.store_id,x.order_id)=(o.store_id,o.order_id)
                AND x.action='capture' AND x.amount=p.total_cents
        ))
    ) AND NOT EXISTS (
        SELECT FROM team_cancellations v LEFT JOIN payment_adjustments a
            ON (a.store_id,a.order_id,a.id)=(v.store_id,v.order_id,v.adjustment_id)
        WHERE v.adjustment_id IS NOT NULL AND (a.line_id IS DISTINCT FROM v.line_id
            OR a.quantity<>1 OR a.reason<>'cancel')
    )"
campaign_access="WITH clients(role_name) AS (
        VALUES ('grade_app'::name),('grade_worker'),('grade_dispatch'),('grade_review')
    ) SELECT (SELECT count(DISTINCT c.oid)=14 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity
        AND NOT has_table_privilege(role_name,c.oid,
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
        FROM clients CROSS JOIN pg_class c WHERE c.oid IN
        ('artwork_records'::regclass,'factory_orders'::regclass,'factory_events'::regclass,
         'capacity_reservations'::regclass,'capacity_history'::regclass,
         'campaigns'::regclass,'campaign_members'::regclass,'campaign_proposals'::regclass,
         'campaign_invitations'::regclass,'campaign_commands'::regclass,'roster_assignments'::regclass,
         'team_orders'::regclass,'team_lines'::regclass,'team_cancellations'::regclass))
    AND (SELECT count(DISTINCT p.oid)=34 AND bool_and(p.prosecdef AND
        has_function_privilege(role_name,p.oid,'EXECUTE') = (role_name='grade_app'
            AND p.proname IN ('capacity_reserve','capacity_release','capacity_status',
                'artwork_read','artwork_record','factory_read','factory_record','factory_revision',
                'campaign_directory','roster_numbers','roster_assign',
                'campaign_detail','campaign_prior','campaign_record','campaign_offer',
                'campaign_enroll','campaign_choice','campaign_advance',
                'roster_release','team_open','team_sales_for','team_void','team_expire_due')))
        FROM clients CROSS JOIN pg_proc p WHERE p.pronamespace='public'::regnamespace
        AND p.proname IN ('capacity_reserve','capacity_release','capacity_status',
            'capacity_stock','capacity_remaining','capacity_lock',
            'artwork_read','artwork_record','factory_read','factory_record','factory_revision',
            'factory_interrupt','protect_material',
            'campaign_directory','roster_numbers','roster_assign','roster_release',
            'campaign_detail','campaign_prior','campaign_record','campaign_offer',
            'campaign_enroll','campaign_choice','campaign_advance',
            'team_open','team_sales_for','team_void','team_expire_due','require_campaign_actor',
            'campaign_editor','campaign_has_sale','campaign_owes_pieces',
            'campaign_charge_expired','stock_fulfillable'))"
test "$(source_sql "$campaign_access")" = t || { echo "Acesso indevido à campanha" >&2; exit 1; }
test "$(source_sql "$campaign_history")" = t || { echo "Vendas de time inválidas" >&2; exit 1; }
expected_campaigns="$(source_sql "$campaign_digest")"
test -n "$expected_campaigns"
# Compare all seven payment relations without exposing accounts, sessions or references.
# The financial worker stays disconnected until reconciliation is complete.
payment_digest="SELECT encode(sha256(convert_to(jsonb_build_object(
    'accounts',(SELECT jsonb_agg(a ORDER BY store_id) FROM payment_accounts a),
    'orders',(SELECT jsonb_agg(o ORDER BY store_id,order_id) FROM payment_orders o),
    'adjustments',(SELECT jsonb_agg(a ORDER BY store_id,order_id,id) FROM payment_adjustments a),
    'attempts',(SELECT jsonb_agg(t ORDER BY store_id,order_id,id) FROM payment_attempts t),
    'outbox',(SELECT jsonb_agg(b ORDER BY store_id,order_id,attempt_id) FROM payment_outbox b),
    'events',(SELECT jsonb_agg(e ORDER BY account,event_id) FROM payment_events e),
    'movements',(SELECT jsonb_agg(m ORDER BY store_id,movement_id) FROM payment_movements m)
    )::text,'UTF8')),'hex')"
payment_history="SELECT (SELECT count(DISTINCT a.store_id)=4 AND
        bool_and(h.host IN ('aurora.localhost','mare.localhost','oeste.localhost','leste.localhost'))
        FROM payment_accounts a JOIN store_hosts h USING(store_id))
    AND EXISTS (SELECT FROM payment_movements WHERE action='excess')
    AND EXISTS (SELECT FROM payment_adjustments WHERE reason='undeliverable')
    AND EXISTS (SELECT FROM payment_movements WHERE action='refund')
    AND EXISTS (
        SELECT FROM payment_attempts t JOIN payment_adjustments a
        ON (a.store_id,a.order_id,a.id)=(t.store_id,t.order_id,t.adjustment_id)
        JOIN payment_outbox b ON (b.store_id,b.order_id,b.attempt_id)=(t.store_id,t.order_id,t.id)
        JOIN store_hosts h ON h.store_id=t.store_id
        WHERE h.host='mare.localhost' AND a.amount=3000 AND t.state='uncertain'
            AND b.state='uncertain' AND a.reason='discount'
        AND NOT EXISTS (SELECT FROM payment_movements m
            WHERE (m.store_id,m.order_id,m.attempt_id)=(t.store_id,t.order_id,t.id))
    )
    AND NOT EXISTS (SELECT FROM payment_attempts t LEFT JOIN payment_outbox b
        ON (b.store_id,b.order_id,b.attempt_id)=(t.store_id,t.order_id,t.id)
        WHERE b.attempt_id IS NULL)"
payment_access="WITH clients(role_name) AS (
        VALUES ('grade_app'::name),('grade_worker'),('grade_dispatch'),('grade_review')
    )
    SELECT (SELECT count(DISTINCT c.oid)=7 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity
        AND NOT has_table_privilege(role_name,c.oid,
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
        FROM clients CROSS JOIN pg_class c WHERE c.oid IN
        ('payment_accounts'::regclass,'payment_orders'::regclass,'payment_adjustments'::regclass,
         'payment_attempts'::regclass,'payment_outbox'::regclass,'payment_events'::regclass,
         'payment_movements'::regclass))
    AND (SELECT count(DISTINCT p.oid)=14 AND bool_and(p.prosecdef AND
        has_function_privilege(role_name,p.oid,'EXECUTE') = (
            (role_name='grade_app' AND p.proname IN ('payment_open','payment_read',
                'payment_adjust','payment_retry','payment_simulate'))
            OR (role_name='grade_worker' AND p.proname IN ('payment_read',
                'payment_suspend','payment_simulate','payment_reconciliation'))))
        FROM clients CROSS JOIN pg_proc p WHERE p.pronamespace='public'::regnamespace
        AND p.proname IN ('payment_open','payment_read','payment_adjust','payment_retry',
            'payment_simulate','payment_suspend','payment_charge_event','payment_refund_event',
            'payment_attempt','payment_access','payment_hold','payment_host_suspended',
            'payment_reconciliation','payment_fulfillable'))"
test "$(source_sql "$payment_access")" = t || { echo "Privilégio financeiro indevido" >&2; exit 1; }
test "$(source_sql "$payment_history")" = t || { echo "Histórico financeiro inválido" >&2; exit 1; }
expected_payments="$(source_sql "$payment_digest")"
test -n "$expected_payments"
aftercare_access="WITH clients(role_name) AS (
    VALUES ('grade_app'::name),('grade_worker'),('grade_dispatch'),('grade_review')
    ) SELECT (SELECT count(DISTINCT c.oid)=13 AND bool_and(c.relrowsecurity AND c.relforcerowsecurity
        AND NOT has_table_privilege(role_name,c.oid,
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'))
        FROM clients CROSS JOIN pg_class c WHERE c.oid IN
        ('support_agents'::regclass,'support_sessions'::regclass,'support_roster'::regclass,
        'support_counters'::regclass,'support_numbers'::regclass,'support_cases'::regclass,
        'support_access'::regclass,'support_events'::regclass,'support_ratings'::regclass,
        'fulfillment_units'::regclass,'fulfillment_events'::regclass,
        'settlement_events'::regclass,'settlement_operators'::regclass))
    AND (SELECT count(DISTINCT p.oid)=25 AND bool_and(p.prosecdef AND
        has_function_privilege(role_name,p.oid,'EXECUTE')=(role_name='grade_app'
           AND p.proname NOT IN ('support_number','support_revoke','support_permit',
                'settlement_actor','settlement_item','fulfillment_guard','fulfillment_protect',
                'fulfillment_delivered','fulfillment_shipped')))
        FROM clients CROSS JOIN pg_proc p WHERE p.pronamespace='public'::regnamespace
           AND p.proname ~ '^(support|fulfillment|settlement)_')"
aftercare_history="SELECT
    (SELECT count(DISTINCT action)=4 FROM settlement_events)
    AND EXISTS (SELECT FROM fulfillment_events WHERE proof IS NOT NULL)
    AND EXISTS (SELECT FROM fulfillment_units WHERE state='superseded')
    AND EXISTS (SELECT FROM support_cases WHERE resolved_at IS NOT NULL)
    AND EXISTS (SELECT FROM support_events WHERE action='read' AND case_id IS NOT NULL)
    AND EXISTS (SELECT FROM support_events WHERE action='refund')
    AND NOT EXISTS (
        SELECT FROM settlement_events e LEFT JOIN payment_orders p USING(store_id,order_id)
        WHERE p.order_id IS NULL
    ) AND NOT EXISTS (
        SELECT FROM support_events e LEFT JOIN payment_adjustments a
        ON (a.store_id,a.order_id,a.id)=(e.store_id,e.order_id,e.operation)
        LEFT JOIN direct_cancellations c
        ON (c.store_id,c.order_id,c.operation)=(e.store_id,e.order_id,e.operation)
        WHERE e.action='adjust' AND (
            CASE WHEN (e.details->>'amount_cents')::bigint=0 THEN
                e.details->>'reason'='cancel' AND a.id IS NULL
            ELSE
                a.id IS NOT NULL AND a.amount=(e.details->>'amount_cents')::bigint
                AND a.reason=e.details->>'reason'
                AND a.quantity=(e.details->>'quantity')::integer
                AND a.line_id IS NOT DISTINCT FROM (e.details->>'line_id')::uuid
            END
            AND CASE WHEN e.details->>'reason'='cancel' THEN
                c.operation IS NOT NULL AND c.line_id=(e.details->>'line_id')::uuid
                AND c.quantity=(e.details->>'quantity')::integer
            ELSE c.operation IS NULL END
        ) IS NOT TRUE
    ) AND NOT EXISTS (
        SELECT FROM direct_orders o LEFT JOIN support_numbers n
        ON n.store_id=o.store_id AND n.order_id=o.id WHERE n.number IS NULL
    )"
aftercare_digest="SELECT encode(sha256(convert_to(jsonb_build_object(
    'roster',(SELECT jsonb_agg(r ORDER BY store_id) FROM support_roster r),
    'numbers',(SELECT jsonb_agg(n ORDER BY store_id,number) FROM support_numbers n),
    'counters',(SELECT jsonb_agg(c ORDER BY store_id) FROM support_counters c),
    'cases',(SELECT jsonb_agg(c ORDER BY store_id,order_id,id) FROM support_cases c),
    'ratings',(SELECT jsonb_agg(r ORDER BY store_id,order_id) FROM support_ratings r),
    'history',(SELECT jsonb_agg(e ORDER BY sequence_no) FROM support_events e),
    'pieces',(SELECT jsonb_agg(u ORDER BY store_id,id) FROM fulfillment_units u),
    'shipments',(SELECT jsonb_agg(e ORDER BY store_id,kind,ref,revision) FROM fulfillment_events e),
    'operators',(SELECT jsonb_agg(o ORDER BY store_id,actor) FROM settlement_operators o),
    'postings',(SELECT jsonb_agg(e ORDER BY store_id,order_id,sequence_no) FROM settlement_events e)
    )::text,'UTF8')),'hex')"
test "$(source_sql "$aftercare_access")" = t || { echo "Privilégio de pós-venda indevido" >&2; exit 1; }
test "$(source_sql "$aftercare_history")" = t || { echo "Histórico de pós-venda incompleto" >&2; exit 1; }
expected_aftercare="$(source_sql "$aftercare_digest")"
test -n "$expected_aftercare"
finance_before
access_before
physical_before
pg_verifybackup "$data"

# This transaction isn't in the base. Reaching it requires WAL from the archive.
source_sql "UPDATE stores SET name='Litoral', revision=revision+1
            WHERE store_id=(SELECT store_id FROM store_hosts WHERE host='aurora.localhost')"
snapshot="SELECT string_agg(store_id::text || name || revision::text, ',' ORDER BY store_id)
          FROM stores"
expected="$(source_sql "$snapshot")"
receipts="$(source_sql 'SELECT count(*) FROM rename_receipts')"
test "$receipts" -ge 3
source_sql "SELECT pg_create_restore_point('grade_recovery')" > "$work/last-lsn"
echo $((10*3600)) > "$work/grade_recovery.seconds"
seal_archive
finance_loss
access_loss
physical_loss
source_sql "UPDATE stores SET name='Depois do ponto',revision=revision+1"
agent_offline
start="$(date +%s)"
exercise_archive
prove_prior
cat >> "$data/postgresql.auto.conf" <<EOF
listen_addresses = ''
unix_socket_directories = '$work'
port = 55432
archive_mode = off
restore_command = 'cp $work/vault/%f %p'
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
expected_art restored > "$work/recovered-art"
LC_ALL=C sort "$work/recovered-art" > "$work/expected-art"
inventory_matches
valid_copy "$work/vault" "$work/latest"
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
test "$(restored "$pending_team")" = 2
test "$(restored "$accepted_team")" = 2
test "$(restored "$trial")" = 2
test "$(restored "$transfer")" = 1
pending_recovery="SELECT count(*) FROM password_recoveries WHERE proof IS NOT NULL"
test "$(restored "$pending_recovery")" = 1
test "$(restored "$decision")" = 1
test "$(restored "$pending_review")" = 1
test "$(restored "$pending_listing")" = 1
restored "BEGIN;
    DELETE FROM support_sessions;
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
test "$(restored 'SELECT count(*) FROM support_sessions')" = 0
test "$(restored 'SELECT count(*) FROM support_access')" = 0
test "$(restored 'SELECT count(*) FROM moderation_sessions')" = 0
test "$(restored 'SELECT count(*) FROM moderation_trials')" = 0
test "$(restored 'SELECT count(*) FROM listing_trials')" = 0
test "$(restored 'SELECT count(*) FROM rating_trials')" = 0
test "$(restored "$operation_access")" = t
test "$(restored "$operation_history")" = t
test "$(restored "$operation_digest")" = "$expected_operation" || {
  echo "Escopo, autoria, exportação ou moderação divergente" >&2
  exit 1
}
echo "Criação, avaliações compartilhadas e exportações conferidas. Desafios revogados."
test "$(restored "$listings")" = t
test "$(restored "$listing_history")" = t
test "$(restored "$listing_rows")" = "$expected_listings" || {
  echo "Escopo ou recibos de moderação do catálogo divergentes" >&2
  exit 1
}
echo "Três decisões de moderação recuperadas. A liberação pendente foi invalidada."
test "$(restored "$decision")" = 1
test "$(restored "SELECT count(*) FROM store_hosts WHERE host='campo-sul.localhost' AND active")" = 1
echo "Suspensão e recibo preservados. Sessões e confirmações da central invalidadas."
test "$(restored "$pending_recovery")" = 0
test "$(restored "SELECT count(*) FROM password_recoveries WHERE reason='consumed'")" = 1
test "$(restored "SELECT count(*) FROM password_recoveries WHERE reason='restored'")" = 1
echo "Recuperação de acesso pendente invalidada. Consumo preservado."
test "$(restored "$pending_team")" = 0
test "$(restored "$accepted_team")" = 2
test "$(restored "SELECT count(*) FROM team_invites WHERE reason='restored'")" = 2
echo "Convite de equipe pendente invalidado. Vínculo aceito preservado para leitura."
test "$(restored "$pending_invites")" = 0
test "$(restored "SELECT count(*) FROM owner_invites WHERE reason='accepted' AND proof IS NULL")" = 5
test "$(restored "SELECT count(*) FROM owner_invites WHERE reason='restored'")" = 1
echo "Convite restaurado invalidado antes da reabertura."
test "$(restored "$pending_codes")" = 0
echo "Códigos restaurados invalidados antes da reabertura."
test "$(restored 'SELECT count(*) FROM sessions')" = 0
test "$(restored "$purchases")" = t || { echo "Compras recuperadas inválidas" >&2; exit 1; }
test "$(restored "$storefront_access")" = t || { echo "Permissões da vitrine inválidas" >&2; exit 1; }
test "$(restored "$purchase_rows")" = "$expected_purchases" || {
  echo "Compras divergentes após a recuperação" >&2
  exit 1
}
echo "Dezesseis compras fictícias recuperadas. As duas lojas preservaram preços e referências."
test "$(restored "$cart_access")" = t || { echo "Permissões do carrinho inválidas" >&2; exit 1; }
test "$(restored "$cart_history")" = t
test "$(restored "$cart_digest")" = "$expected_cart" || {
  echo "Carrinhos ou comandos divergentes após restauração" >&2
  exit 1
}
echo "Carrinhos, personalizações, preços e referências de operação preservados."
test "$(restored "$direct_access")" = t || { echo "Permissões dos pedidos inválidas" >&2; exit 1; }
test "$(restored "$direct_history")" = t
test "$(restored "$direct_digest")" = "$expected_direct" || {
  echo "Pedidos, reservas ou cancelamentos divergentes após restauração" >&2
  exit 1
}
echo "Pedidos, cancelamentos por linha e reservas de estoque conferidos."
test "$(restored "$payment_access")" = t || { echo "Permissões financeiras inválidas" >&2; exit 1; }
test "$(restored "$payment_history")" = t
test "$(restored "$payment_digest")" = "$expected_payments" || {
  echo "Tentativas, movimentos ou referências da conciliação divergentes" >&2
  exit 1
}
test "$(restored "$aftercare_access")" = t
test "$(restored "$aftercare_history")" = t
test "$(restored "$aftercare_digest")" = "$expected_aftercare" || {
    echo "Remessas, ocorrências ou repasses divergiram da origem" >&2
    exit 1
}
echo "Remessas, atendimento e repasses recuperados. Acessos temporários invalidados."
echo "Recebimentos, ajustes e fila preservados. Estorno incerto sem nova emissão."
test "$(restored "$factory_history")" = t
test "$(restored "$factory_digest")" = "$expected_factory" || {
    echo "Aceites, peças ou reservas divergiram da origem" >&2
    exit 1
}
echo "Artes, aceites, bancada e peças recuperados com as revisões e origens."
test "$(restored "$campaign_access")" = t
test "$(restored "$campaign_history")" = t
test "$(restored "$campaign_digest")" = "$expected_campaigns" || {
  echo "Campanhas, numeração ou vendas de time divergentes após a recuperação" >&2
  exit 1
}
echo "Campanhas, numeração, recebimentos e devoluções por linha recuperados."
test "$(restored "$catalog_rows")" = "$expected_catalog" || {
  echo "Catálogo divergente após a recuperação" >&2
  exit 1
}
echo "Catálogo recuperado com duas titulares, 20 modelos adicionais e 53 decisões comerciais."
test "$(restored 'SELECT count(*) FROM team_key_trials')" = 0
test "$(restored "$original_key")" = 1
test "$(restored "$panel_key")" = 1
test "$(restored "$panel")" = 1
test "$(restored 'SELECT count(*) FROM team_previews')" = 0
echo "Decisão do painel preservada e transferência pendente descartada."
echo "Desafio invalidado com a sessão e contador da chave preservado."
test "$(restored "SELECT count(*) FROM rehearsal_log.marker")" = 1
test "$(restored 'SELECT count(*) FROM stores')" = 17
finance_recover
access_recover
echo "Acessos verificados em $(($(date +%s)-start)) s, expedição ainda em conferência."
physical_recover
# Transport the recovered database, including reconciliations, to a new
# application database. Keep both source and private PITR socket untouched.
pg_dump -Fc -h "$work" -p 55432 -U setup -d grade -f "$work/verified.dump"
createdb -U setup grade_resumed
pg_restore --exit-on-error --single-transaction -U setup -d grade_resumed "$work/verified.dump"
test "$(psql -XqAt -U setup -d grade_resumed -v ON_ERROR_STOP=1 -c "
    SELECT count(*)=17 AND bool_and(name<>'Depois do ponto') FROM stores")" = t
echo "Recuperação conferida em $(($(date +%s)-start)) s. Base, WAL, 17 lojas e $receipts recibos. Sessões revogadas."
