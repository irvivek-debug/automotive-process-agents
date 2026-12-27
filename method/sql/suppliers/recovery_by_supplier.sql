SELECT supplier_code, COUNT(*) AS claim_count, ROUND(SUM(claim_amount), 2) AS claim_amount,
       ROUND(SUM(recovered_amount), 2) AS recovered_amount,
       ROUND(100 * try_divide(SUM(recovered_amount), SUM(claim_amount)), 1) AS recovered_pct
FROM supplier_recovery
GROUP BY supplier_code
ORDER BY claim_amount DESC
