import asyncio
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, status

from app.parsers.markdown_parser import MarkdownParser
from app.parsers.pdf_parser import PdfParser
from app.parsers.txt_parser import TxtParser
from app.schemas.documents import (
    DocumentChunk,
    DocumentMeta,
    DocumentStatus,
    DocumentTextResponse,
)
from app.services.chunking_service import ChunkingService
from app.services.embedding_service import EmbeddingsService
from app.services.vector_service import VectorStoreService

logger = logging.getLogger(__name__)


class DocumentsService:
    """Manages uploaded documents and orchestrates parsing, chunking, embedding, and indexing."""

    def __init__(
        self,
        pdf_parser: PdfParser,
        markdown_parser: MarkdownParser,
        txt_parser: TxtParser,
        chunking_service: ChunkingService,
        embeddings_service: EmbeddingsService,
        vector_store_service: VectorStoreService,
    ) -> None:
        self._pdf_parser = pdf_parser
        self._markdown_parser = markdown_parser
        self._txt_parser = txt_parser
        self._chunking_service = chunking_service
        self._embeddings_service = embeddings_service
        self._vector_store_service = vector_store_service
        self._documents: dict[str, DocumentMeta] = {}
        self._background_tasks: set[asyncio.Task[DocumentMeta]] = set()

    def create(
        self,
        *,
        filename: str,
        original_name: str,
        mimetype: str,
        size: int,
        path: str,
    ) -> DocumentMeta:
        existing = next(
            (d for d in self._documents.values() if d.originalName == original_name),
            None,
        )
        if existing is not None:
            logger.info(
                f'[document-upload] Duplicate file "{original_name}" detected (status: "{existing.status}"). Skipping further processing.'
            )
            try:
                if path and os.path.exists(path):
                    os.unlink(path)
            except OSError as exc:
                logger.warning(f"Could not clean up duplicate temp file {path}: {exc}")
            return existing

        doc_id = str(uuid4())
        doc_meta = DocumentMeta(
            id=doc_id,
            filename=filename,
            originalName=original_name,
            mimetype=mimetype,
            size=size,
            path=path,
            status="uploaded",
            uploadedAt=datetime.now(timezone.utc).isoformat(),
        )
        self._documents[doc_id] = doc_meta

        task = asyncio.create_task(self._run_background_pipeline(doc_id))
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

        return doc_meta

    async def _run_background_pipeline(self, doc_id: str) -> DocumentMeta:
        try:
            return await self.parse_and_chunk_document(doc_id)
        except Exception as exc:
            logger.error(f"Error processing document {doc_id}: {exc}")
            return self._documents[doc_id]

    async def parse_and_chunk_document(self, doc_id: str) -> DocumentMeta:
        doc = self.find_one(doc_id)
        doc.status = "parsing"
        self._documents[doc_id] = doc

        try:
            ext = Path(doc.originalName).suffix.lower()
            if ext == ".pdf" or doc.mimetype == "application/pdf":
                result = await self._pdf_parser.parse(doc.path)
            elif ext in (".md", ".markdown"):
                result = await self._markdown_parser.parse(doc.path)
            else:
                result = await self._txt_parser.parse(doc.path)

            doc.extractedText = result.text
            doc.previewText = (
                result.text[:300] + ("..." if len(result.text) > 300 else "")
            )
            doc.pageCount = result.page_count
            doc.ocrPagesCount = result.ocr_pages_count
            doc.characterCount = len(result.text)
            doc.status = "parsed"
            self._documents[doc_id] = doc

            chunks = await self._chunking_service.chunk_text(
                doc.id,
                doc.originalName,
                result.text,
                pages=result.pages or None,
            )
            doc.chunkCount = len(chunks)
            doc.status = "chunked"
            self._documents[doc_id] = doc

            doc.status = "embedding"
            self._documents[doc_id] = doc

            chunk_texts = [c.content for c in chunks]
            embeddings = await self._embeddings_service.generate_batch_embeddings(
                chunk_texts
            )

            await self._vector_store_service.upsert_chunks(chunks, embeddings)
            doc.status = "indexed"

            logger.info(
                f'Successfully indexed document "{doc.originalName}": '
                f"{doc.characterCount} chars, {doc.pageCount} pages, {doc.chunkCount} chunks into Qdrant!"
            )
        except Exception as exc:
            logger.error(f"Processing failed for document {doc_id}: {exc}")
            doc.status = "failed"
            doc.error = str(exc) or "Processing failed"

        self._documents[doc_id] = doc
        return doc

    def find_all(self) -> list[DocumentMeta]:
        return sorted(
            self._documents.values(),
            key=lambda d: d.uploadedAt,
            reverse=True,
        )

    def find_one(self, doc_id: str) -> DocumentMeta:
        doc = self._documents.get(doc_id)
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'Document with ID "{doc_id}" not found.',
            )
        return doc

    def get_extracted_text(self, doc_id: str) -> DocumentTextResponse:
        doc = self.find_one(doc_id)
        if not doc.extractedText:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'Document "{doc_id}" has not been parsed yet.',
            )
        return DocumentTextResponse(
            text=doc.extractedText,
            pageCount=doc.pageCount if doc.pageCount is not None else 1,
            originalName=doc.originalName,
        )

    def get_chunks(self, doc_id: str) -> list[DocumentChunk]:
        self.find_one(doc_id)
        return self._chunking_service.get_chunks(doc_id)

    def update_status(self, doc_id: str, new_status: DocumentStatus) -> DocumentMeta:
        doc = self.find_one(doc_id)
        doc.status = new_status
        self._documents[doc_id] = doc
        return doc

    async def remove(self, doc_id: str) -> bool:
        self.find_one(doc_id)
        self._chunking_service.remove_chunks(doc_id)
        task = asyncio.create_task(
            self._vector_store_service.delete_document_points(doc_id)
        )
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)
        return self._documents.pop(doc_id, None) is not None
