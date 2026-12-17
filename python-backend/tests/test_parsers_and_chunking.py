import hashlib
import shutil
from pathlib import Path

import pymupdf
import pytest

from app.parsers.markdown_parser import MarkdownParser
from app.parsers.pdf_parser import ParsedPage, PdfParser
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
    assert len(result.pages) == 2
    assert result.pages[0].page_number == 1
    assert "Force Majeure" in result.pages[0].text
    assert result.pages[1].page_number == 2
    assert "Delaware" in result.pages[1].text
    assert "Force Majeure" in result.text
    assert "Delaware" in result.text


@pytest.mark.asyncio
@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract binary not installed")
async def test_pdf_parser_ocr_fallback_for_scanned_image_pdf(tmp_path: Path) -> None:
    # Render text to a raster PNG first so the target PDF has zero selectable text
    src_doc = pymupdf.open()
    src_page = src_doc.new_page()
    src_page.insert_text((72, 100), "Section 14: Arbitration Clause governs disputes.")
    png_bytes = src_page.get_pixmap(dpi=200).tobytes("png")
    src_doc.close()

    scanned_pdf = tmp_path / "scanned_contract.pdf"
    img_doc = pymupdf.open()
    img_page = img_doc.new_page()
    img_page.insert_image(img_page.rect, stream=png_bytes)
    img_doc.save(str(scanned_pdf))
    img_doc.close()

    parser = PdfParser()
    result = await parser.parse(str(scanned_pdf))

    assert result.page_count == 1
    assert result.ocr_pages_count == 1
    assert result.pages[0].used_ocr is True
    assert "Arbitration" in result.text


@pytest.mark.asyncio
async def test_chunking_service_preserves_page_numbers_and_section_headings() -> None:
    service = ChunkingService()
    pages = [
        ParsedPage(
            page_number=1,
            text="Clause 1: Confidentiality\nRecipient shall protect all confidential records.",
        ),
        ParsedPage(
            page_number=2,
            text="Such obligations survive termination for three years.\n\nSection 2: Governing Law\nGoverned by Indian Contract Act.",
        ),
    ]

    chunks = await service.chunk_text(
        "doc-legal",
        "nda.pdf",
        "\n\n".join(p.text for p in pages),
        pages=pages,
    )

    assert len(chunks) >= 2
    assert chunks[0].metadata.pageNumber == 1
    assert chunks[0].metadata.sectionHeading == "Clause 1: Confidentiality"
    page_two_chunks = [c for c in chunks if c.metadata.pageNumber == 2]
    assert len(page_two_chunks) >= 1
    assert page_two_chunks[-1].metadata.sectionHeading == "Section 2: Governing Law"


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
