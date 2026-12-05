from tests.conftest import auth, login, register_player


def _catalog(version="1.0", fuel_diffusivity="0.6"):
    return {
        "game_version": version,
        "game_hash": "hash-" + version,
        "unity_version": "6000.3.2f1",
        "tools": [
            {"id": "tool.generator", "name": "Generator", "category": "tools", "type": "tool", "index": 1},
            {"id": "tool.valve", "name": "Valve", "category": "tools", "type": "tool", "index": 6},
        ],
        "materials": [
            {"id": "material.steel", "name": "Steel", "category": "walls", "type": "material", "index": 1},
        ],
        "gases": [
            {
                "id": "gas.fuel",
                "name": "Fuel",
                "category": "gases",
                "type": "species",
                "index": 1,
                "properties": {"diffusivity": fuel_diffusivity},
            }
        ],
        "components": [
            {"id": "component.generator", "name": "Generator", "category": "components", "type": "part",
             "properties": {"rate": "float", "species": "int"}},
        ],
        "reactions": [],
        "metrics": [{"id": "metric.thrust", "name": "Thrust", "type": "metric"}],
    }


def test_catalog_versions_and_diff(client):
    player = register_player(client, install_id="install-catalog-01")

    first = client.post("/api/v1/catalog", headers=auth(player), json=_catalog())
    assert first.status_code == 200, first.text
    assert first.json()["created"] is True
    assert first.json()["id"] == 1

    same = client.post("/api/v1/catalog", headers=auth(player), json=_catalog())
    assert same.status_code == 200
    assert same.json()["created"] is False
    assert same.json()["id"] == 1

    changed = client.post("/api/v1/catalog", headers=auth(player), json=_catalog(version="1.1", fuel_diffusivity="0.9"))
    assert changed.status_code == 200
    assert changed.json()["created"] is True
    assert changed.json()["id"] == 2
    assert changed.json()["summary"]["counts"]["changed"] == 1

    latest = client.get("/api/v1/catalog/latest", headers=auth(player))
    assert latest.status_code == 200
    assert latest.json()["id"] == 2

    owner = login(client)
    diff = client.get("/api/v1/catalog/2/diff", headers=auth(owner))
    assert diff.status_code == 200
    assert diff.json()["from_version"] == 1
    assert diff.json()["changed"]["gases"] == ["gas.fuel"]

    versions = client.get("/api/v1/catalog/versions", headers=auth(owner))
    assert [item["id"] for item in versions.json()] == [2, 1]


def test_catalog_requires_authentication(client):
    assert client.post("/api/v1/catalog", json=_catalog()).status_code == 401


def test_catalog_rejects_invalid_body(client):
    player = register_player(client, install_id="install-catalog-02")
    response = client.post("/api/v1/catalog", headers=auth(player), json={"tools": [{"name": "x"}]})
    assert response.status_code == 422
