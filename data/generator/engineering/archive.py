"""The historical archive as data: documents with format eras and title-block identities (the
crosswalk source), geometry descriptors with near-duplicates (the naming-immune signal), CAE
runs with and without parameterisation, and the requirements/functions thread."""

from __future__ import annotations

import math
from typing import Dict, List

from . import config
from .anchors import Anchors
from .common import add_days, d, dumps, iso, rand_date, rng_for, weighted_choice
from .parts import ACQUISITION_EVENT, MATERIALS, RENUMBERING_EVENT, DRE_NAMES

SOLVERS = ["NASTRAN", "ABAQUS", "STAR-CCM+", "LS-DYNA", "OPTISTRUCT"]
REG_MARKETS = [("UNECE-R100", "EU"), ("UNECE-R155", "EU"), ("EU-2019/2144", "EU"), ("FMVSS-305", "NA"), ("FMVSS-208", "NA"), ("FMVSS-126", "NA")]


def _descriptor(rng, base: Dict = None, jitter: float = 0.012) -> Dict:
    if base is None:
        L, W, H = (rng.uniform(30, 700), rng.uniform(20, 400), rng.uniform(5, 250))
        fill = rng.uniform(0.15, 0.85)
        faces = rng.randint(8, 420)
        holes = rng.randint(0, 24)
    else:
        L, W, H = (base["bbox_x_mm"] * rng.uniform(1 - jitter, 1 + jitter), base["bbox_y_mm"] * rng.uniform(1 - jitter, 1 + jitter),
                   base["bbox_z_mm"] * rng.uniform(1 - jitter, 1 + jitter))
        fill = base["_fill"] * rng.uniform(1 - jitter, 1 + jitter)
        faces = max(4, base["face_count"] + rng.randint(-2, 2))
        holes = max(0, base["hole_count"] + rng.choice([0, 0, 0, 1, -1]))
    vol = L * W * H * fill
    area = 2 * (L * W + W * H + L * H) * rng.uniform(0.9, 1.6)
    rho = rng.choice([2.70e-6, 7.85e-6, 1.4e-6, 8.9e-6]) if base is None else base["_rho"]
    vec = [L / 1000, W / 1000, H / 1000, fill, area / (vol ** (2 / 3) + 1e-9) / 10, faces / 500, holes / 30,
           (L / (W + 1e-9)) / 10]
    return {"volume_mm3": round(vol, 1), "surface_area_mm2": round(area, 1), "bbox_x_mm": round(L, 2), "bbox_y_mm": round(W, 2),
            "bbox_z_mm": round(H, 2), "mass_kg": round(vol * rho, 4), "face_count": faces, "hole_count": holes,
            "descriptor_json": dumps([round(x, 5) for x in vec]), "_fill": fill, "_rho": rho}


