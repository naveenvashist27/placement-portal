import fitz  # PyMuPDF
import pytest


def make_pdf(text: str | None = None, *, blank: bool = False, pages: int = 1) -> bytes:
    doc = fitz.open()
    for _ in range(pages):
        page = doc.new_page()
        if not blank and text:
            page.insert_text((72, 72), text)
    return doc.tobytes()


def tiny_pdf() -> bytes:
    return make_pdf(
        "Aarav Sharma\n"
        "Email: aarav.sharma@iips.edu.in | Phone: +91 9876543210\n"
        "Education: Integrated M.Tech IT, IIPS DAVV Indore, CGPA 8.6\n"
        "Technical Skills: Python, FastAPI, SQL, React, PostgreSQL\n"
        "Projects: Placement Intelligence Portal - built REST APIs and dashboard."
    )


@pytest.fixture(scope="module")
def resume_id(client, student):
    r = client.post("/api/resumes/upload", headers=student, files={"file": ("cv.pdf", tiny_pdf(), "application/pdf")})
    assert r.status_code == 200, r.text
    return r.json()["resume_id"]


def test_uploads_are_not_publicly_served(client, resume_id):
    assert client.get("/static/resumes/anything.pdf").status_code == 404


def test_resume_api_does_not_leak_server_paths(client, student, resume_id):
    assert "file_path" not in client.get("/api/resumes/me", headers=student).json()


def test_owner_and_staff_can_open_but_other_students_cannot(client, student, student2, pcell, resume_id):
    for headers in (student, pcell):
        r = client.get(f"/api/resumes/{resume_id}/file", headers=headers)
        assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert client.get(f"/api/resumes/{resume_id}/file", headers=student2).status_code == 404


def test_file_needs_login(client, resume_id):
    assert client.get(f"/api/resumes/{resume_id}/file").status_code == 401


def test_pcell_can_open_a_student_resume_by_student_id_and_students_cannot(client, student, student2, pcell, resume_id):
    sid = next(s["id"] for s in client.get("/api/students", headers=pcell, params={"q": "student@test.dev"}).json()["items"])
    r = client.get(f"/api/resumes/by-student/{sid}/file", headers=pcell)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert client.get(f"/api/resumes/by-student/{sid}/file", headers=student2).status_code == 403


def test_students_list_and_experience_submitter_flag_resume(client, student, pcell, company, resume_id):
    listing = client.get("/api/students", headers=pcell, params={"q": "student@test.dev"}).json()["items"]
    assert listing[0]["has_resume"] is True
    assert next(s for s in client.get("/api/students", headers=pcell, params={"q": "student2@test.dev"}).json()["items"])["has_resume"] is False

    client.post(
        "/api/experiences",
        headers=student,
        json={"company_id": company["id"], "company_year_id": company["year_id"], "overall_experience": "A long enough experience text."},
    )
    items = client.get("/api/experiences", headers=pcell).json()["items"]
    assert any(i["submitter"]["has_resume"] for i in items if i["submitter"]["email"] == "student@test.dev")


def test_valid_experienced_and_fresher_resumes_accepted(client, student2):
    fresher = make_pdf(
        "Priya Verma | priya@college.edu | 9826012345\n"
        "Education: MCA, IIPS DAVV, 2026\n"
        "Skills: Java, Python, SQL, React\n"
        "Projects: Library Management System using FastAPI and PostgreSQL."
    )
    r1 = client.post("/api/resumes/upload", headers=student2, files={"file": ("fresher.pdf", fresher, "application/pdf")})
    assert r1.status_code == 200, r1.text

    experienced = make_pdf(
        "Rohan Joshi | rohan@example.com | github.com/rohan\n"
        "Education: B.Tech CSE, CGPA 8.4\n"
        "Skills: Python, Docker, FastAPI, SQL\n"
        "Work Experience: Software Engineer Intern at TechCorp (May 2025 - Aug 2025)."
    )
    r2 = client.post("/api/resumes/upload", headers=student2, files={"file": ("exp.pdf", experienced, "application/pdf")})
    assert r2.status_code == 200, r2.text

    two_page = make_pdf(
        "Rohan Joshi | rohan@example.com | github.com/rohan\n"
        "Education: B.Tech CSE, CGPA 8.4\n"
        "Skills: Python, Docker, FastAPI, SQL\n"
        "Projects: Placement Portal",
        pages=2,
    )
    r3 = client.post("/api/resumes/upload", headers=student2, files={"file": ("two_page.pdf", two_page, "application/pdf")})
    assert r3.status_code == 200, r3.text


@pytest.mark.parametrize(
    "label,payload,ctype",
    [
        (
            "certificate",
            make_pdf(
                "Certificate of Completion\n"
                "This is to certify that Aarav Sharma has successfully completed the 6-week workshop on Web Development."
            ),
            "application/pdf",
        ),
        (
            "marksheet",
            make_pdf(
                "Devi Ahilya Vishwavidyalaya\nStatement of Marks - Semester VI\n"
                "Subject CS-601 Marks Obtained: 82 Maximum Marks: 100 SGPA: 8.5"
            ),
            "application/pdf",
        ),
        ("blank", make_pdf(blank=True), "application/pdf"),
        (
            "unrelated_invoice",
            make_pdf("Tax Invoice #INV-2026-09\nBill To: ABC Traders\nSubtotal: 4500\nAmount Due: 5310"),
            "application/pdf",
        ),
        (
            "unrelated_book",
            make_pdf("Chapter 1: Introduction to Operating Systems\nTable of Contents\nISBN 978-0-123456-47-2\nAll rights reserved."),
            "application/pdf",
        ),
        ("empty_file", b"", "application/pdf"),
        (
            "too_many_pages",
            make_pdf(
                "Aarav Sharma | aarav@iips.edu.in | 9876543210\n"
                "Education: M.Tech IT, CGPA 8.5\n"
                "Skills: Python, FastAPI, SQL, React\n"
                "Projects: Placement Portal",
                pages=3,
            ),
            "application/pdf",
        ),
        ("corrupted", b"%PDF-1.4 corrupted-binary-data-not-valid", "application/pdf"),
        ("non_pdf_bytes", b"Not a PDF document at all", "application/pdf"),
        ("wrong_mime", b"plain text", "text/plain"),
    ],
)
def test_non_resume_and_invalid_files_rejected(client, student2, label, payload, ctype):
    r = client.post(
        "/api/resumes/upload",
        headers=student2,
        files={"file": (f"{label}.pdf", payload, ctype)},
    )
    assert r.status_code == 400, f"{label} unexpectedly succeeded: {r.text}"
