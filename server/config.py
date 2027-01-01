import os
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parents[1]
DATA = ROOT / "data"
SNAPSHOT = date(2026, 12, 26)  # date of the OpenSanctions collection
MAX_STEPS = 6  # how far owners are followed


def _secret(name):
    """Read NAME, or the file named in NAME_FILE."""
    if path := os.environ.get(f"{name}_FILE"):
        return Path(path).read_text().strip()
    return os.environ.get(name, "").strip()


API_KEY = _secret("OPENROUTER_API_KEY")
OWNER_DSN = os.environ.get("OWNER_DSN", "postgresql://postgres:dev@127.0.0.1:5440/screening")
APP_DSN = os.environ.get("APP_DSN", "postgresql://screening_app:dev@127.0.0.1:5440/screening")
APP_DB_PASSWORD = os.environ.get("APP_DB_PASSWORD", "dev")

MODEL = os.environ.get("MODEL", "openai/gpt-6-luna")  # answers questions
STRONG_MODEL = os.environ.get("STRONG_MODEL", "openai/gpt-6.1-terra")  # writes the findings of a case
EFFORT = os.environ.get("EFFORT", "low")  # how long the model thinks
FAST_MODEL = os.environ.get("FAST_MODEL", "openai/gpt-6-luna")  # picks passages, reads questions
EMBED_MODEL = os.environ.get("EMBED_MODEL", "intfloat/multilingual-e5-large")
EMBED_FOLDER = os.environ.get("EMBED_FOLDER", "")  # the same model as an ONNX file on this machine, see server/local.py
CANDIDATES = int(os.environ.get("CANDIDATES", "20"))  # passages the small AI chooses from

TRUST_PROXY = os.environ.get("TRUST_PROXY", "0") == "1"
VISITOR_LIMIT_USD = float(os.environ.get("VISITOR_LIMIT_USD", "0.50"))
ADDRESS_LIMIT_USD = 2 * VISITOR_LIMIT_USD  # per IP address and day, in case cookies are cleared
DAILY_LIMIT_USD = float(os.environ.get("DAILY_LIMIT_USD", "3.00"))
QUESTIONS_PER_MINUTE = int(os.environ.get("QUESTIONS_PER_MINUTE", "8"))
RESERVE_USD = 0.03  # held back while a question is being answered
