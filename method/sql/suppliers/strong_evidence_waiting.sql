-- Strong evidence, no answer yet: the claims most worth chasing.
SELECT supplier_code, COUNT(*) AS claim_count, ROUND(SUM(claim_amount), 2) AS open_amount
FROM supplier_recovery
WHERE status = 'PENDING' AND evidence_quality = 'STRONG'
GROUP BY supplier_code
ORDER BY open_amount DESC
