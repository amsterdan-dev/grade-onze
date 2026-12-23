-- Each approval is immutable. The archived identity also includes the grid.
SELECT DISTINCT jsonb_build_array(a.store_id, a.campaign_id, p->>'id',
    p->>'revision', a.receipt->>'grid_revision', p->>'group',
    a.versions->(p->>'group')->>'sponsor', c.rules->'art'->>(p->>'group'))
FROM artwork_records a
JOIN campaigns c ON (c.store_id,c.id)=(a.store_id,a.campaign_id)
CROSS JOIN LATERAL jsonb_array_elements(a.receipt->'proofs') p
WHERE a.receipt->>'action'='approve'
ORDER BY 1;
