"""
RightSight AI - Audio Fingerprinting Module
Generates and compares audio fingerprints using Chromaprint (via fpcalc / pyacoustid).
"""
import subprocess
import struct
import logging
import numpy as np
from pathlib import Path
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


def generate_chromaprint(audio_path: str, duration: int = 30) -> Optional[List[int]]:
    """
    Generate a Chromaprint fingerprint for an audio file.
    Uses fpcalc CLI (shipped with Chromaprint/AcoustID).
    
    Returns:
        List of 32-bit integers representing the fingerprint, or None on failure.
    """
    if not audio_path or not Path(audio_path).exists():
        return None
    
    try:
        cmd = ["fpcalc", "-raw", "-length", str(duration), audio_path]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        
        if result.returncode != 0:
            logger.warning(f"fpcalc failed for {audio_path}: {result.stderr[:200]}")
            return None
        
        # Parse output: FINGERPRINT=123,456,789,...
        for line in result.stdout.strip().split('\n'):
            if line.startswith('FINGERPRINT='):
                raw = line.split('=', 1)[1]
                return [int(x) for x in raw.split(',') if x.strip()]
        
        return None
    except FileNotFoundError:
        logger.error("fpcalc not found. Install Chromaprint: https://acoustid.org/chromaprint")
        return None
    except (subprocess.TimeoutExpired, Exception) as e:
        logger.warning(f"Chromaprint generation failed: {e}")
        return None


def fingerprint_segments(segments: list) -> list:
    """
    Generate Chromaprint fingerprints for a list of audio segments.
    
    Args:
        segments: List of dicts with 'file_path', 'start_sec', 'end_sec'
    
    Returns:
        List of dicts with added 'fingerprint' field (list of ints)
    """
    results = []
    for seg in segments:
        fp = generate_chromaprint(seg['file_path'])
        if fp:
            results.append({
                **seg,
                'fingerprint': fp,
            })
    logger.info(f"Generated {len(results)}/{len(segments)} audio fingerprints")
    return results


def compare_fingerprints(fp1: List[int], fp2: List[int]) -> float:
    """
    Compare two Chromaprint fingerprints using bit-error-rate.
    
    Returns:
        Similarity score between 0 and 1 (1 = identical).
    """
    if not fp1 or not fp2:
        return 0.0
    
    # Use the shorter length
    min_len = min(len(fp1), len(fp2))
    if min_len == 0:
        return 0.0
    
    # Compare using Hamming distance on 32-bit integers
    total_bits = 0
    matching_bits = 0
    
    for i in range(min_len):
        xor = fp1[i] ^ fp2[i]
        # Count differing bits
        diff_bits = bin(xor & 0xFFFFFFFF).count('1')
        total_bits += 32
        matching_bits += (32 - diff_bits)
    
    return matching_bits / total_bits if total_bits > 0 else 0.0


def find_best_offset(source_fps: list, candidate_fps: list,
                     segment_hop_sec: float = 15.0) -> Tuple[float, float, float]:
    """
    Find the best temporal alignment between source and candidate fingerprints.
    Slides candidate across source to find max correlation.
    
    Args:
        source_fps: List of dicts with 'fingerprint', 'start_sec'
        candidate_fps: List of dicts with 'fingerprint', 'start_sec'
        segment_hop_sec: Time hop between segments
    
    Returns:
        Tuple of (best_score, offset_sec, matched_duration_sec)
    """
    if not source_fps or not candidate_fps:
        return 0.0, 0.0, 0.0
    
    best_score = 0.0
    best_offset = 0.0
    best_matched_duration = 0.0
    
    # For each possible alignment offset
    for src_start_idx in range(len(source_fps)):
        similarities = []
        
        for cand_idx, cand_fp in enumerate(candidate_fps):
            src_idx = src_start_idx + cand_idx
            if src_idx >= len(source_fps):
                break
            
            sim = compare_fingerprints(
                source_fps[src_idx]['fingerprint'],
                cand_fp['fingerprint']
            )
            similarities.append(sim)
        
        if not similarities:
            continue
        
        # Find contiguous high-similarity regions
        avg_sim = np.mean(similarities)
        high_sim_count = sum(1 for s in similarities if s > 0.6)
        matched_duration = high_sim_count * segment_hop_sec
        
        score = avg_sim * (high_sim_count / max(len(candidate_fps), 1))
        
        if score > best_score:
            best_score = score
            best_offset = source_fps[src_start_idx]['start_sec']
            best_matched_duration = matched_duration
    
    return best_score, best_offset, best_matched_duration


def compute_audio_match_score(source_fps: list, candidate_fps: list,
                               source_duration: float, 
                               candidate_duration: float) -> dict:
    """
    Compute the overall audio match score between source and candidate.
    
    Returns:
        dict with 'audio_score', 'offset_sec', 'matched_duration_sec'
    """
    if not source_fps or not candidate_fps:
        return {
            'audio_score': 0.0,
            'offset_sec': 0.0,
            'matched_duration_sec': 0.0
        }
    
    score, offset, matched_dur = find_best_offset(source_fps, candidate_fps)
    
    # Normalize: what fraction of the candidate is matched?
    coverage = matched_dur / max(candidate_duration, 1) if candidate_duration else 0
    
    # Final audio score combines alignment quality and coverage
    audio_score = min(1.0, score * 0.6 + coverage * 0.4)
    
    return {
        'audio_score': round(audio_score, 4),
        'offset_sec': round(offset, 2),
        'matched_duration_sec': round(matched_dur, 2)
    }
