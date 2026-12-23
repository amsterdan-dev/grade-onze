#!/bin/sh
# The manifests are trusted input kept separately from the files under test.
valid_copy() (
    test -s "$2" || exit 1
    (cd "$1" && sha256sum -c -) < "$2" >/dev/null 2>&1
)
common_point() {
    if valid_copy "$1" "$2"; then
        echo grade_recovery
    elif valid_copy "$1" "$3"; then
        echo grade_prior
    else
        echo "I6 · nenhum ponto comum comprovado" >&2
        return 1
    fi
}
loss_limit() {
    test "$1" -ge 0 && test "$1" -le 900
}
# The clock is simulated. Each timestamp belongs to a named restore point.
lost_seconds() (
    case "$1" in grade_recovery|grade_prior) ;; *) exit 1 ;; esac
    at=$(cat "$work/$1.seconds")
    test "$at" -le "$2" || exit 1
    echo "$(($2-at))"
)
archive_boundary() (
    # Force rotation to keep tests deterministic on a quiet server. Do not
    # count the open segment toward RPO, even if the source still has it.
    closed=$(source_sql "SELECT pg_walfile_name(pg_switch_wal())")
    attempt=0
    until test -f "$PGDATA/pg_wal/archive_status/$closed.done"; do
        attempt=$((attempt+1))
        test "$attempt" -lt 45 || { echo "WAL não arquivado a tempo" >&2; exit 1; }
        sleep 1
    done
    test -s "/tmp/archive/$closed"
    echo "$closed"
)
archive_seed() (
    umask 077
    mkdir "$work" "$work/vault"
    pg_basebackup -U setup -D "$data" -X stream -c fast
    pg_verifybackup "$data"
    source_sql "SELECT pg_create_restore_point('grade_prior')" > "$work/first-lsn"
    echo $((9*3600+50*60)) > "$work/grade_prior.seconds"
    first=$(archive_boundary)
    # A real, intermediate transaction belongs to neither boundary.
    source_sql "CREATE SCHEMA rehearsal_log;
        REVOKE ALL ON SCHEMA rehearsal_log FROM PUBLIC;
        CREATE TABLE rehearsal_log.marker(id int PRIMARY KEY);
        INSERT INTO rehearsal_log.marker VALUES(1)"
    middle=$(archive_boundary)
    test "$first" != "$middle"
    echo "$first" > "$work/first"
    echo "$middle" > "$work/middle"
)
save_art() (
    count=0
    total=0
    while read -r name payload; do
        if test "$name" = END; then total=$payload; break; fi
        case "$name" in *[!0-9a-z.-]*|.*|'') exit 1 ;; esac
        test ! -e "$work/vault/$name"
        printf %s "$payload" | base64 -d > "$work/vault/$name"
        test -s "$work/vault/$name"
        count=$((count+1))
    done < /tmp/grade-proofs
    test "$count" -gt 0
    test "$total" -eq "$count"
    echo "I6 · $count faces de arte aprovadas no inventário."
)
expected_art() {
    "$1" "SELECT DISTINCT a.store_id::text||'-'||a.campaign_id::text||'-'||(p->>'id')
       ||'.'||(p->>'revision')||'.'||(a.receipt->>'grid_revision')||'.'||face||'.svg'
       FROM artwork_records a CROSS JOIN LATERAL jsonb_array_elements(a.receipt->'proofs') p
       CROSS JOIN unnest(ARRAY['front','back']) face WHERE a.receipt->>'action'='approve'"
}
inventory_matches() (
    cd "$work/vault" || exit 1
    test -s "$work/expected-art" && test -s "$work/required-wal" || exit 1
    printf '%s\n' *.svg | LC_ALL=C sort > "$work/observed"
    cmp -s "$work/observed" "$work/expected-art" || exit 1
    while read -r f; do test -s "$f" || exit 1; done < "$work/required-wal"
)
seal_archive() (
    first=$(cat "$work/first")
    middle=$(cat "$work/middle")
    last=$(archive_boundary)
    test "$middle" != "$last"
    save_art
    expected_art source_sql > "$work/approved"
    LC_ALL=C sort "$work/approved" > "$work/expected-art"
    # Derive the required WAL names from the LSN range, independently of
    # the files present on the archive side. One timeline per fresh cluster.
    source_sql "WITH bounds AS (
        SELECT pg_size_bytes(current_setting('wal_segment_size')) AS bytes,
        pg_wal_lsn_diff('$(cat "$work/first-lsn")','0/0') AS l,
        pg_wal_lsn_diff('$(cat "$work/last-lsn")','0/0') AS r)
        SELECT pg_walfile_name('0/0'::pg_lsn+(n*bytes+1)::numeric)
        FROM bounds, generate_series(floor(l/bytes)::bigint,floor(r/bytes)::bigint) n" > "$work/required-wal"
    grep -Fxq "$middle" "$work/required-wal"
    grep -Fxq "$last" "$work/required-wal"
    for file in /tmp/archive/????????????????????????; do
        test -s "$file"
        cp "$file" "$work/vault/"
    done
    cd "$work/vault"
    inventory_matches
    # Omission before a manifest is built must fail independently of checksums.
    face=$(head -n 1 "$work/expected-art")
    mv "$face" "$work/pending"
    if inventory_matches; then exit 1; fi
    mv "$work/pending" "$face"
    mv "$middle" "$work/pending"
    if inventory_matches; then exit 1; fi
    mv "$work/pending" "$middle"
    inventory_matches
    test -s "$middle" && test -s "$last" && test -s "$first" || exit 1
    for f in ????????????????????????; do
        sha256sum "$f"
        test "$f" != "$first" || break
    done > "$work/prior"
    sha256sum ???????????????????????? *.svg > "$work/latest"
)
agent_offline() (
    # A quiet source loses the open segment. Even a subsequent local archive
    # cannot improve the remote recovery point until its transfer is verified.
    unconfirmed=$(source_sql "SELECT pg_walfile_name(pg_current_wal_flush_lsn())")
    test ! -e "$work/vault/$unconfirmed"
    newer=$(archive_boundary)
    test -s "/tmp/archive/$newer"
    test ! -e "$work/vault/$newer"
    test "$(common_point "$work/vault" "$work/latest" "$work/prior")" = grade_recovery
    echo "I6 · segmento novo retido na origem. A cópia confirmada não avançou."
)
exercise_archive() (
    cd "$work"
    loss=$((10*3600+12*60))
    best=$(common_point vault latest prior)
    test "$best" = grade_recovery
    nominal=$(lost_seconds "$best" "$loss")
    loss_limit "$nominal"
    middle=$(cat middle)
    mv "vault/$middle" .
    selected=$(common_point vault latest prior)
    test "$selected" = grade_prior
    gap=$(lost_seconds "$selected" "$loss")
    if loss_limit "$gap"; then exit 1; fi
    mv "$middle" vault/
    # Different approved revisions of the *same* proof, not different designs.
    # A grid can change while the approved artwork revision stays the same.
    # Select a pair with two genuinely different artwork revisions.
    sample=$(printf '%s\n' vault/*.front.svg | cut -d. -f1,2 | sort -u |
        cut -d. -f1 | uniq -d | head -n 1)
    test -n "$sample"
    old=$(printf '%s\n' "$sample".*.front.svg | sort -t. -k2,2n | head -n 1)
    missing=$(printf '%s\n' "$sample".*.front.svg | sort -t. -k2,2n | tail -n 1)
    test "$(echo "$old" | cut -d. -f2)" != "$(echo "$missing" | cut -d. -f2)"
    test -s "$old"
    mv "$missing" absent
    selected=$(common_point vault latest prior)
    test "$selected" = grade_prior
    incomplete=$(lost_seconds "$selected" "$loss")
    if loss_limit "$incomplete"; then exit 1; fi
    cp "$old" "$missing"
    test "$(common_point vault latest prior)" = grade_prior
    mv absent "$missing"
    first=$(cat first)
    mv "vault/$first" .
    if common_point vault latest prior 2>/dev/null; then exit 1; fi
    mv "$first" vault/
    test "$(common_point vault latest prior)" = grade_recovery
    # The same archive ages without a single additional customer request.
    idle=$(lost_seconds "$best" $((loss+4*60)))
    if loss_limit "$idle"; then exit 1; fi
    echo "I6 · perda simulada de $nominal s. Lacuna de WAL $gap s, arte ausente $incomplete s, transferência interrompida $idle s. Acima da meta ou sem ponto, bloqueio."
)
prove_prior() (
    # A checksum alone does not prove PostgreSQL can actually recover.
    prior_data="$work/fallback"
    cp -R "$data" "$prior_data"
    cat >> "$prior_data/postgresql.auto.conf" <<EOF
listen_addresses = ''
unix_socket_directories = '$work'
port = 55432
archive_mode = off
restore_command = 'cp $work/vault/%f %p'
recovery_target_name = 'grade_prior'
recovery_target_action = 'promote'
EOF
    touch "$prior_data/recovery.signal"
    pg_ctl -w -t 50 -D "$prior_data" -l "$work/prior.log" start
    trap 'pg_ctl -w -D "$prior_data" -m fast stop' EXIT
    attempt=0
    while [ "$(restored 'SELECT pg_is_in_recovery()')" = t ]; do
        attempt=$((attempt+1))
        test "$attempt" -lt 50 || exit 1
        sleep 1
    done
    test "$(restored "SELECT to_regclass('rehearsal_log.marker') IS NULL
        AND NOT EXISTS(SELECT FROM artwork_records)")" = t
    echo 'I6 · PostgreSQL recuperado no ponto anterior, sem as transações posteriores.'
)
