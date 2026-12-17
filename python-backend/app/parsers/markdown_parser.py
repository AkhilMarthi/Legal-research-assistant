import asyncio
import logging
import re

from app.parsers.pdf_parser import ParsedDocumentResult, ParsedPage

logger = logging.getLogger(__name__)


class MarkdownParser:
    """Reads Markdown files and strips basic syntax for plain text processing."""

    async def parse(self, file_path: str) -> ParsedDocumentResult:
        return await asyncio.to_thread(self._parse_sync, file_path)

    def _parse_sync(self, file_path: str) -> ParsedDocumentResult:
        logger.info(f"Parsing Markdown document from path: {file_path}")
        with open(file_path, "r", encoding="utf-8") as f:
            raw_content = f.read()

        clean_text = re.sub(r"^#+\s+", "", raw_content, flags=re.MULTILINE)
        clean_text = re.sub(r"\*\*(.*?)\*\*", r"\1", clean_text)
        clean_text = re.sub(r"\*(.*?)\*", r"\1", clean_text)
        clean_text = re.sub(r"\[(.*?)\]\((.*?)\)", r"\1", clean_text)
        clean_text = clean_text.strip()

        return ParsedDocumentResult(
            text=clean_text,
            page_count=1,
            pages=[ParsedPage(page_number=1, text=clean_text)],
        )
