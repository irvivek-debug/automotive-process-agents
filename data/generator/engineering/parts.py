"""Parts, 150% BOM, spec mappings, identities (the deliberate mess), attributes, crosswalk,
taxonomy, parametric families, and the shadow spreadsheets' rows.

The base estate's 8 PART-NNN parts become the *roots* of generated subtrees, so the existing
USES_PART edges lead into a deep BOM instead of dead-ending.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from . import config
from .anchors import Anchors
from .common import add_days, d, dumps, iso, mint, rand_date, rng_for, weighted_choice

CATEGORIES = ["Battery", "Powertrain", "Chassis", "Power Electronics", "Body", "Thermal",
              "Electrical", "Interior", "Fasteners", "Software"]
CAT_CODE = {"Battery": "BATT", "Powertrain": "PWRT", "Chassis": "CHAS", "Power Electronics": "PELX",
            "Body": "BODY", "Thermal": "THRM", "Electrical": "ELEC", "Interior": "INTR",
            "Fasteners": "FAST", "Software": "SOFT"}
SUBTREE_TEMPLATES = {
    "Battery": ["Module", "Cell Group", "BMS Controller", "Contactor Assembly", "Cooling Plate", "HV Harness", "Enclosure", "Pressure Vent"],
    "Powertrain": ["Stator", "Rotor", "Reduction Gearset", "Resolver", "Motor Housing", "Inverter Interface", "Bearing Set"],
    "Chassis": ["Front Subframe", "Rear Subframe", "Control Arm", "Knuckle", "Crossmember", "Mount Bracket", "Anti-roll Bar"],
    "Power Electronics": ["SiC Module", "DC Link Capacitor", "Gate Driver", "Busbar", "Cold Plate", "EMI Filter"],
    "Body": ["A-Pillar Reinforcement", "Door Inner", "Rocker", "Roof Bow", "Hinge Assembly", "Latch"],
    "Thermal": ["Chiller", "Coolant Pump", "Radiator", "Valve Manifold", "Hose Set", "Heat Pump Compressor"],
    "Electrical": ["Body Control Module", "Wiring Harness", "Fuse Box", "Connector Set", "Ground Strap"],
    "Interior": ["Seat Frame", "IP Carrier", "Console", "Trim Panel", "Airbag Module"],
    "Fasteners": ["Flange Bolt M10", "Flange Bolt M12", "Rivet Nut", "Clip", "Stud"],
    "Software": ["Battery Management FW", "Inverter Control SW", "Thermal Manager SW", "ADAS Perception Stack", "Body Controller FW"],
}
MATERIALS = ["AL6061-T6", "AL7075", "HSLA-340", "DP600", "PA66-GF30", "Cu-ETP", "Boron Steel", "PBT", "SiC", "n/a"]
DRE_NAMES = ["Priya Natarajan", "Tomasz Wieczorek", "Aiko Saito", "Marcus Bell", "Lena Fischer", "Diego Alvarez",
             "Chen Wei", "Fatima Rahimi", "Oliver Grant", "Sunita Iyer"]
PROG_CODE = {"PROG-001": "AE", "PROG-002": "TI", "PROG-003": "VU", "PROG-004": "ZE"}

RENUMBERING_EVENT = d("2024-11-01")     # NVA moved from 3-digit to 5-digit part IDs
ACQUISITION_EVENT = d("2023-03-15")     # Velox Components GmbH acquired; their PDM ingested as-is


def _part_number(cat: str, n: int) -> str:
    return f"PN-{CAT_CODE[cat]}-{n:05d}"


def build(a: Anchors, seed: int = config.SEED) -> Dict[str, List[Dict]]:
    rng = rng_for(seed, "parts")
    new_parts: List[Dict] = []
    ext: List[Dict] = []
    bom: List[Dict] = []
    mappings: List[Dict] = []
    identities: List[Dict] = []
    attrs: List[Dict] = []
    crosswalk: List[Dict] = []
    taxonomy: List[Dict] = []
    families: List[Dict] = []

    supplier_codes = [s["supplier_code"] for s in a.suppliers]
    t1 = [s["supplier_code"] for s in a.suppliers if int(s["tier_level"]) == 1]
    legacy_by_id = {p["part_id"]: p for p in a.legacy_parts}
    legacy_program: Dict[str, str] = {}
    for m in a.legacy_mappings:
        trim = next(t for t in a.trims if t["trim_id"] == m["trim_id"])
        legacy_program.setdefault(m["part_id"], trim["program_id"])

    pid = config.PART_ID_START
    mid = config.MAP_ID_START
    all_parts: List[Dict] = []          # (part dict + meta) for downstream modules

    def new_part(cat: str, name: str, owner_program: str, shared: bool, parent: str, level: int,
                 variant_condition: str, created_on, supplier: str, authority: str, family: str = None) -> Dict:
        nonlocal pid
        part_id = mint("PART", pid, 5)
        pid += 1
        pn = _part_number(cat, pid)
        cost = round(rng.lognormvariate(3.6, 0.9), 2)
        weight = round(rng.lognormvariate(0.4, 1.1), 3)
        rev = rng.choice(["REV-A", "REV-A", "REV-B", "REV-C"])
        row = {"part_id": part_id, "part_number": pn, "name": name, "category": cat,
               "supplier_code": supplier, "cost": cost, "weight_kg": weight, "revision_code": rev}
        new_parts.append(row)
        ext.append({"part_id": part_id, "design_authority": authority, "platform_shared": int(shared),
                    "owning_program_id": None if shared else owner_program, "family_id": family,
                    "era": "CURRENT", "created_on": iso(created_on)})
        bom.append({"parent_part_id": parent, "child_part_id": part_id, "quantity": rng.choice([1, 1, 1, 2, 4, 8]),
                    "level": level, "variant_condition": variant_condition})
        meta = dict(row, program_id=owner_program, shared=shared, level=level, family_id=family,
                    created_on=created_on, authority=authority, variant_condition=variant_condition)
        all_parts.append(meta)
        return meta

    # ---- 1. legacy roots get ext rows and subtrees --------------------------------------
    for lp in a.legacy_parts:
        prog = legacy_program.get(lp["part_id"], "PROG-001")
        ext.append({"part_id": lp["part_id"], "design_authority": "SUPPLIER" if lp["supplier_code"] in t1 else "OEM",
                    "platform_shared": int(lp["category"] in ("Power Electronics",)), "owning_program_id": prog,
                    "family_id": None, "era": "LEGACY", "created_on": iso(add_days(RENUMBERING_EVENT, -rng.randint(200, 900)))})
        all_parts.append(dict(lp, program_id=prog, shared=False, level=1, family_id=None,
                              created_on=add_days(RENUMBERING_EVENT, -400), authority="OEM", variant_condition=None))
        for i, child_name in enumerate(SUBTREE_TEMPLATES[lp["category"]]):
            sup = lp["supplier_code"] if rng.random() < 0.6 else rng.choice(supplier_codes)
            meta = new_part(lp["category"], f"{child_name} ({lp['name'].split(' ')[0]})", prog, False, lp["part_id"], 2,
                            None, add_days(RENUMBERING_EVENT, rng.randint(-300, 300)), sup,
                            "SUPPLIER" if sup in t1 and rng.random() < 0.7 else "OEM")
            if i < 3:   # some grandchildren
                for j in range(rng.randint(2, 4)):
                    new_part(lp["category"], f"{child_name} Sub-{j+1}", prog, False, meta["part_id"], 3, None,
                             add_days(RENUMBERING_EVENT, rng.randint(-300, 400)), rng.choice(supplier_codes), "OEM")

    # ---- 2. platform (shared) tree --------------------------------------------------------
    root_platform = "PLATFORM-NVA-EV1"
    n_platform = 0
    while n_platform < config.N_PLATFORM_PARTS:
        cat = rng.choice(CATEGORIES)
        base = rng.choice(SUBTREE_TEMPLATES[cat])
        sup = rng.choice(supplier_codes)
        parent = new_part(cat, f"{base} Assembly {rng.randint(100, 999)}", None, True, root_platform, 1, None,
                          add_days(RENUMBERING_EVENT, rng.randint(-500, 500)), sup, "SUPPLIER" if sup in t1 and rng.random() < 0.55 else "OEM")
        n_platform += 1
        for j in range(rng.randint(2, 6)):
            if n_platform >= config.N_PLATFORM_PARTS:
                break
            new_part(cat, f"{base} Component {j+1}", None, True, parent["part_id"], 2, None,
                     add_days(RENUMBERING_EVENT, rng.randint(-500, 500)), rng.choice(supplier_codes), "OEM")
            n_platform += 1

    # ---- 3. programme-specific trees -------------------------------------------------------
    for prog in a.programs:
        pid_prog = prog["program_id"]
        root = f"VEHICLE-{prog['program_code']}"
        n = 0
        while n < config.N_PROGRAM_PARTS_EACH:
            cat = rng.choice(CATEGORIES)
            base = rng.choice(SUBTREE_TEMPLATES[cat])
            sup = rng.choice(supplier_codes)
            parent = new_part(cat, f"{base} {PROG_CODE[pid_prog]}-{rng.randint(10, 99)}", pid_prog, False, root, 1, None,
                              add_days(RENUMBERING_EVENT, rng.randint(-400, 450)), sup, "SUPPLIER" if sup in t1 and rng.random() < 0.6 else "OEM")
            n += 1
            for j in range(rng.randint(1, 5)):
                if n >= config.N_PROGRAM_PARTS_EACH:
                    break
                new_part(cat, f"{base} {PROG_CODE[pid_prog]} Part {j+1}", pid_prog, False, parent["part_id"], 2, None,
                         add_days(RENUMBERING_EVENT, rng.randint(-400, 450)), rng.choice(supplier_codes), "OEM")
                n += 1

    # ---- 4. variant-conditional parts (the 150% BOM) ---------------------------------------
    conditions = [f"TRIM={t['trim_id']}" for t in a.trims] + ["FEATURE=AWD", "FEATURE=RWD", "MARKET=EU", "MARKET=NA",
                                                              "BATTERY>=95KWH", "BATTERY<95KWH", "FEATURE=TOW_PACKAGE", "FEATURE=HEAT_PUMP"]
    parents = [p for p in all_parts if p["level"] == 1 and p["part_id"].startswith("PART-0")]
    for i in range(config.N_VARIANT_PARTS):
        cond = rng.choice(conditions)
        parent = rng.choice(parents)
        prog = parent["program_id"]
        new_part(parent["category"], f"{parent['name'].split(' ')[0]} Variant {cond.split('=')[-1]} {i}", prog, parent["shared"],
                 parent["part_id"], parent["level"] + 1, cond, add_days(RENUMBERING_EVENT, rng.randint(-300, 450)),
                 rng.choice(supplier_codes), "OEM")

    # ---- 5. spec mappings: realise the 150% BOM per trim ----------------------------------
    trim_features = {}
    for t in a.trims:
        feats = {f"TRIM={t['trim_id']}", "FEATURE=AWD" if "AWD" in t["motor_layout"] else "FEATURE=RWD",
                 "BATTERY>=95KWH" if float(t["battery_capacity_kwh"]) >= 95 else "BATTERY<95KWH"}
        prog = next(p for p in a.programs if p["program_id"] == t["program_id"])
        feats.add("MARKET=EU" if "Europe" in prog["market_focus"] or "EU" in prog["market_focus"] else "MARKET=NA")
        if "SUV" in prog["segment"] or "Van" in prog["segment"]:
            feats.add("FEATURE=TOW_PACKAGE")
        if "Premium" in prog["segment"] or "Performance" in prog["segment"]:
            feats.add("FEATURE=HEAT_PUMP")
        trim_features[t["trim_id"]] = feats
    existing_pairs = {(m["trim_id"], m["part_id"]) for m in a.legacy_mappings}
    for p in all_parts:
        if p["level"] != 1:
            continue
        for t in a.trims:
            applies = p["shared"] or p["program_id"] == t["program_id"]
            if p["variant_condition"] and p["variant_condition"] not in trim_features[t["trim_id"]]:
                applies = False
            if applies and (t["trim_id"], p["part_id"]) not in existing_pairs:
                mappings.append({"mapping_id": mint("MAP", mid, 4), "trim_id": t["trim_id"], "part_id": p["part_id"],
                                 "quantity_per_vehicle": rng.choice([1, 1, 1, 2])})
                mid += 1
    # variant parts at level 2+ also map when their condition matches
    for p in all_parts:
        if p["level"] >= 2 and p["variant_condition"]:
            for t in a.trims:
                if p["variant_condition"] in trim_features[t["trim_id"]] and (p["shared"] or p["program_id"] == t["program_id"]):
                    mappings.append({"mapping_id": mint("MAP", mid, 4), "trim_id": t["trim_id"], "part_id": p["part_id"],
                                     "quantity_per_vehicle": 1})
                    mid += 1

    # ---- 6. parametric families ------------------------------------------------------------
    fam_id = 1
    by_cat: Dict[str, List[Dict]] = {}
    for p in all_parts:
        by_cat.setdefault(p["category"], []).append(p)
    for cat in ["Fasteners", "Chassis", "Thermal", "Body", "Electrical", "Battery", "Powertrain"]:
        pool = [p for p in by_cat.get(cat, []) if p["part_id"].startswith("PART-0")]
        rng.shuffle(pool)
        for k in range(4 if cat != "Fasteners" else 6):
            members = pool[k * 12:(k + 1) * 12]
            if len(members) < 6:
                break
            fid = f"FAM-{fam_id:03d}"
            fam_id += 1
            for m in members:
                m["family_id"] = fid
            for e in ext:
                if e["part_id"] in {m["part_id"] for m in members}:
                    e["family_id"] = fid
            families.append({"family_id": fid, "name": f"{cat} parametric family {k+1}", "category": cat,
                             "envelope_json": dumps({"length_mm": [rng.randint(40, 120), rng.randint(200, 600)],
                                                     "thickness_mm": [1.5, 6.0], "material": rng.choice(MATERIALS)}),
                             "member_part_ids": dumps([m["part_id"] for m in members]),
                             "authored_by": rng.choice(DRE_NAMES), "authored_on": iso(rand_date(rng, d("2024-01-01"), d("2026-06-01")))})

    # ---- 7. taxonomy + the acquired (Velox) subtree ----------------------------------------
    n_total = len(all_parts)
    n_acq = int(round(n_total * 0.12))
    acq_pool = [p for p in all_parts if p["part_id"].startswith("PART-0") and p["category"] in ("Chassis", "Body", "Thermal", "Fasteners")]
    rng.shuffle(acq_pool)
    acquired = {p["part_id"] for p in acq_pool[:n_acq]}
    for p in all_parts:
        if p["part_id"] in acquired:
            taxonomy.append({"part_id": p["part_id"], "taxonomy_scheme": "VELOX_LEGACY",
                             "class_code": f"VX-{p['category'][:2].upper()}-{rng.randint(1, 40):02d}"})
        else:
            taxonomy.append({"part_id": p["part_id"], "taxonomy_scheme": "NVA_PCF",
                             "class_code": f"{CAT_CODE[p['category']]}.{rng.choice(['ASM', 'CMP', 'SUB'])}.{rng.randint(1, 30):02d}"})

    # ---- 8. identities: 3-5 per part, plus an unresolvable tail ----------------------------
    iid = 1
    engineer_of = {}
    for p in all_parts:
        legacy_era = not p["part_id"].startswith("PART-0")
        scheme = "NVA-3DIGIT-LEGACY" if legacy_era else "NVA-5DIGIT"
        systems = ["ENG", "MFG"] + (["SERVICE"] if rng.random() < 0.82 else []) \
                  + (["SUPPLIER"] if p["authority"] == "SUPPLIER" or rng.random() < 0.45 else []) \
                  + (["LEGACY"] if (legacy_era or p["part_id"] in acquired or rng.random() < 0.18) else [])
        systems = systems[:5]
        if len(systems) < 3:
            systems.append("SERVICE")
        for sy in systems:
            if sy == "ENG":
                ident, sc, conf = p["part_number"], scheme, 1.0
            elif sy == "MFG":
                ident, sc, conf = f"MFG-{rng.randint(1000000, 9999999)}", "MFG-ERP", round(rng.uniform(0.86, 0.99), 2)
            elif sy == "SERVICE":
                ident, sc, conf = f"SVC-{rng.randint(10000, 99999)}-{rng.choice('ABCDEFG')}", "SERVICE-CAT", round(rng.uniform(0.70, 0.97), 2)
            elif sy == "SUPPLIER":
                ident, sc, conf = f"{p['supplier_code'].replace('SUPP-', '')}-{rng.randint(100000, 999999)}", "SUPPLIER", round(rng.uniform(0.62, 0.95), 2)
            else:
                if p["part_id"] in acquired:
                    ident, sc = f"VX{rng.randint(100000, 999999)}", "ACQ-VELOX"
                elif legacy_era:
                    ident, sc = p["part_id"], "NVA-3DIGIT-LEGACY"
                else:
                    ident, sc = f"PART-{rng.randint(100, 999)}", "NVA-3DIGIT-LEGACY"
                conf = round(rng.uniform(0.55, 0.9), 2)
            identities.append({"identity_id": f"IDN-{iid:06d}", "part_id": p["part_id"], "system": sy, "identifier": ident,
                               "numbering_scheme": sc, "resolvable": 1, "confidence": conf,
                               "asserted_by": rng.choice(DRE_NAMES), "asserted_on": iso(rand_date(rng, d("2023-01-01"), d("2026-08-01")))})
            iid += 1
            engineer_of.setdefault(p["part_id"], identities[-1]["asserted_by"])
    # unresolvable tail: identifiers that exist in service/supplier/acquired systems with no path to a canonical part
    n_resolvable = len(identities)
    n_orphans = int(round(n_resolvable * 0.215))     # yields ~17.7% of the final identity table
    for k in range(n_orphans):
        sy = weighted_choice(rng, [("SERVICE", 0.45), ("SUPPLIER", 0.3), ("LEGACY", 0.25)])
        if sy == "SERVICE":
            ident, sc = f"SVC-{rng.randint(10000, 99999)}-{rng.choice('HJKLMN')}", "SERVICE-CAT"
        elif sy == "SUPPLIER":
            ident, sc = f"{rng.choice(supplier_codes).replace('SUPP-', '')}-{rng.randint(100000, 999999)}", "SUPPLIER"
        else:
            ident, sc = (f"VX{rng.randint(100000, 999999)}", "ACQ-VELOX") if rng.random() < 0.5 else (f"PART-{rng.randint(100, 999)}", "NVA-3DIGIT-LEGACY")
        identities.append({"identity_id": f"IDN-{iid:06d}", "part_id": None, "system": sy, "identifier": ident,
                           "numbering_scheme": sc, "resolvable": 0, "confidence": round(rng.uniform(0.05, 0.45), 2),
                           "asserted_by": None, "asserted_on": iso(rand_date(rng, d("2019-01-01"), d("2026-08-01")))})
        iid += 1

    # ---- 9. raw attributes with drift ------------------------------------------------------
    aid = 1
    mass_names = [("mass_kg", "kg", 0.44), ("weight", "kg", 0.22), ("WT_LBS", "lb", 0.18), ("Mass (kg)", "kg", 0.16)]
    sources = ["PLM", "ERP", "SUPPLIER_PORTAL", "LEGACY_PDM"]
    for p in all_parts:
        ident_rows = [i for i in identities if i["part_id"] == p["part_id"]]
        for src in rng.sample(sources, rng.randint(2, 4)):
            ref = rng.choice(ident_rows)["identifier"]
            name, unit, _ = weighted_choice(rng, [(m, m[2]) for m in mass_names])
            val = p["weight_kg"] * (2.20462 if unit == "lb" else 1.0) * rng.uniform(0.985, 1.015)
            attrs.append({"attr_id": f"ATR-{aid:06d}", "source_system": src, "part_ref": ref, "attribute_name": name,
                          "value": f"{val:.3f}", "unit": None if rng.random() < 0.30 else unit})
            aid += 1
            if rng.random() < 0.7:
                attrs.append({"attr_id": f"ATR-{aid:06d}", "source_system": src, "part_ref": ref,
                              "attribute_name": rng.choice(["material", "Material", "MATL_CODE"]),
                              "value": rng.choice(MATERIALS), "unit": None})
                aid += 1
            if rng.random() < 0.5:
                attrs.append({"attr_id": f"ATR-{aid:06d}", "source_system": src, "part_ref": ref,
                              "attribute_name": rng.choice(["cost", "unit_cost", "std_cost_usd"]),
                              "value": f"{p['cost'] * rng.uniform(0.9, 1.1):.2f}", "unit": None if rng.random() < 0.30 else "USD"})
                aid += 1

    # ---- 10. crosswalk: partial, and ~18% stale after the renumbering -----------------------
    xid = 1
    non_eng = [i for i in identities if i["system"] != "ENG" and i["part_id"]]
    pn_of = {p["part_id"]: p["part_number"] for p in all_parts}
    rng.shuffle(non_eng)
    for i in non_eng[: int(len(non_eng) * 0.62)]:
        asserted_on = rand_date(rng, d("2021-01-01"), d("2026-07-01"))
        stale = asserted_on < RENUMBERING_EVENT and rng.random() < 0.25
        to_ident = pn_of[i["part_id"]]
        if stale:
            to_ident = f"PART-{rng.randint(100, 999)}"       # points at a number that no longer exists
        crosswalk.append({"xw_id": f"XW-{xid:06d}", "from_identifier": i["identifier"], "from_system": i["system"],
                          "to_identifier": to_ident, "to_system": "ENG", "asserted_by": rng.choice(DRE_NAMES),
                          "asserted_on": iso(asserted_on), "valid_from": iso(asserted_on),
                          "valid_to": iso(RENUMBERING_EVENT) if stale else None, "stale_flag": int(stale)})
        xid += 1

    return {"eng_bom_parts": new_parts, "eng_part_master_ext": ext, "eng_bom": bom, "eng_vehicle_spec_mappings": mappings,
            "eng_part_identities": identities, "eng_part_attributes_raw": attrs, "eng_identity_crosswalk": crosswalk,
            "eng_part_taxonomy": taxonomy, "eng_parametric_families": families,
            "_all_parts": all_parts, "_acquired": sorted(acquired), "_engineer_of": engineer_of}
