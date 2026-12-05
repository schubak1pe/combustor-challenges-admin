from tests.conftest import auth, login, register_player


def test_login_success_and_failure(client):
    assert client.post("/api/v1/auth/login", json={"username": "owner", "password": "nope"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"username": "ghost", "password": "owner-password"}).status_code == 401
    token = login(client)
    me = client.get("/api/v1/auth/me", headers=auth(token))
    assert me.status_code == 200
    assert me.json()["role"] == "owner"


def test_admin_endpoint_requires_auth(client):
    assert client.get("/api/v1/admin/dashboard").status_code == 401


def test_player_token_cannot_reach_admin_api(client):
    player = register_player(client)
    response = client.get("/api/v1/admin/dashboard", headers=auth(player))
    assert response.status_code == 403


def test_reviewer_permissions(client):
    owner = login(client)
    created = client.post(
        "/api/v1/admin/admins",
        headers=auth(owner),
        json={
            "username": "rev1",
            "password": "reviewer-password",
            "display_name": "Reviewer",
            "role": "reviewer",
        },
    )
    assert created.status_code == 201, created.text

    reviewer = login(client, "rev1", "reviewer-password")
    assert client.get("/api/v1/admin/dashboard", headers=auth(reviewer)).status_code == 200
    forbidden = client.post(
        "/api/v1/admin/challenges",
        headers=auth(reviewer),
        json={"title": "should fail", "rules": {}},
    )
    assert forbidden.status_code == 403
    assert client.get("/api/v1/admin/admins", headers=auth(reviewer)).status_code == 403


def test_token_revoked_after_role_change(client):
    owner = login(client)
    created = client.post(
        "/api/v1/admin/admins",
        headers=auth(owner),
        json={"username": "viewer1", "password": "viewer-password", "role": "viewer"},
    ).json()
    viewer = login(client, "viewer1", "viewer-password")
    assert client.get("/api/v1/auth/me", headers=auth(viewer)).status_code == 200
    patched = client.patch(
        f"/api/v1/admin/admins/{created['id']}",
        headers=auth(owner),
        json={"active": False},
    )
    assert patched.status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth(viewer)).status_code == 401
