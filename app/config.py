"""All settings in one place. Values come from environment variables or a .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PDF_PATH = Path(os.getenv("PDF_PATH", ROOT / "Machine_Learning_Essentials.pdf"))
FIGURES_PATH = ROOT / "data" / "figures.json"
INDEX_DIR = ROOT / "index"

# Chunking and search
MAX_CHUNK_WORDS = int(os.getenv("MAX_CHUNK_WORDS", "180"))
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
TOP_K = int(os.getenv("TOP_K", "8"))

# LLM. Every provider below speaks the same "OpenAI compatible" chat format,
# so switching provider only means changing the address, the key and the model name.
PROVIDERS = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
    "ollama": "http://localhost:11434/v1",
}
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
LLM_BASE_URL = (os.getenv("LLM_BASE_URL") or PROVIDERS.get(LLM_PROVIDER, "")).rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
# One model, or several separated by commas. The next one is used when a model is overloaded.
LLM_MODELS = [name.strip() for name in os.getenv("LLM_MODEL", "").split(",") if name.strip()]
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "40"))

MAX_QUESTION_LENGTH = 1000
