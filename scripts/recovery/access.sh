# I3 e D7. Carregado por restore.sh apenas no banco descartável do ensaio.
# Os verificadores são privados e não entram nos comprovantes de autorização.
access_context="$(cat <<'SQL'
BEGIN;
CREATE TEMP TABLE challenges (
    previous text, changed text, locked text, reset_to text, colleague text,
    cookie text, invitation text, recovery text
) ON COMMIT DROP;
COPY challenges FROM '/tmp/rehearsal-access';
GRANT SELECT ON challenges TO grade_app;
SET LOCAL app.store_id='00000000-0000-0000-0000-000000070001';
SQL
)"

# Identificadores não secretos. A entrega aleatória distingue duas execuções do teste.
access_scope="FROM store_hosts h JOIN store_owners o USING(store_id)
    JOIN members w ON w.store_id=h.store_id AND w.actor=o.actor
    JOIN members m ON m.store_id=h.store_id AND m.email='revogada@example.test'
    JOIN team_invites i ON i.store_id=h.store_id AND i.owner_id=o.actor
    JOIN store_hosts b ON b.host='d7-retida.localhost'
    WHERE h.host='i3-revoga.localhost' AND i.recipient='pendente@example.test'"
access_ids="h.store_id,w.actor,m.actor,i.delivery,b.store_id"

access_before() (
    set -eu
    umask 077
    test -s /tmp/rehearsal-access
    source_sql "$access_context
        INSERT INTO store_hosts(store_id,host,active) VALUES
          (current_setting('app.store_id')::uuid,'i3-revoga.localhost',true),
          (gen_random_uuid(),'d7-retida.localhost',true);
        INSERT INTO stores(store_id,name)
            SELECT store_id,host FROM store_hosts
            WHERE host IN ('i3-revoga.localhost','d7-retida.localhost');
        INSERT INTO members(store_id,actor,email,password_hash,can_edit)
            SELECT current_setting('app.store_id')::uuid,gen_random_uuid(),email,encoded,true
            FROM challenges CROSS JOIN LATERAL (VALUES
              ('antiga@example.test',previous),('revogada@example.test',colleague)
            ) AS a(email,encoded);
        INSERT INTO store_owners(store_id,actor)
            SELECT store_id,actor FROM members
            WHERE store_id=current_setting('app.store_id')::uuid AND email='antiga@example.test';
        INSERT INTO sessions(store_id,actor,token,csrf)
            SELECT store_id,actor,cookie,gen_random_uuid()::text FROM store_owners,challenges
            WHERE store_id=current_setting('app.store_id')::uuid;
        INSERT INTO team_passkeys(store_id,actor,host,credential,public_key,counter)
            SELECT store_id,actor,host,uuid_send(gen_random_uuid()),uuid_send(gen_random_uuid()),1
            FROM store_owners JOIN store_hosts USING(store_id) WHERE host='i3-revoga.localhost';
        -- Dois contatos historicamente verificados antes da titularidade. Só o atual
        -- pode receber um link. Não criar um aceite para liberar a recuperação.
        INSERT INTO team_invites(store_id,owner_id,owner_revision,recipient,member_id,
                                 issued_at,expires_at,closed_at,closed_by,reason)
            SELECT o.store_id,m.actor,1,recipient,o.actor,now()-interval '1 day',
                   now()-interval '23 hours',now()-interval '1 day',session_user,'accepted'
            FROM store_owners o JOIN members m USING(store_id)
            CROSS JOIN (VALUES ('antiga@example.test'),('confirmada@example.test')) AS v(recipient)
            WHERE o.store_id=current_setting('app.store_id')::uuid AND m.email='revogada@example.test';
        INSERT INTO team_invites(store_id,owner_id,owner_revision,recipient,issued_at,expires_at,proof)
            SELECT store_id,actor,1,'pendente@example.test',now(),now()+interval '1 hour',
                   decode(invitation,'hex') FROM store_owners,challenges
            WHERE store_id=current_setting('app.store_id')::uuid;
        COMMIT"
    # Às 10h00 a sessão, o convite, a autorização de edição e o canal antigo funcionam.
    test "$(source_sql "$access_context
        SET LOCAL ROLE grade_app;
        SELECT team_candidate('i3-revoga.localhost',decode(invitation,'hex'))
            AND EXISTS (SELECT FROM team_key_owner('i3-revoga.localhost',cookie)
                        WHERE credential IS NOT NULL)
            AND EXISTS (SELECT FROM login_candidate('antiga@example.test') WHERE password_hash=previous)
            AND EXISTS (SELECT FROM members WHERE email='revogada@example.test' AND can_edit)
            AND EXISTS (SELECT FROM issue_recovery('i3-revoga.localhost','antiga@example.test',
                       decode(recovery,'hex')) WHERE recipient='antiga@example.test')
        FROM challenges;
        ROLLBACK")" = t
    source_sql "SELECT $access_ids $access_scope AND b.active AND h.active AND w.can_edit" > "$work/access-ids"
    test -s "$work/access-ids"
    source_sql "SELECT s.store_id,s.actor,s.started FROM sessions s
        JOIN store_hosts h USING(store_id) WHERE h.host='i3-revoga.localhost'" > "$work/access-session"
    test -s "$work/access-session"
    echo 'I3 · 10h00. Sessão da titular, convite e edição válidos. Referências registradas.'
)

