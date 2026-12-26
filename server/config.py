import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parents[1]
DATA = ROOT / "data"
SNAPSHOT = date(2026, 12, 26)  # date of the OpenSanctions collection
MAX_STEPS = 6  # how far owners are followed
OWNER_DSN = os.environ.get("OWNER_DSN", "postgresql://postgres:dev@127.0.0.1:5440/screening")
