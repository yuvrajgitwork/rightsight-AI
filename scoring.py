"""
RightSight AI - Scoring Module
Combines multi-signal match results into confidence scores and infringement likelihood.
"""
import logging
from config import (
    AUDIO_WEIGHT, VISUAL_WEIGHT, TEXT_WEIGHT,
    CONFIDENCE_HIGH, CONFIDENCE_MEDIUM, CONFIDENCE_LOW,
    MIN_MATCH_DURATION_SEC
)

logger = logging.getLogger(__name__)


def compute_confidence(audio_score: float, visual_score: float, text_score: float) -> float:
    """
    Compute weighted confidence score from individual signal scores.
    
    Formula:
        confidence = AUDIO_WEIGHT × audio_score + VISUAL_WEIGHT × visual_score + TEXT_WEIGHT × text_score
    
    With bonus for multi-signal agreement.
    """
    base = (AUDIO_WEIGHT * audio_score +
            VISUAL_WEIGHT * visual_score +
            TEXT_WEIGHT * text_score)
    
    # Multi-signal agreement bonus: if 2+ signals are strong, boost confidence
    strong_signals = sum(1 for s in [audio_score, visual_score, text_score] if s >= 0.5)
    if strong_signals >= 3:
        base = min(1.0, base * 1.15)  # 15% boost for triple agreement
    elif strong_signals >= 2:
        base = min(1.0, base * 1.08)  # 8% boost for double agreement
    
    return round(min(1.0, max(0.0, base)), 4)


def determine_infringement_likelihood(confidence: float, 
                                        source_upload_date: str,
                                        candidate_upload_date: str,
                                        matched_duration_sec: float = 0) -> str:
    """
    Determine infringement likelihood based on confidence and temporal ordering.
    
    Rules:
    - If candidate was uploaded BEFORE source → 'none' (can't be infringement)
    - confidence ≥ 0.70 → 'high'
    - confidence ≥ 0.50 → 'medium'
    - confidence ≥ 0.35 → 'low'
    - else → 'none'
    """
    # Temporal check
    if source_upload_date and candidate_upload_date:
        try:
            src_date = source_upload_date[:10]
            cand_date = candidate_upload_date[:10]
            if cand_date < src_date:
                return 'none'  # Candidate predates source
        except (ValueError, TypeError):
            pass
    
    # Duration check: very short matches are likely false positives
    if matched_duration_sec < MIN_MATCH_DURATION_SEC and confidence < CONFIDENCE_HIGH:
        return 'none'
    
    if confidence >= CONFIDENCE_HIGH:
        return 'high'
    elif confidence >= CONFIDENCE_MEDIUM:
        return 'medium'
    elif confidence >= CONFIDENCE_LOW:
        return 'low'
    else:
        return 'none'


def determine_action(infringement_likelihood: str, confidence: float,
                     candidate_views: int = 0) -> str:
    """
    Recommend an action based on infringement likelihood.
    
    Returns:
        'file_dmca' | 'review' | 'monitor' | 'ignore'
    """
    if infringement_likelihood == 'high':
        return 'file_dmca'
    elif infringement_likelihood == 'medium':
        if candidate_views > 1000:
            return 'review'  # Significant views, worth reviewing
        return 'monitor'
    elif infringement_likelihood == 'low':
        return 'monitor'
    else:
        return 'ignore'


def score_match(audio_result: dict, visual_result: dict, text_result: dict,
                source_upload_date: str, candidate_upload_date: str,
                candidate_views: int = 0) -> dict:
    """
    Full scoring pipeline for a single source–candidate pair.
    
    Args:
        audio_result: dict from fingerprint_audio.compute_audio_match_score
        visual_result: dict from fingerprint_visual.compute_visual_match_score
        text_result: dict from fingerprint_text.compute_text_similarity
        source_upload_date: YYYY-MM-DD
        candidate_upload_date: YYYY-MM-DD
        candidate_views: view count of candidate
    
    Returns:
        dict with all score fields for database insertion
    """
    audio_score = audio_result.get('audio_score', 0.0)
    visual_score = visual_result.get('visual_score', 0.0)
    text_score = text_result.get('text_score', 0.0)
    
    confidence = compute_confidence(audio_score, visual_score, text_score)
    
    matched_duration = audio_result.get('matched_duration_sec', 0)
    
    likelihood = determine_infringement_likelihood(
        confidence, source_upload_date, candidate_upload_date, matched_duration
    )
    
    action = determine_action(likelihood, confidence, candidate_views)
    
    # Merge matched regions from visual
    matched_regions = visual_result.get('visual_matched_regions', [])
    if audio_result.get('offset_sec') and matched_duration > 0:
        matched_regions.append({
            'source_start_sec': audio_result['offset_sec'],
            'source_end_sec': audio_result['offset_sec'] + matched_duration,
            'candidate_start_sec': 0,
            'candidate_end_sec': matched_duration,
            'type': 'audio_alignment'
        })
    
    return {
        'audio_score': audio_score,
        'audio_offset_sec': audio_result.get('offset_sec', 0),
        'audio_matched_duration_sec': matched_duration,
        'visual_score': visual_score,
        'visual_matched_frames': visual_result.get('visual_matched_frames', 0),
        'visual_total_frames': visual_result.get('visual_total_frames', 0),
        'text_score': text_score,
        'text_matched_chunks': text_result.get('text_matched_chunks', 0),
        'text_total_chunks': text_result.get('text_total_chunks', 0),
        'confidence': confidence,
        'infringement_likelihood': likelihood,
        'matched_regions': matched_regions,
        'recommended_action': action,
    }


def format_score_summary(score_data: dict) -> str:
    """Format a human-readable summary of scores."""
    return (
        f"Confidence: {score_data['confidence']:.0%} "
        f"(Audio: {score_data['audio_score']:.0%}, "
        f"Visual: {score_data['visual_score']:.0%}, "
        f"Text: {score_data['text_score']:.0%}) — "
        f"Likelihood: {score_data['infringement_likelihood'].upper()} — "
        f"Action: {score_data['recommended_action']}"
    )
