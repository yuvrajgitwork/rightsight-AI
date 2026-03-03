# RIGHTSIGHT AI — Design Document
## AI-Powered Content Revenue Recovery Engine (YouTube)

---

## 1. PRODUCT DEFINITION

### Tagline
**"Find your stolen content. Reclaim your revenue."**

### 3-Line Pitch
RightSight AI scans YouTube for unauthorized reuploads and derivative clips of your original long-form content using audio fingerprinting, visual perceptual hashing, and transcript similarity — all running locally with zero paid APIs. It estimates how much revenue each infringing video has captured, and generates enforcement-ready reports with DMCA-style draft text so creators can act immediately. Think of it as your personal Content ID — open-source, free, and built for independent creators.

### User Stories

| Persona | Story |
|---------|-------|
| **Solo Creator** | "I upload 2-hour gaming streams. I want to paste my video URL, walk away, and get a report showing who clipped my content, how many views they got, and a ready-to-file copyright complaint." |
| **Channel Manager** | "I manage 5 creators. I need a dashboard where I can queue all their recent uploads, see a ranked list of suspected infringements across all channels, and export reports for each creator to review." |
| **Agency / MCN** | "I run a talent agency. I need batch processing of 50+ videos/week, CSV/JSON export for our legal team, and the ability to track enforcement actions over time." |

### Version Roadmap

| Feature | v1 (MVP) | v2 | v3 |
|---------|----------|-----|-----|
| Single video scan | ✅ | ✅ | ✅ |
| Audio fingerprinting (Chromaprint) | ✅ | ✅ | ✅ |
| Visual perceptual hashing (pHash) | ✅ | ✅ | ✅ |
| Transcript similarity (Whisper + embeddings) | ✅ | ✅ | ✅ |
| YouTube Data API candidate search | ✅ | ✅ | ✅ |
| Revenue estimation (CPM model) | ✅ | ✅ | ✅ |
| DMCA draft generation | ✅ | ✅ | ✅ |
| HTML report | ✅ | ✅ | ✅ |
| Local browser UI (Flask) | ✅ | ✅ | ✅ |
| SQLite persistence | ✅ | ✅ | ✅ |
| Batch / multi-video queue | — | ✅ | ✅ |
| Scheduled re-scans (cron) | — | ✅ | ✅ |
| Multi-channel dashboard | — | ✅ | ✅ |
| PDF report export | — | ✅ | ✅ |
| Enforcement tracking (sent / response) | — | — | ✅ |
| Plugin for other platforms (Twitch VODs) | — | — | ✅ |
| REST API for external integrations | — | — | ✅ |
| Collaborative workspace (multi-user) | — | — | ✅ |

### Open-Core Recommendation

**Recommended: Open-core model.**

- **Open-source (MIT/Apache 2.0):** Core detection engine, fingerprinting, matching, scoring, CLI, local UI, report generation. This maximizes GitHub adoption, community contributions, and trust.
- **Potential future commercial layer:** Hosted SaaS with managed scanning queues, scheduled monitoring, multi-user workspaces, enforcement tracking, and premium CPM data. This is the monetization path.
- **Reasoning:** Creators won't pay for detection alone — they need it to *work first* and trust it. Open-sourcing the engine builds credibility. The value-add of a SaaS is convenience (no setup), scale (batch/scheduled), and workflow (tracking). This is the same playbook as Plausible Analytics, Cal.com, etc.

---

## 2. TECHNICAL ARCHITECTURE

### 2.1 Module Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        BROWSER UI (Flask)                       │
│   [Scan Form] [Results Dashboard] [Report Viewer] [Settings]   │
└──────────────────────────────┬──────────────────────────────────┘
                               │ HTTP
┌──────────────────────────────▼──────────────────────────────────┐
│                      ORCHESTRATOR (scan_engine.py)               │
│  Coordinates the full pipeline for a given source video          │
└──┬────────┬────────┬────────┬────────┬────────┬────────┬────────┘
   │        │        │        │        │        │        │
   ▼        ▼        ▼        ▼        ▼        ▼        ▼
