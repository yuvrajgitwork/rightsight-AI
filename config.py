"""
RightSight AI - Configuration
Loads settings from .env file and provides defaults.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# Paths
BASE_DIR = Path(__file__).parent.resolve()
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
DATABASE_PATH = Path(os.getenv("DATABASE_PATH", BASE_DIR / "rightsight.db"))

# Ensure data directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
(DATA_DIR / "source").mkdir(exist_ok=True)
(DATA_DIR / "candidates").mkdir(exist_ok=True)
(DATA_DIR / "frames").mkdir(exist_ok=True)
(DATA_DIR / "segments").mkdir(exist_ok=True)

# YouTube API
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")

# ML Models
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

# Scan settings
MAX_CANDIDATES = int(os.getenv("MAX_CANDIDATES", "20"))
AUDIO_SEGMENT_DURATION = 30        # seconds per audio segment
AUDIO_SEGMENT_HOP = 15             # overlap hop (seconds)
FRAME_EXTRACTION_INTERVAL = 2      # extract 1 frame every N seconds
PHASH_MATCH_THRESHOLD = 10         # max Hamming distance to call a frame match
TEXT_CHUNK_SIZE = 512               # tokens per text chunk
TEXT_CHUNK_OVERLAP = 128            # overlap tokens
MIN_MATCH_DURATION_SEC = 15        # minimum matched duration to count

# Scoring weights
AUDIO_WEIGHT = 0.45
VISUAL_WEIGHT = 0.30
TEXT_WEIGHT = 0.25

# Confidence thresholds
CONFIDENCE_HIGH = 0.70
CONFIDENCE_MEDIUM = 0.50
CONFIDENCE_LOW = 0.35

# Speed variants for fingerprinting (handles speed changes)
SPEED_VARIANTS = [0.9, 1.0, 1.1, 1.2]

# Revenue estimation CPM table (USD)
CPM_TABLE = {
    "gaming":        {"low": 1.50, "mid": 3.00, "high": 6.00},
    "entertainment": {"low": 2.00, "mid": 4.00, "high": 8.00},
    "education":     {"low": 3.00, "mid": 6.00, "high": 12.00},
    "tech":          {"low": 3.00, "mid": 7.00, "high": 15.00},
    "finance":       {"low": 5.00, "mid": 12.00, "high": 25.00},
    "music":         {"low": 1.00, "mid": 2.00, "high": 4.00},
    "news":          {"low": 2.00, "mid": 5.00, "high": 10.00},
    "lifestyle":     {"low": 2.00, "mid": 4.00, "high": 8.00},
    "default":       {"low": 2.00, "mid": 4.00, "high": 8.00},
}

MONETIZATION_RATE = 0.55  # ~55% of views are monetized

# Flask
FLASK_HOST = os.getenv("FLASK_HOST", "127.0.0.1")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "true").lower() == "true"
