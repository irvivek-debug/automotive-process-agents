"""All tunable numbers for the engineering layer live here and nowhere else.

Two kinds of value:
  * VOLUMES  — how much to generate. Tests never pin these; they assert properties.
  * THRESHOLDS — the PRD §4 bands. Tests import these so the brief and the gate are one number.
"""

from __future__ import annotations

import os

# ---------------------------------------------------------------- paths
_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(_HERE, "..", "..", ".."))
DATA_DIR = os.path.join(REPO_ROOT, "data")
PLANNING_DB = os.path.join(DATA_DIR, "planning_bom.db")
WARRANTY_DB = os.path.join(DATA_DIR, "aftersales_warranty.db")
MES_DB = os.path.join(DATA_DIR, "manufacturing_mes.db")
IOT_DB = os.path.join(DATA_DIR, "connected_vehicle_iot.db")
SUPPLY_DB = os.path.join(DATA_DIR, "supply_chain.db")
SALES_DB = os.path.join(DATA_DIR, "sales_dealership.db")
ENGINEERING_DB = os.path.join(DATA_DIR, "engineering_plm.db")
SHADOW_XLSX_DIR = os.path.join(DATA_DIR, "shadow_crosswalks")

SEED = 20260905

# ---------------------------------------------------------------- id ranges (disjoint from base)
# Base estate: PART-001..008, ECO-001..006, MAP-001..012, CLM-0001..0012, WO-000000..001199,
# APT-/REQ-/AUD-0001..0012. Everything here starts above those so re-runs can range-delete.
PART_ID_START = 1000            # PART-01000  (5-digit: the *current* numbering era)
ECO_ID_START = 100              # ECO-100     (3-digit, same width as base)
MAP_ID_START = 1000             # MAP-1000
CLM_ID_START = 1000             # CLM-1000
WO_ID_START = 100000            # WO-100000   (6-digit, same width as base)
APT_ID_START = 1000
REQ_ID_START = 1000
AUD_ID_START = 1000

# ---------------------------------------------------------------- volumes
N_PLATFORM_PARTS = 900          # shared across programmes
N_PROGRAM_PARTS_EACH = 380      # programme-specific, x4
N_VARIANT_PARTS = 400           # trim-conditional
N_ECR = 420
N_FAILURE_MODES = 140
N_CLAIMS = 2400
N_FIELD_COMPLAINTS = 600
N_CAE_RUNS = 900
N_FUNCTIONS = 60
N_REQUIREMENTS = 700
N_SHADOW_WORKBOOKS = 4

CLAIM_WINDOW = ("2025-08-01", "2026-08-31")

# ---------------------------------------------------------------- thresholds (PRD §4)
IDENTITIES_PER_PART = (3, 5)
UNRESOLVABLE_IDENTITY_SHARE = (0.15, 0.20)
ATTR_UNIT_MISSING_SHARE = (0.25, 0.35)
ATTR_NAME_VARIANT_SHARE_MIN = 0.25
ACQUIRED_SUBTREE_SHARE = (0.10, 0.14)
CROSSWALK_STALE_SHARE = (0.15, 0.21)
RECURRING_FAILURE_SHARE_MIN = 0.30
ECO_REJECTION_RATE = (0.35, 0.45)
EFFECTIVE_ECO_MIN = 8
EFFECTIVE_ECO_DROP_MIN = 0.40
INEFFECTIVE_ECO_MIN = 5
INEFFECTIVE_ECO_Z_MAX = 2.5          # |z| of post-cut-in claims vs Poisson expectation at the pre-cut-in rate
EFFECTIVE_ECO_Z_MAX = -1.5           # a drop that noise could explain is not evidence
NEAR_DUP_PAIRS_MIN = 80
CAE_UNPARAMETERISED_SHARE = (0.35, 0.45)
OEM_WARRANTY_SHARE = (0.80, 0.90)
RECOVERY_GAP_SHARE = (0.04, 0.14)

# Generator intent used as the mutation control for the effectiveness test (not stored in data).
N_DESIGNED_EFFECTIVE_ECOS = 14
N_DESIGNED_INEFFECTIVE_ECOS = 9
EFFECTIVE_HAZARD_MULTIPLIER = 0.35
INEFFECTIVE_HAZARD_MULTIPLIER = 1.0

# ---------------------------------------------------------------- external sources
ENABLE_EXTERNAL_FETCH = False   # NHTSA ODI; flipped by --fetch on the entry script
NHTSA_COMPLAINTS_URL = "https://api.nhtsa.gov/complaints/complaintsByVehicle"
# Real-vehicle analogues for the fictional programmes. Real ODI complaints are fetched for these and
# re-keyed to the programme; the row keeps the real make/model/year so provenance is explicit.
# Ordered candidates per programme: the first analogue with complaints is used, printed, and
# recorded on every row (make/model/year); exhausting the list is a hard failure, never a fallback.
NHTSA_ANALOGUES = {
    "PROG-001": [("tesla", "model 3", 2022), ("tesla", "model 3", 2021)],                                   # premium EV sedan
    "PROG-002": [("rivian", "r1s", 2023), ("rivian", "r1s", 2022)],                                         # family EV SUV
    "PROG-003": [("porsche", "taycan", 2022), ("porsche", "taycan", 2021)],                                 # performance EV
    "PROG-004": [("ford", "e-transit", 2024), ("ford", "e-transit", 2025), ("ford", "transit connect", 2023),
                 ("chevrolet", "express", 2023), ("ram", "promaster", 2022)],                                # cargo van (electric first)
}
NHTSA_MAX_PER_PROGRAM = 250
# Fetched rows are a sourced input, checked in: a plain run reuses them; --fetch refreshes them.
NHTSA_CACHE = os.path.join(DATA_DIR, "nhtsa_odi_cache.json")
