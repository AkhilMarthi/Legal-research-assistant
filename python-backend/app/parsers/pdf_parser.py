import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Optional

import pymupdf

logger = logging.getLogger(__name__)


@dataclass
class ParsedDocumentResult:
    text: str
    page_count: int
    info: Optional[dict[str, Any]] = None


class PdfParser:
    """Extracts text and page count from PDF files using PyMuPDF."""

    async def parse(self, file_path: str) -> ParsedDocumentResult:
        return await asyncio.to_thread(self._parse_sync, file_path)

    def _parse_sync(self, file_path: str) -> ParsedDocumentResult:
        try:
            logger.info(f"Parsing PDF document from path: {file_path}")
            with pymupdf.open(file_path) as doc:
                page_count = len(doc)
                pages_text = [page.get_text("text") for page in doc]
                text = "\n".join(pages_text)
                info = dict(doc.metadata) if doc.metadata else None

            logger.info(
                f"Successfully parsed PDF ({page_count} pages, {len(text)} characters)"
            )
            return ParsedDocumentResult(text=text, page_count=page_count, info=info)
        except Exception as exc:
            logger.error(f"Failed to parse PDF file at {file_path}: {exc}")
            raise
