"""
RightSight AI - Unit Tests for Fingerprinting
"""
import pytest
import json


class TestAudioFingerprinting:
    """Test audio fingerprint comparison logic."""
    
    def test_identical_fingerprints(self):
        from fingerprint_audio import compare_fingerprints
        fp = [12345, 67890, 11111, 22222, 33333]
        score = compare_fingerprints(fp, fp)
        assert score == 1.0
    
    def test_empty_fingerprints(self):
        from fingerprint_audio import compare_fingerprints
        assert compare_fingerprints([], []) == 0.0
        assert compare_fingerprints([1, 2], []) == 0.0
        assert compare_fingerprints([], [1, 2]) == 0.0
    
    def test_different_fingerprints(self):
        from fingerprint_audio import compare_fingerprints
        fp1 = [0x00000000] * 10
        fp2 = [0xFFFFFFFF] * 10
        score = compare_fingerprints(fp1, fp2)
        assert score == 0.0
    
    def test_similar_fingerprints(self):
        from fingerprint_audio import compare_fingerprints
        fp1 = [100, 200, 300, 400, 500]
        fp2 = [101, 201, 301, 401, 501]  # 1 bit different each
        score = compare_fingerprints(fp1, fp2)
        assert score > 0.9


class TestVisualFingerprinting:
    """Test visual hash comparison logic."""
    
    def test_hamming_distance_identical(self):
        from fingerprint_visual import hamming_distance
        h = "abcdef0123456789"
        assert hamming_distance(h, h) == 0
    
    def test_hamming_distance_different(self):
        from fingerprint_visual import hamming_distance
        h1 = "0000000000000000"
        h2 = "ffffffffffffffff"
        dist = hamming_distance(h1, h2)
        assert dist == 64
    
    def test_hamming_distance_empty(self):
        from fingerprint_visual import hamming_distance
        assert hamming_distance("", "abc") == 64
        assert hamming_distance(None, "abc") == 64


class TestTextFingerprinting:
    """Test text processing functions."""
    
    def test_chunk_text(self):
        from fingerprint_text import chunk_text
        text = " ".join([f"word{i}" for i in range(100)])
        chunks = chunk_text(text, chunk_size=20, overlap=5)
        assert len(chunks) > 1
        # Each chunk should have at most 20 words
        for chunk in chunks:
            assert len(chunk.split()) <= 20
    
    def test_chunk_text_empty(self):
        from fingerprint_text import chunk_text
        assert chunk_text("") == []
        assert chunk_text(None) == []
    
    def test_extract_keywords(self):
        from fingerprint_text import extract_keywords
        text = ("Python programming language is very popular. "
                "Python is used for machine learning and data science. "
                "Python frameworks include Django and Flask.")
        kw = extract_keywords(text, top_n=5)
        assert len(kw) > 0
        # "python" should be a top keyword
        kw_lower = [k.lower() for k in kw]
        assert any("python" in k for k in kw_lower)
    
    def test_extract_keywords_empty(self):
        from fingerprint_text import extract_keywords
        assert extract_keywords("") == []


class TestScoring:
    """Test scoring logic."""
    
    def test_confidence_all_zeros(self):
        from scoring import compute_confidence
        assert compute_confidence(0, 0, 0) == 0.0
    
    def test_confidence_all_ones(self):
        from scoring import compute_confidence
        c = compute_confidence(1.0, 1.0, 1.0)
        assert c >= 0.95  # Should be ~1.0 with bonus
    
    def test_confidence_audio_only(self):
        from scoring import compute_confidence
        c = compute_confidence(0.8, 0, 0)
        assert 0.3 < c < 0.5  # Audio weight is 0.45
    
    def test_infringement_high(self):
        from scoring import determine_infringement_likelihood
        result = determine_infringement_likelihood(0.85, "2026-01-01", "2026-01-10")
        assert result == 'high'
    
    def test_infringement_predates(self):
        from scoring import determine_infringement_likelihood
        result = determine_infringement_likelihood(0.95, "2026-06-01", "2026-01-01")
        assert result == 'none'  # Candidate before source
    
    def test_action_high(self):
        from scoring import determine_action
        assert determine_action('high', 0.8, 5000) == 'file_dmca'
    
    def test_action_medium_many_views(self):
        from scoring import determine_action
        assert determine_action('medium', 0.55, 5000) == 'review'
    
    def test_action_none(self):
        from scoring import determine_action
        assert determine_action('none', 0.1, 0) == 'ignore'


