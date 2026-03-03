"""
RightSight AI - YouTube Search Module
Discovers candidate videos using YouTube Data API v3 with smart query generation.
"""
import logging
import re
from typing import List, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

_youtube_client = None


def _get_youtube_client():
    """Lazy-initialize YouTube API client."""
    global _youtube_client
    if _youtube_client is None:
        from config import YOUTUBE_API_KEY
        if not YOUTUBE_API_KEY or YOUTUBE_API_KEY == "YOUR_API_KEY_HERE":
            logger.error("YouTube API key not configured. Set YOUTUBE_API_KEY in .env")
            raise ValueError("YouTube API key not configured")
        
        from googleapiclient.discovery import build
        _youtube_client = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)
    return _youtube_client


def generate_search_queries(title: str, keywords: list, entities: list,
                             transcript_excerpt: str = "") -> list:
    """
    Generate diverse search queries to find reuploads/clips.
    
    Returns:
        List of search query strings (deduplicated).
    """
    queries = set()
    
    # 1. Title-based queries
    if title:
        queries.add(title)
        # Remove common prefixes/suffixes
        clean_title = re.sub(
            r'^\s*(EP\.?\s*\d+\s*[-|:]?\s*|#\d+\s*[-|:]?\s*|Episode\s+\d+\s*[-|:]?\s*)',
            '', title, flags=re.IGNORECASE
        ).strip()
        if clean_title and clean_title != title:
            queries.add(clean_title)
        
        # First few significant words of title
        title_words = [w for w in title.split() if len(w) > 3]
        if len(title_words) >= 3:
            queries.add(' '.join(title_words[:4]))
    
    # 2. Keyword-based queries (combine top keywords)
    if keywords:
        # Top keywords individually
        for kw in keywords[:3]:
            queries.add(kw)
        
        # Keyword pairs
        for i in range(min(3, len(keywords))):
            for j in range(i + 1, min(5, len(keywords))):
                queries.add(f"{keywords[i]} {keywords[j]}")
    
    # 3. Entity-based queries
    if entities:
        for entity in entities[:5]:
            queries.add(entity)
            if title:
                # Entity + title words combo
                title_word = title.split()[0] if title.split() else ""
                if title_word and len(title_word) > 3:
                    queries.add(f"{entity} {title_word}")
    
    # 4. Distinctive transcript phrases (quoted search)
    if transcript_excerpt:
        # Find distinctive phrases (5-7 words that seem unique)
        words = transcript_excerpt.split()
        for i in range(0, min(len(words) - 6, 200), 20):
            phrase = ' '.join(words[i:i+6])
            if len(phrase) > 15:
                queries.add(f'"{phrase}"')
    
    # Remove empty queries and limit
    queries = [q.strip() for q in queries if q.strip() and len(q.strip()) > 3]
    return queries[:15]  # Max 15 queries to stay within quota


def search_youtube(query: str, published_after: str = None,
                   max_results: int = 20, video_duration: str = None) -> list:
    """
    Search YouTube for videos matching a query.
    
    Args:
        query: Search query string
        published_after: ISO date string (e.g., '2026-01-15T00:00:00Z')
        max_results: Max results per query (max 50)
        video_duration: 'short' (< 4min), 'medium' (4-20min), 'long' (> 20min), or None
    
    Returns:
        List of dicts with video metadata.
    """
    try:
        yt = _get_youtube_client()
        
        params = {
            'q': query,
            'type': 'video',
            'part': 'snippet',
            'maxResults': min(max_results, 50),
            'order': 'relevance',
        }
        
        if published_after:
            params['publishedAfter'] = published_after
        
        if video_duration:
            params['videoDuration'] = video_duration
        
        response = yt.search().list(**params).execute()
        
        results = []
        for item in response.get('items', []):
            vid_id = item['id'].get('videoId')
            if not vid_id:
                continue
            snippet = item['snippet']
            results.append({
                'id': vid_id,
                'url': f"https://www.youtube.com/watch?v={vid_id}",
                'title': snippet.get('title', ''),
                'channel_name': snippet.get('channelTitle', ''),
                'channel_id': snippet.get('channelId', ''),
                'description': snippet.get('description', ''),
                'upload_date': snippet.get('publishedAt', '')[:10],
                'thumbnail_url': snippet.get('thumbnails', {}).get('high', {}).get('url', ''),
            })
        
        logger.info(f"YouTube search '{query[:50]}' returned {len(results)} results")
        return results
    
    except Exception as e:
        logger.error(f"YouTube search failed for '{query[:50]}': {e}")
        return []


