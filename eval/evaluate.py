"""
RightSight AI - Evaluation Script
Measures precision, recall, and false positive modes on a labeled test set.
"""
import json
import time
import argparse
import sys
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import database as db


def evaluate_scan(scan_id: int, ground_truth_path: str):
    """
    Evaluate a completed scan against a ground truth file.
    
    Ground truth format (JSON):
    {
        "source_video_id": "...",
        "known_reuploads": [
            {"video_id": "abc123", "type": "full_reupload"},
            {"video_id": "def456", "type": "clip"},
        ],
        "known_not_infringing": [
            {"video_id": "ghi789", "reason": "different_content"},
        ]
    }
    """
    # Load ground truth
    with open(ground_truth_path, 'r') as f:
        gt = json.load(f)
    
    known_reuploads = {r['video_id'] for r in gt.get('known_reuploads', [])}
    known_clean = {r['video_id'] for r in gt.get('known_not_infringing', [])}
    
    # Get scan matches
    matches = db.get_matches(scan_id)
    scan = db.get_scan(scan_id)
    
    if not scan:
        print(f"ERROR: Scan #{scan_id} not found")
        return
    
    # Compute metrics
    detected_ids = {m['candidate_id'] for m in matches 
                    if m.get('infringement_likelihood') in ('high', 'medium')}
    
    all_candidate_ids = {m['candidate_id'] for m in matches}
    
    # True positives: detected AND actually infringing
    true_positives = detected_ids & known_reuploads
    
    # False positives: detected BUT not actually infringing
    false_positives = detected_ids - known_reuploads
    
    # False negatives: actually infringing BUT not detected
    false_negatives = known_reuploads - detected_ids
    
    # Recall: of known reuploads, how many did we find in candidates at all?
    found_in_candidates = known_reuploads & all_candidate_ids
    
    # Precision@k
    top_k = 5
    top_matches = sorted(matches, key=lambda m: m.get('confidence', 0), reverse=True)[:top_k]
    top_ids = [m['candidate_id'] for m in top_matches]
    precision_at_k = sum(1 for vid in top_ids if vid in known_reuploads) / min(top_k, len(top_ids)) if top_ids else 0
    
    # Time to detect
    if scan.get('started_at') and scan.get('completed_at'):
        from datetime import datetime
        try:
            started = datetime.fromisoformat(scan['started_at'].replace('Z', '+00:00'))
            completed = datetime.fromisoformat(scan['completed_at'].replace('Z', '+00:00'))
            time_to_detect = (completed - started).total_seconds()
        except (ValueError, TypeError):
            time_to_detect = None
    else:
        time_to_detect = None
    
    # Print evaluation report
    print("=" * 60)
    print("  RIGHTSIGHT AI — EVALUATION REPORT")
    print("=" * 60)
    print(f"\n  Scan ID:              #{scan_id}")
    print(f"  Source Video:         {scan.get('source_video_id', '?')}")
    print(f"  Known Reuploads:      {len(known_reuploads)}")
    print(f"  Known Clean:          {len(known_clean)}")
    print(f"  Candidates Found:     {scan.get('candidate_count', 0)}")
    print(f"  Matches (high/med):   {len(detected_ids)}")
    
    print(f"\n  --- METRICS ---")
    print(f"  Precision@{top_k}:          {precision_at_k:.2%}")
    
    if known_reuploads:
        recall = len(true_positives) / len(known_reuploads)
        print(f"  Recall:               {recall:.2%} ({len(true_positives)}/{len(known_reuploads)})")
        discovery_rate = len(found_in_candidates) / len(known_reuploads)
        print(f"  Discovery Rate:       {discovery_rate:.2%} ({len(found_in_candidates)}/{len(known_reuploads)} found in candidates)")
    
    print(f"  True Positives:       {len(true_positives)}")
    print(f"  False Positives:      {len(false_positives)}")
    print(f"  False Negatives:      {len(false_negatives)}")
    
    if time_to_detect:
        mins = int(time_to_detect // 60)
        secs = int(time_to_detect % 60)
        print(f"  Time to Detect:       {mins}m {secs}s")
    
    # False positive analysis
    if false_positives:
        print(f"\n  --- FALSE POSITIVE ANALYSIS ---")
        for fp_id in false_positives:
            fp_match = next((m for m in matches if m['candidate_id'] == fp_id), None)
            if fp_match:
                print(f"    FP: {fp_id}")
                print(f"        Title: {fp_match.get('candidate_title', '?')[:50]}")
                print(f"        Confidence: {fp_match.get('confidence', 0):.2%}")
                print(f"        Audio: {fp_match.get('audio_score', 0):.2%}, "
                      f"Visual: {fp_match.get('visual_score', 0):.2%}, "
                      f"Text: {fp_match.get('text_score', 0):.2%}")
    
    # Miss analysis
    if false_negatives:
        print(f"\n  --- MISSED REUPLOADS ---")
        for fn_id in false_negatives:
            if fn_id in all_candidate_ids:
                fn_match = next((m for m in matches if m['candidate_id'] == fn_id), None)
                if fn_match:
                    print(f"    MISS (found but below threshold): {fn_id}")
                    print(f"        Confidence: {fn_match.get('confidence', 0):.2%}")
            else:
                print(f"    MISS (not in candidates): {fn_id}")
    
    print("\n" + "=" * 60)
    
    # Return metrics dict
    return {
        'precision_at_k': precision_at_k,
        'recall': len(true_positives) / len(known_reuploads) if known_reuploads else 0,
        'true_positives': len(true_positives),
        'false_positives': len(false_positives),
        'false_negatives': len(false_negatives),
        'time_to_detect_sec': time_to_detect,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate RightSight AI scan results")
    parser.add_argument('scan_id', type=int, help='Scan ID to evaluate')
    parser.add_argument('ground_truth', help='Path to ground truth JSON file')
    args = parser.parse_args()
    
    metrics = evaluate_scan(args.scan_id, args.ground_truth)
    
    if metrics:
        # Save metrics
        with open('eval_results.json', 'w') as f:
            json.dump(metrics, f, indent=2)
        print(f"\nMetrics saved to eval_results.json")


if __name__ == '__main__':
    main()