class TestRevenue:
    """Test revenue estimation."""
    
    def test_basic_revenue(self):
        from revenue import estimate_revenue
        result = estimate_revenue(100000, 'gaming')
        assert result['estimated_views'] == 100000
        assert result['monetized_views'] == 55000  # 100k * 0.55
        assert result['estimated_revenue_low'] > 0
        assert result['estimated_revenue_high'] > result['estimated_revenue_low']
    
    def test_zero_views(self):
        from revenue import estimate_revenue
        result = estimate_revenue(0)
        assert result['estimated_revenue_low'] == 0
        assert result['estimated_revenue_high'] == 0
    
    def test_category_mapping(self):
        from revenue import get_category_key
        assert get_category_key('20') == 'gaming'  # YouTube category ID
        assert get_category_key('gaming') == 'gaming'
        assert get_category_key('unknown_category') == 'default'
    
    def test_aggregate_revenue(self):
        from revenue import aggregate_revenue, estimate_revenue
        revs = [
            estimate_revenue(10000, 'gaming'),
            estimate_revenue(20000, 'tech'),
        ]
        total = aggregate_revenue(revs)
        assert total['total_estimated_views'] == 30000
        assert total['match_count'] == 2


class TestIngestion:
    """Test URL parsing."""
    
    def test_extract_standard_url(self):
        from ingestion import extract_video_id
        assert extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    
    def test_extract_short_url(self):
        from ingestion import extract_video_id
        assert extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    
    def test_extract_shorts_url(self):
        from ingestion import extract_video_id
        assert extract_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    
    def test_extract_embed_url(self):
        from ingestion import extract_video_id
        assert extract_video_id("https://www.youtube.com/embed/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    
    def test_extract_bare_id(self):
        from ingestion import extract_video_id
        assert extract_video_id("dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    
    def test_invalid_url(self):
        from ingestion import extract_video_id
        with pytest.raises(ValueError):
            extract_video_id("https://www.google.com")


class TestDatabase:
    """Test database operations."""
    
    def test_init_db(self):
        from database import init_db, get_db
        init_db()
        with get_db() as conn:
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
            table_names = [t['name'] for t in tables]
            assert 'source_videos' in table_names
            assert 'scans' in table_names
            assert 'matches' in table_names
    
    def test_insert_and_get_source_video(self):
        from database import insert_source_video, get_source_video
        video_data = {
            'id': 'test_vid_001',
            'url': 'https://youtube.com/watch?v=test_vid_001',
            'title': 'Test Video',
            'channel_name': 'Test Channel',
        }
        insert_source_video(video_data)
        result = get_source_video('test_vid_001')
        assert result is not None
        assert result['title'] == 'Test Video'
    
    def test_create_and_get_scan(self):
        from database import create_scan, get_scan, update_scan, insert_source_video
        insert_source_video({'id': 'test_scan_vid', 'url': 'https://youtube.com/watch?v=test'})
        scan_id = create_scan('test_scan_vid')
        assert scan_id > 0
        
        scan = get_scan(scan_id)
        assert scan['status'] == 'pending'
        
        update_scan(scan_id, status='complete', progress_pct=100)
        scan = get_scan(scan_id)
        assert scan['status'] == 'complete'
        assert scan['progress_pct'] == 100


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
