import pytest

from app.routes import auth as auth_routes

DETAILS = {"roll_number": "CS2023042", "course": "MBA Tech", "batch": "2023-2028", "phone": "9999999999"}


@pytest.fixture
def google(monkeypatch):
    """Make 'Google' accept tokens of the form 'tok:<email>'."""

    async def fake_verify(credential: str) -> dict:
        email = credential.split(":", 1)[1]
        return {"sub": f"sub-{email}", "email": email, "name": "New Student", "picture": None}

    monkeypatch.setattr(auth_routes, "verify_google_credential", fake_verify)


PCELL_DETAILS = {
    "full_name": "PCELL Coordinator",
    "enrollment_number": "DE210099",
    "course": "MBA Tech",
    "branch": "CS",
    "year_semester": "4th Year / 7th Sem",
    "phone": "9876543210",
}


def google_login(client, email, details=None, requested_role=None, pcell_details=None):
    payload = {"credential": f"tok:{email}", "details": details}
    if requested_role is not None:
        payload["requested_role"] = requested_role
    if pcell_details is not None:
        payload["pcell_details"] = pcell_details
    return client.post("/api/auth/google", json=payload)


def test_first_login_needs_details_then_creates_pending_request(client, google):
    r = google_login(client, "fresh@gmail.com")
    assert r.json()["status"] == "DETAILS_REQUIRED"  # nothing created yet

    r = google_login(client, "fresh@gmail.com", DETAILS)
    assert r.json()["status"] == "PENDING" and r.json()["access_token"] is None

    # Still pending on the next attempt, no token.
    assert google_login(client, "fresh@gmail.com").json()["status"] == "PENDING"


def test_pcell_approves_then_student_gets_in(client, google, pcell):
    google_login(client, "approve@gmail.com", DETAILS)
    pending = client.get("/api/admin/student-requests", headers=pcell).json()["items"]
    req = next(p for p in pending if p["email"] == "approve@gmail.com")
    assert req["roll_number"] == "CS2023042"

    assert client.post(f"/api/admin/student-requests/{req['id']}/approve", headers=pcell).status_code == 200

    r = google_login(client, "approve@gmail.com").json()
    assert r["status"] == "OK" and r["role"] == "STUDENT"
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {r['access_token']}"})
    assert me.json()["email"] == "approve@gmail.com"


def test_rejected_student_is_blocked(client, google, pcell):
    google_login(client, "reject@gmail.com", DETAILS)
    req = next(p for p in client.get("/api/admin/student-requests", headers=pcell).json()["items"] if p["email"] == "reject@gmail.com")
    client.post(f"/api/admin/student-requests/{req['id']}/reject", headers=pcell, json={"note": "1st year"})
    assert google_login(client, "reject@gmail.com").status_code == 403


def test_students_cannot_review_requests(client, student):
    assert client.get("/api/admin/student-requests", headers=student).status_code == 403


def test_google_only_account_cannot_use_password_login(client, google):
    google_login(client, "nopass@gmail.com", DETAILS)
    r = client.post("/api/auth/login", json={"email": "nopass@gmail.com", "password": "whatever123"})
    assert r.status_code == 401


def test_register_endpoint_is_gone(client):
    assert client.post("/api/auth/register", json={}).status_code in (404, 405)


def test_pcell_google_login_pending_then_tpo_approves(client, google, tpo):
    # First PCELL Google sign-in requires registration details.
    r0 = google_login(client, "pcell.new@gmail.com", requested_role="PCELL_MEMBER")
    assert r0.status_code == 200
    assert r0.json()["status"] == "DETAILS_REQUIRED"
    assert r0.json()["role"] == "PCELL_MEMBER"

    # Submitting valid details creates PENDING account and ApprovalRequest.
    r1 = google_login(client, "pcell.new@gmail.com", requested_role="PCELL_MEMBER", pcell_details=PCELL_DETAILS)
    assert r1.status_code == 200
    assert r1.json()["status"] == "PENDING"
    assert r1.json()["role"] == "PCELL_MEMBER"
    assert r1.json()["access_token"] is None

    # Repeated sign-in while pending does not create duplicate users or approval requests.
    r2 = google_login(client, "pcell.new@gmail.com", requested_role="PCELL_MEMBER")
    assert r2.status_code == 200
    assert r2.json()["status"] == "PENDING"

    members = client.get("/api/tpo/pcell-members", headers=tpo).json()["items"]
    matches = [m for m in members if m["email"] == "pcell.new@gmail.com"]
    assert len(matches) == 1
    assert matches[0]["status"] == "PENDING"
    assert matches[0]["enrollment_number"] == "DE210099"
    assert matches[0]["course"] == "MBA Tech"
    assert matches[0]["branch"] == "CS"
    assert matches[0]["year_semester"] == "4th Year / 7th Sem"
    assert matches[0]["phone"] == "9876543210"

    assert client.post(f"/api/tpo/pcell-members/{matches[0]['id']}/approve", headers=tpo).status_code == 200

    r3 = google_login(client, "pcell.new@gmail.com", requested_role="PCELL_MEMBER").json()
    assert r3["status"] == "OK" and r3["role"] == "PCELL_MEMBER"
    auth_hdr = {"Authorization": f"Bearer {r3['access_token']}"}
    assert client.get("/api/admin/student-requests", headers=auth_hdr).status_code == 200
    prof = client.get("/api/profile", headers=auth_hdr).json()
    assert prof["enrollment_number"] == "DE210099"
    assert prof["branch"] == "CS"


def test_pcell_google_login_validates_required_details(client, google):
    bad = {**PCELL_DETAILS, "enrollment_number": "   ", "phone": "123"}
    r = google_login(client, "pcell.bad@gmail.com", requested_role="PCELL_MEMBER", pcell_details=bad)
    assert r.status_code == 422


def test_pcell_google_login_rejected_by_tpo(client, google, tpo):
    google_login(client, "pcell.rej@gmail.com", requested_role="PCELL_MEMBER", pcell_details=PCELL_DETAILS)
    members = client.get("/api/tpo/pcell-members", headers=tpo).json()["items"]
    member = next(m for m in members if m["email"] == "pcell.rej@gmail.com")
    assert client.post(f"/api/tpo/pcell-members/{member['id']}/reject", headers=tpo).status_code == 200

    r = google_login(client, "pcell.rej@gmail.com", requested_role="PCELL_MEMBER")
    assert r.status_code == 403


def test_student_cannot_escalate_to_pcell_or_tpo(client, google, pcell):
    google_login(client, "stu.esc@gmail.com", DETAILS, requested_role="STUDENT")
    req = next(p for p in client.get("/api/admin/student-requests", headers=pcell).json()["items"] if p["email"] == "stu.esc@gmail.com")
    client.post(f"/api/admin/student-requests/{req['id']}/approve", headers=pcell)

    # Approved student cannot sign in as PCELL_MEMBER or self-assign TPO.
    assert google_login(client, "stu.esc@gmail.com", requested_role="PCELL_MEMBER").status_code == 403
    assert google_login(client, "stu.esc@gmail.com", requested_role="TPO").status_code == 422
