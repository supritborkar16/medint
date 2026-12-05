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
    assert r.status_code == 200 and "<title>MedInt" in r.text


def test_search_forgives_typos():
    names = [p["brand_name"] for p in client.get("/api/search", params={"q": "combiflm"}).json()]
    assert "Combiflam" in names


def test_search_ignores_spaces_and_dots():
    for q, brand in [("thyronorm50", "Thyronorm 50"), ("restyl025", "Restyl 0.25"), ("pand", "Pan-D")]:
        assert client.get("/api/search", params={"q": q}).json()[0]["brand_name"] == brand, q
    # Every product containing the typed text whole ranks above near-misses ("akt4" -> AKT-4 Kit, not Aten).
    names = [p["brand_name"] for p in client.get("/api/search", params={"q": "akt4"}).json()]
    assert names[0] == "AKT-4 Kit"


def test_check_finds_interaction_and_duplicate():
    r = client.post("/api/check", json={"product_ids": ids("Combiflam", "Warf 5", "Dolo 650")})
    assert r.status_code == 200
    d = r.json()
    assert d["outcome"] == "INTERACTION_FOUND" and d["pairs_checked"] == 3
    assert any(f["severity"] == "major" for f in d["interactions"])
    assert [(x["ingredient"], x["kind"]) for x in d["duplicates"]] == [("paracetamol", "medicine")]


def test_repeated_vitamins_are_tagged_supplement_and_listed_after_medicines():
    d = client.post("/api/check", json={"product_ids": ids("AKT-4 Kit", "Zincovit", "A to Z NS")}).json()
    kinds = [x["kind"] for x in d["duplicates"]]
    assert "supplement" in kinds and kinds == sorted(kinds)  # 'medicine' < 'supplement'
    assert {x["ingredient"]: x["kind"] for x in d["duplicates"]}["zinc"] == "supplement"


def test_check_rejects_bad_input():
    assert client.post("/api/check", json={"product_ids": []}).status_code == 422
    assert client.post("/api/check", json={"product_ids": [999999]}).status_code == 404
    assert client.get("/api/search", params={"q": ""}).status_code == 422


def test_same_medicine_twice_counts_once():
    [i] = ids("Dolo 650")
    d = client.post("/api/check", json={"product_ids": [i, i]}).json()
    assert d["pairs_checked"] == 0 and d["duplicates"] == []