def cosine(a: List[float], b: List[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0


def build(a: Anchors, parts: Dict, seed: int = config.SEED) -> Dict[str, List[Dict]]:
    rng = rng_for(seed, "archive")
    all_parts = parts["_all_parts"]
    acquired = set(parts["_acquired"])
    identities = parts["eng_part_identities"]
    idents_of: Dict[str, List[Dict]] = {}
    for i in identities:
        if i["part_id"]:
            idents_of.setdefault(i["part_id"], []).append(i)

    # ---- documents ---------------------------------------------------------------------
    docs: List[Dict] = []
    did = 1
    for p in all_parts:
        created = p["created_on"]
        legacy = not p["part_id"].startswith("PART-0")
        if p["part_id"] in acquired:
            fmts = [("IGES", 0.45), ("PDF_SCAN", 0.3), ("DWG", 0.25)]
            era = "ACQUIRED_VELOX"
        elif legacy or created < add_days(RENUMBERING_EVENT, -400):
            fmts = [("STEP_AP203", 0.4), ("DWG", 0.3), ("JT", 0.2), ("IGES", 0.1)]
            era = "LEGACY_3DIGIT"
        elif created < RENUMBERING_EVENT:
            fmts = [("STEP_AP203", 0.5), ("JT", 0.3), ("DWG", 0.2)]
            era = "PRE_RENUMBER"
        else:
            fmts = [("STEP_AP242", 0.65), ("JT", 0.2), ("DWG", 0.15)]
            era = "CURRENT"
        for doc_type in (["DRAWING_2D", "MODEL_3D"] + (["DFMEA"] if rng.random() < 0.35 else []) + (["SPEC"] if rng.random() < 0.25 else [])):
            fmt = weighted_choice(rng, fmts) if doc_type in ("DRAWING_2D", "MODEL_3D") else "PDF_SCAN" if era != "CURRENT" else "PDF"
            if doc_type == "MODEL_3D" and fmt in ("DWG", "PDF_SCAN"):
                fmt = "STEP_AP203" if era != "CURRENT" else "STEP_AP242"
            if doc_type == "DRAWING_2D" and fmt in ("STEP_AP203", "STEP_AP242", "JT"):
                fmt = "DWG" if era == "CURRENT" else rng.choice(["DWG", "PDF_SCAN"])
            tb = p["part_number"]
            supersedes = None
            if doc_type == "DRAWING_2D":
                alts = [i for i in idents_of.get(p["part_id"], []) if i["system"] in ("LEGACY", "SUPPLIER")]
                if alts and rng.random() < 0.42:
                    tb = rng.choice(alts)["identifier"]                     # the title block carries the old/supplier number
                if rng.random() < 0.26:
                    leg = [i for i in idents_of.get(p["part_id"], []) if i["system"] == "LEGACY"]
                    supersedes = rng.choice(leg)["identifier"] if leg else f"PART-{rng.randint(100, 999)}"
            docs.append({"doc_id": f"DOC-{did:06d}", "part_id": p["part_id"], "doc_type": doc_type, "format": fmt, "era": era,
                         "revision": p.get("revision_code", "REV-A"), "title_block_part_number": tb, "supersedes_part_number": supersedes,
                         "material": rng.choice(MATERIALS), "gdt_present": int(fmt in ("STEP_AP242", "DWG") and rng.random() < 0.85),
                         "authored_on": iso(add_days(created, rng.randint(0, 120))), "author": rng.choice(DRE_NAMES),
                         "storage_path": f"archive://eng/{era.lower()}/{p['part_id']}/{doc_type.lower()}.{fmt.split('_')[0].lower()}"})
            did += 1

    # ---- geometry descriptors, with family near-duplicates and cross-scheme true duplicates ----
    geo: List[Dict] = []
    fam_base: Dict[str, Dict] = {}
    for p in all_parts:
        fid = p.get("family_id")
        if fid and fid in fam_base:
            desc = _descriptor(rng, fam_base[fid], jitter=0.012)
        else:
            desc = _descriptor(rng)
            if fid:
                fam_base[fid] = desc
        geo.append(dict({"part_id": p["part_id"], "source_format": "STEP_AP203" if not p["part_id"].startswith("PART-0") else "STEP_AP242",
                         "extracted_on": iso(rand_date(rng, d("2026-06-01"), d("2026-09-01")))}, **{k: v for k, v in desc.items() if not k.startswith("_")}))
        p["_desc"] = desc
    # true duplicates: acquired parts that are geometrically the same as an NVA part under a different name
    own_pool = [p for p in all_parts if p["part_id"] not in acquired and p["part_id"].startswith("PART-0")]
    acq_list = [p for p in all_parts if p["part_id"] in acquired]
    rng.shuffle(acq_list)
    geo_by_id = {g["part_id"]: g for g in geo}
    for p in acq_list[:70]:
        twin = rng.choice([q for q in own_pool if q["category"] == p["category"]] or own_pool)
        desc = _descriptor(rng, twin["_desc"], jitter=0.006)
        geo_by_id[p["part_id"]].update({k: v for k, v in desc.items() if not k.startswith("_")})

    # ---- CAE runs ---------------------------------------------------------------------
    cae: List[Dict] = []
    for i in range(config.N_CAE_RUNS):
        p = rng.choice(all_parts)
        solver = rng.choice(SOLVERS)
        run_date = rand_date(rng, d("2022-01-01"), d("2026-08-30"))
        parameterised = rng.random() >= (0.62 if run_date < RENUMBERING_EVENT else 0.18)
        params = {"thickness_mm": round(rng.uniform(1.5, 6.0), 2), "load_kN": round(rng.uniform(2, 60), 1),
                  "material": rng.choice(MATERIALS[:8]), "mesh_mm": rng.choice([2, 3, 5, 8])} if parameterised else None
        result = ({"max_stress_MPa": round(rng.uniform(80, 420), 1), "safety_factor": round(rng.uniform(0.9, 3.2), 2)} if solver != "STAR-CCM+"
                  else {"drag_cd": round(rng.uniform(0.21, 0.31), 3), "dT_K": round(rng.uniform(4, 28), 1)})
        cae.append({"run_id": f"CAE-{i+1:05d}", "part_id": p["part_id"], "solver": solver, "run_date": iso(run_date),
                    "parameter_json": dumps(params) if params else None, "result_json": dumps(result), "analyst": rng.choice(DRE_NAMES),
                    "wall_clock_hours": round(rng.lognormvariate(1.2, 0.8), 2)})

    # ---- functions, software components, requirements, links ---------------------------------
    funcs, swcs, reqs, links = [], [], [], []
    domains = [("MECH", 240), ("EE", 90), ("SW", 14)]
    for i in range(config.N_FUNCTIONS):
        prog = rng.choice(a.programs)["program_id"]
        dom, cadence = rng.choice(domains)
        funcs.append({"function_id": f"FN-{i+1:03d}", "program_id": prog, "name": rng.choice(["Thermal pre-conditioning", "Regen blending", "Torque vectoring",
                      "Cell balancing", "Door latch control", "Adaptive cruise", "DC fast charge handshake", "Cabin climate", "Lane keep", "OTA campaign gate"]) + f" {i+1}",
                      "domain": dom, "release_cadence_days": cadence, "owner": rng.choice(DRE_NAMES)})
    for i in range(12):
        swcs.append({"swc_id": f"SWC-{i+1:03d}", "name": rng.choice(["BMS", "InverterCtrl", "ThermalMgr", "BodyCtrl", "ADAS-Perception", "Gateway"]) + f"-{i+1}",
                     "ecu": rng.choice(["ECU-BMS", "ECU-INV", "ECU-TMS", "ECU-BCM", "ECU-ADAS", "ECU-GW"]), "version": f"{rng.randint(1, 4)}.{rng.randint(0, 9)}.{rng.randint(0, 20)}",
                     "release_cadence_days": 14, "asil": rng.choice(["QM", "A", "B", "C", "D"])})
    sw_parts = [p for p in all_parts if p["category"] == "Software"]
    for i in range(config.N_REQUIREMENTS):
        fn = rng.choice(funcs)
        rtype = weighted_choice(rng, [("FUNCTIONAL", 0.6), ("SAFETY", 0.25), ("REGULATORY", 0.15)])
        reg, market = rng.choice(REG_MARKETS) if rtype == "REGULATORY" else (None, None)
        req_id = f"REQ-{i+1:04d}"
        reqs.append({"req_id": req_id, "function_id": fn["function_id"], "type": rtype, "asil": rng.choice(["QM", "A", "B", "C", "D"]) if rtype == "SAFETY" else None,
                     "regulation": reg, "market": market, "text": f"The {fn['name']} shall {rng.choice(['limit', 'maintain', 'report', 'inhibit', 'achieve'])} "
                     f"{rng.choice(['cell temperature', 'torque request', 'latch state', 'charge current', 'lateral offset'])} within specification under "
                     f"{rng.choice(['cold soak', 'highway load', 'OTA transition', 'crash pulse', 'fast charge'])}.",
                     "status": weighted_choice(rng, [("APPROVED", 0.7), ("DRAFT", 0.2), ("CHANGED", 0.1)])})
        # implemented by a part (or a software component for SW functions); verified by a CAE run for ~55%
        if fn["domain"] == "SW" and sw_parts:
            links.append({"req_id": req_id, "target_type": "SOFTWARE", "target_ref": rng.choice(swcs)["swc_id"], "link_type": "IMPLEMENTED_BY"})
        else:
            links.append({"req_id": req_id, "target_type": "PART", "target_ref": rng.choice(all_parts)["part_id"], "link_type": "IMPLEMENTED_BY"})
        if rng.random() < 0.55:
            links.append({"req_id": req_id, "target_type": "CAE_RUN", "target_ref": rng.choice(cae)["run_id"], "link_type": "VERIFIED_BY"})

    for p in all_parts:
        p.pop("_desc", None)
    return {"eng_documents": docs, "eng_geometry_descriptors": geo, "eng_cae_runs": cae, "eng_functions": funcs,
            "eng_software_components": swcs, "eng_requirements": reqs, "eng_requirement_links": links}
