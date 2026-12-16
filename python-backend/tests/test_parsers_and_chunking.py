import hashlib
from pathlib import Path

import pymupdf
import pytest

from app.parsers.markdown_parser import MarkdownParser
from app.parsers.pdf_parser import PdfParser
from app.parsers.txt_parser import TxtParser
from app.services.chunking_service import (
    ChunkingService,
    generate_deterministic_chunk_id,
)


@pytest.mark.asyncio
async def test_pdf_parser_extracts_pages_and_text(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample_contract.pdf"
    doc = pymupdf.open()
    page1 = doc.new_page()
    page1.insert_text((72, 72), "Clause 1: Force Majeure applies to unforeseen events.")
    page2 = doc.new_page()
    page2.insert_text((72, 72), "Clause 2: Governing Law shall be Delaware.")
    doc.save(str(pdf_path))
    doc.close()

    parser = PdfParser()
    result = await parser.parse(str(pdf_path))

    assert result.page_count == 2
    assert "Force Majeure" in result.text
    assert "Delaware" in result.text


@pytest.mark.asyncio
async def test_markdown_parser_strips_syntax(tmp_path: Path) -> None:
    md_path = tmp_path / "terms.md"
    md_path.write_text(
        "# Section 1\n**Binding** *Agreement* under [Statute](https://example.com).",
        encoding="utf-8",
    )

    parser = MarkdownParser()
    result = await parser.parse(str(md_path))

    assert result.page_count == 1
    assert result.text == "Section 1\nBinding Agreement under Statute."


@pytest.mark.asyncio
async def test_txt_parser_trims_text(tmp_path: Path) -> None:
    txt_path = tmp_path / "statute.txt"
    txt_path.write_text("   Section 42: Duty of Care.   \n", encoding="utf-8")

    parser = TxtParser()
    result = await parser.parse(str(txt_path))

    assert result.page_count == 1
    assert result.text == "Section 42: Duty of Care."


@pytest.mark.asyncio
async def test_chunking_service_splits_and_uses_deterministic_uuid() -> None:
    service = ChunkingService()
    long_text = "\n\n".join(
        [f"Paragraph {i}: " + ("legal provision " * 15) for i in range(10)]
    )

    chunks = await service.chunk_text("doc-123", "contract.pdf", long_text)

    assert len(chunks) > 1
    assert chunks[0].chunkIndex == 0
    assert chunks[0].metadata.totalChunks == len(chunks)
    assert chunks[0].metadata.originalName == "contract.pdf"

    expected_md5 = hashlib.md5(b"contract.pdf::chunk_0").hexdigest()
    expected_uuid = (
        f"{expected_md5[0:8]}-{expected_md5[8:12]}-{expected_md5[12:16]}-"
        f"{expected_md5[16:20]}-{expected_md5[20:32]}"
    )
    assert chunks[0].id == expected_uuid
    assert generate_deterministic_chunk_id("contract.pdf", 0) == expected_uuid
    assert len(service.get_chunks("doc-123")) == len(chunks)
    assert service.remove_chunks("doc-123") is True
    assert service.get_chunks("doc-123") == []
