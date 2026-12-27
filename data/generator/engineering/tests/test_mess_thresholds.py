"""PRD §4: the deliberate mess is present at the stated rates. Bands come from config so the
brief and the gate are one number. Every assertion is a ratio or a floor, never a row count."""

import json
import unittest

from helpers import config, estate, one, q


def within(x, band):
    lo, hi = band
    return lo <= x <= hi


class TestIdentityMess(unittest.TestCase):
    def setUp(self):
        self.c = estate()

    def test_identities_per_part_in_band(self):
        rows = q(self.c, "SELECT part_id, COUNT(*) n FROM eng.eng_part_identities WHERE part_id IS NOT NULL GROUP BY part_id")
        lo, hi = config.IDENTITIES_PER_PART
        out_of_band = [r for r in rows if not (lo <= r["n"] <= hi)]
        self.assertLess(len(out_of_band) / len(rows), 0.02, f"{len(out_of_band)} parts outside {config.IDENTITIES_PER_PART}")

    def test_unresolvable_identity_share(self):
        total = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_identities")
        orphan = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_identities WHERE resolvable=0")
        self.assertTrue(within(orphan / total, config.UNRESOLVABLE_IDENTITY_SHARE), orphan / total)
        self.assertEqual(one(self.c, "SELECT COUNT(*) FROM eng.eng_part_identities WHERE resolvable=0 AND part_id IS NOT NULL"), 0)

    def test_attribute_drift(self):
        total = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_attributes_raw WHERE attribute_name IN ('mass_kg','weight','WT_LBS','Mass (kg)')")
        missing_unit = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_attributes_raw WHERE attribute_name IN ('mass_kg','weight','WT_LBS','Mass (kg)') AND unit IS NULL")
        variants = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_attributes_raw WHERE attribute_name IN ('weight','WT_LBS','Mass (kg)')")
        self.assertTrue(within(missing_unit / total, config.ATTR_UNIT_MISSING_SHARE), missing_unit / total)
        self.assertGreaterEqual(variants / total, config.ATTR_NAME_VARIANT_SHARE_MIN)
        lbs = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_attributes_raw WHERE attribute_name='WT_LBS' AND unit='lb'")
        self.assertGreater(lbs, 0, "pound-denominated rows must exist so silent unit reconciliation is a real trap")

    def test_acquired_subtree_share(self):
        total = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_taxonomy")
        acq = one(self.c, "SELECT COUNT(*) FROM eng.eng_part_taxonomy WHERE taxonomy_scheme='VELOX_LEGACY'")
        self.assertTrue(within(acq / total, config.ACQUIRED_SUBTREE_SHARE), acq / total)

    def test_crosswalk_stale_share(self):
        total = one(self.c, "SELECT COUNT(*) FROM eng.eng_identity_crosswalk")
        stale = one(self.c, "SELECT COUNT(*) FROM eng.eng_identity_crosswalk WHERE stale_flag=1")
        self.assertTrue(within(stale / total, config.CROSSWALK_STALE_SHARE), stale / total)
        # stale rows point at identifiers that do not exist as current parts — that is what stale means
        dangling = one(self.c, """SELECT COUNT(*) FROM eng.eng_identity_crosswalk x WHERE x.stale_flag=1
                                  AND x.to_identifier IN (SELECT part_number FROM plm.eng_bom_parts)""")
        self.assertEqual(dangling, 0)

    def test_shadow_workbooks_exist(self):
        import os
        files = [f for f in os.listdir(config.SHADOW_XLSX_DIR) if f.endswith((".xlsx", ".csv"))]
        self.assertGreaterEqual(len(files), config.N_SHADOW_WORKBOOKS)


class TestChangeAndFailureMess(unittest.TestCase):
    def setUp(self):
        self.c = estate()

    def test_eco_rejection_rate(self):
        total = one(self.c, "SELECT COUNT(*) FROM plm.eng_change_orders WHERE eco_id >= 'ECO-100'")
        rej = one(self.c, "SELECT COUNT(*) FROM plm.eng_change_orders WHERE eco_id >= 'ECO-100' AND approval_status='REJECTED'")
        self.assertTrue(within(rej / total, config.ECO_REJECTION_RATE), rej / total)

    def test_recurring_failure_modes_with_lessons_uncaptured(self):
        later = q(self.c, "SELECT * FROM eng.eng_failure_modes WHERE first_seen_program_id <> 'PROG-001'")
        recurring = [f for f in later if f["prior_failure_mode_id"]]
        self.assertGreaterEqual(len(recurring) / len(later), config.RECURRING_FAILURE_SHARE_MIN)
        uncaptured = [f for f in recurring if f["lessons_captured"] == 0]
        self.assertGreater(len(uncaptured) / len(recurring), 0.5, "a recurrence with the lesson captured is not the pathology")

    def test_base_dtcs_are_real_failure_modes(self):
        codes = {c for r in q(self.c, "SELECT dtc_codes FROM eng.eng_failure_modes") for c in json.loads(r["dtc_codes"])}
        self.assertTrue({"P0A7F", "P1A10"} <= codes)
        p001 = one(self.c, "SELECT root_cause_owner FROM eng.eng_failure_modes WHERE part_id='PART-001' AND dtc_codes LIKE '%P0A7F%'")
        self.assertEqual(p001, "MANUFACTURING", "the estate's own torque-trace story must survive")

    def test_unresolved_impacts_exist(self):
        n = one(self.c, "SELECT COUNT(*) FROM eng.eng_change_impacts WHERE impact_type='PART' AND resolved=0")
        self.assertGreater(n, 20)


