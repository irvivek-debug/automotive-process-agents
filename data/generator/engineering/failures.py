"""Failure modes (DFMEA-shaped), including the ones that recur across programmes with the
lesson uncaptured — which is the B6 signal — and the two base DTCs preserved as real modes."""

from __future__ import annotations

from typing import Dict, List

from . import config
from .anchors import Anchors
from .common import d, dumps, iso, rand_date, rng_for, weighted_choice

MECHANISMS = [
    ("thermal propagation between cells", "Battery", ["P0A7F", "P0AFA"]),
    ("coolant loop cavitation under high load", "Thermal", ["P1A10", "P0A81"]),
    ("connector fretting corrosion", "Electrical", ["U0100", "B1A2C"]),
    ("weld seam fatigue at mount bracket", "Chassis", ["C1A00"]),
    ("resolver signal dropout above 9k rpm", "Powertrain", ["P0A3F", "P0A40"]),
    ("gate driver latch-up on cold start", "Power Electronics", ["P0A94", "P1A55"]),
    ("hinge bushing wear causing door sag", "Body", ["B1C40"]),
    ("seat frame weld crack", "Interior", ["B0028"]),
    ("flange bolt relaxation after thermal cycling", "Fasteners", ["C0A11"]),
    ("BMS state-of-charge drift after OTA", "Software", ["P0A80", "U3000"]),
    ("busbar creep at high current", "Power Electronics", ["P0A0A"]),
    ("heat pump compressor stall", "Thermal", ["B1A70", "P0A93"]),
    ("harness chafe at A-pillar pass-through", "Electrical", ["B1A05"]),
    ("subframe bushing separation", "Chassis", ["C1B22"]),
    ("inverter control SW watchdog reset", "Software", ["U0111", "P0A5F"]),
]
PROGRAM_ORDER = ["PROG-001", "PROG-002", "PROG-003", "PROG-004"]


def build(a: Anchors, parts: Dict[str, List[Dict]], seed: int = config.SEED) -> Dict[str, List[Dict]]:
    rng = rng_for(seed, "failures")
    all_parts = parts["_all_parts"]
    by_cat: Dict[str, List[Dict]] = {}
    for p in all_parts:
        by_cat.setdefault(p["category"], []).append(p)
    fms: List[Dict] = []
    fid = 1

    def add(part: Dict, mech: str, codes: List[str], program: str, first_seen, prior=None, owner=None, hot=False):
        nonlocal fid
        sev = rng.randint(6, 10) if hot else rng.randint(3, 9)
        occ = rng.randint(4, 9) if hot else rng.randint(2, 7)
        det = rng.randint(3, 8)
        fm = {"failure_mode_id": f"FM-{fid:04d}", "part_id": part["part_id"], "description": f"{part['name']}: {mech}",
              "dtc_codes": dumps(codes), "severity": sev, "occurrence": occ, "detection": det, "rpn": sev * occ * det,
              "first_seen_program_id": program, "first_seen_on": iso(first_seen), "prior_failure_mode_id": prior,
              "root_cause_owner": owner or weighted_choice(rng, [("OEM_DESIGN", 0.43), ("SUPPLIER", 0.40), ("MANUFACTURING", 0.17)]),
              "lessons_captured": int(rng.random() < (0.15 if prior else 0.55)),
              "base_hazard_per_vehicle_month": round(rng.uniform(0.007, 0.015) if hot else rng.uniform(0.0006, 0.004), 5)}
        fms.append(fm)
        fid += 1
        return fm

    # The two base DTCs, on the base parts, as genuine failure modes (root cause per the estate's own story).
    p001 = next(p for p in all_parts if p["part_id"] == "PART-001")
    p008 = next(p for p in all_parts if p["part_id"] == "PART-008")
    add(p001, "thermal propagation after under-torqued module fastening (LINE-B, BATT-OCT-25B)", ["P0A7F"], "PROG-001", d("2025-10-20"), owner="MANUFACTURING", hot=True)
    add(p008, "cooling loop inefficiency at inverter cold plate", ["P1A10"], "PROG-001", d("2025-11-02"), owner="OEM_DESIGN", hot=True)

    # Hot modes on platform parts so effectiveness has exposure across all trims.
    platform_l1 = [p for p in all_parts if p["shared"] and p["level"] == 1]
    rng.shuffle(platform_l1)
    hot_parts = platform_l1[: config.N_DESIGNED_EFFECTIVE_ECOS + config.N_DESIGNED_INEFFECTIVE_ECOS + 4]
    for p in hot_parts:
        mech, cat, codes = rng.choice([m for m in MECHANISMS if m[1] == p["category"]] or MECHANISMS)
        add(p, mech, codes, "PROG-001", rand_date(rng, d("2025-08-01"), d("2025-10-15")), hot=True)

    # Background modes, with recurrence: a mode on a later programme that is the same mechanism as an earlier one.
    while len(fms) < config.N_FAILURE_MODES:
        mech, cat, codes = rng.choice(MECHANISMS)
        pool = by_cat.get(cat, [])
        if not pool:
            continue
        p = rng.choice(pool)
        prog = p["program_id"] or "PROG-001"
        first = rand_date(rng, d("2025-07-15"), d("2026-06-30"))
        prior = None
        if prog != "PROG-001" and rng.random() < 0.55:
            earlier = [f for f in fms if f["first_seen_program_id"] in PROGRAM_ORDER[:PROGRAM_ORDER.index(prog)]
                       and f["description"].endswith(mech)]
            if earlier:
                prior = rng.choice(earlier)["failure_mode_id"]
            else:
                ep = rng.choice(by_cat[cat])
                pf = add(ep, mech, codes, "PROG-001", rand_date(rng, d("2025-07-01"), d("2025-12-01")))
                prior = pf["failure_mode_id"]
        add(p, mech, codes, prog, first, prior=prior)

    return {"eng_failure_modes": fms}
