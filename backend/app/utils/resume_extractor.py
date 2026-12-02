import re

import fitz

from app.utils.skill_dictionary import CANONICAL_SKILLS, canonicalize_skill

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3,5}\)?[\s-]?)?\d{6,10}")

NON_RESUME_PHRASES = (
    "this is to certify that",
    "certificate of participation",
    "certificate of completion",
    "certificate of achievement",
    "certificate of appreciation",
    "statement of marks",
    "marks statement",
    "marksheet",
    "grade card",
    "marks obtained",
    "maximum marks",
    "tax invoice",
    "invoice number",
    "invoice no",
    "amount due",
    "payment receipt",
    "table of contents",
    "all rights reserved",
)

EDUCATION_MARKERS = (
    "education",
    "academic",
    "university",
    "institute",
    "college",
    "b.tech",
    "m.tech",
    "mca",
    "bca",
    "b.sc",
    "m.sc",
    "bachelor",
    "master",
    "degree",
    "cgpa",
    "sgpa",
    "graduation",
)

SKILL_MARKERS = (
    "skills",
    "technical skills",
    "technologies",
    "programming languages",
    "tech stack",
    "tools",
    "competencies",
)

EXPERIENCE_PROJECT_MARKERS = (
    "experience",
    "internship",
    "internships",
    "projects",
    "project",
    "employment",
    "work history",
    "responsibilities",
)


MAX_RESUME_PAGES = 2


def extract_text_from_pdf_bytes(data: bytes) -> str:
    doc = fitz.open(stream=data, filetype="pdf")
    try:
        parts = [page.get_text() for page in doc]
    finally:
        doc.close()
    return "\n".join(parts)


def extract_skills_from_text(text: str) -> list[str]:
    lowered = text.lower()
    found: set[str] = set()
    for skill in CANONICAL_SKILLS:
        if skill in lowered:
            canon = canonicalize_skill(skill)
            if canon:
                found.add(canon)
    # token-ish scan for aliases
    for token in lowered.replace("/", " ").replace(",", " ").split():
        canon = canonicalize_skill(token)
        if canon:
            found.add(canon)
    return sorted(found)


def _resume_category_count(text: str) -> int:
    lowered = text.lower()
    categories = 0

    has_contact = bool(EMAIL_RE.search(text) or PHONE_RE.search(text) or "linkedin.com" in lowered or "github.com" in lowered)
    if has_contact:
        categories += 1

    if any(m in lowered for m in EDUCATION_MARKERS):
        categories += 1

    if any(m in lowered for m in SKILL_MARKERS) or len(extract_skills_from_text(text)) >= 2:
        categories += 1

    if any(m in lowered for m in EXPERIENCE_PROJECT_MARKERS):
        categories += 1

    return categories


def validate_and_extract_resume_text(data: bytes) -> str:
    """Validate PDF bytes, max 2 pages, extract text via PyMuPDF, and verify it is a genuine resume."""
    if not data:
        raise ValueError("Uploaded file is empty. Please upload a valid resume PDF.")
    if not data.lstrip().startswith(b"%PDF-"):
        raise ValueError("Please upload a valid PDF file.")

    try:
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            page_count = doc.page_count
            if page_count == 0:
                raise ValueError("The uploaded PDF is empty.")
            if page_count > MAX_RESUME_PAGES:
                raise ValueError(f"Resume PDF must be at most {MAX_RESUME_PAGES} pages.")
            text = "\n".join(page.get_text() for page in doc)
        finally:
            doc.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("The uploaded file is corrupted or not a readable PDF.") from exc

    stripped = text.strip()
    words = stripped.split()
    if len(stripped) < 40 or len(words) < 5:
        raise ValueError(
            "The uploaded PDF has no readable text (blank or image-only PDF). Please upload a text-based resume PDF."
        )

    lowered = stripped.lower()
    categories = _resume_category_count(stripped)

    # Reject certificates, marksheets, invoices, and books unless strong multi-section resume structure is present.
    if any(phrase in lowered for phrase in NON_RESUME_PHRASES) and categories < 3:
        raise ValueError("Please upload a valid resume PDF, not another document.")

    if len(words) < 15 or categories < 3:
        raise ValueError("Please upload a valid resume PDF, not another document.")

    return text
