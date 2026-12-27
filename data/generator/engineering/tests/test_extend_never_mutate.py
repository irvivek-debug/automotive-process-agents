"""U14: every pre-existing row and column in the base estate survives byte-for-byte.

Ground truth is the git-tracked base database at HEAD, not a literal in this file, so the test
still holds if the base generator is legitimately re-run and committed. If git is unavailable the
test falls back to the eight legacy part numbers that the engineering layer anchors to.
"""

import os
import subprocess
import sqlite3
import tempfile
import unittest

from helpers import config, q, ro

REPO = config.REPO_ROOT
LEGACY_PART_NUMBERS = ["PN-BATT-75A", "PN-BATT-95B", "PN-BATT-120C", "PN-MTR-RWD", "PN-MTR-AWD", "PN-CHAS-SED", "PN-CHAS-SUV", "PN-INV-800V"]

BASE_TABLES = {
    "planning_bom.db": [("eng_bom_parts", "part_id", "PART-[0-9][0-9][0-9]"), ("eng_change_orders", "eco_id", "ECO-0[0-9][0-9]"),
                        ("eng_vehicle_spec_mappings", "mapping_id", "MAP-0[0-9][0-9]"), ("planning_programs", "program_id", "*"),
                        ("planning_trims", "trim_id", "*")],
    "aftersales_warranty.db": [("warranty_claims", "claim_id", "CLM-0[0-9][0-9][0-9]"), ("aftersales_orders", "work_order_id", "WO-00[0-9][0-9][0-9][0-9]"),
                               ("aftersales_appointments", "appointment_id", "APT-0[0-9][0-9][0-9]"),
                               ("aftersales_parts_requisitions", "requisition_id", "REQ-0[0-9][0-9][0-9]"),
                               ("warranty_claim_audits", "audit_id", "AUD-0[0-9][0-9][0-9]")],
}


def _pristine(db_name: str):
    try:
        blob = subprocess.run(["git", "-C", REPO, "show", f"HEAD:data/{db_name}"], capture_output=True, check=True).stdout
    except Exception:
        return None
    fd, path = tempfile.mkstemp(suffix=".db")
    with os.fdopen(fd, "wb") as f:
        f.write(blob)
    return path


class TestExtendNeverMutate(unittest.TestCase):
    def test_base_rows_identical_to_git_head(self):
        checked = 0
        for db_name, tables in BASE_TABLES.items():
            pristine = _pristine(db_name)
            if pristine is None:
                self.skipTest("git not available; see test_legacy_part_numbers_present")
            try:
                before = ro(pristine)
                after = ro(os.path.join(config.DATA_DIR, db_name))
                for table, key, glob in tables:
                    cols_b = [r["name"] for r in before.execute(f"PRAGMA table_info({table})")]
                    cols_a = [r["name"] for r in after.execute(f"PRAGMA table_info({table})")]
                    self.assertEqual(cols_b, cols_a, f"{table}: columns changed")
                    where = f"WHERE {key} GLOB '{glob}'" if glob != "*" else ""
                    rows_b = q(before, f"SELECT * FROM {table} {where} ORDER BY {key}")
                    rows_a = q(after, f"SELECT * FROM {table} {where} ORDER BY {key}")
                    self.assertEqual(rows_b, rows_a, f"{table}: base rows changed")
                    self.assertGreater(len(rows_b), 0, f"{table}: pristine selection is empty — glob is wrong, not the data")
                    checked += len(rows_b)
            finally:
                os.unlink(pristine)
        self.assertGreater(checked, 50)

    def test_legacy_part_numbers_present(self):
        c = ro(config.PLANNING_DB)
        got = [r["part_number"] for r in q(c, "SELECT part_number FROM eng_bom_parts WHERE part_id GLOB 'PART-[0-9][0-9][0-9]' ORDER BY part_id")]
        self.assertEqual(got, LEGACY_PART_NUMBERS)

    def test_base_generator_wipe_is_documented(self):
        with open(os.path.join(REPO, "docs", "engineering_layer_prd.md")) as f:
            self.assertIn("must be re-applied after any base regeneration", f.read())


if __name__ == "__main__":
    unittest.main()
