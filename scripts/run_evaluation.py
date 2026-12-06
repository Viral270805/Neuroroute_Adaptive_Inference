"""Run NeuroRoute's adaptive-versus-fixed offline evaluation.

Run: python scripts/run_evaluation.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.route_engine import NeuroRouteEngine


if __name__ == "__main__":
    report = NeuroRouteEngine().evaluation()
    print(json.dumps({"benchmark": "NeuroRoute adaptive routing suite", "results": report.model_dump()}, indent=2))