access_loss() (
    set -eu
    umask 077
    # Às 10h08, na origem, sem tocar nos dados das demais lojas.
    source_sql "$access_context
        DELETE FROM sessions WHERE store_id=current_setting('app.store_id')::uuid;
        UPDATE team_invites SET proof=NULL,closed_at=clock_timestamp(),closed_by=session_user,
            reason='operator' WHERE store_id=current_setting('app.store_id')::uuid AND proof IS NOT NULL;
        UPDATE members SET can_edit=false
            WHERE store_id=current_setting('app.store_id')::uuid AND email='revogada@example.test';
        UPDATE members SET email='confirmada@example.test',password_hash=changed FROM challenges
            WHERE store_id=current_setting('app.store_id')::uuid AND email='antiga@example.test';
        DELETE FROM team_passkeys WHERE store_id=current_setting('app.store_id')::uuid;
        UPDATE store_hosts SET active=false,suspension_reason='security' WHERE host='d7-retida.localhost';
        COMMIT"
    # Diário independente simulado. Nem identificadores de sessão privados nem
    # verificadores criptográficos são exportados. Os fatos vêm da transação efetivada.
    source_sql "$access_context
        SELECT $access_ids,w.email,w.access_revision,m.can_edit,b.suspension_reason,i.reason,
               'credential-rotated','factor-removed','session-revoked'
        $access_scope AND w.active AND w.can_edit AND m.active AND h.active AND NOT b.active
            AND w.password_hash=(SELECT changed FROM challenges)
            AND i.reason='operator' AND i.proof IS NULL
            AND NOT EXISTS (SELECT FROM sessions WHERE store_id=h.store_id)
            AND NOT EXISTS (SELECT FROM team_passkeys WHERE store_id=h.store_id);
        COMMIT" > "$work/access-journal"
    test -s "$work/access-journal"
    echo 'I3 · 10h08. Revogações, suspensão, troca de credencial, fator e contato registradas fora da cópia.'
)

