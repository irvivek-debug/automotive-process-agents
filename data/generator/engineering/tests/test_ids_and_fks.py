"""Key discipline: one ID format per entity within an era, disjoint ranges from the base rows,
and every foreign key resolves. A join that returns zero rows succeeds silently in SQL; only a
gate like this catches it."""

import re
import unittest

from helpers import config, estate, one, q


class TestIdFormats(unittest.TestCase):
    def setUp(self):
        self.c = estate()

    def test_part_ids_are_exactly_two_eras(self):
        ids = [r["part_id"] for r in q(self.c, "SELECT part_id FROM plm.eng_bom_parts")]
        legacy = [i for i in ids if re.fullmatch(r"PART-\d{3}", i)]
        current = [i for i in ids if re.fullmatch(r"PART-\d{5}", i)]
        self.assertEqual(len(legacy) + len(current), len(ids), "a part_id matches neither era")
        self.assertEqual(len(legacy), 8)
        self.assertGreater(len(current), 1000)
        # no two ids collide modulo zero-padding (the mining key-drift failure)
        self.assertEqual(len({int(i[5:]) for i in current} & {int(i[5:]) for i in legacy}), 0)
        eras = {r["era"] for r in q(self.c, "SELECT DISTINCT era FROM eng.eng_part_master_ext")}
        self.assertEqual(eras, {"LEGACY", "CURRENT"})

    def test_appended_ids_keep_base_width_and_disjoint_range(self):
        for table, col, pat, start in (("plm.eng_change_orders", "eco_id", r"ECO-\d{3}", config.ECO_ID_START),
                                       ("war.warranty_claims", "claim_id", r"CLM-\d{4}", config.CLM_ID_START),
                                       ("war.aftersales_orders", "work_order_id", r"WO-\d{6}", config.WO_ID_START),
                                       ("plm.eng_vehicle_spec_mappings", "mapping_id", r"MAP-\d{4}|MAP-\d{3}", config.MAP_ID_START)):
            ids = [r[col] for r in q(self.c, f"SELECT {col} FROM {table}")]
            bad = [i for i in ids if not re.fullmatch(pat, i)]
            self.assertEqual(bad[:5], [], f"{table}: ids off-format")
            nums = sorted(int(i.split("-")[1]) for i in ids)
            base = [n for n in nums if n < start]
            mine = [n for n in nums if n >= start]
            self.assertGreater(len(base), 0, f"{table}: base rows missing")
            self.assertGreater(len(mine), 0, f"{table}: appended rows missing")
            self.assertEqual(len(set(ids)), len(ids), f"{table}: duplicate ids")


class TestForeignKeys(unittest.TestCase):
    def setUp(self):
        self.c = estate()

    def _orphans(self, sql):
        return one(self.c, sql)

    def test_bom_edges_resolve(self):
        self.assertEqual(self._orphans("""SELECT COUNT(*) FROM eng.eng_bom b LEFT JOIN plm.eng_bom_parts p ON p.part_id=b.child_part_id WHERE p.part_id IS NULL"""), 0)
        roots = self._orphans("""SELECT COUNT(*) FROM eng.eng_bom b LEFT JOIN plm.eng_bom_parts p ON p.part_id=b.parent_part_id
                                  WHERE p.part_id IS NULL AND b.parent_part_id NOT LIKE 'PLATFORM-%' AND b.parent_part_id NOT LIKE 'VEHICLE-%'""")
        self.assertEqual(roots, 0)

    def test_mappings_and_claims_resolve(self):
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM plm.eng_vehicle_spec_mappings m LEFT JOIN plm.eng_bom_parts p ON p.part_id=m.part_id WHERE p.part_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM plm.eng_vehicle_spec_mappings m LEFT JOIN plm.planning_trims t ON t.trim_id=m.trim_id WHERE t.trim_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM war.warranty_claims c LEFT JOIN mes.mfg_vehicles v ON v.vin=c.vin WHERE v.vin IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM war.warranty_claims c LEFT JOIN war.aftersales_orders o ON o.work_order_id=c.work_order_id WHERE o.work_order_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM war.aftersales_orders o LEFT JOIN plm.eng_bom_parts p ON p.part_id=o.replaced_part_id WHERE p.part_id IS NULL"), 0)

    def test_change_chain_resolves(self):
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_eco_ext e LEFT JOIN plm.eng_change_orders o ON o.eco_id=e.eco_id WHERE o.eco_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_eco_ext e LEFT JOIN eng.eng_change_requests r ON r.ecr_id=e.ecr_id WHERE r.ecr_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_effectivity f LEFT JOIN plm.eng_change_orders o ON o.eco_id=f.eco_id WHERE o.eco_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_effectivity f LEFT JOIN plm.planning_trims t ON t.trim_id=f.trim_id WHERE t.trim_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_effectivity f WHERE f.cut_in_vin IS NOT NULL AND f.cut_in_vin NOT IN (SELECT vin FROM mes.mfg_vehicles)"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_change_impacts i LEFT JOIN plm.eng_bom_parts p ON p.part_id=i.target_ref WHERE i.impact_type='PART' AND p.part_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_change_impacts i WHERE i.impact_type='SUPPLIER' AND i.target_ref NOT IN (SELECT supplier_code FROM sup.supply_suppliers)"), 0)

    def test_failure_and_recovery_resolve(self):
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_failure_modes f LEFT JOIN plm.eng_bom_parts p ON p.part_id=f.part_id WHERE p.part_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_failure_modes f WHERE f.prior_failure_mode_id IS NOT NULL AND f.prior_failure_mode_id NOT IN (SELECT failure_mode_id FROM eng.eng_failure_modes)"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.supplier_recovery r LEFT JOIN war.warranty_claims c ON c.claim_id=r.claim_id WHERE c.claim_id IS NULL"), 0)
        self.assertEqual(self._orphans("SELECT COUNT(*) FROM eng.eng_part_identities i WHERE i.part_id IS NOT NULL AND i.part_id NOT IN (SELECT part_id FROM plm.eng_bom_parts)"), 0)


if __name__ == "__main__":
    unittest.main()
