from tests.conftest import PASSWORD, _login


def test_tpo_creates_pcell_member_who_can_log_in(client):
    tpo = _login(client, "tpo@test.dev")
    r = client.post(
        "/api/tpo/pcell-members",
        headers=tpo,
        json={"full_name": "New Member", "email": "New.Member@Test.dev", "password": "Strong@1234"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["email"] == "new.member@test.dev" and r.json()["status"] == "ACTIVE"

    login = client.post("/api/auth/login", json={"email": "new.member@test.dev", "password": "Strong@1234"})
    assert login.status_code == 200 and login.json()["role"] == "PCELL_MEMBER"

    listed = client.get("/api/tpo/pcell-members", headers=tpo).json()["items"]
    assert any(m["email"] == "new.member@test.dev" for m in listed)


def test_duplicate_email_is_rejected(client):
    tpo = _login(client, "tpo@test.dev")
    r = client.post(
        "/api/tpo/pcell-members", headers=tpo, json={"full_name": "Dup", "email": "student@test.dev", "password": PASSWORD}
    )
    assert r.status_code == 409


def test_short_password_is_rejected(client):
    tpo = _login(client, "tpo@test.dev")
    r = client.post("/api/tpo/pcell-members", headers=tpo, json={"full_name": "X", "email": "x@test.dev", "password": "short"})
    assert r.status_code == 422


def test_only_tpo_can_create(client, pcell, student):
    body = {"full_name": "Nope", "email": "nope@test.dev", "password": "Strong@1234"}
    assert client.post("/api/tpo/pcell-members", headers=pcell, json=body).status_code == 403
    assert client.post("/api/tpo/pcell-members", headers=student, json=body).status_code == 403
    assert client.post("/api/tpo/pcell-members", json=body).status_code == 401
