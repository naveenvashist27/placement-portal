import asyncio
from pathlib import Path

import pytest

from app.utils.storage import StorageService, safe_filename


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("resume.pdf", "resume.pdf"),
        ("../../etc/passwd", "passwd"),
        ("..\\..\\windows\\system32\\evil.pdf", "evil.pdf"),
        ("/abs/path/cv.pdf", "cv.pdf"),
        ("my cv (final).pdf", "my_cv_final.pdf"),
        ("..", "file"),
        ("", "file"),
        ("\x00bad\nname.pdf", "bad_name.pdf"),
        ("\u0930\u093e\u092e.pdf", "file.pdf"),
        (".hidden", "hidden"),
    ],
)
def test_safe_filename(raw, expected):
    assert safe_filename(raw) == expected


def test_safe_filename_caps_length_and_keeps_extension():
    name = safe_filename("a" * 500 + ".pdf")
    assert len(name) <= 100 and name.endswith(".pdf")


def test_local_upload_stays_inside_storage_folder(tmp_path, monkeypatch):
    service = StorageService()
    monkeypatch.setattr(service.settings, "local_storage_path", str(tmp_path))
    monkeypatch.setattr(service.settings, "supabase_url", None)
    stored = asyncio.run(service.upload("resumes", "../../../escape.pdf", b"%PDF-1.4", "application/pdf"))
    path = Path(stored).resolve()
    assert tmp_path.resolve() / "resumes" == path.parent
    assert path.name.endswith("_escape.pdf")
    assert path.read_bytes() == b"%PDF-1.4"
