"""Persist the layer. engineering_plm.db is dropped and recreated; the two base DBs receive
append-only rows in disjoint ID ranges, and a re-run range-deletes its own prior rows first
so the step is idempotent. Base rows are never touched (test_extend_never_mutate proves it)."""

from __future__ import annotations

import json
import os
from typing import Dict, List

from . import config
from .common import connect, insert_many, require, scalar

ENGINEERING_DDL = {
    "eng_part_master_ext": "part_id TEXT PRIMARY KEY, design_authority TEXT, platform_shared INTEGER, owning_program_id TEXT, family_id TEXT, era TEXT, created_on TEXT",
    "eng_bom": "parent_part_id TEXT, child_part_id TEXT, quantity INTEGER, level INTEGER, variant_condition TEXT",
    "eng_part_identities": "identity_id TEXT PRIMARY KEY, part_id TEXT, system TEXT, identifier TEXT, numbering_scheme TEXT, resolvable INTEGER, confidence REAL, asserted_by TEXT, asserted_on TEXT",
    "eng_part_attributes_raw": "attr_id TEXT PRIMARY KEY, source_system TEXT, part_ref TEXT, attribute_name TEXT, value TEXT, unit TEXT",
    "eng_identity_crosswalk": "xw_id TEXT PRIMARY KEY, from_identifier TEXT, from_system TEXT, to_identifier TEXT, to_system TEXT, asserted_by TEXT, asserted_on TEXT, valid_from TEXT, valid_to TEXT, stale_flag INTEGER",
    "eng_part_taxonomy": "part_id TEXT, taxonomy_scheme TEXT, class_code TEXT",
    "eng_parametric_families": "family_id TEXT PRIMARY KEY, name TEXT, category TEXT, envelope_json TEXT, member_part_ids TEXT, authored_by TEXT, authored_on TEXT",
    "eng_failure_modes": "failure_mode_id TEXT PRIMARY KEY, part_id TEXT, description TEXT, dtc_codes TEXT, severity INTEGER, occurrence INTEGER, detection INTEGER, rpn INTEGER, first_seen_program_id TEXT, first_seen_on TEXT, prior_failure_mode_id TEXT, root_cause_owner TEXT, lessons_captured INTEGER, base_hazard_per_vehicle_month REAL",
    "eng_change_requests": "ecr_id TEXT PRIMARY KEY, part_id TEXT, raised_by TEXT, raised_on TEXT, reason_category TEXT, failure_mode_id TEXT, evidence_claim_count INTEGER, state TEXT, resolved_on TEXT, cycle_time_days INTEGER, duplicate_of_ecr_id TEXT",
    "eng_eco_ext": "eco_id TEXT PRIMARY KEY, ecr_id TEXT, failure_mode_id TEXT, ccb_date TEXT, state TEXT, design_authority TEXT, supplier_code TEXT",
    "eng_change_impacts": "eco_id TEXT, impact_type TEXT, target_ref TEXT, resolved INTEGER",
    "eng_effectivity": "eco_id TEXT, trim_id TEXT, cut_in_date TEXT, cut_in_vin TEXT, plant_id TEXT",
    "eng_ccb_events": "eco_id TEXT, event TEXT, event_on TEXT, actor TEXT",
    "supplier_recovery": "recovery_id TEXT PRIMARY KEY, claim_id TEXT, supplier_code TEXT, claim_amount REAL, recovered_amount REAL, status TEXT, evidence_quality TEXT, failure_mode_id TEXT",
    "claim_failure_attribution": "claim_id TEXT PRIMARY KEY, failure_mode_id TEXT, part_id TEXT, basis TEXT, confidence REAL",
    "field_complaints": "odi_number TEXT, program_id TEXT, component TEXT, summary TEXT, incident_date TEXT, crash INTEGER, fire INTEGER, injuries INTEGER, vin TEXT, failure_mode_id TEXT, source TEXT, make TEXT, model TEXT, model_year INTEGER",
    "eng_documents": "doc_id TEXT PRIMARY KEY, part_id TEXT, doc_type TEXT, format TEXT, era TEXT, revision TEXT, title_block_part_number TEXT, supersedes_part_number TEXT, material TEXT, gdt_present INTEGER, authored_on TEXT, author TEXT, storage_path TEXT",
    "eng_geometry_descriptors": "part_id TEXT PRIMARY KEY, source_format TEXT, extracted_on TEXT, volume_mm3 REAL, surface_area_mm2 REAL, bbox_x_mm REAL, bbox_y_mm REAL, bbox_z_mm REAL, mass_kg REAL, face_count INTEGER, hole_count INTEGER, descriptor_json TEXT",
    "eng_cae_runs": "run_id TEXT PRIMARY KEY, part_id TEXT, solver TEXT, run_date TEXT, parameter_json TEXT, result_json TEXT, analyst TEXT, wall_clock_hours REAL",
    "eng_functions": "function_id TEXT PRIMARY KEY, program_id TEXT, name TEXT, domain TEXT, release_cadence_days INTEGER, owner TEXT",
    "eng_software_components": "swc_id TEXT PRIMARY KEY, name TEXT, ecu TEXT, version TEXT, release_cadence_days INTEGER, asil TEXT",
    "eng_requirements": "req_id TEXT PRIMARY KEY, function_id TEXT, type TEXT, asil TEXT, regulation TEXT, market TEXT, text TEXT, status TEXT",
    "eng_requirement_links": "req_id TEXT, target_type TEXT, target_ref TEXT, link_type TEXT",
    "agent_claims": "claim_id TEXT PRIMARY KEY, author_agent TEXT, entity_type TEXT, entity_id TEXT, assertion TEXT, evidence_refs TEXT, confidence REAL, scope TEXT, status TEXT, asserted_on TEXT, superseded_by TEXT",
    "adjudication_queue": "item_id TEXT PRIMARY KEY, kind TEXT, ref_id TEXT, confidence REAL, proposed_resolution TEXT, assigned_to TEXT, status TEXT, opened_on TEXT, decided_on TEXT, decision TEXT",
}

