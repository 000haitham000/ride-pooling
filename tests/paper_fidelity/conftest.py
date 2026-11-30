"""Paper-fidelity tests for Schulz & Pfeiffer (2026), OR Spectrum 48:541-586.

Each test module targets one gap from RidePooling_research_handoff_2026-11-29.md
(Section 5) and docs/paper_algorithm_notes.md. Tests that expose a gap are
expected to FAIL against the current implementation; that is intentional.
"""

import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
