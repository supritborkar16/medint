import csv
import json

from sqlalchemy import select, text

from medbuddy_interactions import import_1mg
from medbuddy_interactions.import_1mg import form_route
from medbuddy_interactions.interactions import FOUND, UNABLE, check_interactions
from medbuddy_interactions.models import AUTO_MAPPED, UNVERIFIED, Product


def write(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(rows)


def test_form_route():
    assert form_route("strip of 10 tablet mr") == ("tablet", "oral")
    assert form_route("vial of 10 ml Injection") == ("injection", "parenteral")
    assert form_route("tube of 30 gm Gel") == ("gel", "topical")
    assert form_route("bottle of 5 ml Eye Drop") == ("drop", "other")
    assert form_route("") == ("unknown", "unknown")


def test_parse_keeps_name_parentheticals_and_takes_last_as_dose():
    from medbuddy_interactions.composition import parse
    [p] = parse("Vitamin B6 (Pyridoxine) (50mg)")
    assert (p["name"], p["amount"], p["unit"]) == ("Vitamin B6 (Pyridoxine)", 50.0, "mg")
    [p] = parse("Calcium (as carbonate)")  # no digit: not a dose
    assert (p["name"], p["amount"]) == ("Calcium (as carbonate)", None)
    from medbuddy_interactions.import_1mg import _variants
    assert _variants("paracetamol/acetaminophen") == ["paracetamol", "acetaminophen", "paracetamol/acetaminophen"]
    assert _variants("vitamin b6 (pyridoxine)") == ["vitamin b6", "pyridoxine", "vitamin b6 (pyridoxine)"]
    assert _variants("tramadol") == ["tramadol"]
    # A bad full-name ingredient from an earlier import must not win over the real one.
    from medbuddy_interactions.import_1mg import _known
    by_name = {"paracetamol": 1, "paracetamol/acetaminophen": 99}
    assert next(_known(v, by_name) for v in _variants("paracetamol/acetaminophen") if _known(v, by_name)) == 1


def test_salt_and_mineral_names_map_to_known_ingredients():
    from medbuddy_interactions.import_1mg import _known
    by_name = {"dextromethorphan": 1, "zinc": 2, "iron": 3, "clavulanic acid": 4, "potassium": 5}
    assert _known("dextromethorphan hydrobromide", by_name) == 1
    assert _known("zinc sulphate monohydrate", by_name) == 2
    assert _known("ferrous bisglycinate", by_name) == 3
    assert _known("potassium clavulanate", by_name) == 4
    assert _known("potassium nitrate", by_name) is None  # not a salt of a known drug: stays its own ingredient


def test_import(db, tmp_path):
    med = ["name", "composition", "pack_size", "manufacturer", "price_inr", "rx_required", "therapeutic_class",
           "action_class"]
    write(tmp_path / "medicines.csv", med, [
        dict.fromkeys(med, "") | {"name": "Testoflam 400", "composition": "Ibuprofen (400mg) + Paracetamol (325mg)",
                                  "pack_size": "strip of 10 tablets", "manufacturer": "Test Labs"},
        dict.fromkeys(med, "") | {"name": "Testazepam", "composition": "Zzznewdrugine (5mg)",
                                  "pack_size": "strip of 10 tablets", "manufacturer": "Test Labs"},
        # Slashed synonym and an extra parenthetical: both must land on known ingredients, not new ones.
        dict.fromkeys(med, "") | {"name": "Testdismol P", "composition": "Paracetamol/Acetaminophen  (50mg) +  Tramadol (500mg)",
                                  "pack_size": "vial of 2 ml Injection", "manufacturer": "Test Labs"},
        dict.fromkeys(med, "") | {"name": "Testobion", "composition": "Thiamine(Vitamin B1) (250mg) + Vitamin B6 (Pyridoxine) (50mg)",
                                  "pack_size": "strip of 10 tablets", "manufacturer": "Test Labs"},
        dict.fromkeys(med, "") | {"name": "Dolo 650", "composition": "Paracetamol (650mg)",  # already in catalogue
                                  "pack_size": "strip of 15 tablets", "manufacturer": "Micro Labs"},
    ])
    write(tmp_path / "otc_list.csv", ["section", "category", "name", "pack_size", "price_inr", "url"],
          [{"section": "Ayurveda", "category": "x", "name": "Test Herbal Syrup", "pack_size": "bottle of 100 ml Syrup",
            "price_inr": "", "url": "u1"},
           {"section": "Ayurveda", "category": "x", "name": "Test Liv. 52 Tablet", "pack_size": "100 tablets",
            "price_inr": "", "url": "u2"}])  # no detail row yet: still imported
    write(tmp_path / "otc_details.csv", ["url", "category_l1", "category_l2", "manufacturer", "ingredients", "uses"],
          [{"url": "u1", "category_l1": "Ayurveda", "category_l2": "", "manufacturer": "Herb Co",
            "ingredients": "Tulsi, Mulethi", "uses": ""}])
    try:
        out = import_1mg.run(db, tmp_path)
        assert out == {"medicines": 4, "auto_mapped": 4, "new_ingredients": 1, "otc": 2}
        dismol = db.scalars(select(Product).filter_by(brand_name="Testdismol P")).one()
        assert sorted((pi.ingredient.canonical_name, float(pi.amount)) for pi in dismol.ingredients) == [
            ("paracetamol", 50.0), ("tramadol", 500.0)]
        bion = db.scalars(select(Product).filter_by(brand_name="Testobion")).one()
        assert sorted(pi.ingredient.canonical_name for pi in bion.ingredients) == ["pyridoxine", "thiamine"]
        # The paracetamol + warfarin rule now reaches the injection.
        assert check_interactions(db, [dismol, db.scalars(select(Product).filter_by(brand_name="Warf 5")).one()]
                                  )["outcome"] == FOUND
        assert import_1mg.relink(db)["removed_ingredients"] == 0  # relink is stable: same links, nothing orphaned
        liv = db.scalars(select(Product).filter_by(brand_name="Test Liv. 52 Tablet")).one()
        assert liv.verification_status == UNVERIFIED and liv.composition_text is None and liv.manufacturer is None
        flam = db.scalars(select(Product).filter_by(brand_name="Testoflam 400")).one()
        assert flam.verification_status == AUTO_MAPPED and flam.route == "oral"
        assert sorted(pi.ingredient.canonical_name for pi in flam.ingredients) == ["ibuprofen", "paracetamol"]
        herbal = db.scalars(select(Product).filter_by(brand_name="Test Herbal Syrup")).one()
        assert herbal.verification_status == UNVERIFIED and herbal.composition_text == "Tulsi, Mulethi"

        warf = db.scalars(select(Product).filter_by(brand_name="Warf 5")).one()
        r = check_interactions(db, [flam, warf])
        assert r["outcome"] == FOUND and r["checked_products"][0]["verification_status"] == AUTO_MAPPED
        assert check_interactions(db, [herbal, warf])["outcome"] == UNABLE
        assert import_1mg.run(db, tmp_path) == {"medicines": 0, "auto_mapped": 0, "new_ingredients": 0, "otc": 0}

        def item(id, name, maker, system="Ayurveda", category="Mind Care", **kw):
            return {"id": id, "name": name, "manufacturer": maker, "system": system, "category": category,
                    "subcategory": None, "pack_size": "10 tablets", "price_inr": 10.0, "rx_required": False,
                    "uses": [], "ingredients": None} | kw
        (tmp_path / "products.jsonl").write_text("\n".join(json.dumps(r) for r in [
            item(1, "Testoflam 400", "Test  Labs", "Allopathy", "PAIN ANALGESICS", rx_required=True, price_inr=42.5),
            item(2, "Test Herbal Syrup", "Other Co", uses=["wrong maker"]),
            item(3, "Test Herbal Syrup", "Herb Co", uses=["Cough"]),  # same name, the maker picks this one
            item(4, "Test Liv. 52 Tablet", "Himalaya", ingredients="Caper bush"),  # unique name, fills gaps
            item(5, "Testazepam", "A Labs"), item(6, "Testazepam", "B Labs"),  # shared name, no maker match: skipped
            item(7, "Dolo 650 Tablet", "Micro Labs Ltd", "Allopathy", "PAIN ANALGESICS",
                 subcategory="Analgesic & Antipyretic-PCM", ingredients="never written"),
        ]), encoding="utf-8")
        assert import_1mg.enrich(db, tmp_path / "products.jsonl") == {
            "dataset_rows": 7, "matched_by_name_and_maker": 2, "matched_by_unique_name": 2}
        db.expire_all()
        get = lambda n: db.scalars(select(Product).filter_by(brand_name=n)).one()
        assert (get("Testoflam 400").category, get("Testoflam 400").rx_required, float(get("Testoflam 400").price_inr)) \
            == ("PAIN ANALGESICS", True, 42.5)
        assert get("Test Herbal Syrup").catalogue_id == 3 and get("Test Herbal Syrup").uses == ["Cough"]
        liv = get("Test Liv. 52 Tablet")
        assert (liv.manufacturer, liv.composition_text, liv.verification_status) == ("Himalaya", "Caper bush", UNVERIFIED)
        assert get("Testazepam").catalogue_id is None
        dolo = get("Dolo 650")  # seed row: display columns only, its own maker and composition stay
        assert (dolo.subcategory, dolo.manufacturer, dolo.composition_text) == (
            "Analgesic & Antipyretic-PCM", "Micro Labs", None)
    finally:
        db.rollback()
        with db.begin():
            db.execute(text("DELETE FROM product WHERE source = 'TATA_1MG_SCRAPE'"))
            db.execute(text("DELETE FROM dataset_version WHERE source = 'TATA_1MG_SCRAPE'"))
            db.execute(text("DELETE FROM ingredient WHERE canonical_name = 'zzznewdrugine'"))
