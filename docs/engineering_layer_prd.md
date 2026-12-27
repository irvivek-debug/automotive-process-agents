# Engineering Layer PRD — product requirements, user stories, and the data they need

**Status:** Phase 1 gate artifact. Approved for data build by the product owner on 2026-09-05
("go ahead create, source data so the entire application is connected and not discrete").
**Parent thesis:** *The Engineering Memory Thesis* (automotive cut, v6).
**Estate it extends:** `automotive-agents` — the NVA EV OEM (programmes PROG-001..004,
trims TRIM-001..008, 1,200 built VINs, 7 tiered suppliers, DTC-coded telemetry, torque-trace
warranty audit, 108 registered agents).

---

## 1. Problem statement

The NVA estate has a rich vehicle, telemetry, manufacturing, finance and dealer layer sitting on an
engineering layer of **8 parts and 6 change orders**. Nothing in it can answer the questions the
thesis says an OEM must be able to answer — *what does this change touch, was this failure seen
before, did last year's fix work, is this the same part as that one* — because the data that would
carry those answers does not exist. Every engineering agent in the manifest (ECO agents #26–30,
DFMEA #16–20, CAD specs #11–15, supplier qualification #31–35) is therefore grounded on a toy.

The business quantities at stake are the ones the thesis sources: warranty at roughly 3–4% of OEM
revenue with 80–90% of it carried by the OEM; a routinely-recoverable-but-unrecovered gap of
4–14% of warranty total; new-part-number cost of $5k–$25k each with a 10–20% duplicate share.

## 2. Personas (carried from Phase 0, not rewritten)

Design Release Engineer (primary) · Platform/Commonality Engineer · Supplier Technical Engineer ·
CAE Analyst · Function Owner (SDV) · Homologation Engineer · Field Quality Engineer.
The knowledge steward (§10 of the thesis) is a consumer of the adjudication queue, not a persona
with its own screen at this phase.

## 3. User stories and the join path each one needs

Every story is written so it can be answered by a join, and every join is asserted non-empty with a
real signal by `tests/test_connectivity.py`. A story with no join path is not in scope.

| # | As a… | I want to… | So that… | Join path (tables) | Branch |
|---|---|---|---|---|---|
| U1 | DRE | see everything an ECR touches across variants, programmes, documents and certified positions | I sign a release I can defend | ecr → eco → eng_change_impacts → eng_bom / eng_vehicle_spec_mappings → planning_trims → planning_programs; → eng_documents; → eng_requirements(REGULATORY) | B5 |
| U2 | DRE | know that some affected parts could **not** be resolved to the service catalogue | I am not handed a confident, incomplete impact statement | eng_change_impacts.resolved = 0 → eng_part_identities (no SERVICE identity resolves) | B5 · §06 move 05 |
| U3 | DRE | see whether a warranty spike on my part matches a failure mode already seen on a prior programme | I stop re-diagnosing a solved problem | warranty_claims → eng_failure_modes (via dtc / defect_code) → prior_failure_mode_id → planning_programs | B6 |
| U4 | Field Quality | know whether the claim rate actually dropped after an ECO's cut-in | I can tell the board which fixes worked | eng_effectivity → mfg_vehicles.production_date (denominator) → warranty_claims (numerator, by failure mode) | B6 |
| U5 | Field Quality | see the recovery position on claims whose root cause sits with a supplier | recovery is evidenced, not argued | warranty_claims → eng_failure_modes.root_cause_owner → supply_suppliers → supplier_recovery | B6 · §10 |
| U6 | Platform Engineer | know whether an existing part or parametric family already covers a proposed new part | part count stops growing | eng_bom_parts → eng_geometry_descriptors (near-duplicate pairs) → eng_part_identities → eng_parametric_families | B2 |
| U7 | Supplier Technical Eng. | know what a Tier-1 can actually receive for a change and what is lost in translation | I do not release a change that is correct and unexecutable | eng_change_impacts → eng_bom_parts.supplier_code → supply_suppliers.tier_level → eng_documents.format (AP242 vs IGES/JT) | B5 · boundary |
| U8 | CAE Analyst | know whether we have effectively run this case before, and whether the archive is trainable | solve budget goes to the genuinely unknown | eng_cae_runs (parameter_json present / absent) → eng_bom_parts → eng_geometry_descriptors | B4 |
| U9 | Function Owner | see the thread from requirement to implementing part/software to verifying test | I can say whether the function is done | eng_functions → eng_requirements → eng_requirement_links → eng_bom_parts / eng_software_components → eng_cae_runs | B1 · cadence |
| U10 | Homologation Eng. | know instantly which markets and regulations a change touches | no unplanned re-homologation at launch | eng_change_impacts(impact_type = CERTIFICATION) → eng_requirements(type = REGULATORY, market) | B5 |
| U11 | Knowledge steward | adjudicate uncertain identity matches and agent claims in one queue | one queue, not two | adjudication_queue → eng_part_identities / agent_claims | §06 · §07 |
| U12 | Any agent | recall what another agent concluded about this part, with provenance and status | shared memory is safe by construction | agent_claims (entity_type, entity_id, status, evidence_refs) | shared memory |
| U13 | Data steward | harvest the engineers' shadow cross-reference spreadsheets as seed labels | the ontology starts from real, human-curated mappings | data/shadow_crosswalks/*.xlsx → eng_identity_crosswalk | §06 move 03 |
| U14 | Existing 108 agents | keep working unchanged | the estate is extended, not broken | every pre-existing row and column preserved byte-for-byte | — |

## 4. Success metrics for the data layer (what the tests assert)

These are the generator's acceptance thresholds. They live in `config.py` and are asserted as
*properties* (bands and ratios), never as literal row counts.

| Metric | Band | Why this band |
|---|---|---|
| Identities per canonical part | 3–5 | ENG / MFG / SERVICE / SUPPLIER / LEGACY realities |
| Unresolvable identity share | 15–20% | move 05 needs something to be loud about |
| Raw attribute rows with undeclared unit | ≈30% | the `mass_kg` / `weight` / `WT_LBS` problem |
| Parts in the "acquired" subtree with a foreign taxonomy | ≈12% | simulated acquisition |
| Stale crosswalk rows (right pre-renumbering, wrong after) | ≈18% | the renumbering event |
| Failure modes on PROG-002+ with a prior instance on an earlier programme | ≥30% | lessons not learned |
| ECO rejection rate | 35–45% | plausible bad baseline (Teradyne before-state was 70%) |
| ECOs with a ≥40% post-cut-in claim-rate drop **and** z ≤ −1.5 vs the pre-cut-in rate | ≥8 | true positives; a drop noise could explain does not count |
| ECOs whose post-cut-in claims sit within \|z\| ≤ 2.5 of the Poisson expectation at the pre-cut-in rate | ≥5 | true negatives, stated as the verifier's own statistic rather than a relative band |
| Geometric near-duplicate pairs with different part numbers | ≥80 | the naming-immune signal |
| CAE runs with no parameterisation | ≈40% | the "is the archive trainable" audit |
| OEM share of warranty cost | 80–90% | public-filing figure |
| Recoverable-but-unrecovered share of warranty total | 4–14% | industry recovery-gap figure |

## 5. Data model — what is new, what is extended, what is untouched

**Governing rule: extend, never mutate.** Pre-existing rows and columns survive byte-for-byte
(`tests/test_extend_never_mutate.py`). New rows in existing tables use the base ID formats in
disjoint ranges. New tables hang off existing keys (`part_id`, `vin`, `trim_id`, `program_id`,
`supplier_code`, `eco_id`, `claim_id`) so the deployed `automotive_graph` extends without conflict.

### 5.1 Numbering eras (deliberate)
The base estate's `PART-NNN` (3-digit) and `ECO-NNN` are treated as the **legacy numbering era**.
New engineering parts are `PART-NNNNN` (5-digit, from 01000). The era is recorded explicitly in
`eng_part_identities.numbering_scheme` so it is a fact the ontology has to handle, not an accident.

### 5.2 Extended tables (append only, same columns)
| DB | Table | Base rows | Appended | Range |
|---|---|---|---|---|
| planning_bom | eng_bom_parts | 8 | ≈2,800 | PART-01000+ |
| planning_bom | eng_change_orders | 6 | ≈300 | ECO-100+ |
| planning_bom | eng_vehicle_spec_mappings | 12 | ≈3,000 | MAP-1000+ |
| aftersales_warranty | warranty_claims / aftersales_orders / _appointments / _parts_requisitions / warranty_claim_audits | 12 each | ≈2,400 each | CLM-1000+, WO-100000+, APT-1000+, REQ-1000+, AUD-1000+ |

### 5.3 New tables (`engineering_plm.db`; loaded to `automotive_dataset` alongside the rest)

**Identity & ontology** — `eng_part_identities` (identity_id, part_id NULLABLE, system, identifier,
numbering_scheme, resolvable, confidence), `eng_part_attributes_raw` (source_system, part_ref,
attribute_name, value, unit NULLABLE), `eng_identity_crosswalk` (from_identifier, to_identifier,
asserted_by, asserted_on, valid_from, valid_to, stale_flag), `eng_part_taxonomy` (part_id,
taxonomy_scheme, class_code) — plus `data/shadow_crosswalks/*.xlsx`.

**Structure** — `eng_bom` (parent_part_id, child_part_id, quantity, level, variant_condition),
`eng_parametric_families` (family_id, envelope_json, member part_ids), `eng_software_components`
(swc_id, ecu, version, release_cadence_days).

**Change** — `eng_change_requests` (ecr_id, part_id, raised_by, raised_on, reason_category,
evidence_claim_ids, state, resolved_state_on, cycle_time_days, duplicate_of_ecr_id NULLABLE),
`eng_change_impacts` (eco_id, impact_type ∈ {PART, DOCUMENT, PROGRAM, CERTIFICATION, SUPPLIER,
SOFTWARE}, target_ref, resolved 0/1), `eng_effectivity` (eco_id, trim_id, cut_in_date, cut_in_vin,
plant_id), `eng_ccb_events` (eco_id, event, event_on, actor).

**Failure & field** — `eng_failure_modes` (failure_mode_id, part_id, description, dtc_codes,
severity, occurrence, detection, rpn, first_seen_program_id, prior_failure_mode_id NULLABLE,
root_cause_owner ∈ {OEM_DESIGN, SUPPLIER, MANUFACTURING}, lessons_captured 0/1),
`supplier_recovery` (claim_id, supplier_code, claim_amount, recovered_amount, status,
evidence_quality), `field_complaints` (NHTSA ODI shape: odi_number, program_id, component,
summary, incident_date, crash, fire, injuries, source ∈ {NHTSA_ODI, SYNTHETIC}).

**Archive** — `eng_documents` (doc_id, part_id, doc_type, format ∈ {IGES, STEP_AP203, STEP_AP242,
JT, DWG, PDF_SCAN}, era, revision, title_block_part_number, supersedes_part_number, material,
gdt_present), `eng_geometry_descriptors` (part_id, volume_mm3, surface_area_mm2, bbox_x/y/z,
mass_kg, face_count, hole_count, descriptor_json), `eng_cae_runs` (run_id, part_id, solver,
run_date, parameter_json NULLABLE, result_json).

**Requirements** — `eng_functions` (function_id, program_id, domain ∈ {MECH, EE, SW}, cadence_days),
`eng_requirements` (req_id, function_id, type ∈ {FUNCTIONAL, SAFETY, REGULATORY}, asil, market,
text), `eng_requirement_links` (req_id, target_type, target_ref, link_type ∈ {IMPLEMENTED_BY,
VERIFIED_BY}).

**Memory** — `agent_claims` (claim_id, author_agent, entity_type, entity_id, assertion,
evidence_refs, confidence, scope, status ∈ {proposed, corroborated, accepted, superseded,
retracted}, asserted_on), `adjudication_queue` (item_id, kind ∈ {IDENTITY_MATCH, MEMORY_CLAIM},
ref_id, confidence, assigned_to, status).

### 5.4 Claim attribution — and why DTC alone is not enough
`claim_failure_attribution` (claim_id, failure_mode_id, part_id, basis, confidence) records the quality function's
attribution of each engineering-layer claim to a failure mode. It exists because DTC codes are **deliberately shared
across modes** (as they are in life): an agent that attributes claims by DTC alone pools several modes into one count
and cannot see an ECO's effect. `test_dtc_alone_overattributes` keeps that trap real.

## 6. Field data sourcing

`field_complaints` holds two sources side by side, distinguished by `source`. **Synthetic** rows (`SYNTHETIC`) are
derived from the failure modes and carry `failure_mode_id`, so the field→design join is never empty. **Real** rows
(`NHTSA_ODI`) are fetched with `--fetch` from `api.nhtsa.gov` for a real-vehicle analogue of each programme
(`config.NHTSA_ANALOGUES`: Model 3 / Model Y / Taycan / E-Transit) and re-keyed to the programme; each keeps its real
make/model/year and carries no `failure_mode_id` — matching real complaint text to the synthetic failure modes is an
agent task, not a generator assumption. A zero result for any analogue raises; nothing falls back silently. Fetched rows are checked in as
`data/nhtsa_odi_cache.json` — a plain run reuses them (reproducible, offline), `--fetch` refreshes them.

## 7. Assumption ledger (carried forward verbatim from Phase 0, plus build-time additions)

* **ASSUMPTION**: No ERP join. Impact answers name affected parts, documents, programmes and
  certifications but cannot cost them or check open POs. — *If wrong, add cut-in/effectivity
  costing as a sixth branch.*
* **ASSUMPTION**: No requirements/ALM system of record; `eng_requirements` is generated. — *If a
  real ALM appears, the link table is the only thing that changes.*
* **ASSUMPTION**: Baseline ECO cycle time and rejection rate are unmeasured at the client; the
  generated baseline (median ≈40 days, rejection 35–45%) is a plausible-bad starting point, not a
  claim about any OEM.
* **ASSUMPTION**: The NVA estate's 3-digit part scheme is the legacy era. — *Deliberate reuse; if
  the base generator ever re-mints IDs, `test_extend_never_mutate` fails first.*
* **ASSUMPTION (build)**: Real NHTSA rows are re-keyed from analogue vehicles, not from NVA vehicles (which do not
  exist). — *They evidence the shape and language of real field complaints; they are not claims about NVA.*
* **ASSUMPTION (build)**: PROG-004's real analogue is thin and not electric — E-Transit 2022–2025 return zero ODI
  rows and Transit / Transit Connect return HTTP 400 (oversized result sets), so the first usable candidate was
  Chevrolet Express 2023 with 2 complaints. — *Swap in a better analogue in `config.NHTSA_ANALOGUES` when one is
  known; nothing else changes.*
* **ASSUMPTION (build)**: Real ODI rows are stored as received, including data-entry errors (a 1973 incident date on
  a 2022 Model 3). — *Deliberate: provenance-tagged field reality is the point; sanity-flagging is an agent task.*
* **ASSUMPTION (build)**: No CAD files are shipped; the archive is represented by documents,
  format eras and geometry descriptors. — *Descriptor extraction from real STEP (ABC/MCB/Fusion
  360 Gallery) is the v2 step and drops into `eng_geometry_descriptors` unchanged.*

## 8. Out of scope

Real PLM connectivity (Teamcenter/3DEXPERIENCE), native CAD parsing, surrogate model training,
UX screens (Phase 2), agent code (Phase 5), property graph DDL (Phase 3 §3 — written
after this data lands and is verified).

## 9. How to run

```bash
python3 scripts/generate_automotive_data.py          # base estate (wipes and recreates the .db files)
python3 scripts/generate_engineering_layer.py        # this layer: idempotent post-step
python3 -m unittest discover -s data/generator/engineering/tests -v
```

The engineering layer must be re-applied after any base regeneration, because the base generator
removes the database files before recreating them.