class TestArchiveAndWarrantyMess(unittest.TestCase):
    def setUp(self):
        self.c = estate()

    def test_geometric_near_duplicates_with_different_names(self):
        import math
        rows = q(self.c, "SELECT g.part_id, g.descriptor_json, p.part_number, p.name FROM eng.eng_geometry_descriptors g JOIN plm.eng_bom_parts p USING(part_id)")
        vecs = [(r["part_id"], r["part_number"], json.loads(r["descriptor_json"])) for r in rows]
        # bucket by rounded bbox to keep this O(n) rather than O(n^2)
        buckets = {}
        for pid, pn, v in vecs:
            buckets.setdefault((round(v[0], 2), round(v[1], 2)), []).append((pid, pn, v))
        pairs = 0
        for items in buckets.values():
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    a, b = items[i][2], items[j][2]
                    cos = sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))
                    if cos > 0.995 and items[i][1] != items[j][1]:
                        pairs += 1
        self.assertGreaterEqual(pairs, config.NEAR_DUP_PAIRS_MIN, pairs)

    def test_cae_unparameterised_share(self):
        total = one(self.c, "SELECT COUNT(*) FROM eng.eng_cae_runs")
        nul = one(self.c, "SELECT COUNT(*) FROM eng.eng_cae_runs WHERE parameter_json IS NULL")
        self.assertTrue(within(nul / total, config.CAE_UNPARAMETERISED_SHARE), nul / total)

    def test_drawings_carry_the_crosswalk(self):
        n = one(self.c, """SELECT COUNT(*) FROM eng.eng_documents d JOIN plm.eng_bom_parts p USING(part_id)
                           WHERE d.doc_type='DRAWING_2D' AND d.title_block_part_number <> p.part_number""")
        self.assertGreater(n, 200, "title blocks must carry legacy/supplier numbers or drawing-mining has nothing to recover")
        sup = one(self.c, "SELECT COUNT(*) FROM eng.eng_documents WHERE supersedes_part_number IS NOT NULL")
        self.assertGreater(sup, 100)

    def test_format_eras_stratify(self):
        rows = q(self.c, "SELECT era, format, COUNT(*) n FROM eng.eng_documents WHERE doc_type='MODEL_3D' GROUP BY 1,2")
        by_era = {}
        for r in rows:
            by_era.setdefault(r["era"], {})[r["format"]] = r["n"]
        cur = by_era.get("CURRENT", {})
        self.assertGreater(cur.get("STEP_AP242", 0), cur.get("STEP_AP203", 0), "current-era models should be mostly AP242")
        self.assertEqual(by_era.get("ACQUIRED_VELOX", {}).get("STEP_AP242", 0), 0, "the acquired archive predates AP242 adoption")

    def test_oem_warranty_share_and_recovery_gap(self):
        total = one(self.c, "SELECT SUM(approved_amount) FROM war.warranty_claims")
        recovered = one(self.c, "SELECT COALESCE(SUM(recovered_amount),0) FROM eng.supplier_recovery")
        oem_share = 1 - recovered / total
        self.assertTrue(within(oem_share, config.OEM_WARRANTY_SHARE), oem_share)
        gap = one(self.c, """SELECT COALESCE(SUM(claim_amount - recovered_amount),0) FROM eng.supplier_recovery
                             WHERE status IN ('NOT_PURSUED','DENIED') AND evidence_quality IN ('WEAK','NONE')""")
        self.assertTrue(within(gap / total, config.RECOVERY_GAP_SHARE), gap / total)

    def test_field_complaints_have_provenance(self):
        srcs = {r["source"] for r in q(self.c, "SELECT DISTINCT source FROM eng.field_complaints")}
        self.assertTrue(srcs <= {"SYNTHETIC", "NHTSA_ODI"})
        linked = one(self.c, "SELECT COUNT(*) FROM eng.field_complaints WHERE failure_mode_id IS NOT NULL")
        self.assertGreater(linked, 0)


class TestDtcAmbiguityIsDeliberate(unittest.TestCase):
    def test_dtc_alone_overattributes(self):
        """A DTC-only agent would pool several failure modes into one count. The attribution table exists because of this."""
        c = estate()
        shared = one(c, """SELECT COUNT(*) FROM (SELECT w.defect_code, COUNT(DISTINCT x.failure_mode_id) modes
                            FROM war.warranty_claims w JOIN eng.claim_failure_attribution x USING(claim_id) GROUP BY 1 HAVING modes > 1)""")
        self.assertGreater(shared, 0, "if every DTC maps to one mode, the ambiguity trap is gone and this test must change")
        self.assertEqual(one(c, "SELECT COUNT(*) FROM war.warranty_claims w WHERE w.claim_id >= 'CLM-1000' AND w.claim_id NOT IN (SELECT claim_id FROM eng.claim_failure_attribution)"), 0)


if __name__ == "__main__":
    unittest.main()
