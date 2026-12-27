#!/usr/bin/env python3
"""Entry point: build the engineering layer over the existing NVA estate.

Run AFTER scripts/generate_automotive_data.py (which removes and recreates the base .db files).
Idempotent: re-running replaces only the rows this layer wrote. See docs/engineering_layer_prd.md.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "generator"))

from engineering.run_all import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
