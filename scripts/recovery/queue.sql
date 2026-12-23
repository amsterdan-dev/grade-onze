-- No DDL on a selling store. The transaction and its private sample disappear together.
BEGIN;
SET LOCAL statement_timeout='15s';
CREATE TEMP TABLE task_sample(state text NOT NULL,attempts int NOT NULL);
INSERT INTO task_sample
SELECT CASE WHEN i%1000=0 THEN 'held' ELSE 'done' END, i%3+1
FROM generate_series(1,100000) AS i;
ANALYZE task_sample;
DO $$
DECLARE
    query text := 'EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
        SELECT count(*), count(*) FILTER(WHERE attempts>=3) FROM task_sample WHERE state=''held''';
    baseline jsonb; indexed jsonb; reversed jsonb; sample bigint;
BEGIN
    EXECUTE query INTO baseline;
    EXECUTE query INTO baseline;
    EXECUTE 'CREATE INDEX queue_sample_idx ON task_sample(attempts) WHERE state=''held''';
    EXECUTE query INTO indexed;
    EXECUTE query INTO indexed;
    EXECUTE 'DROP INDEX pg_temp.queue_sample_idx';
    EXECUTE query INTO reversed;
    SELECT count(*) INTO sample FROM task_sample WHERE state='held';
    IF sample<>100 OR baseline::text LIKE '%queue_sample_idx%'
        OR indexed::text NOT LIKE '%queue_sample_idx%' OR reversed::text LIKE '%queue_sample_idx%'
        OR to_regclass('public.held_platform_tasks') IS NULL
        THEN RAISE EXCEPTION 'Unexpected search plan'; END IF;
    RAISE NOTICE 'Fila 100 de 100000 · antes % ms, com índice % ms, depois de reverter % ms',
        baseline#>>'{0,Execution Time}',indexed#>>'{0,Execution Time}',reversed#>>'{0,Execution Time}';
    RAISE NOTICE 'Blocos locais lidos do cache · antes %, com índice %, após retorno %',
        baseline#>>'{0,Plan,Local Hit Blocks}', indexed#>>'{0,Plan,Local Hit Blocks}',
        reversed#>>'{0,Plan,Local Hit Blocks}';
END $$;
ROLLBACK;
