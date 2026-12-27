SELECT station_id, COUNT(*) AS readings, count_if(status = 'FAIL') AS failed,
       ROUND(1000 * count_if(status = 'FAIL') / COUNT(*), 2) AS failed_per_1000,
       ROUND(AVG(actual_torque - target_torque), 3) AS mean_offset_nm
FROM mfg_torque_logs
GROUP BY station_id
ORDER BY failed DESC, station_id