┌──────┐┌──────┐┌────────┐┌────────┐┌───────┐┌───────┐┌────────┐
│INGEST││SEGMNT││FINGER- ││CANDIDTE││MATCH &││REVENUE││REPORT  │
│      ││      ││PRINT   ││SEARCH  ││SCORE  ││ESTIM. ││GENERAT.│
│yt-dlp││ffmpeg││        ││YT API  ││       ││       ││        │
│      ││      ││audio:  ││+ heur- ││multi- ││CPM    ││JSON    │
│down- ││split ││chrmap  ││istics  ││signal ││model  ││HTML    │
│load  ││into  ││        ││        ││fusion ││       ││DMCA    │
│audio ││segmts││visual: ││fetch   ││       ││       ││draft   │
│video ││extract││pHash  ││metadata││       ││       ││        │
│meta  ││frames││        ││        ││       ││       ││        │
│      ││      ││text:   ││        ││       ││       ││        │
│      ││      ││whisper ││        ││       ││       ││        │
│      ││      ││+embed  ││        ││       ││       ││        │
└──┬───┘└──┬───┘└───┬────┘└───┬────┘└──┬────┘└──┬────┘└───┬────┘
   │       │        │         │        │        │         │
   ▼       ▼        ▼         ▼        ▼        ▼         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    SQLite DATABASE (rightsight.db)               │
│  source_videos | segments | fingerprints | candidates |         │
│  matches | scans | reports                                      │
└─────────────────────────────────────────────────────────────────┘
```

### 2.2 Data Flow (single scan)

```
1. User submits YouTube URL of THEIR original video
       │
2. INGESTION: yt-dlp downloads audio (opus/m4a) + lowest-res video (360p)
   + fetches metadata (title, description, tags, duration, upload date)
       │
3. SEGMENTATION: ffmpeg splits audio into 30-sec overlapping segments (15s hop)
   ffmpeg extracts keyframes (1 frame/2sec) from video
   Whisper transcribes audio → full transcript
       │
4. FINGERPRINTING:
   - Audio: chromaprint on each 30s segment → fingerprint vectors
   - Visual: pHash on each keyframe → 64-bit hashes
   - Text: sentence-transformer embeddings on transcript chunks (512 tokens)
   All stored in DB
       │
5. CANDIDATE SEARCH:
   - Extract keywords/entities from transcript (TF-IDF + spaCy NER)
   - Generate search queries: title variations, keyword combos, quotes
   - YouTube Data API v3: search.list for each query (max 50 results/query)
   - Heuristics: also search by channel analysis, related videos
   - Deduplicate candidates by video ID
   - Fetch metadata for all candidates (videos.list, batch 50)
       │
6. CANDIDATE PROCESSING (for each candidate):
   - Download audio + keyframes via yt-dlp
   - Generate fingerprints (same pipeline as step 4)
       │
7. MATCHING & SCORING:
   - Audio: cross-correlate chromaprint fingerprints, find best-offset alignment
   - Visual: Hamming distance on pHash sequences, find aligned frame runs
   - Text: cosine similarity on transcript embedding chunks
   - Combine into confidence score (weighted fusion)
   - Apply "likely infringement" threshold
       │
8. REVENUE ESTIMATION:
   - For each match above threshold: views × estimated CPM / 1000
   - Output: estimated revenue captured, estimated lost opportunity
       │
9. REPORTING:
   - Generate JSON report object
   - Render HTML report with evidence sections
   - Generate DMCA draft text (template, not legal advice)
   - Store in DB, serve via UI
