# ⚡ RightSight AI

**Find your stolen content. Reclaim your revenue.**

An open-source, AI-powered Content Revenue Recovery Engine for YouTube creators. Detects reuploads, estimates revenue leakage, and generates enforcement-ready reports — all running locally.

![Python](https://img.shields.io/badge/Python-3.9+-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-v1_MVP-orange)

---

## What It Does

1. **Ingests** your original YouTube video (audio, video frames, transcript)
2. **Fingerprints** it using 3 independent signals:
   - 🎵 Audio fingerprinting (Chromaprint) — robust to crop, zoom, overlay
   - 🖼️ Visual perceptual hashing (pHash) — robust to minor edits, mirror, resize
   - 📝 Transcript semantic similarity (Whisper + sentence-transformers) — robust to visual transforms
3. **Searches** YouTube for candidate reuploads using smart AI-generated queries
4. **Matches** each candidate against your fingerprints with partial-match support
5. **Scores** with a weighted multi-signal confidence score
6. **Estimates** revenue captured by each infringer (CPM model)
7. **Generates** an actionable HTML report + DMCA draft text

## Quick Start

### Prerequisites

- **Python 3.9+**
- **ffmpeg** (must be in PATH): [Download](https://ffmpeg.org/download.html)
- **Chromaprint** (`fpcalc` must be in PATH): [Download](https://acoustid.org/chromaprint)
- **YouTube Data API v3 key** (free): [Get one here](https://console.cloud.google.com/apis/credentials)

### Setup

```bash
# Clone the repo
git clone https://github.com/YOUR_USERNAME/rightsight-ai.git
cd rightsight-ai

# Create virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Download spaCy model (optional, for NER)
python -m spacy download en_core_web_sm

# Configure
copy .env.example .env
# Edit .env and add your YOUTUBE_API_KEY
```

### Run the Web UI

```bash
python app.py
```

Open http://127.0.0.1:5000 in your browser.

### Run via CLI

```bash
# Scan a video
python cli.py scan "https://www.youtube.com/watch?v=YOUR_VIDEO_ID"

# View results
python cli.py results 1

# Export report
python cli.py report 1 --format json

# List all scans
python cli.py list
```

## Architecture

```
Source Video URL
       │
       ▼
┌─────────────┐    ┌──────────────┐    ┌─────────────────┐
│  INGESTION   │───►│ SEGMENTATION │───►│  FINGERPRINTING  │
│  (yt-dlp)    │    │  (ffmpeg)    │    │ Audio: Chromaprint│
│              │    │              │    │ Visual: pHash     │
│              │    │              │    │ Text: Whisper+SBERT│
└──────────────┘    └──────────────┘    └────────┬─────────┘
                                                  │
┌─────────────┐    ┌──────────────┐    ┌─────────▼─────────┐
│  REPORTING   │◄───│   SCORING    │◄───│  CANDIDATE SEARCH  │
│ JSON+HTML+   │    │ Multi-signal │    │  YouTube API +     │
│ DMCA draft   │    │ fusion       │    │  yt-dlp download   │
└──────────────┘    └──────────────┘    └──────────────────┘
```

## Detection Robustness

Handles common pirate transforms:

| Transform | Audio | Visual | Text |
|-----------|:-----:|:------:|:----:|
| Crop to 9:16 | ✅ | ✅ | ✅ |
| Mirror/flip | ✅ | ✅ | ✅ |
| Speed 0.9x–1.2x | ✅ | ⚠️ | ✅ |
| Subtitle overlay | ✅ | ⚠️ | ✅ |
| Color changes | ✅ | ✅ | ✅ |
| Intro/outro added | ✅ | ✅ | ✅ |
| Partial clips | ✅ | ✅ | ✅ |
| Background music replaced | ❌ | ✅ | ✅ |

## Scoring Formula

```
confidence = 0.45 × audio_score + 0.30 × visual_score + 0.25 × text_score
             + multi-signal agreement bonus (8-15%)

HIGH likelihood:   confidence ≥ 70% AND uploaded after source
MEDIUM likelihood: confidence ≥ 50% AND uploaded after source
LOW likelihood:    confidence ≥ 35% AND uploaded after source
```

## Revenue Estimation

```
estimated_revenue = views × monetization_rate (55%) × CPM / 1000
```

CPM ranges by category (USD): Gaming $1.50–$6, Tech $3–$15, Education $3–$12, etc.

## Evaluation Metrics

| Metric | Target | How to Measure |
|--------|--------|----------------|
| Precision@5 | ≥ 60% | Of top 5 results, how many are true infringements? |
| Time-to-detect | < 30 min | Wall-clock time for a 1-hour source video |
| Recall | ≥ 67% | Of known reuploads, how many were found? |

Run evaluation:
```bash
python eval/evaluate.py SCAN_ID eval/ground_truth_example.json
```

## Project Structure

```
rightsight-ai/
├── app.py                 # Flask web application
├── cli.py                 # CLI interface
├── config.py              # Configuration & defaults
├── database.py            # SQLite schema & CRUD
├── ingestion.py           # yt-dlp download & metadata
├── segmentation.py        # ffmpeg audio/video splitting
├── fingerprint_audio.py   # Chromaprint audio fingerprinting
├── fingerprint_visual.py  # pHash visual fingerprinting
├── fingerprint_text.py    # Whisper + sentence-transformer
├── youtube_search.py      # YouTube API candidate discovery
├── scoring.py             # Multi-signal score fusion
├── revenue.py             # CPM-based revenue estimation
├── reporter.py            # Report & DMCA draft generation
├── scan_engine.py         # Pipeline orchestrator
├── templates/             # Flask HTML templates
├── static/                # CSS & JS
├── tests/                 # Unit tests
├── eval/                  # Evaluation scripts
├── DESIGN.md              # Full technical design document
└── PROJECT_BRIEF.md       # Project overview
```

## Configuration

Copy `.env.example` to `.env` and configure:

| Variable | Description | Default |
|----------|-------------|---------|
| `YOUTUBE_API_KEY` | YouTube Data API v3 key (required) | — |
| `WHISPER_MODEL` | Whisper model size | `base` |
| `MAX_CANDIDATES` | Max candidates per scan | `20` |
| `FLASK_PORT` | Web UI port | `5000` |

## Running Tests

```bash
pip install pytest
python -m pytest tests/ -v
```

## Limitations

- **YouTube API quota**: Free tier allows ~5 full scans/day (10,000 units). Cache aggressively.
- **Whisper speed**: Transcription of a 1-hour video takes ~5-15 min on CPU. Use `tiny` model for speed.
- **No real-time monitoring**: v1 is on-demand scanning only.
- **Fair use**: The tool cannot determine fair use — it flags potential matches for human review.

## Roadmap

- **v2**: Batch scanning, scheduled re-scans, multi-channel dashboard, PDF reports
- **v3**: REST API, enforcement tracking, multi-platform (Twitch VODs), collaborative workspaces

## License

MIT — See [LICENSE](LICENSE) for details.

## Disclaimer

This tool is for informational purposes only. It is not legal advice. Always review detected matches manually before taking any enforcement action. Filing false copyright claims may have legal consequences. Consult a qualified legal professional in your jurisdiction.
