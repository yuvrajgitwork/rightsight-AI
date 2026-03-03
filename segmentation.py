"""
RightSight AI - Segmentation Module
Splits audio into overlapping segments and extracts video keyframes using ffmpeg.
"""
import subprocess
import logging
from pathlib import Path
from config import (
    DATA_DIR, AUDIO_SEGMENT_DURATION, AUDIO_SEGMENT_HOP,
    FRAME_EXTRACTION_INTERVAL
)

logger = logging.getLogger(__name__)


def segment_audio(audio_path: str, video_id: str, 
                  segment_duration: int = AUDIO_SEGMENT_DURATION,
                  hop: int = AUDIO_SEGMENT_HOP) -> list:
    """
    Split audio into overlapping segments.
    
    Returns:
        List of dicts: [{"file_path": str, "start_sec": float, "end_sec": float}, ...]
    """
    if not audio_path or not Path(audio_path).exists():
        logger.warning(f"Audio file not found: {audio_path}")
        return []
    
    segments_dir = DATA_DIR / "segments" / video_id
    segments_dir.mkdir(parents=True, exist_ok=True)
    
    # Get audio duration
    duration = _get_duration(audio_path)
    if duration <= 0:
        logger.warning(f"Could not determine audio duration: {audio_path}")
        return []
    
    segments = []
    start = 0.0
    idx = 0
    
    while start < duration:
        end = min(start + segment_duration, duration)
        if end - start < 5:  # Skip very short trailing segments
            break
        
        output_path = segments_dir / f"seg_{idx:04d}.wav"
        
        if not output_path.exists():
            try:
                cmd = [
                    "ffmpeg", "-y",
                    "-i", audio_path,
                    "-ss", str(start),
                    "-t", str(end - start),
                    "-ar", "16000",      # 16kHz for fingerprinting
                    "-ac", "1",          # mono
                    "-acodec", "pcm_s16le",
                    str(output_path)
                ]
                subprocess.run(cmd, capture_output=True, timeout=30, check=True)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
                logger.warning(f"Audio segment extraction failed at {start}s: {e}")
                start += hop
                idx += 1
                continue
        
        if output_path.exists():
            segments.append({
                "file_path": str(output_path),
                "start_sec": start,
                "end_sec": end,
            })
        
        start += hop
        idx += 1
    
    logger.info(f"Extracted {len(segments)} audio segments from {video_id}")
    return segments


def extract_frames(video_path: str, video_id: str,
                   interval: int = FRAME_EXTRACTION_INTERVAL) -> list:
    """
    Extract keyframes at regular intervals from video.
    
    Returns:
        List of dicts: [{"file_path": str, "timestamp_sec": float}, ...]
    """
    if not video_path or not Path(video_path).exists():
        logger.warning(f"Video file not found: {video_path}")
        return []
    
    frames_dir = DATA_DIR / "frames" / video_id
    frames_dir.mkdir(parents=True, exist_ok=True)
    
    # Get video duration
    duration = _get_duration(video_path)
    if duration <= 0:
        logger.warning(f"Could not determine video duration: {video_path}")
        return []
    
    # Extract frames using ffmpeg
    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-vf", f"fps=1/{interval}",
            "-q:v", "5",
            "-s", "320x180",   # Low res for hashing (fast + robust)
            str(frames_dir / "frame_%05d.jpg")
        ]
        subprocess.run(cmd, capture_output=True, timeout=300, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        logger.warning(f"Frame extraction failed for {video_id}: {e}")
        return []
    
    # Collect extracted frames
    frames = []
    for i, frame_file in enumerate(sorted(frames_dir.glob("frame_*.jpg"))):
        frames.append({
            "file_path": str(frame_file),
            "timestamp_sec": i * interval,
        })
    
    logger.info(f"Extracted {len(frames)} frames from {video_id}")
    return frames


def extract_full_audio_wav(audio_path: str, video_id: str) -> str:
    """
    Convert audio to a single WAV file for Whisper transcription.
    
    Returns:
        Path to WAV file, or None on failure.
    """
    if not audio_path or not Path(audio_path).exists():
        return None
    
    wav_dir = DATA_DIR / "segments" / video_id
    wav_dir.mkdir(parents=True, exist_ok=True)
    wav_path = wav_dir / "full_audio.wav"
    
    if wav_path.exists():
        return str(wav_path)
    
    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", audio_path,
            "-ar", "16000",
            "-ac", "1",
            "-acodec", "pcm_s16le",
            str(wav_path)
        ]
        subprocess.run(cmd, capture_output=True, timeout=300, check=True)
        return str(wav_path) if wav_path.exists() else None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        logger.warning(f"Full audio conversion failed for {video_id}: {e}")
        return None


def create_speed_variant(audio_path: str, speed: float, video_id: str) -> str:
    """
    Create a speed-adjusted version of audio for fingerprinting.
    
    Returns:
        Path to speed-adjusted WAV file, or None on failure.
    """
    if speed == 1.0 or not audio_path or not Path(audio_path).exists():
        return audio_path
    
    variant_dir = DATA_DIR / "segments" / video_id
    variant_dir.mkdir(parents=True, exist_ok=True)
    variant_path = variant_dir / f"speed_{speed:.2f}.wav"
    
    if variant_path.exists():
        return str(variant_path)
    
    try:
        # atempo filter accepts 0.5-2.0 range
        cmd = [
            "ffmpeg", "-y",
            "-i", audio_path,
            "-filter:a", f"atempo={speed}",
            "-ar", "16000",
            "-ac", "1",
            str(variant_path)
        ]
        subprocess.run(cmd, capture_output=True, timeout=120, check=True)
        return str(variant_path) if variant_path.exists() else None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        logger.warning(f"Speed variant creation failed ({speed}x): {e}")
        return None


def _get_duration(media_path: str) -> float:
    """Get duration of a media file in seconds using ffprobe."""
    try:
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            media_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        return float(result.stdout.strip())
    except (subprocess.CalledProcessError, ValueError, subprocess.TimeoutExpired):
        return 0.0
