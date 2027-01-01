"""Prepares PDF files for a model that reads text and pictures, but not PDFs."""

from __future__ import annotations

import base64
import io

import pypdfium2
from PIL import Image

MOST_IMAGES = 2  # Cerebras allows two for each request on a trial account
MOST_PAGES = 6
WIDTH = 1100  # pixels, enough for small print on a receipt
ENOUGH_TEXT = 40


def read_pdfs(files: list[bytes]) -> tuple[str, list[str]]:
    """Text where a page has it, and pictures of the pages that are scans.

    Bangla pages are always sent as pictures, because the text inside a PDF
    often has its Bangla letters in the wrong order.
    """
    texts: list[str] = []
    scans: list[Image.Image] = []
    for number, content in enumerate(files, start=1):
        try:
            pdf = pypdfium2.PdfDocument(content)
        except pypdfium2.PdfiumError:
            texts.append(f"[File {number} could not be opened]")
            continue
        for index in range(min(len(pdf), MOST_PAGES)):
            page = pdf[index]
            text = page.get_textpage().get_text_range().strip()
            if len(text) >= ENOUGH_TEXT and not _has_bangla(text):
                texts.append(f"<file number='{number}' page='{index + 1}'>\n{text}\n</file>")
            else:
                scans.append(page.render(scale=WIDTH / page.get_width()).to_pil().convert("RGB"))
        pdf.close()
    return "\n".join(texts), [_data_url(image) for image in _fit(scans)]


def _has_bangla(text: str) -> bool:
    return any("\u0980" <= letter <= "\u09ff" for letter in text)


def _fit(pages: list[Image.Image]) -> list[Image.Image]:
    """Put pages under each other when there are more than we may send."""
    if len(pages) <= MOST_IMAGES:
        return pages
    size = -(-len(pages) // MOST_IMAGES)
    return [_stack(pages[start:start + size]) for start in range(0, len(pages), size)]


def _stack(pages: list[Image.Image]) -> Image.Image:
    sheet = Image.new("RGB", (max(p.width for p in pages), sum(p.height for p in pages)), "white")
    top = 0
    for page in pages:
        sheet.paste(page, (0, top))
        top += page.height
    return sheet


def _data_url(image: Image.Image) -> str:
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