# Retorna 40 para fonte ausente, parcial ou de outro incidente. Não executar
# SQL nem utilizar um destinatário fornecido por um arquivo externo.
access_reconcile() (
    set -eu
    test -s "$1" || return 40
    scope="$(restored "SELECT $access_ids $access_scope")" || return 1
    test -n "$scope" && test "$scope" = "$(cat "$work/access-ids")" || return 40
    expected="$scope|confirmada@example.test|2|f|security|operator|credential-rotated|factor-removed|session-revoked"
    test "$(cat "$1")" = "$expected" || return 40
    test -s "$work/access-reviewed" || return 40
    test "$(cat "$work/access-reviewed")" = "$scope|presencial|confirmada@example.test" || return 40

    # Uma segunda leitura não pode desfazer uma suspensão nem redefinir uma senha nova.
    restored "$access_context
        WITH eligible AS MATERIALIZED (
            SELECT h.store_id,w.actor AS holder,m.actor AS former $access_scope
              AND NOT h.active AND h.suspension_reason='security'
              AND NOT b.active AND b.suspension_reason='security'
              AND NOT w.active AND w.access_revision=2
              AND w.email='antiga@example.test' AND w.password_hash='!pending'
              AND NOT m.active AND m.access_revision=2
              AND i.reason='restored' AND i.proof IS NULL
              AND NOT EXISTS (SELECT FROM team_passkeys WHERE store_id=h.store_id)
            FOR UPDATE OF h,w,m,b,o
        ), granted AS (
            UPDATE members m SET active=true,can_edit=(m.actor=e.holder),
                email=CASE WHEN m.actor=e.holder THEN 'confirmada@example.test' ELSE m.email END,
                password_hash=CASE WHEN m.actor=e.holder THEN c.locked ELSE m.password_hash END
            FROM eligible e,challenges c
            WHERE m.store_id=e.store_id AND m.actor IN (e.holder,e.former)
            RETURNING m.store_id
        )
        UPDATE store_hosts SET active=true,suspension_reason=NULL
        WHERE store_id IN (SELECT store_id FROM granted GROUP BY store_id HAVING count(*)=2);
        COMMIT"
)

