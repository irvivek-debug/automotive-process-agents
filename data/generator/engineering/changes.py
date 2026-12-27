"""ECR -> ECO state machine, impacts (with unresolved targets), effectivity (cut-in dates and
VINs from the real build record), CCB events, and the ECO extension table. Also decides which
ECOs are *designed* to be effective/ineffective in the field — generator intent that field.py
applies and the tests use as their mutation control. Intent is never written to a DB table."""

from __future__ import annotations

from typing import Dict, List, Set

from . import config
from .anchors import Anchors
from .common import add_days, d, dumps, iso, lognormal_days, mint, rand_date, rng_for, weighted_choice
from .parts import DRE_NAMES

STATES = ["DRAFT", "SUBMITTED", "IN_REVIEW", "CCB_SCHEDULED", "APPROVED", "RELEASED", "IMPLEMENTED"]
REASONS = [("FIELD_FAILURE", 0.34), ("COST", 0.18), ("SUPPLIER_REQUEST", 0.16), ("DFM", 0.14), ("REGULATORY", 0.08), ("SOFTWARE_DEFECT", 0.10)]
WINDOW = (d("2025-07-01"), d("2026-07-15"))


def build(a: Anchors, parts: Dict[str, List[Dict]], failures: Dict[str, List[Dict]], seed: int = config.SEED) -> Dict:
    rng = rng_for(seed, "changes")
    all_parts = parts["_all_parts"]
    part_by_id = {p["part_id"]: p for p in all_parts}
    fms = failures["eng_failure_modes"]
    fm_by_part: Dict[str, List[Dict]] = {}
    for f in fms:
        fm_by_part.setdefault(f["part_id"], []).append(f)
    children: Dict[str, List[str]] = {}
    parent_of: Dict[str, str] = {}
    for e in parts["eng_bom"]:
        children.setdefault(e["parent_part_id"], []).append(e["child_part_id"])
        parent_of[e["child_part_id"]] = e["parent_part_id"]
    trims_using: Dict[str, Set[str]] = {}
    for m in list(parts["eng_vehicle_spec_mappings"]) + a.legacy_mappings:
        trims_using.setdefault(m["part_id"], set()).add(m["trim_id"])
    trim_program = {t["trim_id"]: t["program_id"] for t in a.trims}
    unresolvable_service = {i["part_id"] for i in parts["eng_part_identities"] if i["part_id"]} - \
        {i["part_id"] for i in parts["eng_part_identities"] if i["system"] == "SERVICE" and i["part_id"]}

    ecrs: List[Dict] = []
    ecos: List[Dict] = []
    eco_ext: List[Dict] = []
    impacts: List[Dict] = []
    effectivity: List[Dict] = []
    ccb: List[Dict] = []
    intent = {"effective": [], "ineffective": []}

    hot = [f for f in fms if f["base_hazard_per_vehicle_month"] >= 0.007]
    designed = hot[: config.N_DESIGNED_EFFECTIVE_ECOS + config.N_DESIGNED_INEFFECTIVE_ECOS]
    designed_fm_ids = {f["failure_mode_id"] for f in designed}

    ecr_n, eco_n = 1, config.ECO_ID_START

    def raise_ecr(part_id: str, reason: str, raised_on, fm=None, force_outcome=None):
        nonlocal ecr_n, eco_n
        ecr_id = mint("ECR", ecr_n, 4)
        ecr_n += 1
        # designed ECOs cap the cycle so cut-in lands by early February and both sides carry months
        # of exposure; everything else keeps the long tail that makes cycle time realistic
        cycle = lognormal_days(rng, 38, 0.6, 5, 70 if force_outcome else 260)
        dup = None
        if force_outcome is None and rng.random() < 0.08 and ecrs:
            dup = rng.choice(ecrs)["ecr_id"]
            final, cycle = "WITHDRAWN", rng.randint(3, 20)
        elif force_outcome:
            final = force_outcome
        else:
            final = weighted_choice(rng, [("IMPLEMENTED", 0.42), ("RELEASED", 0.06), ("REJECTED", 0.30), ("IN_REVIEW", 0.09),
                                          ("CCB_SCHEDULED", 0.05), ("SUBMITTED", 0.05), ("WITHDRAWN", 0.03)])
        resolved = add_days(raised_on, cycle) if final in ("IMPLEMENTED", "RELEASED", "REJECTED", "WITHDRAWN") else None
        ecrs.append({"ecr_id": ecr_id, "part_id": part_id, "raised_by": rng.choice(DRE_NAMES), "raised_on": iso(raised_on),
                     "reason_category": reason, "failure_mode_id": fm["failure_mode_id"] if fm else None,
                     "evidence_claim_count": rng.randint(3, 40) if fm else 0, "state": final,
                     "resolved_on": iso(resolved) if resolved else None, "cycle_time_days": cycle if resolved else None,
                     "duplicate_of_ecr_id": dup})
        reached_ccb = final in ("IMPLEMENTED", "RELEASED", "REJECTED", "CCB_SCHEDULED")
        if not reached_ccb or dup:
            return None
        eco_id = mint("ECO", eco_n, 3)
        eco_n += 1
        approved = final in ("IMPLEMENTED", "RELEASED")
        release = add_days(raised_on, cycle) if approved else None
        p = part_by_id[part_id]
        reason_txt = {
            "FIELD_FAILURE": f"Field failure mode {fm['failure_mode_id'] if fm else ''}: {fm['description'].split(': ', 1)[-1] if fm else 'field return'}. Revise {p['name']}.",
            "COST": f"Cost-down on {p['name']}: consolidate to family tooling and re-source.",
            "SUPPLIER_REQUEST": f"Supplier {p['supplier_code']} requests tolerance relief on {p['name']} for tooling constraint.",
            "DFM": f"DFM: open draft angle and relocate parting line on {p['name']}.",
            "REGULATORY": f"Regulatory: update {p['name']} for market-specific certification requirement.",
            "SOFTWARE_DEFECT": f"Software defect in {p['name']}: watchdog reset under OTA transition.",
        }[reason]
        ecos.append({"eco_id": eco_id, "part_id": part_id, "change_reason": reason_txt, "author": ecrs[-1]["raised_by"],
                     "release_date": iso(release) if release else iso(add_days(raised_on, cycle)),
                     "safety_impact_score": round(rng.uniform(0.5, 4.8), 2), "approval_status": "APPROVED" if approved else "REJECTED"})
        eco_ext.append({"eco_id": eco_id, "ecr_id": ecr_id, "failure_mode_id": fm["failure_mode_id"] if fm else None,
                        "ccb_date": iso(add_days(raised_on, max(1, cycle - rng.randint(2, 9)))), "state": final,
                        "design_authority": p["authority"], "supplier_code": p["supplier_code"]})
        # CCB events
        t0 = raised_on
        for ev, off in (("SUBMITTED", 0), ("REVIEW_STARTED", rng.randint(1, 6)), ("CCB_SCHEDULED", max(2, cycle - rng.randint(5, 14))),
                        ("DECISION", max(3, cycle - rng.randint(1, 4)))):
            ccb.append({"eco_id": eco_id, "event": ev, "event_on": iso(add_days(t0, off)), "actor": rng.choice(DRE_NAMES + ["CCB Chair"])})
        if approved:
            ccb.append({"eco_id": eco_id, "event": "RELEASED", "event_on": iso(release), "actor": "Change Analyst"})
        # impacts: where-used up, siblings, docs, programmes, certification, supplier, software
        targets = [("PART", part_id)]
        up = parent_of.get(part_id)
        hops = 0
        while up and hops < 3:
            if up.startswith("PLATFORM-"):
                targets.append(("PLATFORM", up))
                break
            if up.startswith("VEHICLE-"):
                break
            targets.append(("PART", up))
            up = parent_of.get(up)
            hops += 1
        for sib in rng.sample(children.get(parent_of.get(part_id, ""), []), min(3, len(children.get(parent_of.get(part_id, ""), [])))):
            if sib != part_id:
                targets.append(("PART", sib))
        for prog in sorted({trim_program[t] for t in trims_using.get(part_id, set())}):
            targets.append(("PROGRAM", prog))
        targets.append(("SUPPLIER", p["supplier_code"]))
        targets.append(("DOCUMENT", f"DOC-FOR:{part_id}"))
        if reason == "REGULATORY" or rng.random() < 0.18:
            targets.append(("CERTIFICATION", rng.choice(["UNECE-R100", "FMVSS-305", "UNECE-R155", "FMVSS-208", "EU-2019/2144"])))
        if p["category"] in ("Software", "Electrical", "Power Electronics") and rng.random() < 0.6:
            targets.append(("SOFTWARE", f"SWC-{rng.randint(1, 12):03d}"))
        for kind, ref in targets:
            resolved = 1
            if kind == "PART" and ref in unresolvable_service and rng.random() < 0.75:
                resolved = 0
            impacts.append({"eco_id": eco_id, "impact_type": kind, "target_ref": ref, "resolved": resolved})
        # effectivity per trim that uses the part
        if approved:
            for trim_id in sorted(trims_using.get(part_id, set()) or {rng.choice(a.trims)["trim_id"]}):
                cut_in = add_days(release, rng.randint(15, 45))
                later = [v for v in a.vehicles_by_trim.get(trim_id, []) if d(v["production_date"]) >= cut_in]
                effectivity.append({"eco_id": eco_id, "trim_id": trim_id, "cut_in_date": iso(cut_in),
                                    "cut_in_vin": later[0]["vin"] if later else None, "plant_id": "PLANT-DET"})
        return eco_id

    # 1. designed ECOs: raised on field evidence, approved, cut-in mid-window so both sides have exposure
    for k, fm in enumerate(designed):
        raised = rand_date(rng, d("2025-09-15"), d("2025-11-10"))
        eco_id = raise_ecr(fm["part_id"], "FIELD_FAILURE", raised, fm=fm, force_outcome="IMPLEMENTED")
        (intent["effective"] if k < config.N_DESIGNED_EFFECTIVE_ECOS else intent["ineffective"]).append(
            {"eco_id": eco_id, "failure_mode_id": fm["failure_mode_id"], "part_id": fm["part_id"]})

    # 2. everything else
    while len(ecrs) < config.N_ECR:
        reason = weighted_choice(rng, REASONS)
        if reason == "FIELD_FAILURE":
            fm = rng.choice([f for f in fms if f["failure_mode_id"] not in designed_fm_ids])
            part_id = fm["part_id"]
        else:
            fm = None
            pool = [p for p in all_parts if p["category"] == "Software"] if reason == "SOFTWARE_DEFECT" else all_parts
            part_id = rng.choice(pool)["part_id"]
        raise_ecr(part_id, reason, rand_date(rng, *WINDOW), fm=fm)

    return {"eng_change_requests": ecrs, "eng_change_orders": ecos, "eng_eco_ext": eco_ext, "eng_change_impacts": impacts,
            "eng_effectivity": effectivity, "eng_ccb_events": ccb, "_intent": intent}
