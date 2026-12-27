-- A safety rule: fixed limit, no model involved.
SELECT vin, MAX(cell_temp) AS max_cell_temp_c, COUNT(*) AS hot_readings, MAX(active_dtc) AS fault_code
FROM connected_telemetry
WHERE cell_temp >= :limit_c
GROUP BY vin
ORDER BY max_cell_temp_c DESC, vin
