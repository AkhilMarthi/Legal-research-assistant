import asyncio
import logging

from app.parsers.pdf_parser import ParsedDocumentResult

logger = logging.getLogger(__name__)


class TxtParser:
    """Reads plain UTF-8 text files."""

    async def parse(self, file_path: str) -> ParsedDocumentResult:
        return await asyncio.to_thread(self._parse_sync, file_path)

    def _parse_sync(self, file_path: str) -> ParsedDocumentResult:
        logger.info(f"Parsing TXT document from path: {file_path}")
        with open(file_path, "r", encoding="utf-8") as f:
            text = f.read()

        return ParsedDocumentResult(text=text.strip(), page_count=1)
