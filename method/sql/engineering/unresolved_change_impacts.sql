SELECT i.eco_id, e.state, COUNT(*) AS unresolved_impacts
FROM eng_change_impacts i
JOIN eng_eco_ext e ON e.eco_id = i.eco_id
WHERE i.resolved = 0
GROUP BY i.eco_id, e.state
ORDER BY unresolved_impacts DESC, i.eco_id
