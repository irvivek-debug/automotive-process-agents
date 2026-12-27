-- Claims an audit rule has held, by rule. Someone has to pay or reject each one.
SELECT a.rule_triggered, COUNT(*) AS claim_count, ROUND(SUM(c.approved_amount), 2) AS claim_amount
FROM warranty_claim_audits a
JOIN warranty_claims c ON c.claim_id = a.claim_id
WHERE a.audit_decision = 'AUDIT_HOLD'
GROUP BY a.rule_triggered
ORDER BY claim_amount DESC
