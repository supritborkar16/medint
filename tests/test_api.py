from fastapi.testclient import TestClient

from medbuddy_interactions.api import app

client = TestClient(app)


def ids(*brands):
    out = []
    for b in brands:
        [hit] = [p for p in client.get("/api/search", params={"q": b}).json() if p["brand_name"] == b]
        out.append(hit["id"])
    return out


def test_index_serves_the_page():
    r = client.get("/")
    assert r.status_code == 200 and "<title>MedInt</title>" in r.text


def test_search_forgives_typos():
    names = [p["brand_name"] for p in client.get("/api/search", params={"q": "combiflm"}).json()]
    assert "Combiflam" in names


def test_check_finds_interaction_and_duplicate():
    r = client.post("/api/check", json={"product_ids": ids("Combiflam", "Warf 5", "Dolo 650")})
    assert r.status_code == 200
    d = r.json()
    assert d["outcome"] == "INTERACTION_FOUND" and d["pairs_checked"] == 3
    assert any(f["severity"] == "major" for f in d["interactions"])
    assert [x["ingredient"] for x in d["duplicates"]] == ["paracetamol"]


def test_check_rejects_bad_input():
    assert client.post("/api/check", json={"product_ids": []}).status_code == 422
    assert client.post("/api/check", json={"product_ids": [999999]}).status_code == 404
    assert client.get("/api/search", params={"q": ""}).status_code == 422


def test_same_medicine_twice_counts_once():
    [i] = ids("Dolo 650")
    d = client.post("/api/check", json={"product_ids": [i, i]}).json()
    assert d["pairs_checked"] == 0 and d["duplicates"] == []
