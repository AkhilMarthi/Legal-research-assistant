import math
import re
import zlib
from collections import Counter

from qdrant_client.models import SparseVector

TOKEN_RE = re.compile(r"[a-z0-9]+")

STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "about",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "did",
        "do",
        "does",
        "explain",
        "for",
        "from",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "say",
        "tell",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "whose",
        "why",
        "will",
        "with",
    }
)


def tokenize_legal_terms(text: str) -> list[str]:
    """Extracts normalized lowercase unigrams + adjacent bigrams preserving legal codes (e.g. '3a', '138')."""
    if not text:
        return []
    raw_tokens = TOKEN_RE.findall(text.lower())
    unigrams = [tok for tok in raw_tokens if tok not in STOPWORDS and len(tok) >= 2]
    bigrams = [f"{unigrams[i]}_{unigrams[i + 1]}" for i in range(len(unigrams) - 1)]
    return unigrams + bigrams


def _hash_term(term: str) -> int:
    """Deterministically maps a term string to a positive 31-bit integer sparse dimension index."""
    return zlib.crc32(term.encode("utf-8")) & 0x7FFF_FFFF


def build_sparse_vector(text: str) -> SparseVector:
    """Builds a Qdrant SparseVector using sublinear BM25-style TF weights (IDF applied server-side)."""
    terms = tokenize_legal_terms(text)
    if not terms:
        return SparseVector(indices=[], values=[])

    counts = Counter(terms)
    bucket_weights: dict[int, float] = {}

    for term, tf in counts.items():
        idx = _hash_term(term)
        # Sublinear TF saturation + slight boost for exact two-word legal phrases
        phrase_boost = 1.25 if "_" in term else 1.0
        weight = (1.0 + math.log(tf)) * phrase_boost
        bucket_weights[idx] = bucket_weights.get(idx, 0.0) + weight

    sorted_indices = sorted(bucket_weights.keys())
    return SparseVector(
        indices=sorted_indices,
        values=[float(bucket_weights[idx]) for idx in sorted_indices],
    )
