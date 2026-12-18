import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from medbuddy_interactions.interactions import FOUND, NONE_FOUND, UNABLE, check_interactions
from medbuddy_interactions.models import UNVERIFIED, InteractionRule, Product


def P(db, brand):
    return db.scalars(select(Product).where(Product.brand_name == brand)).one()


def check(db, *brands, new=None):
    """The check as if only the hand-written seed rules existed, so these hard cases hold whether or not the real
    DDInter / must-alert rules are loaded (MEDBUDDY_TEST_DDINTER=1). Rows are filtered, never changed."""
    r = check_interactions(db, [P(db, b) for b in brands], new=P(db, new) if new else None)
    r["interactions"] = [f for f in r["interactions"] if f["source"]["source"] == "MEDBUDDY_SEED"]
    if r["outcome"] == FOUND and not r["interactions"]:
        r["outcome"] = UNABLE if r["unable_to_assess"] else NONE_FOUND
    return r


def rule_pairs(r):
    return {frozenset((f["a"]["ingredient"], f["b"]["ingredient"])) for f in r["interactions"]}


def test_dolo_plus_crocin_is_duplicate_paracetamol(db):
    r = check(db, "Dolo 650", "Crocin Advance")
    assert r["outcome"] == NONE_FOUND
    [d] = r["duplicates"]
    assert d["ingredient"] == "paracetamol" and d["total_per_dose"] == {"amount": 1150.0, "unit": "mg"}


def test_combiflam_with_ecosprin(db):
    r = check(db, "Combiflam", "Ecosprin 75")
    assert r["outcome"] == FOUND
    assert rule_pairs(r) == {frozenset(("ibuprofen", "aspirin"))}
    # Two rules match: ibuprofen+aspirin specifically, and NSAID+NSAID by class. Each is its own record.
    assert {f["source"]["source_record_id"] for f in r["interactions"]} == {"SEED-0002", "SEED-0003"}
    top = r["interactions"][0]
    assert top["severity"] == "major" and top["evidence_level"] == "established" and top["clinical_relevance"]
    assert top["source"]["dataset_version"] == "dev-seed-1"


def test_combiflam_with_dolo_duplicate_but_combination_not_checked_against_itself(db):
    r = check(db, "Combiflam", "Dolo 650")
    assert r["outcome"] == NONE_FOUND and r["interactions"] == []
    assert [d["ingredient"] for d in r["duplicates"]] == ["paracetamol"]
    assert check(db, "Combiflam")["outcome"] == NONE_FOUND  # ibuprofen+paracetamol inside one product


def test_salt_forms_resolve_to_base_moiety(db):
    r = check(db, "Losacar 50", "Aldactone 25")  # losartan potassium + spironolactone
    assert r["outcome"] == FOUND and rule_pairs(r) == {frozenset(("losartan", "spironolactone"))}
    assert r["interactions"][0]["matched_on"] == [
        {"type": "class", "name": "Angiotensin receptor blockers"},
        {"type": "class", "name": "Potassium-sparing diuretics"}]


def test_pan_d_adds_domperidone(db):
    assert check(db, "Pan 40", "Claribid 500")["outcome"] == NONE_FOUND
    r = check(db, "Pan-D", "Claribid 500")
    assert rule_pairs(r) == {frozenset(("domperidone", "clarithromycin"))}


def test_ppi_specific_rule_not_class(db):
    assert check(db, "Omez 20", "Clopilet 75")["outcome"] == FOUND
    assert check(db, "Pan 40", "Clopilet 75")["outcome"] == NONE_FOUND


def test_class_rule_nsaid_plus_anticoagulant(db):
    assert rule_pairs(check(db, "Brufen 400", "Warf 5")) == {frozenset(("ibuprofen", "warfarin"))}
    assert rule_pairs(check(db, "Voveran 50", "Eliquis 5")) == {frozenset(("diclofenac", "apixaban"))}


