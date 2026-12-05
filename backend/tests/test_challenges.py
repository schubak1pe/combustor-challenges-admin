from tests.conftest import active_challenge, auth, login

BASE = {"title": "Week test", "description": "d", "instructions": "i", "difficulty": "normal", "rules": {}}


def _create(client, token, **overrides):
    body = dict(BASE)
    body.update(overrides)
    return client.post("/api/v1/admin/challenges", headers=auth(token), json=body)


def test_weekly_window_is_snapped_to_monday(client):
    token = login(client)
    response = _create(client, token, starts_on="2026-12-09")  # Wednesday
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["status"] == "draft"
    assert data["starts_at"] == "2026-12-07T05:00:00Z"
    assert data["ends_at"] == "2026-12-14T05:00:00Z"  # EST week


def test_publish_requires_a_week(client):
    token = login(client)
    created = _create(client, token).json()
    response = client.post(f"/api/v1/admin/challenges/{created['id']}/publish", headers=auth(token))
    assert response.status_code == 422


def test_publish_and_overlap_rejected(client):
    token = login(client)
    first = _create(client, token, starts_on="2026-12-07").json()
    published = client.post(f"/api/v1/admin/challenges/{first['id']}/publish", headers=auth(token))
    assert published.status_code == 200
    assert published.json()["status"] == "scheduled"

    clash = _create(client, token, title="Clash", starts_on="2026-12-07")
    assert clash.status_code == 409

    other = _create(client, token, title="Other week", starts_on="2026-12-14")
    assert other.status_code == 201


def test_reorder_future_queue(client):
    token = login(client)
    a = _create(client, token, title="Week A", starts_on="2026-12-14").json()
    b = _create(client, token, title="Week B", starts_on="2026-12-21").json()
    c = _create(client, token, title="Week C", starts_on="2026-12-28").json()

    response = client.post(
        f"/api/v1/admin/challenges/{c['id']}/reorder?position=1", headers=auth(token)
    )
    assert response.status_code == 200, response.text
    items = response.json()
    assert items[0]["id"] == c["id"]
    assert items[0]["queue_position"] == 1
    assert {item["id"] for item in items} == {a["id"], b["id"], c["id"]}


def test_delete_rules_and_active_cancel(app, client):
    token = login(client)
    draft = _create(client, token, starts_on="2027-01-04").json()
    assert client.delete(f"/api/v1/admin/challenges/{draft['id']}", headers=auth(token)).status_code == 204

    scheduled = _create(client, token, starts_on="2027-01-11").json()
    client.post(f"/api/v1/admin/challenges/{scheduled['id']}/publish", headers=auth(token))
    assert client.delete(f"/api/v1/admin/challenges/{scheduled['id']}", headers=auth(token)).status_code == 409
    assert client.post(f"/api/v1/admin/challenges/{scheduled['id']}/cancel", headers=auth(token)).status_code == 200

    active = active_challenge(app)
    assert client.post(f"/api/v1/admin/challenges/{active.id}/cancel", headers=auth(token)).status_code == 409


def test_forbidden_overlap_in_rules(client):
    token = login(client)
    response = _create(
        client,
        token,
        rules={
            "allowed_tools": ["Valve"],
            "forbidden_tools": ["Valve"],
        },
    )
    assert response.status_code == 422
