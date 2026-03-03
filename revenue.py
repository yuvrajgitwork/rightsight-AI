"""
RightSight AI - Revenue Estimation Module
CPM-based revenue estimation for candidate videos.
"""
import logging
from config import CPM_TABLE, MONETIZATION_RATE

logger = logging.getLogger(__name__)

# YouTube category ID to our category mapping
YOUTUBE_CATEGORY_MAP = {
    '1': 'entertainment',   # Film & Animation
    '2': 'entertainment',   # Autos & Vehicles
    '10': 'music',          # Music
    '15': 'lifestyle',      # Pets & Animals
    '17': 'entertainment',  # Sports
    '19': 'lifestyle',      # Travel & Events
    '20': 'gaming',         # Gaming
    '22': 'lifestyle',      # People & Blogs
    '23': 'entertainment',  # Comedy
    '24': 'entertainment',  # Entertainment
    '25': 'news',           # News & Politics
    '26': 'lifestyle',      # Howto & Style
    '27': 'education',      # Education
    '28': 'tech',           # Science & Technology
    '29': 'entertainment',  # Nonprofits & Activism
}


def get_category_key(category: str) -> str:
    """Map a YouTube category (ID or name) to our CPM table key."""
    if not category:
        return 'default'
    
    # Try direct match (name)
    cat_lower = str(category).lower().strip()
    if cat_lower in CPM_TABLE:
        return cat_lower
    
    # Try YouTube category ID
    if category in YOUTUBE_CATEGORY_MAP:
        return YOUTUBE_CATEGORY_MAP[category]
    
    # Try partial match
    for key in CPM_TABLE:
        if key in cat_lower or cat_lower in key:
            return key
    
    return 'default'


def estimate_revenue(view_count: int, category: str = 'default') -> dict:
    """
    Estimate revenue captured by a video using CPM model.
    
    Args:
        view_count: Total view count of the video
        category: Video category (name or YouTube category ID)
    
    Returns:
        dict with revenue estimates
    """
    if not view_count or view_count <= 0:
        return {
            'estimated_views': 0,
            'monetized_views': 0,
            'estimated_cpm_low': 0,
            'estimated_cpm_mid': 0,
            'estimated_cpm_high': 0,
            'estimated_revenue_low': 0,
            'estimated_revenue_mid': 0,
            'estimated_revenue_high': 0,
            'currency': 'USD',
            'category_used': 'default',
        }
    
    cat_key = get_category_key(category)
    cpm = CPM_TABLE.get(cat_key, CPM_TABLE['default'])
    
    monetized_views = int(view_count * MONETIZATION_RATE)
    
    revenue_low = round(monetized_views * cpm['low'] / 1000, 2)
    revenue_mid = round(monetized_views * cpm['mid'] / 1000, 2)
    revenue_high = round(monetized_views * cpm['high'] / 1000, 2)
    
    return {
        'estimated_views': view_count,
        'monetized_views': monetized_views,
        'estimated_cpm_low': cpm['low'],
        'estimated_cpm_mid': cpm['mid'],
        'estimated_cpm_high': cpm['high'],
        'estimated_revenue_low': revenue_low,
        'estimated_revenue_mid': revenue_mid,
        'estimated_revenue_high': revenue_high,
        'currency': 'USD',
        'category_used': cat_key,
    }


def format_revenue_summary(revenue_data: dict) -> str:
    """Format a human-readable revenue summary."""
    if revenue_data['estimated_views'] == 0:
        return "No views data available"
    
    return (
        f"{revenue_data['estimated_views']:,} views → "
        f"~{revenue_data['monetized_views']:,} monetized → "
        f"${revenue_data['estimated_revenue_low']:.2f}–"
        f"${revenue_data['estimated_revenue_high']:.2f} USD "
        f"(category: {revenue_data['category_used']}, "
        f"CPM: ${revenue_data['estimated_cpm_low']}–${revenue_data['estimated_cpm_high']})"
    )


def aggregate_revenue(match_revenues: list) -> dict:
    """
    Aggregate revenue estimates across multiple matches.
    
    Args:
        match_revenues: List of revenue estimate dicts
    
    Returns:
        dict with total estimates
    """
    total = {
        'total_estimated_views': 0,
        'total_estimated_revenue_low': 0,
        'total_estimated_revenue_mid': 0,
        'total_estimated_revenue_high': 0,
        'match_count': len(match_revenues),
        'currency': 'USD',
    }
    
    for rev in match_revenues:
        total['total_estimated_views'] += rev.get('estimated_views', 0)
        total['total_estimated_revenue_low'] += rev.get('estimated_revenue_low', 0)
        total['total_estimated_revenue_mid'] += rev.get('estimated_revenue_mid', 0) 
        total['total_estimated_revenue_high'] += rev.get('estimated_revenue_high', 0)
    
    # Round totals
    for key in ['total_estimated_revenue_low', 'total_estimated_revenue_mid', 'total_estimated_revenue_high']:
        total[key] = round(total[key], 2)
    
    return total
