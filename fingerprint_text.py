"""
RightSight AI - Text Fingerprinting Module
Transcription via Whisper + semantic similarity via sentence-transformers.
"""
import logging
import re
from pathlib import Path
from typing import List, Optional, Tuple
import numpy as np

logger = logging.getLogger(__name__)

# Lazy-loaded models (expensive to import)
_whisper_model = None
_sentence_model = None


def _get_whisper_model():
    """Lazy-load Whisper model."""
    global _whisper_model
    if _whisper_model is None:
        try:
            from config import WHISPER_MODEL
            import whisper
            logger.info(f"Loading Whisper model '{WHISPER_MODEL}'...")
            _whisper_model = whisper.load_model(WHISPER_MODEL)
            logger.info("Whisper model loaded.")
        except ImportError:
            logger.error("openai-whisper not installed. Run: pip install openai-whisper")
            raise
    return _whisper_model


def _get_sentence_model():
    """Lazy-load sentence-transformer model."""
    global _sentence_model
    if _sentence_model is None:
        try:
            from config import EMBEDDING_MODEL
            from sentence_transformers import SentenceTransformer
            logger.info(f"Loading embedding model '{EMBEDDING_MODEL}'...")
            _sentence_model = SentenceTransformer(EMBEDDING_MODEL)
            logger.info("Embedding model loaded.")
        except ImportError:
            logger.error("sentence-transformers not installed. Run: pip install sentence-transformers")
            raise
    return _sentence_model


def transcribe(audio_path: str) -> Optional[str]:
    """
    Transcribe audio file using Whisper.
    
    Args:
        audio_path: Path to audio file (WAV preferred)
    
    Returns:
        Full transcript text, or None on failure.
    """
    if not audio_path or not Path(audio_path).exists():
        logger.warning(f"Audio file not found for transcription: {audio_path}")
        return None
    
    try:
        model = _get_whisper_model()
        logger.info(f"Transcribing {audio_path}...")
        result = model.transcribe(audio_path, language=None, verbose=False)
        transcript = result.get("text", "").strip()
        logger.info(f"Transcription complete: {len(transcript)} characters")
        return transcript if transcript else None
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        return None


def chunk_text(text: str, chunk_size: int = 512, overlap: int = 128) -> list:
    """
    Split text into overlapping chunks by word count.
    
    Returns:
        List of text chunks.
    """
    if not text:
        return []
    
    words = text.split()
    chunks = []
    start = 0
    
    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunk = ' '.join(words[start:end])
        if chunk.strip():
            chunks.append(chunk)
        start += (chunk_size - overlap)
    
    return chunks


def embed_chunks(chunks: list) -> Optional[np.ndarray]:
    """
    Generate embeddings for text chunks using sentence-transformers.
    
    Returns:
        numpy array of shape (n_chunks, embedding_dim), or None.
    """
    if not chunks:
        return None
    
    try:
        model = _get_sentence_model()
        embeddings = model.encode(chunks, show_progress_bar=False, convert_to_numpy=True)
        return embeddings
    except Exception as e:
        logger.error(f"Embedding generation failed: {e}")
        return None


