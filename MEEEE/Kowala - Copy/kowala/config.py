from pathlib import Path
import os
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

APP_NAME = "Kowala"
BG = "#211B19"
BURGUNDY = "#421220"
ESPRESSO = "#472F26"
OLIVE = "#43473D"
PANEL = "#2B2421"
TEXT = "#F5EEE9"
MUTED = "#B8AAA2"
BORDER = "#51443E"

CLIENT_SECRET_FILE = ROOT / "client_secret.json"
TOKEN_FILE = ROOT / "token.json"
EXPORT_DIR = ROOT / "exports"
EXPORT_DIR.mkdir(exist_ok=True)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
