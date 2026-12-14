import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    """Tiny .env reader so we don't need python-dotenv."""
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()
DB_PATH = Path(os.getenv("RM_DB_PATH", ROOT / "data" / "bank.db"))
OUTPUT_DIR = ROOT / "output"

BANK_NAME = "Acme Bank"
LLM_MODEL = os.getenv("RM_LLM_MODEL", "llama-3.3-70b-versatile")   # Groq model name
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
USE_LLM = bool(os.getenv("GROQ_API_KEY")) and os.getenv("RM_NO_LLM") != "1"

# business rules
HIGH_VALUE_THRESHOLD = 55          # value score cutoff
MIN_CREDIT_SCORE = 700
MAX_FOIR = 0.50                    # obligations / income after the new loan
AGE_RANGE = (21, 60)
LIFE_EVENT_CATEGORIES = ("travel", "electronics", "wedding", "education", "medical", "home_improvement")
# never mention these in customer messages
SENSITIVE_CATEGORIES = ("medical",)
