-- A failure seen on an earlier program, with no lesson recorded.
SELECT f.failure_mode_id, f.part_id, f.first_seen_program_id, f.prior_failure_mode_id, f.severity, f.rpn,
       COUNT(a.claim_id) AS claim_count
FROM eng_failure_modes f
LEFT JOIN claim_failure_attribution a ON a.failure_mode_id = f.failure_mode_id
WHERE COALESCE(f.prior_failure_mode_id, '') <> '' AND f.lessons_captured = 0
GROUP BY ALL
ORDER BY f.rpn DESC, f.failure_mode_id
