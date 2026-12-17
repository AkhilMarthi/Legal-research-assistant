import asyncio
import logging
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any, Optional

import pymupdf

logger = logging.getLogger(__name__)

MIN_DIRECT_TEXT_CHARS = 40
OCR_DPI = 200


@dataclass
class ParsedPage:
    page_number: int
    text: str
    used_ocr: bool = False


@dataclass
class ParsedDocumentResult:
    text: str
    page_count: int
    info: Optional[dict[str, Any]] = None
    pages: list[ParsedPage] = field(default_factory=list)
    ocr_pages_count: int = 0


class PdfParser:
    """Extracts per-page text and metadata from PDF files using PyMuPDF, with Tesseract OCR fallback."""

    async def parse(self, file_path: str) -> ParsedDocumentResult:
        return await asyncio.to_thread(self._parse_sync, file_path)

    def _ocr_page(self, page: pymupdf.Page, page_number: int) -> str:
        if not shutil.which("tesseract"):
            logger.warning(
                f"Page {page_number} has low extractable text and 'tesseract' binary is unavailable; skipping OCR."
            )
            return ""

        pix = page.get_pixmap(dpi=OCR_DPI)
        proc = subprocess.run(
            ["tesseract", "stdin", "stdout", "--psm", "6"],
            input=pix.tobytes("png"),
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="ignore").strip()
            logger.warning(f"Tesseract OCR failed on page {page_number}: {err}")
            return ""
        return proc.stdout.decode("utf-8", errors="ignore").strip()

    def _parse_sync(self, file_path: str) -> ParsedDocumentResult:
        try:
            logger.info(f"Parsing PDF document from path: {file_path}")
            pages: list[ParsedPage] = []
            ocr_pages_count = 0

            with pymupdf.open(file_path) as doc:
                page_count = len(doc)
                info = dict(doc.metadata) if doc.metadata else None

                for idx, page in enumerate(doc):
                    page_num = idx + 1
                    raw_text = page.get_text("text").strip()
                    used_ocr = False

                    if len(raw_text) < MIN_DIRECT_TEXT_CHARS:
                        ocr_text = self._ocr_page(page, page_num)
                        if len(ocr_text) > len(raw_text):
                            raw_text = ocr_text
                            used_ocr = True
                            ocr_pages_count += 1

                    pages.append(
                        ParsedPage(
                            page_number=page_num,
                            text=raw_text,
                            used_ocr=used_ocr,
                        )
                    )

            text = "\n\n".join(p.text for p in pages if p.text)
            logger.info(
                f"Successfully parsed PDF ({page_count} pages, {len(text)} characters, ocr_pages={ocr_pages_count})"
            )
            return ParsedDocumentResult(
                text=text,
                page_count=page_count,
                info=info,
                pages=pages,
                ocr_pages_count=ocr_pages_count,
            )
        except Exception as exc:
            logger.error(f"Failed to parse PDF file at {file_path}: {exc}")
            raise
