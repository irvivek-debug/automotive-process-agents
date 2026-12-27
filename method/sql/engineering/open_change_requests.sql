-- Age is counted to the newest request in the data, so the sample gives the same answer every day.
WITH latest AS (SELECT MAX(raised_on) AS as_of FROM eng_change_requests)
SELECT r.state, COUNT(*) AS request_count, ROUND(AVG(datediff(l.as_of, r.raised_on)), 1) AS mean_age_days,
       MAX(datediff(l.as_of, r.raised_on)) AS oldest_days
FROM eng_change_requests r CROSS JOIN latest l
WHERE r.state IN ('SUBMITTED', 'IN_REVIEW', 'CCB_SCHEDULED')
GROUP BY r.state
ORDER BY oldest_days DESC
