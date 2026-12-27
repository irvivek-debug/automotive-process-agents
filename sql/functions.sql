CREATE OR REPLACE FUNCTION vehicle_history(wanted_vin STRING COMMENT 'The full vehicle number')
RETURNS TABLE (event_date DATE, event STRING, detail STRING, amount DOUBLE)
COMMENT 'Build, failed bolts and warranty claims for one vehicle, oldest first'
RETURN
  SELECT CAST(production_date AS DATE), 'Built', concat(plant_id, ' ', line_id), CAST(NULL AS DOUBLE) FROM mfg_vehicles WHERE vin = wanted_vin
  UNION ALL
  SELECT CAST(timestamp AS DATE), 'Failed bolt', concat(station_id, ' at ', actual_torque, ' Nm'), CAST(NULL AS DOUBLE) FROM mfg_torque_logs WHERE vin = wanted_vin AND status = 'FAIL'
  UNION ALL
  SELECT CAST(claim_date AS DATE), 'Warranty claim', defect_code, approved_amount FROM warranty_claims WHERE vin = wanted_vin;
