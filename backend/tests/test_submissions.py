import json

from tests.conftest import PNG_1PX, active_challenge, auth, login, payload_for, register_player


def _submit(client, token, challenge_id, *, violations=0, screenshot=True):
    data = {"payload": json.dumps(payload_for(challenge_id, violations=violations))}
    files = {"screenshot": ("shot.png", PNG_1PX, "image/png")} if screenshot else None
    return client.post("/api/v1/submissions", headers=auth(token), data=data, files=files)


def test_full_submission_review_flow(app, client):
    challenge = active_challenge(app)
    player = register_player(client)
    response = _submit(client, player, challenge.id, violations=2)
    assert response.status_code == 201, response.text
    submission = response.json()
    assert submission["status"] == "pending_review"
    assert submission["metrics"]["Thrust"] == 123.4
    assert len(submission["report"]["violations"]) == 2
    assert submission["screenshot_url"]

    duplicate = _submit(client, player, challenge.id)
    assert duplicate.status_code == 409

    owner = login(client)
    listing = client.get("/api/v1/admin/submissions", headers=auth(owner))
    assert listing.status_code == 200
    items = listing.json()
    assert len(items) == 1
    assert items[0]["violations"] == 2
    assert items[0]["player_name"] == "Tester"

    detail = client.get(f"/api/v1/admin/submissions/{submission['id']}", headers=auth(owner))
    assert detail.status_code == 200
    assert detail.json()["engine"]["counts"]["Generator"] == 1

    shot = client.get(f"/api/v1/admin/submissions/{submission['id']}/screenshot", headers=auth(owner))
    assert shot.status_code == 200
    assert shot.headers["content-type"] == "image/png"
    assert shot.content == PNG_1PX

    review = client.post(
        f"/api/v1/admin/submissions/{submission['id']}/review",
        headers=auth(owner),
        json={"decision": "approved", "comment": "nice engine"},
    )
    assert review.status_code == 200, review.text
    assert review.json()["participation"] == "approved"

    again = client.post(
        f"/api/v1/admin/submissions/{submission['id']}/review",
        headers=auth(owner),
        json={"decision": "rejected"},
    )
    assert again.status_code == 409

    blocked = _submit(client, player, challenge.id)
    assert blocked.status_code == 409


def test_rejection_allows_a_new_attempt(app, client):
    challenge = active_challenge(app, show_id="ch-reject")
    player = register_player(client, install_id="install-reject-0001")
    first = _submit(client, player, challenge.id)
    assert first.status_code == 201

    owner = login(client)
    review = client.post(
        f"/api/v1/admin/submissions/{first.json()['id']}/review",
        headers=auth(owner),
        json={"decision": "rejected", "comment": "rule 3"},
    )
    assert review.status_code == 200
    assert review.json()["participation"] == "rejected"

    second = _submit(client, player, challenge.id)
    assert second.status_code == 201, second.text


def test_screenshot_is_mandatory(app, client):
    challenge = active_challenge(app, show_id="ch-shot")
    player = register_player(client, install_id="install-shot-0001")
    response = _submit(client, player, challenge.id, screenshot=False)
    assert response.status_code == 422


def test_submission_after_deadline_is_rejected(app, client):
    challenge = active_challenge(app, show_id="ch-late", hours_left=-1)
    player = register_player(client, install_id="install-late-0001")
    response = _submit(client, player, challenge.id)
    assert response.status_code == 409
    assert "not active" in response.json()["detail"] or "ended" in response.json()["detail"]


def test_player_cannot_read_admin_submission_endpoints(app, client):
    challenge = active_challenge(app, show_id="ch-priv")
    player = register_player(client, install_id="install-priv-0001")
    created = _submit(client, player, challenge.id)
    submission_id = created.json()["id"]

    assert client.get(f"/api/v1/admin/submissions/{submission_id}", headers=auth(player)).status_code == 403
    assert client.get(f"/api/v1/admin/submissions/{submission_id}/screenshot", headers=auth(player)).status_code == 403


def test_submission_requires_player_token(app, client):
    challenge = active_challenge(app, show_id="ch-anon")
    response = _submit(client, "not-a-token", challenge.id)
    assert response.status_code == 401


def test_open_attempt_limit_is_configurable(app, client):
    challenge = active_challenge(app, show_id="ch-limit")
    owner = login(client)
    patched = client.put(
        "/api/v1/admin/settings",
        headers=auth(owner),
        json={"open_attempts_per_challenge": 1},
    )
    assert patched.status_code == 200
    player = register_player(client, install_id="install-limit-0001")
    assert _submit(client, player, challenge.id).status_code == 201


def test_two_administrators_share_the_same_submission_state(app, client):
    challenge = active_challenge(app, show_id="ch-sync")
    player = register_player(client, install_id="install-sync-0001")
    created = _submit(client, player, challenge.id)
    submission_id = created.json()["id"]

    owner = login(client)
    client.post(
        "/api/v1/admin/admins",
        headers=auth(owner),
        json={
            "username": "second",
            "password": "second-password",
            "display_name": "Second",
            "role": "reviewer",
        },
    )
    second = login(client, "second", "second-password")

    listing = client.get("/api/v1/admin/submissions", headers=auth(second))
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()] == [submission_id]

    reviewed = client.post(
        f"/api/v1/admin/submissions/{submission_id}/review",
        headers=auth(second),
        json={"decision": "rejected", "comment": "second admin decision"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["participation"] == "rejected"

    detail = client.get(f"/api/v1/admin/submissions/{submission_id}", headers=auth(owner))
    assert detail.json()["status"] == "rejected"
    assert detail.json()["review_comment"] == "second admin decision"
    assert detail.json()["reviewed_by"] == "Second"
