-- Run once as an owner of the schema, after the setup job. Replace the catalog and the three group names.
-- readers: people who ask questions. approvers: people who sign. runner: the identity that runs the checks job.
-- cx_customers, cx_registrations and mkt_leads hold made-up names, emails and phone numbers. finance_credit_scores holds made-up credit data.
-- Nobody below gets those tables except the runner, which needs them for its checks.
USE CATALOG my_catalog;
USE SCHEMA automotive_agents;
GRANT USE CATALOG ON CATALOG my_catalog TO `readers`;
GRANT USE CATALOG ON CATALOG my_catalog TO `approvers`;
GRANT USE CATALOG ON CATALOG my_catalog TO `runner`;
GRANT USE SCHEMA ON SCHEMA automotive_agents TO `readers`;
GRANT USE SCHEMA ON SCHEMA automotive_agents TO `approvers`;
GRANT USE SCHEMA ON SCHEMA automotive_agents TO `runner`;
GRANT SELECT ON TABLE change_facts TO `readers`;
GRANT SELECT ON TABLE change_metrics TO `readers`;
GRANT SELECT ON TABLE claim_facts TO `readers`;
GRANT SELECT ON TABLE open_proposals TO `readers`;
GRANT SELECT ON TABLE recovery_facts TO `readers`;
GRANT SELECT ON TABLE supplier_recovery_metrics TO `readers`;
GRANT SELECT ON TABLE torque_facts TO `readers`;
GRANT SELECT ON TABLE torque_metrics TO `readers`;
GRANT SELECT ON TABLE warranty_metrics TO `readers`;
GRANT EXECUTE ON FUNCTION vehicle_history TO `readers`;
GRANT SELECT ON TABLE open_proposals TO `approvers`;
GRANT SELECT ON TABLE check_results TO `approvers`;
GRANT SELECT, MODIFY ON TABLE decisions TO `approvers`;
GRANT SELECT ON SCHEMA automotive_agents TO `runner`;
GRANT MODIFY ON TABLE check_results TO `runner`;
GRANT MODIFY ON TABLE proposals TO `runner`;
-- The runner is never given MODIFY on decisions, so the job cannot approve its own proposal.