```

### 2.3 Database Schema (SQLite v1)

```sql
-- Source videos (creator's originals)
CREATE TABLE source_videos (
    id              TEXT PRIMARY KEY,  -- YouTube video ID
    url             TEXT NOT NULL,
    title           TEXT,
    channel_name    TEXT,
    channel_id      TEXT,
    description     TEXT,
    duration_sec    INTEGER,
    upload_date     TEXT,
    view_count      INTEGER,
    tags            TEXT,  -- JSON array
    category        TEXT,
    thumbnail_url   TEXT,
    audio_path      TEXT,
    video_path      TEXT,
    transcript      TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

-- Segments of source video
CREATE TABLE segments (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id        TEXT REFERENCES source_videos(id),
    segment_type    TEXT NOT NULL,  -- 'audio' | 'visual' | 'text'
    start_sec       REAL,
    end_sec         REAL,
    file_path       TEXT,          -- path to segment file (audio clip / frame image)
    content         TEXT,          -- transcript text for text segments
    created_at      TEXT DEFAULT (datetime('now'))
);

-- Fingerprints
CREATE TABLE fingerprints (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    segment_id      INTEGER REFERENCES segments(id),
    video_id        TEXT,          -- source or candidate video ID
    fingerprint_type TEXT NOT NULL, -- 'chromaprint' | 'phash' | 'embedding'
    fingerprint_data BLOB,         -- binary fingerprint data
    fingerprint_hex  TEXT,         -- hex representation (for pHash)
    timestamp_sec    REAL,         -- position in original video
    created_at       TEXT DEFAULT (datetime('now'))
);

-- Scans (one per user-initiated scan)
CREATE TABLE scans (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_video_id TEXT REFERENCES source_videos(id),
    status          TEXT DEFAULT 'pending',  -- pending|ingesting|searching|matching|complete|error
    started_at      TEXT,
    completed_at    TEXT,
    candidate_count INTEGER DEFAULT 0,
    match_count     INTEGER DEFAULT 0,
    error_message   TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

-- Candidate videos (potential infringements)
CREATE TABLE candidates (
    id              TEXT,           -- YouTube video ID
    scan_id         INTEGER REFERENCES scans(id),
    url             TEXT NOT NULL,
    title           TEXT,
    channel_name    TEXT,
    channel_id      TEXT,
    description     TEXT,
    duration_sec    INTEGER,
    upload_date     TEXT,
    view_count      INTEGER,
    thumbnail_url   TEXT,
    audio_path      TEXT,
    video_path      TEXT,
    transcript      TEXT,
    search_query    TEXT,          -- query that found this candidate
    status          TEXT DEFAULT 'pending',  -- pending|processing|matched|cleared|error
    created_at      TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (id, scan_id)
);

-- Match results
CREATE TABLE matches (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id         INTEGER REFERENCES scans(id),
    candidate_id    TEXT,
    source_video_id TEXT REFERENCES source_videos(id),

    -- Audio match details
    audio_score     REAL DEFAULT 0,      -- 0-1
    audio_offset_sec REAL,               -- time offset alignment
    audio_matched_duration_sec REAL,     -- how many seconds matched

    -- Visual match details
    visual_score    REAL DEFAULT 0,      -- 0-1
    visual_matched_frames INTEGER,
    visual_total_frames INTEGER,

    -- Text match details
    text_score      REAL DEFAULT 0,      -- 0-1
    text_matched_chunks INTEGER,
    text_total_chunks INTEGER,

    -- Combined
    confidence      REAL NOT NULL,       -- 0-1 weighted combined score
    infringement_likelihood TEXT,         -- 'high' | 'medium' | 'low' | 'none'

    -- Matched regions (JSON array of {source_start, source_end, candidate_start, candidate_end})
    matched_regions TEXT,

    -- Revenue estimation
    estimated_views      INTEGER,
    estimated_cpm_low    REAL,
    estimated_cpm_high   REAL,
    estimated_revenue_low  REAL,
    estimated_revenue_high REAL,

    -- Action
    recommended_action   TEXT,           -- 'file_dmca' | 'monitor' | 'ignore' | 'review'

    created_at      TEXT DEFAULT (datetime('now'))
);

-- Reports
CREATE TABLE reports (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id         INTEGER REFERENCES scans(id),
    report_json     TEXT,
    report_html     TEXT,
    dmca_draft      TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);
```

### 2.4 Third-Party Libraries & Tools

| Package | Purpose | Why this one |
|---------|---------|--------------|
| **yt-dlp** | Download audio/video from YouTube | Best maintained youtube-dl fork; handles all formats |
| **ffmpeg** (+ ffmpeg-python) | Audio/video processing, segmentation, frame extraction | Industry standard; Python wrapper for clean API |
| **pyacoustid** + **chromaprint** (fpcalc) | Audio fingerprinting | Open-source Content-ID-grade audio fingerprinting; robust to crop/zoom/speed |
| **imagehash** | Perceptual hashing (pHash, dHash, aHash) | Pure Python; fast; handles common visual transforms |
| **Pillow** | Image processing for frames | Standard Python imaging |
| **openai-whisper** (or faster-whisper) | Local speech-to-text | State-of-art open ASR; runs locally; free |
| **sentence-transformers** | Text embedding for semantic similarity | Best open embedding models; local inference |
| **spacy** (en_core_web_sm) | NER + keyword extraction | Fast, free, good entity recognition |
| **scikit-learn** | TF-IDF, cosine similarity | Standard ML toolkit |
| **numpy** | Numerical operations, array handling | Fundamental |
| **Flask** | Web UI | Lightweight; perfect for local app |
| **Jinja2** | HTML template rendering | Built into Flask |
| **google-api-python-client** | YouTube Data API v3 | Official Google client |
| **python-dotenv** | Config / API key management | Simple .env loading |
| **rich** | CLI pretty printing / progress | Better terminal UX | 
| **weasyprint** (optional, v2) | PDF report generation | HTML→PDF; no external service |

---

## 3. DETECTION STRATEGY

### 3.1 Multi-Signal Approach

#### Signal A — Audio Fingerprinting (Chromaprint)
- **How:** Generate chromaprint fingerprints for 30-second overlapping segments of source audio. For each candidate, do the same. Compare using fingerprint cross-correlation.
- **Robustness:** Audio fingerprints are inherently invariant to: crop/zoom (no audio change), resolution changes, subtitle overlays, color changes, intro/outro overlays (unmatched regions simply get low scores). Chromaprint handles minor speed changes (±5%) natively; for larger speed changes (0.9x–1.2x), we generate fingerprints at 0.9x, 1.0x, and 1.1x speed variants.
- **Partial matching:** Slide source segments across candidate audio; find the offset that maximizes match count. This finds clips embedded in longer videos.

#### Signal B — Visual Perceptual Hashing (pHash)
- **How:** Extract keyframes at 1 frame/2sec from source video. Compute pHash (64-bit) for each frame. For candidates, do the same. Compare via Hamming distance (threshold ≤ 10 bits = match).
- **Robustness:** pHash is invariant to: resize, minor crop, color shift, compression artifacts, subtitle overlays (partial), brightness/contrast changes. For mirror transforms: also compute pHash of horizontally flipped frames and match both. For 9:16 crop: the central content is preserved, pHash still matches if the core image content overlaps.
- **Partial matching:** Find longest contiguous run of matching frame hashes between source and candidate, accounting for temporal offset.

#### Signal C — Transcript / Semantic Similarity
- **How:** Whisper transcribes source and candidate audio. Split transcripts into 512-token chunks with 128-token overlap. Embed each chunk with sentence-transformers (all-MiniLM-L6-v2). Compute pairwise cosine similarity matrix. Find best-matching chunk pairs.
- **Robustness:** Transcripts are invariant to all visual transforms. Handles mild audio edits (if speech is preserved). Catches cases where audio fingerprint fails (e.g., background music replaced but speech kept).
- **Partial matching:** Chunk-level matching inherently supports partial clips.

### 3.2 Partial Matching Strategy

For a source video of duration S and a candidate of duration C:

1. **Audio:** Use a sliding window approach. For each 30s source segment, find the best-matching position in the candidate (within ±2s tolerance). Build an alignment map. Identify contiguous aligned regions.

2. **Visual:** Build a frame-hash timeline for both. Use a longest-common-subsequence (LCS) variant with temporal tolerance (±3 frames) to find aligned sequences.

3. **Text:** Chunk-level matching already handles partials. Additionally, check if candidate transcript is a substring-match of source transcript (handles exact clips).

### 3.3 Scoring Formula

For each source–candidate pair:

```
audio_score  ∈ [0, 1]  =  matched_audio_duration / min(source_duration, candidate_duration)
                           × audio_fingerprint_similarity (correlation coefficient)

visual_score ∈ [0, 1]  =  matched_frame_count / min(source_frames, candidate_frames)
                           × (1 - avg_hamming_distance / 64)

text_score   ∈ [0, 1]  =  max_chunk_cosine_similarity across all chunk pairs
                           × matched_chunks / total_source_chunks
```

**Combined Confidence Score:**
```
confidence = 0.45 × audio_score + 0.30 × visual_score + 0.25 × text_score
```

Weights rationale: Audio is most robust and hardest to evade without destroying content. Visual catches cases where audio is replaced. Text catches speech-preserved cases.

**Infringement Likelihood:**
```
if confidence ≥ 0.70 and candidate uploaded AFTER source   → HIGH
if confidence ≥ 0.50 and candidate uploaded AFTER source   → MEDIUM
if confidence ≥ 0.35 and candidate uploaded AFTER source   → LOW
if candidate uploaded BEFORE source                        → NONE (you may be the reposter)
else                                                       → NONE
```

**Recommended Action:**
```
HIGH   → file_dmca
MEDIUM → review (manual inspection recommended)
LOW    → monitor (re-scan later)
NONE   → ignore
```

---

## 4. YOUTUBE INTEGRATION

### 4.1 Candidate Discovery via YouTube Data API

**Query Generation Strategy:**
1. **Title-based:** Use source video title + variations (remove common prefixes like "EP 42 |", etc.)
2. **Keyword-based:** Extract top 5 TF-IDF keywords from transcript; combine into 2-3 word queries
3. **Entity-based:** Extract named entities (people, games, events) from transcript via spaCy
4. **Quote-based:** Take distinctive 5-7 word phrases from transcript and search as quoted strings

**API Calls:**
- `youtube.search().list(q=query, type='video', part='snippet', maxResults=50, order='relevance')`
- Also search with `order='date'` for recent reuploads
- Filter: `publishedAfter` = source video upload date (infringers can't predate you)

**Quota Management:**
- YouTube Data API v3: 10,000 units/day (free tier)
- search.list = 100 units per call
- videos.list = 1 unit per call  
- Budget per scan: ~15-20 search calls (1,500-2,000 units) + metadata fetches
- That allows ~5 full scans per day on free quota
- Mitigation: cache results aggressively, deduplicate before metadata fetch

### 4.2 Candidate Expansion Heuristics

1. **Channel mining:** If a candidate matches, fetch that channel's recent uploads (channels.list + search by channelId). Serial infringers often reupload multiple videos.
2. **Related videos:** For high-confidence matches, search for the candidate's title too — sometimes stolen content gets re-stolen.
3. **Shorts detection:** Search with `#shorts` appended to queries; also filter by `videoDuration=short` in search params.

### 4.3 Metadata Fetching

```python
# Batch fetch metadata for up to 50 video IDs at once (1 quota unit)
youtube.videos().list(
    id=','.join(video_ids[:50]),
    part='snippet,statistics,contentDetails'
)
```

Extract: title, description, channelTitle, channelId, publishedAt, viewCount, likeCount, duration, thumbnail URL.

---

## 5. REVENUE ESTIMATION

### 5.1 CPM Model

**Formula:**
```
estimated_revenue = views × CPM / 1000
```

**CPM Ranges by Category (USD):**

| Category | Low CPM | Mid CPM | High CPM |
|----------|---------|---------|----------|
| Gaming | $1.50 | $3.00 | $6.00 |
| Entertainment | $2.00 | $4.00 | $8.00 |
| Education | $3.00 | $6.00 | $12.00 |
| Tech | $3.00 | $7.00 | $15.00 |
| Finance | $5.00 | $12.00 | $25.00 |
| Music | $1.00 | $2.00 | $4.00 |
| News | $2.00 | $5.00 | $10.00 |
| Lifestyle/Vlog | $2.00 | $4.00 | $8.00 |
| Default | $2.00 | $4.00 | $8.00 |

**Assumptions:**
- ~55% of views are monetized (ads not shown to all viewers)
- CPM applies to monetized views only
- We report a range (low–high) to reflect uncertainty
- These are global averages; actual CPM varies by geography

**Output per match:**

```
estimated_views = candidate.view_count
monetized_views = estimated_views × 0.55
revenue_low  = monetized_views × cpm_low / 1000
revenue_high = monetized_views × cpm_high / 1000
revenue_mid  = monetized_views × cpm_mid / 1000
```

**"Lost opportunity" framing:**
```
lost_opportunity = revenue_mid  (best estimate of revenue the reuploader captured
                                 that could have gone to the original creator)
```

---

## 6. REPORTING + DMCA DRAFT

### 6.1 Report JSON Schema

```json
{
  "report_id": "RS-2026-0302-001",
  "generated_at": "2026-03-02T14:30:00Z",
  "tool_version": "1.0.0",
  "disclaimer": "This report is generated by automated analysis and is not legal advice. Review all matches manually before taking action.",
  
  "source_video": {
    "video_id": "dQw4w9WgXcQ",
    "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    "title": "My Original Stream - Episode 42",
    "channel": "MyCreatorChannel",
    "channel_id": "UC...",
    "upload_date": "2026-01-15",
    "duration_sec": 7200,
    "views": 150000
  },
  
  "scan_summary": {
    "scan_id": 1,
    "candidates_found": 23,
    "candidates_analyzed": 23,
    "matches_found": 3,
    "total_estimated_revenue_lost_low": 45.00,
    "total_estimated_revenue_lost_high": 320.00,
    "total_estimated_views_captured": 85000,
    "scan_duration_sec": 1847
  },
  
  "matches": [
    {
      "rank": 1,
      "candidate": {
        "video_id": "abc123xyz",
        "url": "https://www.youtube.com/watch?v=abc123xyz",
        "title": "BEST MOMENTS Stream Ep 42 🔥🔥",
        "channel": "ClipFarmChannel",
        "channel_id": "UC...",
        "upload_date": "2026-01-20",
        "duration_sec": 612,
        "views": 50000,
        "thumbnail_url": "https://i.ytimg.com/vi/abc123xyz/hqdefault.jpg"
      },
      "match_details": {
        "confidence": 0.87,
        "infringement_likelihood": "high",
        "audio_score": 0.92,
        "visual_score": 0.85,
        "text_score": 0.78,
        "matched_regions": [
          {
            "source_start_sec": 1200,
            "source_end_sec": 1812,
            "candidate_start_sec": 0,
            "candidate_end_sec": 612,
            "type": "clip"
          }
        ],
        "detected_transforms": ["crop_9_16", "subtitle_overlay", "speed_1.1x"]
      },
      "revenue_estimate": {
        "candidate_views": 50000,
        "monetized_views": 27500,
        "estimated_cpm_range": {"low": 1.50, "mid": 3.00, "high": 6.00},
        "estimated_revenue_captured": {"low": 41.25, "mid": 82.50, "high": 165.00},
        "currency": "USD"
      },
      "recommended_action": "file_dmca",
      "action_details": "High-confidence match (87%). This appears to be a direct clip from your original at 20:00–30:12. The candidate was uploaded 5 days after your original and has accumulated 50,000 views. Recommended: file a copyright complaint via YouTube."
    }
  ],
  
  "dmca_drafts": [
    {
      "for_match_rank": 1,
      "platform": "youtube",
      "draft_text": "See dmca_draft field in reports table",
      "filing_url": "https://www.youtube.com/copyright_complaint_page"
    }
  ]
}
```

### 6.2 DMCA Draft Template

**IMPORTANT DISCLAIMER: This is a template/draft only. It is not legal advice. Consult a qualified legal professional before filing. This tool does not assume your jurisdiction — it provides YouTube's platform-specific process which is available globally.**

```
--- COPYRIGHT COMPLAINT DRAFT (YouTube Platform Process) ---

[This is a draft generated by RightSight AI. Review carefully before submitting.]

REPORTING PARTY INFORMATION:
Name: [YOUR FULL NAME]
Email: [YOUR EMAIL]
Country: [YOUR COUNTRY, e.g., India]

ORIGINAL WORK:
Title: "My Original Stream - Episode 42"
URL: https://www.youtube.com/watch?v=dQw4w9WgXcQ
Upload Date: 2026-01-15
Description of original work: [DESCRIBE YOUR ORIGINAL CONTENT]

INFRINGING CONTENT:
URL: https://www.youtube.com/watch?v=abc123xyz
Channel: ClipFarmChannel
Title: "BEST MOMENTS Stream Ep 42 🔥🔥"
Upload Date: 2026-01-20

DESCRIPTION OF INFRINGEMENT:
The above video contains a clip taken from my original video. 
Specifically, the content from 20:00 to 30:12 in my original video 
appears in its entirety in the reported video (0:00 to 10:12).
The content has been cropped to vertical format and has minor 
overlays added, but the audio and visual content are substantively identical.

[When filing on YouTube's copyright complaint form, you will need to 
provide the following statements under penalty of perjury. Only check 
these boxes if they are truthful:]

□ I have a good faith belief that the use of the material in the 
  manner complained of is not authorized by the copyright owner, 
  its agent, or the law.

□ The information in this notification is accurate, and under penalty 
  of perjury, I am the owner, or an agent authorized to act on behalf 
  of the owner, of an exclusive right that is allegedly infringed.

FILING STEPS (YouTube):
1. Go to: https://www.youtube.com/copyright_complaint_page
2. Sign in with the Google account that owns the original content
3. Fill in your contact information
4. Select "Video" as the type of work
5. Provide the URLs above
6. Describe the infringement as above
7. Add timestamps if prompted
8. Review and submit

NOTE: YouTube also provides a "Copyright Match Tool" for channels 
in the YouTube Partner Program. If you have access, you can use 
that for faster resolution.
---
```

---

## 7. HOW PIRATES WILL EVADE THIS (AND v1 MITIGATIONS)

### Evasion Techniques

| Technique | Evades | v1 Mitigation |
|-----------|--------|---------------|
| **Replace audio entirely** (add new music/voiceover) | Audio fingerprint | Visual + text signals still catch it |
| **Speed change > 1.2x or < 0.9x** | Audio fingerprint (at default speed) | Generate fingerprints at 0.85x, 0.9x, 1.0x, 1.1x, 1.2x, 1.15x speeds |
| **Heavy visual filter** (cartoon filter, deep-fried) | pHash | Audio + text signals still catch it; could add edge-hash in v2 |
| **Mirror + crop + zoom combined** | Some pHash matches | Generate mirrored pHash variants; audio is unaffected |
| **Re-record screen with phone** (analog hole) | High-quality fingerprints | Audio still partially matches; text/transcript still catches narration |
| **Use TTS to re-narrate** | Audio fingerprint + transcript | Visual signal still catches it; v2: add content semantic analysis |
| **Very short clips (< 10 sec)** | Minimum segment matching | Lower minimum segment to 5sec; risk more false positives |
| **Add long intro/outro** (bury stolen content) | Naive full-video comparison | Partial matching strategy handles this directly |
| **Pitch-shift audio** | Chromaprint (to a degree) | Chromaprint is somewhat pitch-invariant; fallback to text signal |
| **Different language dub** | Transcript matching | Audio + visual fingerprints still work |
| **AI-generated "reaction" framing** | All signals (if enough original commentary) | Check for long uninterrupted segments of source; v2: ratio analysis |

### Key Insight
Most pirates apply 1-2 transforms (crop + speed OR crop + overlay). Very few apply 3+ transforms because it degrades quality and viewership. RightSight's multi-signal approach means an evader must defeat ALL THREE signals simultaneously, which is extremely difficult without destroying the watchability of the stolen content.

---

## 8. BUILD PLAN (7 days)

### Day 1: Project scaffold + Ingestion
- [ ] Set up repo structure, virtualenv, requirements.txt
- [ ] Implement `ingestion.py`: yt-dlp wrapper for audio/video download + metadata
- [ ] Implement `database.py`: SQLite schema creation + basic CRUD
- [ ] Test: download a video, store metadata in DB
- **Checkpoint:** Can download any YouTube video and store metadata

### Day 2: Segmentation + Audio Fingerprinting
- [ ] Implement `segmentation.py`: ffmpeg audio splitting + frame extraction
- [ ] Implement `fingerprint_audio.py`: chromaprint fingerprint generation
- [ ] Test: fingerprint a video and store in DB
- **Checkpoint:** Can generate audio fingerprints for any video

### Day 3: Visual Hashing + Transcript
- [ ] Implement `fingerprint_visual.py`: pHash on extracted frames
- [ ] Implement `fingerprint_text.py`: Whisper transcription + sentence-transformer embeddings
- [ ] Test: full fingerprinting pipeline end-to-end
- **Checkpoint:** All three fingerprint types generated and stored

### Day 4: YouTube Search + Candidate Fetching
- [ ] Implement `youtube_search.py`: query generation + API search + metadata fetch
- [ ] Implement `candidate_processor.py`: download + fingerprint candidates
- [ ] Test: search for candidates, download top 5, fingerprint them
- **Checkpoint:** Can discover and process candidate videos

### Day 5: Matching + Scoring + Revenue
- [ ] Implement `matcher.py`: audio, visual, text matching algorithms
- [ ] Implement `scoring.py`: multi-signal fusion + confidence + infringement level
- [ ] Implement `revenue.py`: CPM-based estimation
- [ ] Test: full pipeline from source → candidates → matches → scores
- **Checkpoint:** End-to-end detection working via CLI

### Day 6: Reporting + DMCA + UI
- [ ] Implement `reporter.py`: JSON + HTML report generation + DMCA draft
- [ ] Implement Flask app: scan form, progress, results dashboard, report viewer
- [ ] Templates: HTML/Jinja2 for UI pages
- **Checkpoint:** Full web UI working locally

### Day 7: Integration Testing + Polish + README
- [ ] End-to-end test with real videos
- [ ] Write README with setup instructions, demo, metrics
- [ ] Create evaluation script with precision/recall metrics
- [ ] Record demo GIF/screenshots
- **Checkpoint:** Repo ready for GitHub

### Evaluation Metrics for README

| Metric | How to Measure | Target |
|--------|---------------|--------|
| **Precision@5** | Of top 5 results, how many are true infringements? | ≥ 60% |
| **Time-to-detect** | Wall-clock time from scan start to results | < 30 min for 1-hour source |
| **Recall on known reuploads** | If you know 3 reuploads exist, how many did we find? | ≥ 2/3 (67%) |
| **False positive modes** | Manual review of FP cases and categorization | Document top 3 FP modes |

**Common False Positive Modes:**
1. **Same game, different player** — Similar gameplay footage triggers visual match. Mitigation: require audio OR text match alongside visual.
2. **Compilation/montage channels** — Legitimate compilations with brief clips. Mitigation: require minimum matched duration (>30 sec).
3. **React/commentary fair use** — Substantial commentary may constitute fair use. Mitigation: flag as "review" rather than "file_dmca"; note in report.

---

## 9. REPO STRUCTURE

```
rightsight-ai/
├── README.md
├── LICENSE                    # MIT
├── requirements.txt
├── .env.example
├── .gitignore
├── setup.py
├── config.py                  # Configuration + defaults
├── database.py                # SQLite schema + CRUD
├── ingestion.py               # yt-dlp download + metadata
├── segmentation.py            # ffmpeg audio split + frame extraction
├── fingerprint_audio.py       # Chromaprint fingerprinting
├── fingerprint_visual.py      # pHash frame fingerprinting
├── fingerprint_text.py        # Whisper + sentence-transformer
├── youtube_search.py          # YouTube Data API candidate discovery
├── candidate_processor.py     # Download + fingerprint candidates
├── matcher.py                 # Cross-matching algorithms
├── scoring.py                 # Multi-signal score fusion
├── revenue.py                 # CPM-based revenue estimation
├── reporter.py                # JSON + HTML + DMCA report generation
├── scan_engine.py             # Pipeline orchestrator
├── app.py                     # Flask web application
├── cli.py                     # CLI interface
├── templates/
│   ├── base.html
│   ├── index.html             # Scan form
│   ├── scan_status.html       # Progress view
│   ├── results.html           # Match results dashboard
│   └── report.html            # Full report view
├── static/
│   ├── style.css
│   └── app.js
├── data/                      # Downloaded media (gitignored)
├── tests/
│   ├── test_fingerprint.py
│   ├── test_matcher.py
│   └── test_revenue.py
└── eval/
    └── evaluate.py            # Precision/recall evaluation script
```
