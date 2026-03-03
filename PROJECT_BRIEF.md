# RightSight AI — Project Brief

## One-Sentence Tagline
**"Find your stolen content. Reclaim your revenue."**

## What Is This?
RightSight AI is an open-source, AI-powered Content Revenue Recovery Engine that helps YouTube creators detect unauthorized reuploads and derivative clips of their content, estimate revenue leakage, and generate enforcement-ready reports with DMCA-style draft text — all running locally with zero paid APIs.

## The Problem
Independent creators lose significant revenue when their content is reuploaded or clipped by unauthorized channels. YouTube's Content ID is only available to large rights holders. Small and mid-tier creators have no automated tool to:
1. **Find** who is reposting their content (especially cropped, sped-up, or overlaid versions)
2. **Estimate** how much revenue those reuploads are generating
3. **Act** quickly with pre-drafted copyright complaints

## The Solution
A local Python web app that:
- Downloads and fingerprints your original video (audio, visual, text)
- Searches YouTube for candidate reuploads using smart query generation
- Compares candidates using multi-signal matching (Chromaprint + pHash + semantic transcript embeddings)
- Scores each match with a confidence score and infringement likelihood
- Estimates captured revenue using a CPM model
- Generates HTML reports and DMCA draft text for filing

## Target Users
- **Solo YouTube creators** who suspect their content is being stolen
- **Channel managers** overseeing multiple creator accounts
- **Talent agencies / MCNs** needing batch enforcement workflows

## Technology
- Python, Flask, SQLite
- yt-dlp, ffmpeg, Chromaprint, imagehash, Whisper, sentence-transformers
- YouTube Data API v3 (free tier)
- 100% local processing — no paid SaaS APIs

## Status
v1 MVP — functional end-to-end pipeline with web UI.
