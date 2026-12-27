-- Follows a failed bolt on the line to a warranty claim on the same vehicle.
WITH failed AS (SELECT vin, MIN(station_id) AS station_id, COUNT(*) AS failed_bolts FROM mfg_torque_logs WHERE status = 'FAIL' GROUP BY vin)
SELECT f.vin, f.station_id, f.failed_bolts, COUNT(c.claim_id) AS claim_count,
       ROUND(COALESCE(SUM(c.approved_amount), 0), 2) AS claim_amount
FROM failed f
LEFT JOIN warranty_claims c ON c.vin = f.vin
GROUP BY f.vin, f.station_id, f.failed_bolts
ORDER BY claim_amount DESC, f.vin