access_recover() (
    set -eu
    # Às 10h12, o ponto restaurado ainda contém a permissão e o fator antigos.
    test "$(restored "SELECT h.active AND b.active AND w.can_edit AND m.can_edit
        AND w.email='antiga@example.test' AND i.reason='restored' AND i.proof IS NULL
        AND EXISTS (SELECT FROM team_passkeys WHERE store_id=h.store_id AND actor=w.actor)
        $access_scope")" = t
    test "$(restored "$access_context
        SET LOCAL ROLE grade_app;
        SELECT NOT EXISTS(SELECT FROM sessions WHERE token=cookie)
           AND NOT EXISTS(SELECT FROM team_key_owner('i3-revoga.localhost',cookie))
           AND NOT enroll_team('i3-revoga.localhost',decode(invitation,'hex'),colleague)
           AND EXISTS (SELECT FROM login_candidate('antiga@example.test') WHERE password_hash=previous)
        FROM challenges;
        ROLLBACK")" = t

    # A contenção é confirmada antes de consultar a evidência. Falha de leitura
    # ou da etapa seguinte mantém ambas as lojas fechadas no auxiliar.
    restored "$access_context
        UPDATE store_hosts SET active=false,suspension_reason='security'
        WHERE host IN ('i3-revoga.localhost','d7-retida.localhost');
        UPDATE members SET active=false,can_edit=false,
            password_hash=CASE WHEN email='antiga@example.test' THEN '!pending' ELSE password_hash END
        WHERE store_id=current_setting('app.store_id')::uuid;
        DELETE FROM team_passkeys WHERE store_id=current_setting('app.store_id')::uuid;
        COMMIT"
    # Simular a falta da fonte, a falta da análise independente e um registro truncado.
    # A última contraprova tem o parecer, mas falta a última revogação no diário.
    cut -d '|' -f 1-12 "$work/access-journal" > "$work/access-partial"
    for proof in "$work/access-missing" "$work/access-journal" "$work/access-partial"; do
        if test "$proof" = "$work/access-partial"; then
            printf '%s|presencial|confirmada@example.test\n' "$(cat "$work/access-ids")" > "$work/access-reviewed"
        fi
        if access_reconcile "$proof"; then
            echo 'I3 · Uma fonte insuficiente permitiu a reabertura.' >&2
            exit 1
        else
            test "$?" = 40
        fi
        test "$(restored "$access_context
            SET LOCAL ROLE grade_app;
            SELECT resolve_active_host('i3-revoga.localhost') IS NULL
               AND resolve_active_host('d7-retida.localhost') IS NULL
               AND NOT EXISTS (SELECT FROM login_candidate('antiga@example.test'))
               AND NOT EXISTS (SELECT FROM login_candidate('revogada@example.test'))
               AND NOT EXISTS (SELECT FROM issue_recovery('i3-revoga.localhost',
                                     'antiga@example.test',decode(recovery,'hex')))
            FROM challenges;
            ROLLBACK")" = t
    done
    echo 'I3 · Sem prova suficiente, lojas isoladas, autenticação e recuperação bloqueadas.'

    # Parecer presencial de teste e diário completo referem-se ao mesmo incidente.
    access_reconcile "$work/access-journal"
    test "$(restored "$access_context
        SET LOCAL ROLE grade_app;
        SELECT NOT EXISTS (SELECT FROM login_candidate('antiga@example.test'))
           AND EXISTS (SELECT FROM login_candidate('confirmada@example.test')
                       WHERE password_hash=locked AND password_hash<>previous)
           AND NOT EXISTS (SELECT FROM issue_recovery('i3-revoga.localhost',
                                'antiga@example.test',decode(recovery,'hex')))
        FROM challenges;
        COMMIT")" = t
    test "$(restored "$access_context
        SET LOCAL ROLE grade_app;
        SELECT recipient='confirmada@example.test' FROM challenges,
            issue_recovery('i3-revoga.localhost','confirmada@example.test',decode(recovery,'hex'));
        SELECT consume_recovery('i3-revoga.localhost',decode(recovery,'hex'),reset_to)
           ='confirmada@example.test' FROM challenges;
        SELECT consume_recovery('i3-revoga.localhost',decode(recovery,'hex'),previous)
            IS NULL FROM challenges;
        COMMIT")" = "$(printf 't\nt\nt')"

    access_reconcile "$work/access-journal"
    test "$(restored "$access_context
        SET LOCAL ROLE grade_app;
        INSERT INTO sessions(store_id,actor,token,csrf)
            SELECT current_setting('app.store_id')::uuid,actor,gen_random_uuid()::text,gen_random_uuid()::text
            FROM challenges CROSS JOIN LATERAL (VALUES
                ('confirmada@example.test',reset_to),('revogada@example.test',colleague)
            ) AS v(mailbox,encoded) CROSS JOIN LATERAL login_candidate(mailbox)
            WHERE password_hash=encoded AND password_hash<>previous;
        SELECT resolve_active_host('i3-revoga.localhost')=current_setting('app.store_id')::uuid
            AND resolve_active_host('d7-retida.localhost') IS NULL
            AND NOT EXISTS(SELECT FROM sessions WHERE token=cookie)
            AND NOT enroll_team('i3-revoga.localhost',decode(invitation,'hex'),colleague)
            AND EXISTS(SELECT FROM sessions s JOIN members m USING(store_id,actor)
                       WHERE m.email='revogada@example.test' AND NOT m.can_edit)
            AND EXISTS(SELECT FROM sessions s JOIN members m USING(store_id,actor)
                       CROSS JOIN LATERAL team_key_owner('i3-revoga.localhost',s.token) k
                       WHERE m.email='confirmada@example.test' AND m.can_edit
                             AND k.actor=m.actor AND k.credential IS NULL)
        FROM challenges;
        ROLLBACK")" = t
    test "$(restored "SELECT count(*)=1 AND bool_and(reason='consumed' AND proof IS NULL)
          FROM password_recoveries WHERE store_id='00000000-0000-0000-0000-000000070001'")" = t
    rm -f /tmp/rehearsal-access
    echo 'I3 · Sessão e convite recusados. Após novo login, ex-editora só lê. Outra vitrine continua suspensa.'
    echo 'D7 · Credencial, fator e canal antigos recusados. Titular recuperada uma vez pelo canal reconfirmado.'
)
