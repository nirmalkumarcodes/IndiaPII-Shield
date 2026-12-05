from __future__ import annotations

import io

import pytesseract  # type: ignore[import-untyped]
from PIL import Image

DEFAULT_OCR_LANGS = "eng+hin+tam"


def ocr_image_bytes(data: bytes, *, lang: str = DEFAULT_OCR_LANGS) -> str:
    """Run Tesseract OCR on image bytes with English, Hindi, and Tamil language packs."""
    image = Image.open(io.BytesIO(data))
    text = pytesseract.image_to_string(image, lang=lang)
    return str(text)
