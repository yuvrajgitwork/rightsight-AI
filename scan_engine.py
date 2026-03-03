"""
RightSight AI - Scan Engine (Orchestrator)
Coordinates the full detection pipeline from source video URL to final report.
"""
import json
import logging
import traceback
from datetime import datetime, timezone

import database as db
from ingestion import extract_video_id, download_video, get_metadata_only
from segmentation import segment_audio, extract_frames, extract_full_audio_wav
from fingerprint_audio import fingerprint_segments, compute_audio_match_score
from fingerprint_visual import fingerprint_frames, compute_visual_match_score
from fingerprint_text import (
    transcribe, chunk_text, embed_chunks, 
    compute_text_similarity, extract_keywords, extract_entities
)
from youtube_search import discover_candidates
from scoring import score_match, format_score_summary
from revenue import estimate_revenue
from reporter import generate_report_json, generate_report_html, generate_dmca_draft
from config import MAX_CANDIDATES, SPEED_VARIANTS

logger = logging.getLogger(__name__)


def run_scan(youtube_url: str) -> int:
    """
    Run a full detection scan for a YouTube video.
    
    Args:
        youtube_url: YouTube URL of the creator's original video
    
    Returns:
        scan_id: ID of the scan record
    """
    scan_id = None
    
    try:
        # --- Step 1: Extract video ID ---
        video_id = extract_video_id(youtube_url)
        url = f"https://www.youtube.com/watch?v={video_id}"
        logger.info(f"Starting scan for {video_id}")
        
        # Create scan record
        scan_id = db.create_scan(video_id)
        _update_progress(scan_id, 5, "Downloading source video...")
        
        # --- Step 2: Ingest source video ---
        db.update_scan(scan_id, status='ingesting')
        
        dl_result = download_video(url, video_id, dest_type="source")
        
        # Get metadata
        metadata = dl_result.get('metadata', {})
        if not metadata.get('title'):
            metadata = get_metadata_only(url, video_id)
        
        metadata['id'] = video_id
        metadata['url'] = url
        metadata['audio_path'] = dl_result.get('audio_path')
        metadata['video_path'] = dl_result.get('video_path')
        
        db.insert_source_video(metadata)
        source_video = db.get_source_video(video_id)
        
        _update_progress(scan_id, 10, "Segmenting audio & extracting frames...")
        
        # --- Step 3: Segment and fingerprint source ---
        # Audio segments
        audio_segments = segment_audio(dl_result.get('audio_path'), video_id)
        audio_fps = fingerprint_segments(audio_segments)
        
        # Store audio fingerprints
        for fp in audio_fps:
            seg_id = db.insert_segment({
                'video_id': video_id,
                'segment_type': 'audio',
                'start_sec': fp['start_sec'],
                'end_sec': fp['end_sec'],
                'file_path': fp['file_path'],
            })
            db.insert_fingerprint({
                'segment_id': seg_id,
                'video_id': video_id,
                'fingerprint_type': 'chromaprint',
                'fingerprint_data': json.dumps(fp['fingerprint']).encode(),
                'timestamp_sec': fp['start_sec'],
            })
        
        _update_progress(scan_id, 20, "Extracting visual fingerprints...")
        
        # Visual frames
        frames = extract_frames(dl_result.get('video_path'), video_id)
        visual_fps = fingerprint_frames(frames)
        
        # Store visual fingerprints
        for vfp in visual_fps:
            seg_id = db.insert_segment({
                'video_id': video_id,
                'segment_type': 'visual',
                'start_sec': vfp['timestamp_sec'],
                'end_sec': vfp['timestamp_sec'],
                'file_path': vfp['file_path'],
            })
            db.insert_fingerprint({
                'segment_id': seg_id,
                'video_id': video_id,
                'fingerprint_type': 'phash',
                'fingerprint_hex': vfp['phash'],
                'timestamp_sec': vfp['timestamp_sec'],
            })
        
        _update_progress(scan_id, 30, "Transcribing audio...")
        
        # Transcript
        wav_path = extract_full_audio_wav(dl_result.get('audio_path'), video_id)
        transcript = transcribe(wav_path) if wav_path else None
        
        if transcript:
            # Update source video with transcript
            with db.get_db() as conn:
                conn.execute("UPDATE source_videos SET transcript = ? WHERE id = ?",
                           (transcript, video_id))
        
        # Text chunks and embeddings
        source_chunks = chunk_text(transcript) if transcript else []
        source_embeddings = embed_chunks(source_chunks) if source_chunks else None
        
        # Extract keywords and entities for search
        keywords = extract_keywords(transcript) if transcript else []
        entities = extract_entities(transcript) if transcript else []
        
        _update_progress(scan_id, 40, "Searching YouTube for candidates...")
        
        # --- Step 4: Discover candidates ---
        db.update_scan(scan_id, status='searching')
        
        title = metadata.get('title', '')
        upload_date = metadata.get('upload_date', '')
        
        candidates = discover_candidates(
            title=title,
            keywords=keywords,
            entities=entities,
            transcript=transcript or '',
            upload_date=upload_date,
            source_video_id=video_id,
            max_candidates=MAX_CANDIDATES
        )
        
        db.update_scan(scan_id, candidate_count=len(candidates))
        
        # Store candidates
        for cand in candidates:
            cand['scan_id'] = scan_id
            db.insert_candidate(cand)
        
        _update_progress(scan_id, 50, f"Processing {len(candidates)} candidates...")
        
        # --- Step 5: Process each candidate ---
        db.update_scan(scan_id, status='matching')
        
        match_count = 0
        all_match_data = []
        all_revenue_data = []
        
        for i, cand in enumerate(candidates):
            cand_id = cand['id']
            cand_url = cand['url']
            
            progress_pct = 50 + int((i / max(len(candidates), 1)) * 40)
            _update_progress(scan_id, progress_pct, 
                           f"Analyzing candidate {i+1}/{len(candidates)}: {cand.get('title', '')[:40]}...")
            
            try:
                # Download candidate
                cand_dl = download_video(cand_url, cand_id, dest_type="candidates")
                
                db.update_candidate(cand_id, scan_id,
                                   audio_path=cand_dl.get('audio_path'),
                                   video_path=cand_dl.get('video_path'),
                                   status='processing')
                
                # Audio fingerprint candidate
                cand_audio_segs = segment_audio(cand_dl.get('audio_path'), cand_id)
                cand_audio_fps = fingerprint_segments(cand_audio_segs)
                
                # Visual fingerprint candidate
                cand_frames = extract_frames(cand_dl.get('video_path'), cand_id)
                cand_visual_fps = fingerprint_frames(cand_frames)
                
                # Transcript for candidate
                cand_wav = extract_full_audio_wav(cand_dl.get('audio_path'), cand_id)
                cand_transcript = transcribe(cand_wav) if cand_wav else None
                cand_chunks = chunk_text(cand_transcript) if cand_transcript else []
                cand_embeddings = embed_chunks(cand_chunks) if cand_chunks else None
                
                # --- Step 6: Match ---
                # Audio matching
                audio_result = compute_audio_match_score(
                    audio_fps, cand_audio_fps,
                    float(metadata.get('duration_sec', 0)),
                    float(cand.get('duration_sec', 0))
                )
                
                # Visual matching
                visual_result = compute_visual_match_score(
                    visual_fps, cand_visual_fps
                )
                
                # Text matching
                text_result = compute_text_similarity(
                    source_chunks, source_embeddings,
                    cand_chunks, cand_embeddings
                )
                
                # --- Step 7: Score ---
                score_data = score_match(
                    audio_result, visual_result, text_result,
                    upload_date, cand.get('upload_date', ''),
                    cand.get('view_count', 0)
                )
                
                # --- Step 8: Revenue estimation ---
                rev_data = estimate_revenue(
                    cand.get('view_count', 0),
                    cand.get('category', metadata.get('category', 'default'))
                )
                
                # Store match if confidence is above minimum threshold
                if score_data['confidence'] >= 0.20:  # Store even low matches for review
                    match_record = {
                        'scan_id': scan_id,
                        'candidate_id': cand_id,
                        'source_video_id': video_id,
                        **score_data,
                        'estimated_views': cand.get('view_count', 0),
                        'estimated_cpm_low': rev_data.get('estimated_cpm_low', 0),
                        'estimated_cpm_high': rev_data.get('estimated_cpm_high', 0),
                        'estimated_revenue_low': rev_data.get('estimated_revenue_low', 0),
                        'estimated_revenue_high': rev_data.get('estimated_revenue_high', 0),
                    }
                    db.insert_match(match_record)
                    match_count += 1
                    
                    all_match_data.append(match_record)
                    all_revenue_data.append(rev_data)
                    
                    logger.info(f"Match: {cand.get('title', '')[:50]} — {format_score_summary(score_data)}")
                
                db.update_candidate(cand_id, scan_id, status='matched' if score_data['confidence'] >= 0.35 else 'cleared')
                
            except Exception as e:
                logger.error(f"Error processing candidate {cand_id}: {e}")
                logger.debug(traceback.format_exc())
                db.update_candidate(cand_id, scan_id, status='error')
                continue
        
        db.update_scan(scan_id, match_count=match_count)
        
        _update_progress(scan_id, 95, "Generating report...")
        
        # --- Step 9: Generate report ---
        scan_data = db.get_scan(scan_id)
        matches = db.get_matches(scan_id)
        
        # Build parallel revenue list for matches
        final_revenues = []
        for m in matches:
            rev = estimate_revenue(
                m.get('candidate_views', m.get('estimated_views', 0)),
                metadata.get('category', 'default')
            )
            final_revenues.append(rev)
        
        report_json = generate_report_json(scan_data, source_video, matches, final_revenues)
        report_html = generate_report_html(report_json)
        
        # Generate combined DMCA draft
        dmca_draft = ""
        for draft_info in report_json.get('dmca_drafts', []):
            dmca_draft += draft_info.get('draft_text', '') + "\n\n---\n\n"
        
        db.insert_report(scan_id, json.dumps(report_json, indent=2), report_html, dmca_draft)
        
        # Mark scan complete
        db.update_scan(scan_id, 
                      status='complete',
                      completed_at=datetime.now(timezone.utc).isoformat(),
                      progress_pct=100,
                      progress_msg=f"Complete! Found {match_count} matches.")
        
        logger.info(f"Scan {scan_id} complete: {match_count} matches found")
        return scan_id
    
    except Exception as e:
        logger.error(f"Scan failed: {e}")
        logger.error(traceback.format_exc())
        if scan_id:
            db.update_scan(scan_id, 
                          status='error',
                          error_message=str(e)[:500],
                          completed_at=datetime.now(timezone.utc).isoformat())
        raise


def _update_progress(scan_id: int, pct: int, msg: str):
    """Helper to update scan progress."""
    db.update_scan(scan_id, progress_pct=pct, progress_msg=msg)
    logger.info(f"[Scan {scan_id}] {pct}% — {msg}")
