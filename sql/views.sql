-- One row per claim, with the vehicle it belongs to. No customer details.
CREATE OR REPLACE VIEW claim_facts AS
SELECT c.claim_id, c.vin, c.claim_date, c.defect_code, c.approved_amount, c.parts_cost, c.labor_cost,
       v.plant_id, v.program_id, t.trim_name, a.audit_decision
FROM warranty_claims c
JOIN mfg_vehicles v ON v.vin = c.vin
JOIN planning_trims t ON t.trim_id = v.trim_id
LEFT JOIN warranty_claim_audits a ON a.claim_id = c.claim_id;
CREATE OR REPLACE VIEW recovery_facts AS
SELECT r.recovery_id, r.claim_id, r.supplier_code, r.status, r.evidence_quality, r.claim_amount, r.recovered_amount, c.claim_date
FROM supplier_recovery r
JOIN warranty_claims c ON c.claim_id = r.claim_id;
CREATE OR REPLACE VIEW torque_facts AS
SELECT l.log_id, l.vin, l.station_id, l.target_torque, l.actual_torque, l.status, CAST(l.timestamp AS DATE) AS reading_date, v.plant_id, v.line_id
FROM mfg_torque_logs l
JOIN mfg_vehicles v ON v.vin = l.vin;
CREATE OR REPLACE VIEW change_facts AS
SELECT ecr_id, part_id, reason_category, state, raised_on, resolved_on, cycle_time_days
FROM eng_change_requests;
-- The warranty trace that 54 catalogued agents read: from the plant and the bolt to the claim and the supplier.
CREATE OR REPLACE VIEW gold_manufacturing_warranty_trace AS
SELECT c.claim_id, c.vin, v.plant_id, v.line_id, v.production_date, v.program_id, v.battery_batch_id, COALESCE(b.failed_bolts, 0) AS failed_bolts, b.failed_station_id,
       c.claim_date, c.defect_code, c.approved_amount, f.failure_mode_id, f.part_id, r.supplier_code, r.status AS recovery_status
FROM warranty_claims c
JOIN mfg_vehicles v ON v.vin = c.vin
LEFT JOIN (SELECT vin, COUNT(*) AS failed_bolts, MIN(station_id) AS failed_station_id FROM mfg_torque_logs WHERE status = 'FAIL' GROUP BY vin) b ON b.vin = c.vin
LEFT JOIN claim_failure_attribution f ON f.claim_id = c.claim_id
LEFT JOIN supplier_recovery r ON r.claim_id = c.claim_id;