# (db, table, id column, prefix, numeric start) for the append-only base tables
APPENDS = [
    (config.PLANNING_DB, "eng_bom_parts", "part_id", "PART-", config.PART_ID_START),
    (config.PLANNING_DB, "eng_change_orders", "eco_id", "ECO-", config.ECO_ID_START),
    (config.PLANNING_DB, "eng_vehicle_spec_mappings", "mapping_id", "MAP-", config.MAP_ID_START),
    (config.WARRANTY_DB, "warranty_claims", "claim_id", "CLM-", config.CLM_ID_START),
    (config.WARRANTY_DB, "aftersales_orders", "work_order_id", "WO-", config.WO_ID_START),
    (config.WARRANTY_DB, "aftersales_appointments", "appointment_id", "APT-", config.APT_ID_START),
    (config.WARRANTY_DB, "aftersales_parts_requisitions", "requisition_id", "REQ-", config.REQ_ID_START),
    (config.WARRANTY_DB, "warranty_claim_audits", "audit_id", "AUD-", config.AUD_ID_START),
]


def _numeric(id_value: str, prefix: str) -> int:
    return int(id_value[len(prefix):])


def range_delete(conn, table: str, id_col: str, prefix: str, start: int) -> int:
    ids = [r[0] for r in conn.execute(f"SELECT {id_col} FROM {table} WHERE {id_col} LIKE ?", (prefix + "%",)).fetchall()]
    mine = [i for i in ids if _numeric(i, prefix) >= start]
    for chunk in range(0, len(mine), 900):
        batch = mine[chunk:chunk + 900]
        conn.execute(f"DELETE FROM {table} WHERE {id_col} IN ({','.join('?' for _ in batch)})", batch)
    return len(mine)


def write_all(layer: Dict[str, List[Dict]], intent: Dict, shadow_rows: Dict[str, List[Dict]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    # --- engineering_plm.db: fresh every run
    if os.path.exists(config.ENGINEERING_DB):
        os.remove(config.ENGINEERING_DB)
    with connect(config.ENGINEERING_DB) as c:
        for table, ddl in ENGINEERING_DDL.items():
            c.execute(f"CREATE TABLE {table} ({ddl})")
            counts[table] = insert_many(c, table, layer.get(table, []))
        c.commit()
    # --- append-only into base DBs
    by_db: Dict[str, List] = {}
    for db, table, col, prefix, start in APPENDS:
        by_db.setdefault(db, []).append((table, col, prefix, start))
    for db, specs in by_db.items():
        with connect(db) as c:
            for table, col, prefix, start in specs:
                removed = range_delete(c, table, col, prefix, start)
                n = insert_many(c, table, layer.get(table, []))
                counts[f"{os.path.basename(db)}:{table}"] = n
                counts[f"{os.path.basename(db)}:{table}:replaced_prior"] = removed
            c.commit()
            c.execute("VACUUM")   # canonical page layout, so identical content yields identical bytes across runs
    # --- generator intent sidecar (never a DB table; agents must not read it)
    with open(os.path.join(config.DATA_DIR, "engineering_gen_intent.json"), "w") as f:
        json.dump({"note": "Generator intent used only by tests as a mutation control. Not data. Agents must never read this.",
                   **intent}, f, indent=2)
    # --- shadow crosswalk workbooks
    counts["shadow_workbooks"] = write_shadow_workbooks(shadow_rows)
    return counts


def write_shadow_workbooks(shadow_rows: Dict[str, List[Dict]]) -> int:
    try:
        from openpyxl import Workbook
    except ImportError:            # fall back to CSV so the harvest demo still has files
        import csv
        os.makedirs(config.SHADOW_XLSX_DIR, exist_ok=True)
        for name, rws in shadow_rows.items():
            with open(os.path.join(config.SHADOW_XLSX_DIR, name + ".csv"), "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(rws[0].keys()))
                w.writeheader()
                w.writerows(rws)
        return len(shadow_rows)
    import datetime
    import zipfile
    os.makedirs(config.SHADOW_XLSX_DIR, exist_ok=True)
    fixed = datetime.datetime(2026, 9, 6, 0, 0, 0)
    for name, rws in shadow_rows.items():
        wb = Workbook()
        ws = wb.active
        ws.title = "xref"
        headers = list(rws[0].keys())
        ws.append(headers)
        for r in rws:
            ws.append([r[h] for h in headers])
        wb.properties.created = wb.properties.modified = fixed
        wb.properties.creator = wb.properties.lastModifiedBy = "engineering-layer generator"
        path = os.path.join(config.SHADOW_XLSX_DIR, name + ".xlsx")
        wb.save(path)
        # openpyxl stamps zip entries with wall-clock time; rewrite them with a fixed timestamp so
        # a regeneration with identical content is byte-identical (git stays clean)
        with zipfile.ZipFile(path) as zin:
            entries = [(i.filename, zin.read(i.filename)) for i in zin.infolist()]
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
            for fname, data in entries:
                zi = zipfile.ZipInfo(fname, date_time=(2026, 9, 6, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(zi, data)
    return len(shadow_rows)