def compute_text_similarity(source_chunks: list, source_embeddings: np.ndarray,
                             candidate_chunks: list, candidate_embeddings: np.ndarray) -> dict:
    """
    Compute semantic similarity between source and candidate transcripts.
    
    Returns:
        dict with 'text_score', 'matched_chunks', 'total_chunks', 'best_pairs'
    """
    if source_embeddings is None or candidate_embeddings is None:
        return {
            'text_score': 0.0,
            'text_matched_chunks': 0,
            'text_total_chunks': 0,
        }
    
    if len(source_embeddings) == 0 or len(candidate_embeddings) == 0:
        return {
            'text_score': 0.0,
            'text_matched_chunks': 0,
            'text_total_chunks': 0,
        }
    
    # Compute pairwise cosine similarity matrix
    # Normalize embeddings
    src_norm = source_embeddings / (np.linalg.norm(source_embeddings, axis=1, keepdims=True) + 1e-8)
    cand_norm = candidate_embeddings / (np.linalg.norm(candidate_embeddings, axis=1, keepdims=True) + 1e-8)
    
    sim_matrix = np.dot(cand_norm, src_norm.T)  # (n_cand, n_src)
    
    # For each candidate chunk, find the best matching source chunk
    best_similarities = np.max(sim_matrix, axis=1)  # (n_cand,)
    
    # Count chunks with high similarity (threshold: 0.7)
    high_sim_threshold = 0.7
    matched_chunks = int(np.sum(best_similarities >= high_sim_threshold))
    total_chunks = len(candidate_chunks)
    
    # Overall text score
    if total_chunks == 0:
        text_score = 0.0
    else:
        # Weighted: max similarity matters a lot, plus coverage
        max_sim = float(np.max(best_similarities))
        coverage = matched_chunks / total_chunks
        text_score = max_sim * 0.6 + coverage * 0.4
    
    return {
        'text_score': round(min(1.0, text_score), 4),
        'text_matched_chunks': matched_chunks,
        'text_total_chunks': total_chunks,
    }


def extract_keywords(text: str, top_n: int = 10) -> list:
    """
    Extract top keywords from text using TF-IDF-like scoring.
    Falls back to simple frequency if sklearn is not available.
    
    Returns:
        List of keyword strings.
    """
    if not text:
        return []
    
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        
        # Split text into sentences as documents
        sentences = re.split(r'[.!?]+', text)
        sentences = [s.strip() for s in sentences if len(s.strip()) > 20]
        
        if len(sentences) < 2:
            sentences = [text]
        
        vectorizer = TfidfVectorizer(
            max_features=200,
            stop_words='english',
            ngram_range=(1, 2),
            min_df=1,
        )
        tfidf_matrix = vectorizer.fit_transform(sentences)
        
        # Get feature names and their average TF-IDF scores
        feature_names = vectorizer.get_feature_names_out()
        avg_scores = tfidf_matrix.mean(axis=0).A1
        
        # Sort by score
        top_indices = avg_scores.argsort()[-top_n:][::-1]
        keywords = [feature_names[i] for i in top_indices]
        
        return keywords
    
    except ImportError:
        # Fallback: simple word frequency
        words = re.findall(r'\b[a-zA-Z]{4,}\b', text.lower())
        stop_words = {'this', 'that', 'with', 'from', 'have', 'been', 'were', 'they',
                      'their', 'about', 'would', 'could', 'should', 'there', 'where',
                      'which', 'these', 'those', 'what', 'when', 'your', 'will',
                      'just', 'like', 'know', 'going', 'thing', 'really', 'very'}
        words = [w for w in words if w not in stop_words]
        
        from collections import Counter
        freq = Counter(words)
        return [w for w, _ in freq.most_common(top_n)]


def extract_entities(text: str) -> list:
    """
    Extract named entities from text using spaCy.
    Falls back to regex-based extraction if spaCy is unavailable.
    
    Returns:
        List of entity strings.
    """
    if not text:
        return []
    
    try:
        import spacy
        try:
            nlp = spacy.load("en_core_web_sm")
        except OSError:
            logger.warning("spaCy model not found. Run: python -m spacy download en_core_web_sm")
            return _regex_entities(text)
        
        # Process only first 10000 chars for speed
        doc = nlp(text[:10000])
        entities = list(set(ent.text.strip() for ent in doc.ents 
                           if ent.label_ in ('PERSON', 'ORG', 'PRODUCT', 'EVENT', 'WORK_OF_ART', 'GPE')
                           and len(ent.text.strip()) > 2))
        return entities[:20]
    
    except ImportError:
        return _regex_entities(text)


def _regex_entities(text: str) -> list:
    """Simple regex-based entity extraction (capitalized multi-word phrases)."""
    # Find capitalized phrases (likely names/titles)
    pattern = r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b'
    matches = re.findall(pattern, text[:5000])
    return list(set(matches))[:10]
