"""Resume file parsing (PDF, DOCX, TXT) and light metadata inference."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from pypdf import PdfReader

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
YEARS_RE = re.compile(
    r"(\d{1,2})\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:professional\s+)?experience",
    re.IGNORECASE,
)
ALT_YEARS_RE = re.compile(
    r"experience\s*(?:of|:)?\s*(\d{1,2})\+?\s*(?:years?|yrs?)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class ParsedResume:
    text: str
    warnings: list[str] = field(default_factory=list)
    years_experience: int | None = None
    seniority: str | None = None


class ResumeParser:
    """Convert an uploaded file to plain text without executing its content."""

    def parse(self, filename: str, content: bytes) -> ParsedResume:
        suffix = Path(filename or "").suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file type: {suffix or 'unknown'}")

        warnings: list[str] = []
        try:
            if suffix == ".pdf":
                text = self._read_pdf(content, warnings)
            elif suffix == ".docx":
                text = self._read_docx(content, warnings)
            else:
                text = content.decode("utf-8", errors="replace")
                if "\ufffd" in text:
                    warnings.append("Some characters could not be decoded as UTF-8.")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Could not read the {suffix} file: {exc}") from exc

        text = text.replace("\x00", " ").strip()
        if not text:
            raise ValueError("No readable text could be extracted from the file.")

        years = infer_years_experience(text)
        return ParsedResume(
            text=text,
            warnings=warnings,
            years_experience=years,
            seniority=infer_seniority(text, years),
        )

    def _read_pdf(self, content: bytes, warnings: list[str]) -> str:
        reader = PdfReader(io.BytesIO(content))
        pages: list[str] = []
        for index, page in enumerate(reader.pages):
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                warnings.append(f"Could not extract text from PDF page {index + 1}.")
        if reader.is_encrypted:
            warnings.append("The PDF is encrypted; extraction may be incomplete.")
        return "\n".join(pages)

    def _read_docx(self, content: bytes, warnings: list[str]) -> str:
        document = Document(io.BytesIO(content))
        parts = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                parts.extend(cell.text for cell in row.cells)
        if not any(part.strip() for part in parts):
            warnings.append("The DOCX file contains no paragraph or table text.")
        return "\n".join(parts)


def infer_years_experience(text: str) -> int | None:
    values: list[int] = []
    for pattern in (YEARS_RE, ALT_YEARS_RE):
        values.extend(int(value) for value in pattern.findall(text))
    plausible = [value for value in values if 0 <= value <= 60]
    return max(plausible) if plausible else None


def infer_seniority(text: str, years: int | None) -> str | None:
    lowered = text.lower()
    for level in ("senior", "lead", "principal", "staff", "mid", "junior", "intern"):
        if re.search(rf"\b{level}\b", lowered):
            return {
                "lead": "senior",
                "principal": "senior",
                "staff": "senior",
                "intern": "junior",
            }.get(level, level)
    if years is None:
        return None
    if years >= 6:
        return "senior"
    if years >= 2:
        return "mid"
    return "junior"
