"""Every user story's join path returns rows with a real signal — the whole point of the layer.
A story whose join is empty is a story the agents cannot answer, however good the model is."""

import unittest

from helpers import estate, one, q


class TestUserStoryJoins(unittest.TestCase):
    def setUp(self):
        self.c = estate()

    def test_u1_ecr_to_eco_to_impacts_to_programmes_and_docs(self):
        rows = q(self.c, """
            SELECT r.ecr_id, o.eco_id, COUNT(DISTINCT CASE WHEN i.impact_type='PART' THEN i.target_ref END) parts,
                   COUNT(DISTINCT CASE WHEN i.impact_type='PROGRAM' THEN i.target_ref END) programmes,
                   COUNT(DISTINCT CASE WHEN i.impact_type='DOCUMENT' THEN i.target_ref END) docs,
                   COUNT(DISTINCT CASE WHEN i.impact_type='CERTIFICATION' THEN i.target_ref END) certs
            FROM eng.eng_change_requests r JOIN eng.eng_eco_ext e ON e.ecr_id=r.ecr_id
            JOIN plm.eng_change_orders o ON o.eco_id=e.eco_id
            JOIN eng.eng_change_impacts i ON i.eco_id=o.eco_id
            GROUP BY 1,2 HAVING parts>=2 AND programmes>=1 AND docs>=1""")
        self.assertGreater(len(rows), 100)
        self.assertGreater(sum(1 for r in rows if r["certs"] > 0), 20, "some changes must touch a certified position")

    def test_u2_unresolved_parts_are_named_not_hidden(self):
        rows = q(self.c, """
            SELECT i.eco_id, i.target_ref FROM eng.eng_change_impacts i
            WHERE i.impact_type='PART' AND i.resolved=0
              AND NOT EXISTS (SELECT 1 FROM eng.eng_part_identities n WHERE n.part_id=i.target_ref AND n.system='SERVICE')""")
        self.assertGreater(len(rows), 20)

    def test_u3_warranty_spike_matches_prior_programme_failure_mode(self):
        rows = q(self.c, """
            SELECT f.failure_mode_id, f.first_seen_program_id, pf.failure_mode_id prior_id, pf.first_seen_program_id prior_prog, COUNT(c.claim_id) claims
            FROM eng.eng_failure_modes f JOIN eng.eng_failure_modes pf ON pf.failure_mode_id=f.prior_failure_mode_id
            JOIN eng.claim_failure_attribution a ON a.failure_mode_id=f.failure_mode_id JOIN war.warranty_claims c ON c.claim_id=a.claim_id
            GROUP BY 1,2,3,4 HAVING claims>0""")
        self.assertGreater(len(rows), 5)
        self.assertTrue(all(r["prior_prog"] != r["first_seen_program_id"] for r in rows))

    def test_u4_effectivity_reaches_the_build_record(self):
        n = one(self.c, """SELECT COUNT(*) FROM eng.eng_effectivity f JOIN mes.mfg_vehicles v ON v.trim_id=f.trim_id AND v.production_date >= f.cut_in_date""")
        m = one(self.c, """SELECT COUNT(*) FROM eng.eng_effectivity f JOIN mes.mfg_vehicles v ON v.trim_id=f.trim_id AND v.production_date <  f.cut_in_date""")
        self.assertGreater(n, 1000)
        self.assertGreater(m, 1000)

    def test_u5_recovery_position_per_supplier(self):
        rows = q(self.c, """
            SELECT s.supplier_code, s.tier_level, COUNT(*) n, SUM(r.claim_amount) claimed, SUM(r.recovered_amount) recovered
            FROM eng.supplier_recovery r JOIN sup.supply_suppliers s ON s.supplier_code=r.supplier_code GROUP BY 1,2""")
        self.assertGreaterEqual(len(rows), 5)
        self.assertTrue(all(r["recovered"] < r["claimed"] for r in rows), "recovery must be partial for every supplier")

    def test_u6_reuse_candidates_via_geometry_and_families(self):
        fams = one(self.c, "SELECT COUNT(*) FROM eng.eng_parametric_families")
        self.assertGreater(fams, 10)
        members = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_master_ext WHERE family_id IS NOT NULL")
        self.assertGreater(members, 100)
        with_geo = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_master_ext e JOIN eng.eng_geometry_descriptors g USING(part_id) WHERE e.family_id IS NOT NULL")
        self.assertEqual(with_geo, members)

    def test_u7_supplier_boundary_and_translation_loss(self):
        rows = q(self.c, """
            SELECT i.eco_id, s.tier_level, d.format FROM eng.eng_change_impacts i
            JOIN plm.eng_bom_parts p ON p.part_id=i.target_ref AND i.impact_type='PART'
            JOIN sup.supply_suppliers s ON s.supplier_code=p.supplier_code
            JOIN eng.eng_documents d ON d.part_id=p.part_id AND d.doc_type='MODEL_3D'
            WHERE s.tier_level=1""")
        formats = {r["format"] for r in rows}
        self.assertTrue({"STEP_AP242", "STEP_AP203"} <= formats, formats)
        self.assertTrue("IGES" in formats or "JT" in formats, "some supplier-owned parts must sit behind lossy formats")

    def test_u8_cae_archive_trainability_is_visible(self):
        rows = q(self.c, "SELECT (parameter_json IS NULL) untrainable, COUNT(*) n FROM eng.eng_cae_runs GROUP BY 1")
        self.assertEqual(len(rows), 2)

    def test_u9_function_to_requirement_to_part_to_test(self):
        full = one(self.c, """
            SELECT COUNT(DISTINCT r.req_id) FROM eng.eng_functions f JOIN eng.eng_requirements r ON r.function_id=f.function_id
            JOIN eng.eng_requirement_links li ON li.req_id=r.req_id AND li.link_type='IMPLEMENTED_BY'
            JOIN eng.eng_requirement_links lv ON lv.req_id=r.req_id AND lv.link_type='VERIFIED_BY'
            JOIN eng.eng_cae_runs c ON c.run_id=lv.target_ref""")
        broken = one(self.c, """
            SELECT COUNT(*) FROM eng.eng_requirements r WHERE NOT EXISTS
              (SELECT 1 FROM eng.eng_requirement_links lv WHERE lv.req_id=r.req_id AND lv.link_type='VERIFIED_BY')""")
        self.assertGreater(full, 100)
        self.assertGreater(broken, 100, "the lost thread must be real: many requirements have no verifying test")
        sw = one(self.c, "SELECT COUNT(*) FROM eng.eng_functions WHERE domain='SW' AND release_cadence_days < 30")
        mech = one(self.c, "SELECT COUNT(*) FROM eng.eng_functions WHERE domain='MECH' AND release_cadence_days > 180")
        self.assertGreater(sw, 0)
        self.assertGreater(mech, 0)

    def test_u10_certification_impacts_map_to_regulatory_requirements(self):
        rows = q(self.c, """
            SELECT DISTINCT i.target_ref regulation, r.market FROM eng.eng_change_impacts i
            JOIN eng.eng_requirements r ON r.regulation=i.target_ref WHERE i.impact_type='CERTIFICATION'""")
        self.assertGreater(len(rows), 3)

    def test_u11_one_queue_two_kinds(self):
        kinds = {r["kind"] for r in q(self.c, "SELECT DISTINCT kind FROM eng.adjudication_queue")}
        self.assertEqual(kinds, {"IDENTITY_MATCH", "MEMORY_CLAIM"})

    def test_u12_agent_claims_carry_provenance_and_status(self):
        rows = q(self.c, "SELECT * FROM eng.agent_claims")
        self.assertGreater(len(rows), 3)
        for r in rows:
            self.assertTrue(r["author_agent"] and r["evidence_refs"] and r["status"] in ("proposed", "corroborated", "accepted", "superseded", "retracted"))

    def test_u13_shadow_spreadsheets_are_harvestable(self):
        import os
        from helpers import config
        files = [f for f in os.listdir(config.SHADOW_XLSX_DIR) if f.endswith(".xlsx")]
        if not files:
            self.skipTest("openpyxl not present; CSV fallback used")
        from openpyxl import load_workbook
        wb = load_workbook(os.path.join(config.SHADOW_XLSX_DIR, files[0]), read_only=True)
        ws = wb.active
        header = [c for c in next(ws.iter_rows(values_only=True))]
        n = sum(1 for _ in ws.iter_rows(values_only=True)) - 1
        self.assertGreater(n, 100)
        self.assertTrue(any(isinstance(h, str) for h in header))

    def test_the_vertical_thread_end_to_end(self):
        """Complaint-shaped failure -> ECR -> ECO -> impacts -> effectivity -> post-cut-in vehicles -> claims."""
        rows = q(self.c, """
            SELECT r.ecr_id, o.eco_id, f.failure_mode_id, e.trim_id, e.cut_in_date,
                   (SELECT COUNT(*) FROM eng.eng_change_impacts i WHERE i.eco_id=o.eco_id) impacts,
                   (SELECT COUNT(*) FROM mes.mfg_vehicles v WHERE v.trim_id=e.trim_id AND v.production_date>=e.cut_in_date) vehicles_after,
                   (SELECT COUNT(*) FROM eng.claim_failure_attribution a JOIN war.warranty_claims c ON c.claim_id=a.claim_id JOIN mes.mfg_vehicles v ON v.vin=c.vin
                     WHERE v.trim_id=e.trim_id AND a.failure_mode_id=f.failure_mode_id) claims_on_mode
            FROM eng.eng_change_requests r JOIN eng.eng_eco_ext x ON x.ecr_id=r.ecr_id
            JOIN plm.eng_change_orders o ON o.eco_id=x.eco_id
            JOIN eng.eng_failure_modes f ON f.failure_mode_id=r.failure_mode_id
            JOIN eng.eng_effectivity e ON e.eco_id=o.eco_id
            WHERE r.reason_category='FIELD_FAILURE' AND o.approval_status='APPROVED'""")
        complete = [r for r in rows if r["impacts"] >= 3 and r["vehicles_after"] > 0 and r["claims_on_mode"] > 0]
        self.assertGreater(len(complete), 20, f"{len(rows)} threads, {len(complete)} complete")


if __name__ == "__main__":
    unittest.main()