def test_gel_and_tablet_duplicate_has_no_summed_dose(db):
    r = check(db, "Voveran Emulgel", "Voveran 50")
    [d] = r["duplicates"]
    assert d["ingredient"] == "diclofenac" and d["total_per_dose"] is None
    assert {p["route"] for p in d["products"]} == {"topical", "oral"}


def test_supplements(db):
    # Calcium in a supplement reduces levothyroxine absorption; a multivitamin without calcium does not.
    assert rule_pairs(check(db, "Shelcal 500", "Thyronorm 50")) == {frozenset(("calcium", "levothyroxine"))}
    assert check(db, "A to Z NS", "Thyronorm 50")["outcome"] == NONE_FOUND
    assert rule_pairs(check(db, "Zincovit", "Ciplox 500")) == {
        frozenset((m, "ciprofloxacin")) for m in ("zinc", "magnesium")}
    # Two vitamin D products: duplicate, summed only when both carry amounts.
    [d] = check(db, "Uprise-D3 60K", "Tayo 60K")["duplicates"]
    assert d["ingredient"] == "vitamin d3" and d["total_per_dose"] == {"amount": 120000.0, "unit": "IU"}
    [d] = check(db, "Uprise-D3 60K", "A to Z NS+")["duplicates"]
    assert d["ingredient"] == "vitamin d3" and d["total_per_dose"] is None


def test_herb_drug(db):
    r = check(db, "Guduchi Churna", "Glycomet 500")
    assert r["outcome"] == FOUND and r["interactions"][0]["evidence_level"] == "limited"
    assert check(db, "Triphala Churna", "Warf 5")["outcome"] == NONE_FOUND


def test_ginger_in_trikatu_with_warfarin_is_cited(db):
    r = check(db, "Trikatu Churna", "Warf 5")
    assert r["outcome"] == FOUND and rule_pairs(r) == {frozenset(("shunthi", "warfarin"))}
    f = r["interactions"][0]
    assert f["source"]["pmid"] == "32478963" and f["source"]["review_status"] == "UNREVIEWED"
    assert f["alert_tier"] == "check"


def test_pairs_group_findings_and_tier_them(db):
    r = check_interactions(db, [P(db, "Combiflam"), P(db, "Ecosprin 75")])
    [pair] = r["pairs"]
    assert pair["severity"] == min((f["severity"] for f in r["interactions"]),
                                   key=["major", "moderate", "minor", "unknown"].index)
    assert sorted(pair["finding_indexes"]) == list(range(len(r["interactions"])))
    assert pair["alert_tier"] in ("serious", "check", "info")


def test_unverified_product_is_unable_to_assess(db):
    local = Product(brand_name="Local Triphala", search_name="local triphala", dosage_form="churna", route="oral",
                    verification_status=UNVERIFIED, composition_text="Triphala 100 g")
    db.add(local)
    db.commit()
    r = check_interactions(db, [P(db, "Dolo 650")], new=local)
    assert r["outcome"] == UNABLE and r["pairs_checked"] == 0
    assert r["unable_to_assess"][0]["brand_name"] == "Local Triphala"
    # Found interactions still show even if another item can't be assessed.
    r = check_interactions(db, [P(db, "Combiflam"), P(db, "Ecosprin 75"), local])
    assert r["outcome"] == FOUND and len(r["unable_to_assess"]) == 1


def test_incremental_checks_only_new_pairs(db):
    r = check(db, "Combiflam", "Ecosprin 75", "Telma 40", new="Dolo 650")
    assert r["pairs_checked"] == 3
    assert r["interactions"] == []  # Combiflam+Ecosprin is an old pair, not re-reported


