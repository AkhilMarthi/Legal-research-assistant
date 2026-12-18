import asyncio
import logging
import re
from typing import Any, Optional

from app.core.config import Settings, get_settings
from app.schemas.vector_store import SearchResult
from app.services.sparse_encoder import STOPWORDS, TOKEN_RE

logger = logging.getLogger(__name__)

LEGAL_REF_RE = re.compile(
    r"\b(?:section|clause|article|rule|chapter|schedule|annexure)\s+([a-z0-9.\-]+)",
    re.IGNORECASE,
)


def _extract_query_terms(text: str) -> tuple[list[str], list[str], list[str]]:
    tokens = [t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS and len(t) >= 2]
    bigrams = [f"{tokens[i]} {tokens[i + 1]}" for i in range(len(tokens) - 1)]
    legal_refs = [m.group(0).lower() for m in LEGAL_REF_RE.finditer(text)]
    return tokens, bigrams, legal_refs


class RerankerService:
    """Two-stage reranker combining optional ONNX Cross-Encoder (FlashRank) with legal multi-signal scoring."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._ranker: Any = None
        self._ranker_attempted = False

    def _get_cross_encoder(self) -> Any:
        if not self._settings.reranker_use_cross_encoder:
            return None
        if self._ranker_attempted:
            return self._ranker
        self._ranker_attempted = True
        try:
            from flashrank import Ranker

            self._ranker = Ranker(
                model_name="ms-marco-MiniLM-L-12-v2",
                cache_dir=self._settings.reranker_cache_dir,
            )
            logger.info("[reranker] Loaded FlashRank ONNX cross-encoder (ms-marco-MiniLM-L-12-v2)")
        except Exception as exc:
            logger.warning(
                f"[reranker] Cross-encoder unavailable ({exc}); using deterministic legal multi-signal reranker."
            )
            self._ranker = None
        return self._ranker

    def _score_lexical_signals(
        self,
        query_tokens: list[str],
        query_bigrams: list[str],
        legal_refs: list[str],
        res: SearchResult,
        rank_index: int,
        hybrid_mode: bool,
    ) -> float:
        haystack = f"{res.sectionHeading or ''} {res.text}".lower()
        haystack_tokens = set(TOKEN_RE.findall(haystack))

        if query_tokens:
            matched_tokens = sum(1 for t in query_tokens if t in haystack_tokens)
            lexical_cov = matched_tokens / len(query_tokens)
        else:
            lexical_cov = 0.0

        if query_bigrams:
            matched_bigrams = sum(1 for bg in query_bigrams if bg in haystack)
            bigram_cov = matched_bigrams / len(query_bigrams)
        else:
            bigram_cov = 0.0

        citation_boost = 0.0
        if legal_refs:
            ref_hits = sum(1 for ref in legal_refs if ref in haystack)
            if ref_hits > 0:
                citation_boost = 0.22 * (ref_hits / len(legal_refs))

        # RRF scores sit around 0.25-1.0 regardless of cosine; blend rank decay in hybrid mode
        rank_signal = 1.0 / (1.0 + 0.15 * rank_index)
        retrieval_prior = (
            max(min(1.0, res.score), rank_signal * 0.85)
            if hybrid_mode
            else min(1.0, max(0.0, res.score))
        )

        if query_tokens and lexical_cov == 0.0 and citation_boost == 0.0:
            # Penalize zero-lexical-overlap noise; still allow strong dense semantic paraphrases (>= 0.72)
            if not hybrid_mode and res.score >= 0.72:
                score = res.score * 0.55
            else:
                score = min(1.0, res.score) * 0.25 if hybrid_mode else res.score * 0.35
        else:
            score = (
                0.45 * retrieval_prior
                + 0.35 * lexical_cov
                + 0.15 * bigram_cov
                + citation_boost
            )

        return round(min(0.999, max(0.0, score)), 4)

    def _rerank_sync(
        self,
        query: str,
        candidates: list[SearchResult],
        top_k: int,
        min_score: float,
        hybrid_mode: bool,
    ) -> list[SearchResult]:
        if not candidates:
            return []

        query_tokens, query_bigrams, legal_refs = _extract_query_terms(query)
        cross_encoder = self._get_cross_encoder()
        ce_scores: dict[int, float] = {}

        if cross_encoder is not None:
            try:
                from flashrank import RerankRequest

                passages = [
                    {
                        "id": idx,
                        "text": f"{c.sectionHeading + ': ' if c.sectionHeading else ''}{c.text}",
                    }
                    for idx, c in enumerate(candidates)
                ]
                ranked = cross_encoder.rerank(RerankRequest(query=query, passages=passages))
                ce_scores = {int(item["id"]): float(item["score"]) for item in ranked}
            except Exception as exc:
                logger.warning(f"[reranker] Cross-encoder scoring failed, falling back: {exc}")

        rescored: list[SearchResult] = []
        for idx, res in enumerate(candidates):
            heuristic_score = self._score_lexical_signals(
                query_tokens,
                query_bigrams,
                legal_refs,
                res,
                idx,
                hybrid_mode,
            )
            if idx in ce_scores:
                # Blend ONNX cross-encoder probability with exact statutory citation signal
                final_score = round(
                    min(0.999, max(0.0, 0.7 * ce_scores[idx] + 0.3 * heuristic_score)),
                    4,
                )
            else:
                final_score = heuristic_score

            if final_score >= min_score:
                rescored.append(res.model_copy(update={"score": final_score}))

        rescored.sort(key=lambda item: item.score, reverse=True)
        final_results = rescored[:top_k]

        logger.info(
            f"[reranker] candidates={len(candidates)} -> passed_min_score({min_score})={len(rescored)} -> top_k={len(final_results)}"
        )
        return final_results

    async def rerank(
        self,
        query: str,
        candidates: list[SearchResult],
        top_k: Optional[int] = None,
        min_score: Optional[float] = None,
        hybrid_mode: bool = True,
    ) -> list[SearchResult]:
        k = top_k if top_k is not None else self._settings.rag_top_k
        threshold = min_score if min_score is not None else self._settings.rag_min_score
        return await asyncio.to_thread(
            self._rerank_sync,
            query,
            candidates,
            k,
            threshold,
            hybrid_mode,
        )
