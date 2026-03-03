"""
RightSight AI - Visual Fingerprinting Module
Generates and compares perceptual hashes (pHash) on video frames.
"""
import logging
from pathlib import Path
from typing import List, Tuple, Optional
import numpy as np

logger = logging.getLogger(__name__)

# Lazy imports for optional dependencies
_imagehash = None
_PIL_Image = None


def _ensure_imports():
    """Lazy import imagehash and PIL."""
    global _imagehash, _PIL_Image
    if _imagehash is None:
        try:
            import imagehash
            from PIL import Image
            _imagehash = imagehash
            _PIL_Image = Image
        except ImportError:
            logger.error("imagehash/Pillow not installed. Run: pip install imagehash Pillow")
            raise


def compute_phash(image_path: str, hash_size: int = 8) -> Optional[str]:
    """
    Compute perceptual hash (pHash) for a single image.
    
    Returns:
        Hex string of the pHash, or None on failure.
    """
    _ensure_imports()
    try:
        img = _PIL_Image.open(image_path)
        h = _imagehash.phash(img, hash_size=hash_size)
        return str(h)
    except Exception as e:
        logger.warning(f"pHash computation failed for {image_path}: {e}")
        return None


def compute_phash_mirrored(image_path: str, hash_size: int = 8) -> Optional[str]:
    """Compute pHash for a horizontally mirrored version of the image."""
    _ensure_imports()
    try:
        img = _PIL_Image.open(image_path)
        img_mirrored = img.transpose(_PIL_Image.FLIP_LEFT_RIGHT)
        h = _imagehash.phash(img_mirrored, hash_size=hash_size)
        return str(h)
    except Exception as e:
        logger.warning(f"Mirrored pHash failed for {image_path}: {e}")
        return None


def fingerprint_frames(frames: list) -> list:
    """
    Generate pHash fingerprints for a list of video frames.
    Also generates mirrored variant for mirror-transform robustness.
    
    Args:
        frames: List of dicts with 'file_path', 'timestamp_sec'
    
    Returns:
        List of dicts with added 'phash' and 'phash_mirrored' fields
    """
    results = []
    for frame in frames:
        phash = compute_phash(frame['file_path'])
        phash_mirr = compute_phash_mirrored(frame['file_path'])
        
        if phash:
            results.append({
                **frame,
                'phash': phash,
                'phash_mirrored': phash_mirr,
            })
    
    logger.info(f"Generated {len(results)}/{len(frames)} visual fingerprints")
    return results


def hamming_distance(hash1: str, hash2: str) -> int:
    """
    Compute Hamming distance between two hex hash strings.
    """
    if not hash1 or not hash2:
        return 64  # max distance
    
    _ensure_imports()
    try:
        h1 = _imagehash.hex_to_hash(hash1)
        h2 = _imagehash.hex_to_hash(hash2)
        return h1 - h2
    except Exception:
        return 64


def compare_frame_sequences(source_frames: list, candidate_frames: list,
                             threshold: int = 10) -> Tuple[float, int, int, list]:
    """
    Compare two sequences of frame hashes to find matching regions.
    Checks both normal and mirrored hashes.
    
    Args:
        source_frames: List of dicts with 'phash', 'phash_mirrored', 'timestamp_sec'
        candidate_frames: Same format
        threshold: Max Hamming distance to consider a match
    
    Returns:
        Tuple of (visual_score, matched_frames, total_frames, matched_regions)
    """
    if not source_frames or not candidate_frames:
        return 0.0, 0, 0, []
    
    total_candidate_frames = len(candidate_frames)
    matched_count = 0
    matched_regions = []
    current_region_start = None
    
    for cand_frame in candidate_frames:
        cand_hash = cand_frame['phash']
        best_dist = 64
        best_src_time = 0
        
        for src_frame in source_frames:
            # Check normal hash
            dist = hamming_distance(src_frame['phash'], cand_hash)
            if dist < best_dist:
                best_dist = dist
                best_src_time = src_frame['timestamp_sec']
            
            # Check mirrored hash
            if src_frame.get('phash_mirrored'):
                dist_mirr = hamming_distance(src_frame['phash_mirrored'], cand_hash)
                if dist_mirr < best_dist:
                    best_dist = dist_mirr
                    best_src_time = src_frame['timestamp_sec']
        
        if best_dist <= threshold:
            matched_count += 1
            
            if current_region_start is None:
                current_region_start = {
                    'candidate_start': cand_frame['timestamp_sec'],
                    'source_start': best_src_time,
                }
            current_region_end = {
                'candidate_end': cand_frame['timestamp_sec'],
                'source_end': best_src_time,
            }
        else:
            # End of matched region
            if current_region_start is not None:
                matched_regions.append({
                    **current_region_start,
                    **current_region_end,
                })
                current_region_start = None
    
    # Close any open region
    if current_region_start is not None:
        matched_regions.append({
            **current_region_start,
            **current_region_end,
        })
    
    # Score: fraction of candidate frames that match
    match_fraction = matched_count / total_candidate_frames if total_candidate_frames else 0
    
    # Weight by hash quality (lower average distance = better match)
    visual_score = min(1.0, match_fraction * 1.2)  # slight boost since pHash is strict
    
    return visual_score, matched_count, total_candidate_frames, matched_regions


def compute_visual_match_score(source_frames: list, candidate_frames: list,
                                threshold: int = 10) -> dict:
    """
    Compute the overall visual match score.
    
    Returns:
        dict with 'visual_score', 'matched_frames', 'total_frames', 'matched_regions'
    """
    score, matched, total, regions = compare_frame_sequences(
        source_frames, candidate_frames, threshold
    )
    
    return {
        'visual_score': round(score, 4),
        'visual_matched_frames': matched,
        'visual_total_frames': total,
        'visual_matched_regions': regions,
    }
