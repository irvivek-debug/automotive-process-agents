SELECT defect_code, COUNT(*) AS claim_count, ROUND(SUM(approved_amount), 2) AS claim_amount,
       ROUND(100 * SUM(approved_amount) / SUM(SUM(approved_amount)) OVER (), 1) AS share_of_cost_pct
FROM warranty_claims
GROUP BY defect_code
ORDER BY claim_amount DESC
