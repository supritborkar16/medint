"""Alert tiers and pair grouping. Pure functions, so these tests need no database."""
from medbuddy_interactions.alerts import group_by_pair, most_cautious, product_warnings, tier


def _f(a, b, sev):
    return {"a": {"product_id": a, "brand_name": f"P{a}"}, "b": {"product_id": b, "brand_name": f"P{b}"},
            "severity": sev}


def test_tiers():
    assert tier("major") == "serious"
    assert tier("moderate") == "check"
    assert tier("minor") == "info" and tier("unknown") == "info" and tier(None) == "info"
    assert tier("odd-value") == "info"


def test_most_cautious():
    assert most_cautious(["minor", "major", "moderate"]) == "major"
    assert most_cautious(["unknown", "minor"]) == "minor"
    assert most_cautious([]) == "unknown"


def test_pair_takes_most_cautious_and_flags_disagreement():
    pairs = group_by_pair([_f(1, 2, "moderate"), _f(2, 1, "major"), _f(3, 4, "minor")])
    assert [p["product_ids"] for p in pairs] == [[1, 2], [3, 4]]
    assert pairs[0]["severity"] == "major" and pairs[0]["alert_tier"] == "serious"
    assert pairs[0]["sources_disagree"] is True and pairs[0]["finding_indexes"] == [0, 1]
    assert pairs[1]["alert_tier"] == "info" and pairs[1]["sources_disagree"] is False


def test_unknown_severity_is_not_a_disagreement():
    (p,) = group_by_pair([_f(1, 2, "moderate"), _f(1, 2, "unknown")])
    assert p["severity"] == "moderate" and p["sources_disagree"] is False


def _p(i, brand, *ingredients):
    return {"product_id": i, "brand_name": brand, "ingredients": list(ingredients)}


def test_product_warnings():
    trikatu = _p(1, "Trikatu Churna", "shunthi", "maricha", "pippali")
    assert product_warnings([trikatu]) == []  # piperine matters only with another medicine
    ws = product_warnings([trikatu, _p(2, "Warf 5", "warfarin"), _p(3, "Swarna Bhasma", "gold")])
    assert [(w["product_id"], w["kind"]) for w in ws] == [(1, "bioenhancer"), (3, "heavy_metal")]
    assert all(w["alert_tier"] == "info" and w["pmid"] for w in ws)
    assert product_warnings([_p(4, "Rasayana Churna", "amalaki"), _p(5, "Dolo 650", "paracetamol")]) == []
