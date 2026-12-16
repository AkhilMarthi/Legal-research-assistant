import os
import random
import time
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.api.dependencies import ServiceContainer, get_container
from app.schemas.documents import (
    DeleteDocumentResponse,
    DocumentChunk,
    DocumentMeta,
    DocumentTextResponse,
)

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_MIMETYPES = {
    "application/pdf",
    "text/plain",
    "text/markdown",
    "text/x-markdown",
}
ALLOWED_EXTS = {".pdf", ".txt", ".md", ".markdown"}


@router.post("/upload", response_model=DocumentMeta, response_model_exclude_none=True)
async def upload_file(
    file: UploadFile | None = File(default=None),
    container: ServiceContainer = Depends(get_container),
) -> DocumentMeta:
    if file is None or not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='File is required. Please attach a file under the "file" field.',
        )

    ext = Path(file.filename).suffix.lower()
    content_type = file.content_type or ""

    if content_type not in ALLOWED_MIMETYPES and ext not in ALLOWED_EXTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Invalid file type. Only PDF, TXT, and Markdown files are supported. "
                f"Received: {content_type} ({ext})"
            ),
        )

    settings = container.settings
    os.makedirs(settings.upload_dir, exist_ok=True)
    unique_suffix = f"{int(time.time() * 1000)}-{random.randint(0, 1_000_000_000)}"
    disk_filename = f"file-{unique_suffix}{ext}"
    file_path = os.path.join(settings.upload_dir, disk_filename)

    total_size = 0
    max_bytes = settings.max_file_size_bytes

    try:
        with open(file_path, "wb") as dest:
            while chunk := await file.read(1024 * 1024):
                total_size += len(chunk)
                if total_size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"File size exceeds {settings.max_file_size_mb}MB limit.",
                    )
                dest.write(chunk)
    except HTTPException:
        if os.path.exists(file_path):
            os.unlink(file_path)
        raise
    finally:
        await file.close()

    return container.documents_service.create(
        filename=disk_filename,
        original_name=file.filename,
        mimetype=content_type or "application/octet-stream",
        size=total_size,
        path=file_path,
    )


@router.get("", response_model=list[DocumentMeta], response_model_exclude_none=True)
async def find_all(
    container: ServiceContainer = Depends(get_container),
) -> list[DocumentMeta]:
    return container.documents_service.find_all()


@router.get("/{doc_id}", response_model=DocumentMeta, response_model_exclude_none=True)
async def find_one(
    doc_id: str,
    container: ServiceContainer = Depends(get_container),
) -> DocumentMeta:
    return container.documents_service.find_one(doc_id)


@router.get("/{doc_id}/text", response_model=DocumentTextResponse)
async def get_extracted_text(
    doc_id: str,
    container: ServiceContainer = Depends(get_container),
) -> DocumentTextResponse:
    return container.documents_service.get_extracted_text(doc_id)


@router.get("/{doc_id}/chunks", response_model=list[DocumentChunk])
async def get_chunks(
    doc_id: str,
    container: ServiceContainer = Depends(get_container),
) -> list[DocumentChunk]:
    return container.documents_service.get_chunks(doc_id)


@router.post(
    "/{doc_id}/parse",
    response_model=DocumentMeta,
    response_model_exclude_none=True,
)
async def parse_document(
    doc_id: str,
    container: ServiceContainer = Depends(get_container),
) -> DocumentMeta:
    return await container.documents_service.parse_and_chunk_document(doc_id)


@router.delete("/{doc_id}", response_model=DeleteDocumentResponse)
async def remove_document(
    doc_id: str,
    container: ServiceContainer = Depends(get_container),
) -> DeleteDocumentResponse:
    success = await container.documents_service.remove(doc_id)
    return DeleteDocumentResponse(success=success)
