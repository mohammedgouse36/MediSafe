import re
from calendar import monthrange
from datetime import date


DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b"), "dmy"),
    (re.compile(r"\b(\d{1,2})[-/.](\d{4})\b"), "my"),
    (re.compile(r"\b(\d{1,2})[-/.](\d{2})\b"), "my2"),
]


def extract_text_from_image(image_file):
    """Return OCR text. pytesseract and the Tesseract binary are optional."""
    try:
        from PIL import Image
        import pytesseract
    except ImportError as exc:
        raise RuntimeError(
            "OCR packages are not installed. Install Pillow and pytesseract; "
            "also install the Tesseract OCR application."
        ) from exc
    image = Image.open(image_file)
    image.verify()
    image_file.seek(0)
    image = Image.open(image_file).convert("RGB")
    return pytesseract.image_to_string(image)


def parse_expiry_date(text):
    """Best-effort expiry parsing; returns a date or None. MM/YY means month end."""
    for pattern, kind in DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        try:
            values = [int(v) for v in match.groups()]
            if kind == "ymd":
                year, month, day = values
            elif kind == "dmy":
                day, month, year = values
            else:
                month, year = values
                if kind == "my2":
                    year += 2000 if year < 70 else 1900
                day = monthrange(year, month)[1]
            return date(year, month, day)
        except (ValueError, OverflowError):
            continue
    return None


def suggest_medicine_name(text):
    lines = [re.sub(r"\s+", " ", line).strip(" :-|") for line in text.splitlines()]
    ignored = ("batch", "lot", "mfg", "manufact", "exp", "expiry", "mrp", "tablet", "capsule")
    for line in lines:
        if len(line) >= 3 and not any(word in line.lower() for word in ignored):
            return line[:100]
    return ""
