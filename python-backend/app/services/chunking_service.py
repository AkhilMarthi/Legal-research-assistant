import hashlib
import logging
import re
from typing import Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import Settings, get_settings
from app.parsers.pdf_parser import ParsedPage
from app.schemas.documents import ChunkMetadata, DocumentChunk

logger = logging.getLogger(__name__)

LEGAL_SEPARATORS = [
    "\n\n",
    "\nSection ",
    "\nSECTION ",
    "\nClause ",
    "\nCLAUSE ",
    "\nArticle ",
    "\nARTICLE ",
    "\nChapter ",
    "\nCHAPTER ",
    "\n",
    ". ",
    " ",
    "",
]

LEGAL_HEADING_RE = re.compile(
    r"^(?:"
    r"(?:Section|Clause|Article|Chapter|Rule|Part|Schedule|Annexure)\s+[A-Za-z0-9.\-]+(?:[:\-\s][^\n]{0,80})?"
    r"|\d+(?:\.\d+)*[.)]\s+[A-Z][^\n]{2,80}"
    r")",
    re.IGNORECASE | re.MULTILINE,
)


def generate_deterministic_chunk_id(original_name: str, chunk_index: int) -> str:
    """Deterministically derives an RFC 4122-shaped UUID from filename + chunkIndex."""
    digest = hashlib.md5(
        f"{original_name}::chunk_{chunk_index}".encode("utf-8")
    ).hexdigest()
    return f"{digest[0:8]}-{digest[8:12]}-{digest[12:16]}-{digest[16:20]}-{digest[20:32]}"


def extract_section_heading(text: str, current_heading: Optional[str] = None) -> Optional[str]:
    """Extracts the latest legal section/clause heading from chunk text, falling back to carry-over."""
    matches = LEGAL_HEADING_RE.findall(text)
    if not matches:
        return current_heading
    # Take first line only and trim trailing punctuation/whitespace
    latest = str(matches[-1]).splitlines()[0].strip(" .:-")
    return latest[:100] if latest else current_heading


class ChunkingService:
    """Splits extracted document text into legal-aware overlapping chunks with page & heading metadata."""

    def __init__(self, settings: Settings | None = None) -> None:
        cfg = settings or get_settings()
        self._document_chunks_map: dict[str, list[DocumentChunk]] = {}
        self._text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=cfg.chunk_size,
            chunk_overlap=cfg.chunk_overlap,
            separators=LEGAL_SEPARATORS,
            keep_separator=True,
        )

    async def chunk_text(
        self,
        document_id: str,
        original_name: str,
        text: str,
        pages: Optional[list[ParsedPage]] = None,
    ) -> list[DocumentChunk]:
        logger.info(
            f'Chunking text for document "{original_name}" ({len(text)} characters)...'
        )

        # Tuple list of (chunk_content, page_number, section_heading)
        staged: list[tuple[str, Optional[int], Optional[str]]] = []
        current_heading: Optional[str] = None

        if pages:
            for page in pages:
                page_body = page.text.strip()
                if not page_body:
                    continue
                raw_chunks = self._text_splitter.split_text(page_body)
                for raw in raw_chunks:
                    cleaned = raw.strip()
                    if not cleaned:
                        continue
                    current_heading = extract_section_heading(cleaned, current_heading)
                    staged.append((cleaned, page.page_number, current_heading))
        else:
            raw_chunks = self._text_splitter.split_text(text)
            for raw in raw_chunks:
                cleaned = raw.strip()
                if not cleaned:
                    continue
                current_heading = extract_section_heading(cleaned, current_heading)
                staged.append((cleaned, None, current_heading))

        total_chunks = len(staged)
        chunks = [
            DocumentChunk(
                id=generate_deterministic_chunk_id(original_name, idx),
                documentId=document_id,
                chunkIndex=idx,
                content=content,
                characterCount=len(content),
                metadata=ChunkMetadata(
                    documentId=document_id,
                    originalName=original_name,
                    chunkIndex=idx,
                    totalChunks=total_chunks,
                    pageNumber=page_number,
                    sectionHeading=section_heading,
                ),
            )
            for idx, (content, page_number, section_heading) in enumerate(staged)
        ]

        self._document_chunks_map[document_id] = chunks
        logger.info(
            f'Successfully generated {total_chunks} chunks for document "{original_name}"'
        )
        return chunks

    def get_chunks(self, document_id: str) -> list[DocumentChunk]:
        return self._document_chunks_map.get(document_id, [])

    def remove_chunks(self, document_id: str) -> bool:
        return self._document_chunks_map.pop(document_id, None) is not None
