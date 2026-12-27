-- Vehicles without a claim stay in the bottom of the fraction.
SELECT v.program_id, COUNT(DISTINCT v.vin) AS vehicles_built, COUNT(c.claim_id) AS claim_count,
       ROUND(100 * COUNT(c.claim_id) / COUNT(DISTINCT v.vin), 1) AS claims_per_100_vehicles
FROM mfg_vehicles v
LEFT JOIN warranty_claims c ON c.vin = v.vin
GROUP BY v.program_id
ORDER BY claims_per_100_vehicles DESC
