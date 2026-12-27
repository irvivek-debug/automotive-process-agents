"""Warranty claims (with the full work-order chain the base schema expects), supplier recovery,
and NHTSA-shaped field complaints. Claim hazards respect ECO effectivity so the B6 verifier
has true positives and true negatives to find."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List

from . import config
from .anchors import Anchors
from .common import add_days, connect, d, iso, mint, rand_date, rng_for, rows, weighted_choice
from .metrics import month_starts

NHTSA_COMPONENTS = ["ELECTRICAL SYSTEM", "POWER TRAIN", "STRUCTURE", "ENGINE AND ENGINE COOLING", "SERVICE BRAKES",
                    "STEERING", "SUSPENSION", "ELECTRONIC STABILITY CONTROL", "SEATS", "LATCHES/LOCKS/LINKAGES",
                    "FUEL/PROPULSION SYSTEM", "VISIBILITY/WIPER", "AIR BAGS"]
CAT_TO_COMPONENT = {"Battery": "FUEL/PROPULSION SYSTEM", "Powertrain": "POWER TRAIN", "Chassis": "SUSPENSION",
                    "Power Electronics": "ELECTRICAL SYSTEM", "Body": "STRUCTURE", "Thermal": "ENGINE AND ENGINE COOLING",
                    "Electrical": "ELECTRICAL SYSTEM", "Interior": "SEATS", "Fasteners": "STRUCTURE", "Software": "ELECTRICAL SYSTEM"}
MECHANICS = ["Mechanic Austin", "Mechanic Ortega", "Mechanic Nakamura", "Mechanic Lindqvist", "Mechanic Obi"]


def _dealers() -> List[str]:
    with connect(config.SALES_DB, readonly=True) as c:
        return [r["dealer_id"] for r in rows(c, "SELECT dealer_id FROM deal_dealerships ORDER BY dealer_id")]


def build(a: Anchors, parts: Dict, failures: Dict, changes: Dict, seed: int = config.SEED) -> Dict[str, List[Dict]]:
    rng = rng_for(seed, "field")
    window = (d(config.CLAIM_WINDOW[0]), d(config.CLAIM_WINDOW[1]))
    all_parts = parts["_all_parts"]
    part_by_id = {p["part_id"]: p for p in all_parts}
    fms = failures["eng_failure_modes"]
    dealers = _dealers()
    trims_using: Dict[str, set] = {}
    for m in list(parts["eng_vehicle_spec_mappings"]) + a.legacy_mappings:
        trims_using.setdefault(m["part_id"], set()).add(m["trim_id"])
    # ECO effect on hazard, by (failure_mode_id, trim) -> (cut_in_date, multiplier)
    eco_effect: Dict[str, Dict[str, tuple]] = {}
    mult_of_eco = {x["eco_id"]: config.EFFECTIVE_HAZARD_MULTIPLIER for x in changes["_intent"]["effective"]}
    mult_of_eco.update({x["eco_id"]: config.INEFFECTIVE_HAZARD_MULTIPLIER for x in changes["_intent"]["ineffective"]})
    fm_of_eco = {e["eco_id"]: e["failure_mode_id"] for e in changes["eng_eco_ext"] if e["failure_mode_id"]}
    for eff in changes["eng_effectivity"]:
        fm_id = fm_of_eco.get(eff["eco_id"])
        if not fm_id:
            continue
        mult = mult_of_eco.get(eff["eco_id"], 0.6)   # undesigned field-failure ECOs: modest, noisy effect
        eco_effect.setdefault(fm_id, {})[eff["trim_id"]] = (d(eff["cut_in_date"]), mult)

    claims, orders, appts, reqs, audits, recovery, attributions = [], [], [], [], [], [], []
    clm_n, wo_n, apt_n, req_n, aud_n = config.CLM_ID_START, config.WO_ID_START, config.APT_ID_START, config.REQ_ID_START, config.AUD_ID_START
    used_wo = set()

    for fm in fms:
        part = part_by_id[fm["part_id"]]
        codes = json.loads(fm["dtc_codes"])
        trims = trims_using.get(fm["part_id"])
        if not trims:
            # part not on any trim: attach the failure mode to its nearest mapped ancestor's trims via programme
            trims = {t["trim_id"] for t in a.trims if part["shared"] or t["program_id"] == part["program_id"]}
        h = fm["base_hazard_per_vehicle_month"]
        for trim_id in sorted(trims):
            for v in a.vehicles_by_trim.get(trim_id, []):
                pd_ = d(v["production_date"])
                eff = eco_effect.get(fm["failure_mode_id"], {}).get(trim_id)
                hazard = h * (eff[1] if eff and pd_ >= eff[0] else 1.0)
                for ms in month_starts(pd_, window):
                    if rng.random() >= hazard:
                        continue
                    service_day = add_days(ms, rng.randint(0, 27))
                    if service_day > window[1]:
                        continue
                    wo_id = mint("WO", wo_n, 6)
                    wo_n += 1
                    odo = round((service_day - pd_).days * rng.uniform(18, 60), 1)
                    dtc = rng.choice(codes)
                    parts_cost = round(part["cost"] * rng.uniform(1.05, 1.35), 2)
                    labor_cost = round(rng.choice([120, 180, 240, 360, 480]) * rng.uniform(0.9, 1.1), 2)
                    orders.append({"work_order_id": wo_id, "vin": v["vin"], "appointment_date": iso(service_day), "odometer": odo,
                                   "mechanic_name": rng.choice(MECHANICS), "service_type": "DIAGNOSTIC_REPAIR",
                                   "complaint": f"Customer reports {fm['description'].split(': ', 1)[-1]}. Code logged: {dtc}.",
                                   "resolution": f"Confirmed {fm['description'].split(': ', 1)[-1]}. Replaced {part['name']}.",
                                   "replaced_part_id": fm["part_id"]})
                    appts.append({"appointment_id": mint("APT", apt_n, 4), "dealer_id": rng.choice(dealers), "scheduled_date": iso(service_day),
                                  "bay_number": rng.randint(1, 6), "work_order_id": wo_id})
                    apt_n += 1
                    reqs.append({"requisition_id": mint("REQ", req_n, 4), "work_order_id": wo_id, "part_id": fm["part_id"], "quantity": 1,
                                 "stock_out_flag": "TRUE" if rng.random() < 0.07 else "FALSE"})
                    req_n += 1
                    claim_id = mint("CLM", clm_n, 4)
                    clm_n += 1
                    claims.append({"claim_id": claim_id, "vin": v["vin"], "work_order_id": wo_id, "defect_code": dtc,
                                   "approved_amount": round(parts_cost + labor_cost, 2), "parts_cost": parts_cost, "labor_cost": labor_cost,
                                   "claim_date": iso(add_days(service_day, rng.randint(1, 4)))})
                    attributions.append({"claim_id": claim_id, "failure_mode_id": fm["failure_mode_id"], "part_id": fm["part_id"],
                                         "basis": "CAUSAL_PART+DTC", "confidence": round(rng.uniform(0.8, 0.99), 2)})
                    rule = {"MANUFACTURING": "MANUFACTURING_FASTENER_TORQUE_DEVIATION", "SUPPLIER": "SUPPLIER_ROOT_CAUSE_CANDIDATE",
                            "OEM_DESIGN": "DESIGN_FAILURE_MODE_MATCH"}[fm["root_cause_owner"]]
                    prob = round(rng.uniform(0.55, 0.98), 2)
                    decision = weighted_choice(rng, [("PAYOUT_RELEASED", 0.78), ("AUDIT_HOLD", 0.14), ("AUDIT_REJECTED_RECALL_MAPPED", 0.08)])
                    audits.append({"audit_id": mint("AUD", aud_n, 4), "claim_id": claim_id, "rule_triggered": rule, "anomaly_probability": prob,
                                   "audit_decision": decision})
                    aud_n += 1
                    if fm["root_cause_owner"] == "SUPPLIER":
                        total = parts_cost + labor_cost
                        evidence = weighted_choice(rng, [("STRONG", 0.50), ("WEAK", 0.35), ("NONE", 0.15)])
                        if evidence == "STRONG":
                            status = weighted_choice(rng, [("RECOVERED", 0.72), ("PARTIAL", 0.20), ("PENDING", 0.08)])
                        elif evidence == "WEAK":
                            status = weighted_choice(rng, [("PARTIAL", 0.38), ("DENIED", 0.28), ("NOT_PURSUED", 0.17), ("PENDING", 0.17)])
                        else:
                            status = weighted_choice(rng, [("NOT_PURSUED", 0.8), ("DENIED", 0.2)])
                        recovered = {"RECOVERED": total * rng.uniform(0.85, 1.0), "PARTIAL": total * rng.uniform(0.3, 0.6)}.get(status, 0.0)
                        recovery.append({"recovery_id": f"RCV-{len(recovery)+1:05d}", "claim_id": claim_id, "supplier_code": part["supplier_code"],
                                         "claim_amount": round(total, 2), "recovered_amount": round(recovered, 2), "status": status,
                                         "evidence_quality": evidence, "failure_mode_id": fm["failure_mode_id"]})
                    if len(claims) >= 9000:
                        break

    # field complaints (NHTSA ODI shape), synthetic unless fetched
    complaints: List[Dict] = []
    for i in range(config.N_FIELD_COMPLAINTS):
        fm = rng.choice(fms)
        part = part_by_id[fm["part_id"]]
        prog = part["program_id"] or rng.choice(a.programs)["program_id"]
        linked = rng.random() < 0.7
        vin = rng.choice(a.vehicles)["vin"] if rng.random() < 0.55 else None
        complaints.append({"odi_number": str(11000000000 + rng.randint(1, 99999999)), "program_id": prog,
                           "component": CAT_TO_COMPONENT[part["category"]] if linked else rng.choice(NHTSA_COMPONENTS),
                           "summary": (f"VEHICLE EXHIBITED {fm['description'].split(': ', 1)[-1].upper()}. DEALER UNABLE TO DUPLICATE ON FIRST VISIT."
                                       if linked else "CONSUMER STATES INTERMITTENT WARNING LIGHT; NO FAULT FOUND AT DEALER."),
                           "incident_date": iso(rand_date(rng, d("2025-09-01"), d("2026-08-20"))), "crash": int(rng.random() < 0.03),
                           "fire": int(rng.random() < 0.02 and part["category"] == "Battery"), "injuries": rng.choice([0, 0, 0, 0, 1]),
                           "vin": vin, "failure_mode_id": fm["failure_mode_id"] if linked else None, "source": "SYNTHETIC",
                           "make": "NVA", "model": prog, "model_year": 2026})

    return {"warranty_claims": claims, "aftersales_orders": orders, "aftersales_appointments": appts,
            "aftersales_parts_requisitions": reqs, "warranty_claim_audits": audits, "supplier_recovery": recovery,
            "claim_failure_attribution": attributions,
            "field_complaints": complaints}


class NhtsaRejected(RuntimeError):
    """NHTSA answered 400 for this make/model/year under every encoding — the candidate is unusable
    (typically an oversized result set). Distinct from network/5xx errors, which still abort."""


def _iso_from_us(s):
    """NHTSA dates arrive as MM/DD/YYYY; every other date in the estate is ISO."""
    if not s:
        return None
    try:
        m, day, y = s[:10].split("/")
        return f"{int(y):04d}-{int(m):02d}-{int(day):02d}"
    except ValueError:
        return None


def fetch_nhtsa(make: str, model: str, model_year: int, program_id: str) -> List[Dict]:
    """Real ODI complaints, re-keyed to a programme. Only called with --fetch; raises on failure
    rather than returning [] so a network problem never masquerades as 'no complaints'."""
    if not config.ENABLE_EXTERNAL_FETCH:
        raise RuntimeError("external fetch disabled; pass --fetch to enable")
    # percent-encode first (spaces as %20); on a 400 retry once with form encoding (+). Any failure
    # names the exact URL, because a fetch that fails quietly is indistinguishable from "no complaints".
    attempts = [
        f"make={urllib.parse.quote(make, safe='')}&model={urllib.parse.quote(model, safe='')}&modelYear={model_year}",
        urllib.parse.urlencode({"make": make, "model": model, "modelYear": model_year}),
    ]
    payload, last_err = None, None
    for qs in attempts:
        url = f"{config.NHTSA_COMPLAINTS_URL}?{qs}"
        try:
            with urllib.request.urlopen(url, timeout=45) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            last_err = f"HTTP {e.code} for {url}"
            if e.code != 400:
                raise RuntimeError(last_err)
    if payload is None:
        raise NhtsaRejected(f"NHTSA rejected every encoding: {last_err}")
    results = payload.get("results")
    if results is None:
        raise RuntimeError(f"NHTSA payload had no results key: {list(payload.keys())}")
    out = []
    for r in results:
        out.append({"odi_number": str(r.get("odiNumber")), "program_id": program_id, "component": r.get("components"),
                    "summary": r.get("summary"), "incident_date": _iso_from_us(r.get("dateOfIncident")),
                    "crash": int(bool(r.get("crash"))), "fire": int(bool(r.get("fire"))), "injuries": int(r.get("numberOfInjuries") or 0),
                    "vin": None, "failure_mode_id": None, "source": "NHTSA_ODI", "make": make, "model": model, "model_year": model_year})
    return out
