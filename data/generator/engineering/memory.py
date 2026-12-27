"""Shared agent memory: the claim envelope and the single adjudication queue. Seeded with a
handful of rows so the graph and UI have shape; agents write the rest as residue of work."""

from __future__ import annotations

from typing import Dict, List

from . import config
from .common import dumps, iso, d, rng_for


def build(parts: Dict, changes: Dict, failures: Dict, seed: int = config.SEED) -> Dict[str, List[Dict]]:
    rng = rng_for(seed, "memory")
    low_conf = [i for i in parts["eng_part_identities"] if i["part_id"] and i["confidence"] < 0.75][:8]
    eff = changes["_intent"]["effective"][:2]
    ineff = changes["_intent"]["ineffective"][:1]
    recurring = [f for f in failures["eng_failure_modes"] if f["prior_failure_mode_id"]][:2]

    claims = []
    for k, x in enumerate(eff):
        claims.append({"claim_id": f"ACL-{k+1:05d}", "author_agent": "change-effectiveness-verifier", "entity_type": "ECO", "entity_id": x["eco_id"],
                       "assertion": f"Post-cut-in claim rate for {x['failure_mode_id']} fell materially versus pre-cut-in vehicles.",
                       "evidence_refs": dumps(["automotive_dataset.warranty_claims", "automotive_dataset.eng_effectivity", "automotive_dataset.mfg_vehicles"]),
                       "confidence": 0.86, "scope": dumps({"program_ids": ["PROG-001", "PROG-002"], "window": list(config.CLAIM_WINDOW)}),
                       "status": "proposed", "asserted_on": "2026-09-01", "superseded_by": None})
    for x in ineff:
        claims.append({"claim_id": f"ACL-{len(claims)+1:05d}", "author_agent": "change-effectiveness-verifier", "entity_type": "ECO", "entity_id": x["eco_id"],
                       "assertion": f"No material change in claim rate for {x['failure_mode_id']} after cut-in; change appears ineffective.",
                       "evidence_refs": dumps(["automotive_dataset.warranty_claims", "automotive_dataset.eng_effectivity"]), "confidence": 0.79,
                       "scope": dumps({"window": list(config.CLAIM_WINDOW)}), "status": "proposed", "asserted_on": "2026-09-01", "superseded_by": None})
    for f in recurring:
        claims.append({"claim_id": f"ACL-{len(claims)+1:05d}", "author_agent": "field-evidence-justification", "entity_type": "FAILURE_MODE",
                       "entity_id": f["failure_mode_id"], "assertion": f"Mechanism previously seen as {f['prior_failure_mode_id']} on {f['first_seen_program_id']}; lesson not captured.",
                       "evidence_refs": dumps(["automotive_dataset.eng_failure_modes"]), "confidence": 0.9, "scope": dumps({}),
                       "status": "corroborated", "asserted_on": "2026-09-02", "superseded_by": None})
    claims.append({"claim_id": f"ACL-{len(claims)+1:05d}", "author_agent": "blast-radius-analyst", "entity_type": "PART", "entity_id": "PART-001",
                   "assertion": "Where-used for PART-001 spans three trims; two child parts have no resolvable service identity.",
                   "evidence_refs": dumps(["automotive_dataset.eng_bom", "automotive_dataset.eng_part_identities"]), "confidence": 0.93,
                   "scope": dumps({"program_ids": ["PROG-001", "PROG-002"]}), "status": "accepted", "asserted_on": "2026-08-28", "superseded_by": None})

    queue = []
    for k, i in enumerate(low_conf):
        queue.append({"item_id": f"ADJ-{k+1:05d}", "kind": "IDENTITY_MATCH", "ref_id": i["identity_id"], "confidence": i["confidence"],
                      "proposed_resolution": f"{i['identifier']} ({i['system']}) -> {i['part_id']}", "assigned_to": rng.choice(["Priya Natarajan", "Marcus Bell", "Lena Fischer"]),
                      "status": "OPEN", "opened_on": "2026-09-03", "decided_on": None, "decision": None})
    for c in claims:
        if c["status"] == "proposed":
            queue.append({"item_id": f"ADJ-{len(queue)+1:05d}", "kind": "MEMORY_CLAIM", "ref_id": c["claim_id"], "confidence": c["confidence"],
                          "proposed_resolution": "promote to accepted", "assigned_to": "Sunita Iyer", "status": "OPEN", "opened_on": "2026-09-03",
                          "decided_on": None, "decision": None})
    return {"agent_claims": claims, "adjudication_queue": queue}
