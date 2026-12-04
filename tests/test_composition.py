from sqlalchemy import select

from medbuddy_interactions.composition import parse, suggest
from medbuddy_interactions.interactions import UNABLE, FOUND, check_interactions
from medbuddy_interactions.models import UNVERIFIED, Product, ProductIngredient


def cat(db, brand, composition):
    p = Product(brand_name=brand, search_name=brand.lower(), composition_text=composition, dosage_form="tablet",
                route="oral", verification_status=UNVERIFIED, source="IN_MEDICINE_DATASET")
    db.add(p)
    db.commit()
    return p


def names(r):
    return [x["candidates"][0]["canonical_name"] if x["candidates"] else None for x in r["parts"]]


def test_parse_units():
    assert [(x["name"], x["amount"], x["unit"]) for x in parse("Ibuprofen (400mg) + Paracetamol (325mg)")] == \
        [("Ibuprofen", 400.0, "mg"), ("Paracetamol", 325.0, "mg")]
    assert [(x["amount"], x["unit"]) for x in parse(
        "Levothyroxine (50mcg) + Cetirizine (5mg/5ml) + Ciprofloxacin (0.3% w/v) + Lactobacillus (60Million spores)")] \
        == [(50.0, "mcg"), (5.0, "mg/5ml"), (0.3, "%"), (None, None)]
    assert parse("") == [] and parse("Paracetamol")[0]["amount"] is None


def test_salt_forms_never_merged(db):
    salt = suggest(db, cat(db, "Test Losartan K", "Losartan Potassium (50mg)"))
    assert names(salt) == ["losartan potassium"] and salt["ready_to_verify"]
    base = suggest(db, cat(db, "Test Losartan", "Losartan (50mg)"))
    assert names(base) == ["losartan"] and not base["ready_to_verify"]
    assert "Salt form not given" in base["parts"][0]["flags"][0]


def test_spelling_and_typos(db):
    r = suggest(db, cat(db, "Test Amox", "Amoxycillin (500mg)"))  # Indian spelling is a stored alias
    assert names(r) == ["amoxicillin"] and r["parts"][0]["match"] == "exact"
    r = suggest(db, cat(db, "Test Amox Typo", "Amoxicilin (500mg)"))
    assert names(r) == ["amoxicillin"] and r["parts"][0]["match"] == "fuzzy" and not r["ready_to_verify"]
    r = suggest(db, cat(db, "Test Unknown", "Notarealdrugzine (10mg)"))
    assert names(r) == [None] and "No matching" in r["parts"][0]["flags"][0]


def test_pan_40_vs_pan_d(db):
    pan = suggest(db, cat(db, "Test Pan 40", "Pantoprazole (40mg)"))
    pan_d = suggest(db, cat(db, "Test Pan-D", "Domperidone (30mg) + Pantoprazole (40mg)"))
    assert names(pan) == ["pantoprazole"] and names(pan_d) == ["domperidone", "pantoprazole"]


def test_kit_and_slashed_names_are_flagged(db):
    assert suggest(db, cat(db, "Test 3 Kit", "Fluconazole (150mg) + Azithromycin (1000mg)"))["flags"]
    assert suggest(db, cat(db, "Test S 231mg/69mg/4mg Tablet", "Etofylline (231mg) + Theophylline (69mg)"))["flags"]
    assert not suggest(db, cat(db, "Test Beta 5mg/25mg Tablet", "Amlodipine (5mg) + Atenolol (50mg)"))["flags"]
