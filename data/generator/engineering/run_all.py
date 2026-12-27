"""One command: build the engineering layer on top of the existing NVA estate.

    python3 scripts/generate_engineering_layer.py            # synthetic field complaints
    python3 scripts/generate_engineering_layer.py --fetch    # replace with real NHTSA ODI rows

Order is fixed by what reads whose output: anchors -> parts -> failures -> changes -> field
-> archive -> memory -> write. Every step is seeded from config.SEED via a stable hash, so two
runs in two processes produce identical databases.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Dict, List

from . import anchors, archive, changes, config, failures, field, memory, parts, write
from .common import GenerationError, rng_for


def shadow_workbooks(parts_out: Dict, seed: int = config.SEED) -> Dict[str, List[Dict]]:
    """Four engineers' private cross-reference spreadsheets, each a partial, inconsistent view
    of the crosswalk. The harvest step in the ontology solve reads these."""
    rng = rng_for(seed, "shadow")
    xw = parts_out["eng_identity_crosswalk"]
    rng.shuffle(xw := list(xw))
    books: Dict[str, List[Dict]] = {}
    styles = [
        ("priya_xref_v7_FINAL", lambda r: {"Old PN": r["from_identifier"], "New PN": r["to_identifier"], "System": r["from_system"], "Notes": rng.choice(["", "", "check w/ Marcus", "superseded?", "from Velox drawing"])}),
        ("marcus_parts_lookup", lambda r: {"legacy": r["from_identifier"].strip(), "current": r["to_identifier"], "src": r["from_system"].lower(), "added": r["asserted_on"]}),
        ("velox_migration_map_2023", lambda r: {"VELOX_ID": r["from_identifier"], "NVA_PN": r["to_identifier"], "confidence": rng.choice(["high", "med", "low", ""]), "owner": r["asserted_by"]}),
        ("service_catalog_xref_DRAFT", lambda r: {"Service No": r["from_identifier"], "Eng Part Number ": r["to_identifier"], "Comment": rng.choice(["", "dup?", "verify rev", "typo in cat"])}),
    ]
    for k, (name, fmt) in enumerate(styles[: config.N_SHADOW_WORKBOOKS]):
        subset = xw[k::4][: rng.randint(180, 420)]
        rws = [fmt(r) for r in subset]
        # human mess: a few whitespace-padded and lowercase identifiers, one duplicated row
        for r in rng.sample(rws, min(12, len(rws))):
            key = next(iter(r))
            r[key] = ("  " + str(r[key]) + " ") if rng.random() < 0.5 else str(r[key]).lower()
        if rws:
            rws.append(dict(rws[0]))
        books[name] = rws
    return books


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="fetch real NHTSA ODI complaints (network)")
    ap.add_argument("--seed", type=int, default=config.SEED)
    args = ap.parse_args(argv)
    if args.fetch:
        config.ENABLE_EXTERNAL_FETCH = True
    t0 = time.time()
    a = anchors.load()
    print(f"anchors: {len(a.programs)} programmes, {len(a.trims)} trims, {len(a.vehicles)} vehicles, {len(a.legacy_parts)} legacy parts")
    p = parts.build(a, args.seed)
    f = failures.build(a, p, args.seed)
    ch = changes.build(a, p, f, args.seed)
    fd = field.build(a, p, f, ch, args.seed)
    if args.fetch:
        real = []
        for prog in a.programs:
            got, tried = [], []
            for make, model, year in config.NHTSA_ANALOGUES[prog["program_id"]]:
                try:
                    got = field.fetch_nhtsa(make, model, year, prog["program_id"])[: config.NHTSA_MAX_PER_PROGRAM]
                except field.NhtsaRejected as e:
                    got = []
                    tried.append(f"{make} {model} {year}: HTTP 400")
                    continue
                tried.append(f"{make} {model} {year}: {len(got)}")
                if got:
                    break
            if not got:
                raise GenerationError(f"NHTSA returned zero complaints for every analogue of {prog['program_id']} "
                                      f"({'; '.join(tried)}); refusing to fall back to synthetic silently")
            print(f"  NHTSA {prog['program_id']} <- {make} {model} {year}: {len(got)} complaints" + (f"   (tried: {'; '.join(tried[:-1])})" if len(tried) > 1 else ""))
            real.extend(got)
        # real rows coexist with the synthetic, failure-mode-linked rows; `source` tells them apart
        fd["field_complaints"] = real + fd["field_complaints"]
        with open(config.NHTSA_CACHE, "w") as fh:
            json.dump(real, fh, indent=1, sort_keys=True)
        print(f"fetched {len(real)} NHTSA rows -> {os.path.basename(config.NHTSA_CACHE)}; {len(fd['field_complaints'])} field_complaints total")
    elif os.path.exists(config.NHTSA_CACHE):
        with open(config.NHTSA_CACHE) as fh:
            real = json.load(fh)
        if not real:
            raise GenerationError(f"{config.NHTSA_CACHE} exists but is empty; delete it or run with --fetch")
        fd["field_complaints"] = real + fd["field_complaints"]
        print(f"NHTSA rows from {os.path.basename(config.NHTSA_CACHE)}: {len(real)} (run with --fetch to refresh)")
    else:
        print("no NHTSA cache and no --fetch: field_complaints are synthetic only")
    ar = archive.build(a, p, args.seed)
    mem = memory.build(p, ch, f, args.seed)
    layer: Dict[str, List[Dict]] = {}
    for part in (p, f, ch, fd, ar, mem):
        for k, v in part.items():
            if not k.startswith("_"):
                layer[k] = v
    counts = write.write_all(layer, ch["_intent"], shadow_workbooks(p, args.seed))
    print(f"\nwritten in {time.time() - t0:.1f}s")
    for k in sorted(counts):
        print(f"  {k:60s} {counts[k]:>8}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