def test_findings_carry_citation_and_reviewer_fields(db):
    from datetime import date
    r = check(db, "Combiflam", "Ecosprin 75")
    for f in r["interactions"]:  # seed rules are uncited and unreviewed: nothing invented
        src = f["source"]
        assert src["review_status"] == "UNREVIEWED"
        assert all(src[k] is None for k in
                   ("citation_text", "citation_url", "pmid", "licence", "reviewed_by", "reviewed_on"))
    rule = db.scalars(select(InteractionRule).filter_by(source_record_id="SEED-0002")).one()
    try:  # flushed, never committed
        rule.citation_text, rule.citation_url, rule.pmid = "Test citation", "https://example.org/x", "123"
        rule.licence, rule.reviewed_by, rule.reviewed_on = "CC BY-NC-SA 4.0", "Test Reviewer", date(2026, 1, 2)
        [src] = [f["source"] for f in check(db, "Combiflam", "Ecosprin 75")["interactions"]
                 if f["source"]["source_record_id"] == "SEED-0002"]
        assert src["citation_url"] == "https://example.org/x" and src["pmid"] == "123"
        assert src["licence"] == "CC BY-NC-SA 4.0" and src["reviewed_by"] == "Test Reviewer"
        assert src["reviewed_on"] == "2026-01-02" and src["citation_text"] == "Test citation"
    finally:
        db.rollback()


def test_pair_order_is_enforced(db):
    r = db.scalars(select(InteractionRule)).first()
    db.add(InteractionRule(subject_a_type=r.subject_b_type, subject_a_id=r.subject_b_id + 1000,
                           subject_b_type=r.subject_a_type, subject_b_id=r.subject_a_id, severity="minor",
                           source="X", source_record_id="X", dataset_version_id=r.dataset_version_id,
                           review_status="UNREVIEWED"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_never_says_safe(db):
    r = check(db, "Telma 40", "Amlong 5")
    assert r["outcome"] == NONE_FOUND and "safe" not in str(r).lower().replace("unsafe", "")
    assert r["checked_sources"] and r["disclaimer"]


def test_must_alert_list_is_cited_and_unreviewed(db):
    from medbuddy_interactions import must_alert
    from medbuddy_interactions.models import Ingredient, ProductIngredient, VERIFIED
    ids = {n: db.scalars(select(Ingredient.id).filter_by(canonical_name=n)).one() for n in ("tizanidine", "ciprofloxacin")}
    prods = [Product(brand_name=f"Test {n}", search_name=f"test {n}", dosage_form="tablet", route="oral",
                     verification_status=VERIFIED, ingredients=[ProductIngredient(ingredient_id=i, amount=1, unit="mg")])
             for n, i in ids.items()]
    db.add_all(prods)
    db.commit()
    try:
        [f] = [f for f in check_interactions(db, prods)["interactions"] if f["source"]["source"] == must_alert.SOURCE]
        assert f["severity"] == "major" and f["source"]["pmid"] == "22539083" and f["source"]["citation_url"]
        assert f["source"]["review_status"] == "UNREVIEWED" and f["source"]["source_record_id"].startswith("T2-13:")
        assert must_alert.load(db) == must_alert.load(db)  # idempotent
    finally:
        for p in prods:
            db.delete(p)
        db.commit()


@pytest.mark.skipif(not __import__("os").environ.get("MEDBUDDY_TEST_DDINTER"), reason="needs the real DDInter CSVs")
def test_real_ddinter_rules_appear_with_licence(db):
    r = check_interactions(db, [P(db, "Warf 5"), P(db, "Ecosprin 75")])
    dd = [f for f in r["interactions"] if f["source"]["source"] == "DDINTER"]
    assert [f["severity"] for f in dd] == ["major"] and all(f["source"]["licence"] == "CC BY-NC-SA 4.0" and f["source"]["review_status"] == "UNREVIEWED"
                      for f in dd)
    assert check_interactions(db, [P(db, "Combiflam")])["interactions"] == []  # never checked against itself
    assert [d["ingredient"] for d in check_interactions(db, [P(db, "Dolo 650"), P(db, "Crocin Advance")])["duplicates"]] \
        == ["paracetamol"]
