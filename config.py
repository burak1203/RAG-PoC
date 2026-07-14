"""Merkezi konfigürasyon (v2)."""
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(os.getenv("IHALE_DATA_DIR", Path(__file__).resolve().parent / "data"))
CACHE_DIR = BASE_DIR / "cache"          # sayfa başına vision çıktısı (md)
SQLITE_PATH = BASE_DIR / "ihale.db"
CHROMA_DIR = str(BASE_DIR / "chroma")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "")   # boşsa gerçek OpenAI
VISION_MAX_TOKENS = int(os.getenv("VISION_MAX_TOKENS", "8192"))
VISION_TIMEOUT = int(os.getenv("VISION_TIMEOUT", "120"))
# VISION_COOLDOWN = float(os.getenv("VISION_COOLDOWN", "15"))  # sn, vision çağrıları arası
VISION_COOLDOWN = float(os.getenv("VISION_COOLDOWN", "0"))
VISION_MODEL = os.getenv("VISION_MODEL", "gpt-4o") # gemini-3.1-flash-lite
CHEAP_MODEL = os.getenv("CHEAP_MODEL", "gpt-4o-mini") # gemini-3.1-flash-lite
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small") # gemini-embedding-001
COLLECTION_NAME = "sartname_chunks_v2"

RASTER_DPI = int(os.getenv("RASTER_DPI", "150"))
MAX_CHUNK_CHARS = 1800
MAX_GOOD_DISTANCE = float(os.getenv("MAX_GOOD_DISTANCE", "0.35"))
EMBED_BATCH_SIZE = int(os.getenv("EMBED_BATCH_SIZE", "64"))

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )


def ensure_dirs() -> None:
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)