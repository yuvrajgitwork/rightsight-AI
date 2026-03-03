"""
RightSight AI - Ingestion Module
Downloads YouTube videos (audio + low-res video) and extracts metadata using yt-dlp.
"""
import re
import json
import subprocess
import logging
from pathlib import Path
from config import DATA_DIR

logger = logging.getLogger(__name__)


def extract_video_id(url: str) -> str:
    """Extract YouTube video ID from various URL formats."""
    patterns = [
        r'(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/|youtube\.com/shorts/)([a-zA-Z0-9_-]{11})',
        r'^([a-zA-Z0-9_-]{11})$',  # bare ID
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    raise ValueError(f"Could not extract video ID from: {url}")


def download_video(url: str, video_id: str, dest_type: str = "source") -> dict:
    """
    Download a YouTube video's audio and low-res video.
    
    Args:
        url: YouTube video URL
        video_id: YouTube video ID  
        dest_type: 'source' or 'candidates'
    
    Returns:
        dict with keys: audio_path, video_path, metadata
    """
    dest_dir = DATA_DIR / dest_type / video_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    
    audio_path = dest_dir / "audio.m4a"
    video_path = dest_dir / "video.mp4"
    info_path = dest_dir / "info.json"
    
    result = {"audio_path": None, "video_path": None, "metadata": {}}
    
    # Download metadata + audio
    if not info_path.exists():
        try:
            logger.info(f"Downloading metadata for {video_id}...")
            cmd = [
                "yt-dlp",
                "--write-info-json",
                "--skip-download",
                "-o", str(dest_dir / "info"),
                "--no-playlist",
                url
            ]
            subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=True)
        except subprocess.CalledProcessError as e:
            logger.warning(f"Metadata download failed for {video_id}: {e.stderr[:200]}")
        except subprocess.TimeoutExpired:
            logger.warning(f"Metadata download timed out for {video_id}")
    
    # Parse metadata
    # yt-dlp may name the file info.info.json
    for p in [info_path, dest_dir / "info.info.json"]:
        if p.exists():
            try:
                with open(p, 'r', encoding='utf-8') as f:
                    info = json.load(f)
                result["metadata"] = _extract_metadata(info, url)
                info_path = p
                break
            except (json.JSONDecodeError, KeyError) as e:
                logger.warning(f"Failed to parse info.json: {e}")
    
    # Download audio
    if not audio_path.exists():
        try:
            logger.info(f"Downloading audio for {video_id}...")
            cmd = [
                "yt-dlp",
                "-f", "bestaudio[ext=m4a]/bestaudio",
                "-o", str(audio_path),
                "--no-playlist",
                "--no-post-overwrites",
                url
            ]
            subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            logger.warning(f"Audio download failed for {video_id}: {e}")
    
    if audio_path.exists():
        result["audio_path"] = str(audio_path)
    else:
        # Try with different format
        for ext in ["opus", "webm", "mp3"]:
            alt_path = dest_dir / f"audio.{ext}"
            if alt_path.exists():
                result["audio_path"] = str(alt_path)
                break
        
        # Check if yt-dlp used a different extension
        for f in dest_dir.glob("audio.*"):
            if f.suffix in ('.m4a', '.opus', '.webm', '.mp3', '.ogg'):
                result["audio_path"] = str(f)
                break
    
    # Download low-res video (for frame extraction)
    if not video_path.exists():
        try:
            logger.info(f"Downloading low-res video for {video_id}...")
            cmd = [
                "yt-dlp",
                "-f", "bestvideo[height<=360][ext=mp4]/bestvideo[height<=360]/worst[ext=mp4]/worst",
                "-o", str(video_path),
                "--no-playlist",
                "--no-post-overwrites",
                url
            ]
            subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=True)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            logger.warning(f"Video download failed for {video_id}: {e}")
    
    if video_path.exists():
        result["video_path"] = str(video_path)
    else:
        for f in dest_dir.glob("video.*"):
            if f.suffix in ('.mp4', '.webm', '.mkv'):
                result["video_path"] = str(f)
                break
    
    return result


def get_metadata_only(url: str, video_id: str) -> dict:
    """Get video metadata without downloading media files."""
    try:
        cmd = [
            "yt-dlp",
            "--dump-json",
            "--no-playlist",
            url
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if proc.returncode == 0:
            info = json.loads(proc.stdout)
            return _extract_metadata(info, url)
    except Exception as e:
        logger.warning(f"Metadata fetch failed for {video_id}: {e}")
    return {"id": video_id, "url": url}


def _extract_metadata(info: dict, url: str) -> dict:
    """Extract relevant metadata fields from yt-dlp info dict."""
    return {
        "id": info.get("id", ""),
        "url": url,
        "title": info.get("title", ""),
        "channel_name": info.get("channel", info.get("uploader", "")),
        "channel_id": info.get("channel_id", ""),
        "description": (info.get("description", "") or "")[:2000],
        "duration_sec": info.get("duration", 0),
        "upload_date": _format_date(info.get("upload_date", "")),
        "view_count": info.get("view_count", 0),
        "tags": info.get("tags", []),
        "category": info.get("categories", [""])[0] if info.get("categories") else "",
        "thumbnail_url": info.get("thumbnail", ""),
    }


def _format_date(date_str: str) -> str:
    """Convert YYYYMMDD to YYYY-MM-DD."""
    if date_str and len(date_str) == 8:
        return f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
    return date_str or ""
