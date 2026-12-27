"""Read-only view of the existing estate. Everything the engineering layer generates is
anchored to these IDs; nothing here writes.

If a base table is missing or empty this raises — a generator that silently built an
engineering layer over an empty estate would produce exactly the connected-looking,
disconnected data this project exists to avoid.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from . import config
from .common import connect, require, rows


@dataclass
class Anchors:
    programs: List[Dict] = field(default_factory=list)
    trims: List[Dict] = field(default_factory=list)
    legacy_parts: List[Dict] = field(default_factory=list)      # the 8 base PART-NNN rows
    legacy_ecos: List[Dict] = field(default_factory=list)       # ECO-001..006
    legacy_mappings: List[Dict] = field(default_factory=list)
    suppliers: List[Dict] = field(default_factory=list)
    plants: List[Dict] = field(default_factory=list)
    vehicles: List[Dict] = field(default_factory=list)          # 1,200 VINs
    legacy_claims: List[Dict] = field(default_factory=list)     # CLM-0001..0012
    legacy_orders: List[Dict] = field(default_factory=list)
    dtc_codes: List[str] = field(default_factory=list)

    @property
    def trims_by_program(self) -> Dict[str, List[Dict]]:
        out: Dict[str, List[Dict]] = {}
        for t in self.trims:
            out.setdefault(t["program_id"], []).append(t)
        return out

    @property
    def vehicles_by_trim(self) -> Dict[str, List[Dict]]:
        out: Dict[str, List[Dict]] = {}
        for v in self.vehicles:
            out.setdefault(v["trim_id"], []).append(v)
        return out


def load() -> Anchors:
    a = Anchors()
    with connect(config.PLANNING_DB, readonly=True) as c:
        a.programs = rows(c, "SELECT * FROM planning_programs ORDER BY program_id")
        a.trims = rows(c, "SELECT * FROM planning_trims ORDER BY trim_id")
        a.legacy_parts = rows(c, "SELECT * FROM eng_bom_parts WHERE part_id GLOB 'PART-[0-9][0-9][0-9]' ORDER BY part_id")
        a.legacy_ecos = rows(c, "SELECT * FROM eng_change_orders WHERE eco_id GLOB 'ECO-0[0-9][0-9]' ORDER BY eco_id")
        a.legacy_mappings = rows(c, "SELECT * FROM eng_vehicle_spec_mappings WHERE mapping_id GLOB 'MAP-0[0-9][0-9]' ORDER BY mapping_id")
    with connect(config.SUPPLY_DB, readonly=True) as c:
        a.suppliers = rows(c, "SELECT * FROM supply_suppliers ORDER BY supplier_code")
    with connect(config.MES_DB, readonly=True) as c:
        a.plants = rows(c, "SELECT * FROM mfg_plants ORDER BY plant_id")
        a.vehicles = rows(c, "SELECT vin, plant_id, program_id, trim_id, production_date, line_id, battery_batch_id FROM mfg_vehicles ORDER BY production_date, vin")
    with connect(config.WARRANTY_DB, readonly=True) as c:
        a.legacy_claims = rows(c, "SELECT * FROM warranty_claims WHERE claim_id GLOB 'CLM-0[0-9][0-9][0-9]' ORDER BY claim_id")
        a.legacy_orders = rows(c, "SELECT * FROM aftersales_orders WHERE work_order_id GLOB 'WO-00[0-9][0-9][0-9][0-9]' ORDER BY work_order_id")
    with connect(config.IOT_DB, readonly=True) as c:
        a.dtc_codes = [r["active_dtc"] for r in rows(
            c, "SELECT DISTINCT active_dtc FROM connected_telemetry WHERE active_dtc IS NOT NULL AND active_dtc NOT IN ('', 'NONE') ORDER BY 1")]

    require(len(a.programs) >= 4, f"expected >=4 programmes, found {len(a.programs)}")
    require(len(a.trims) >= 8, f"expected >=8 trims, found {len(a.trims)}")
    require(len(a.legacy_parts) == 8, f"expected exactly 8 legacy parts, found {len(a.legacy_parts)}")
    require(len(a.suppliers) >= 7, f"expected >=7 suppliers, found {len(a.suppliers)}")
    require(len(a.vehicles) >= 1000, f"expected >=1000 built vehicles, found {len(a.vehicles)}")
    require(len(a.dtc_codes) >= 2, f"expected the base DTC codes, found {a.dtc_codes}")
    return a