def fetch_video_metadata(video_ids: list) -> dict:
    """
    Fetch detailed metadata for a list of video IDs (batch).
    
    Args:
        video_ids: List of YouTube video IDs (max 50 per call)
    
    Returns:
        Dict mapping video_id -> metadata dict
    """
    if not video_ids:
        return {}
    
    try:
        yt = _get_youtube_client()
        metadata = {}
        
        # Batch in groups of 50
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i+50]
            response = yt.videos().list(
                id=','.join(batch),
                part='snippet,statistics,contentDetails'
            ).execute()
            
            for item in response.get('items', []):
                vid_id = item['id']
                snippet = item.get('snippet', {})
                stats = item.get('statistics', {})
                content = item.get('contentDetails', {})
                
                metadata[vid_id] = {
                    'id': vid_id,
                    'url': f"https://www.youtube.com/watch?v={vid_id}",
                    'title': snippet.get('title', ''),
                    'channel_name': snippet.get('channelTitle', ''),
                    'channel_id': snippet.get('channelId', ''),
                    'description': (snippet.get('description', '') or '')[:2000],
                    'upload_date': snippet.get('publishedAt', '')[:10],
                    'view_count': int(stats.get('viewCount', 0)),
                    'duration_sec': _parse_duration(content.get('duration', '')),
                    'thumbnail_url': snippet.get('thumbnails', {}).get('high', {}).get('url', ''),
                    'category': snippet.get('categoryId', ''),
                }
        
        logger.info(f"Fetched metadata for {len(metadata)}/{len(video_ids)} videos")
        return metadata
    
    except Exception as e:
        logger.error(f"Metadata fetch failed: {e}")
        return {}


def search_channel_videos(channel_id: str, published_after: str = None,
                          max_results: int = 20) -> list:
    """
    Search for videos on a specific channel (for serial infringer detection).
    """
    try:
        yt = _get_youtube_client()
        
        params = {
            'channelId': channel_id,
            'type': 'video',
            'part': 'snippet',
            'maxResults': min(max_results, 50),
            'order': 'date',
        }
        
        if published_after:
            params['publishedAfter'] = published_after
        
        response = yt.search().list(**params).execute()
        
        results = []
        for item in response.get('items', []):
            vid_id = item['id'].get('videoId')
            if not vid_id:
                continue
            snippet = item['snippet']
            results.append({
                'id': vid_id,
                'url': f"https://www.youtube.com/watch?v={vid_id}",
                'title': snippet.get('title', ''),
                'channel_name': snippet.get('channelTitle', ''),
                'channel_id': snippet.get('channelId', ''),
                'description': snippet.get('description', ''),
                'upload_date': snippet.get('publishedAt', '')[:10],
            })
        
        return results
    
    except Exception as e:
        logger.error(f"Channel search failed for {channel_id}: {e}")
        return []


def discover_candidates(title: str, keywords: list, entities: list,
                         transcript: str, upload_date: str,
                         source_video_id: str,
                         max_candidates: int = 20) -> list:
    """
    Full candidate discovery pipeline: generate queries → search → deduplicate → fetch metadata.
    
    Returns:
        List of candidate video dicts with full metadata.
    """
    # Generate search queries
    transcript_excerpt = transcript[:1000] if transcript else ""
    queries = generate_search_queries(title, keywords, entities, transcript_excerpt)
    
    if not queries:
        logger.warning("No search queries generated")
        return []
    
    # Search YouTube with each query
    published_after = None
    if upload_date:
        try:
            dt = datetime.strptime(upload_date, "%Y-%m-%d")
            published_after = dt.strftime("%Y-%m-%dT00:00:00Z")
        except ValueError:
            pass
    
    all_candidates = {}
    
    for query in queries:
        # Search for both regular videos and shorts
        results = search_youtube(query, published_after=published_after, max_results=15)
        for r in results:
            if r['id'] != source_video_id:
                if r['id'] not in all_candidates:
                    all_candidates[r['id']] = r
                    all_candidates[r['id']]['search_query'] = query
    
    logger.info(f"Found {len(all_candidates)} unique candidates from {len(queries)} queries")
    
    if not all_candidates:
        return []
    
    # Fetch detailed metadata for all candidates
    video_ids = list(all_candidates.keys())[:max_candidates * 2]  # fetch extra, filter later
    metadata = fetch_video_metadata(video_ids)
    
    # Merge metadata
    candidates = []
    for vid_id in video_ids:
        base = all_candidates[vid_id]
        meta = metadata.get(vid_id, {})
        merged = {**base, **meta}
        merged['search_query'] = base.get('search_query', '')
        candidates.append(merged)
    
    # Sort by view count (most views = most revenue impact)
    candidates.sort(key=lambda x: x.get('view_count', 0), reverse=True)
    
    # Limit to max_candidates
    candidates = candidates[:max_candidates]
    
    logger.info(f"Returning {len(candidates)} top candidates for analysis")
    return candidates


def _parse_duration(duration_str: str) -> int:
    """Parse ISO 8601 duration string (PT1H2M3S) to seconds."""
    if not duration_str:
        return 0
    
    match = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', duration_str)
    if not match:
        return 0
    
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)
    
    return hours * 3600 + minutes * 60 + seconds
