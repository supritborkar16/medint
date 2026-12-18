import os

import pytest
from sqlalchemy import select

from medbuddy_interactions import ddinter
from medbuddy_interactions.interactions import check_interactions
from medbuddy_interactions.models import ExternalId, InteractionRule, Product

# These use a synthetic fixture and wipe DDINTER rows, so they cannot run alongside the real import.
pytestmark = pytest.mark.skipif(bool(os.environ.get("MEDBUDDY_TEST_DDINTER")), reason="real DDInter data loaded")

HEADER = "DDInterID_A,Drug_A,DDInterID_B,Drug_B,Level\n"


def write(tmp_path, body, name="ddinter_downloads_code_A.csv"):
    d = tmp_path / "raw"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(HEADER + body, encoding="utf-8")
    return d


@pytest.fixture
def cleanup(db):
    yield
    db.query(InteractionRule).filter_by(source="DDINTER").delete()
    db.query(ExternalId).filter_by(system="DDINTER").delete()
    db.commit()


def test_suggest_then_import(tmp_path, db, cleanup):
    raw = write(tmp_path, "DDInter1,Telmisartan,DDInter2,Amlodipine,Moderate\n"
                          "DDInter2,Amlodipine,DDInter1,Telmisartan,Major\n"  # same pair reversed, another level
                          "DDInter1,Telmisartan,DDInter9,Unobtainium,Major\n")
    mapping = tmp_path / "map.csv"
    assert ddinter.suggest(db, raw, mapping) == 2
    # Nothing verified yet -> nothing linked, nothing imported.
    assert ddinter.import_rules(db, raw, "test", mapping)["imported"] == 0
    mapping.write_text(mapping.read_text().replace(",no", ",yes"))
    stats = ddinter.import_rules(db, raw, "test", mapping)
    assert stats == {"imported": 1, "updated": 0, "skipped_unlinked": 1, "skipped_existing": 0, "skipped_self": 0,
                     "conflicting_levels": 1}
    assert ddinter.import_rules(db, raw, "test", mapping)["skipped_existing"] == 1  # idempotent

    telma, amlong = (db.scalars(select(Product).filter_by(brand_name=b)).one() for b in ("Telma 40", "Amlong 5"))
    r = check_interactions(db, [telma, amlong])  # amlodipine besylate -> base amlodipine
    assert r["outcome"] == "INTERACTION_FOUND"
    assert r["interactions"][0]["source"].items() >= {"source": "DDINTER", "source_record_id": "DDInter1:DDInter2",
                                              "dataset_version": "test", "review_status": "UNREVIEWED"}.items()
    f = r["interactions"][0]
    assert f["evidence_level"] is None and f["mechanism"] is None  # DDInter gives severity only; never invented
    assert f["severity"] == "major" and "different severities" in f["management"]  # most severe level kept
    assert f["source"]["licence"] == "CC BY-NC-SA 4.0" and f["source"]["citation_url"] == "https://ddinter.scbdd.com/"


def test_rejects_unexpected_header(tmp_path, db):
    d = tmp_path / "raw"
    d.mkdir()
    (d / "x.csv").write_text("a,b\n1,2\n")
    with pytest.raises(SystemExit, match="unexpected header"):
        list(ddinter.read_rows(d))


def test_newer_version_upgrades_the_stored_pair(tmp_path, db, cleanup):
    mapping = tmp_path / "map.csv"
    mapping.write_text("ddinter_id,ddinter_name,ingredient,verified\n"
                       "DDInter1,Telmisartan,telmisartan,yes\nDDInter2,Amlodipine,amlodipine,yes\n")
    ddinter.import_rules(db, write(tmp_path, "DDInter1,Telmisartan,DDInter2,Amlodipine,Minor\n"), "1.0-test", mapping)
    raw2 = write(tmp_path / "v2", "DDInter1,Telmisartan,DDInter2,Amlodipine,Moderate\n")
    assert ddinter.import_rules(db, raw2, "2.0-test", mapping)["updated"] == 1
    (rule,) = db.scalars(select(InteractionRule).filter_by(source="DDINTER")).all()
    assert rule.severity == "moderate" and rule.dataset_version.version == "2.0-test"
    assert "DDInter 2.0" in rule.citation_text and rule.citation_url == "https://ddinter2.scbdd.com/"


def test_rows_from_api():  # no database needed
    rows = ddinter.rows_from_api("DDInter1951", "Warfarin", [
        {"drug_id": "DDInter900", "drug_name": "Ibuprofen ", "level": 3},
        {"drug_id": "DDInter9", "drug_name": "Acalabrutinib", "level": 0}])
    assert rows == [["DDInter1951", "Warfarin", "DDInter900", "Ibuprofen", "Major"],
                    ["DDInter1951", "Warfarin", "DDInter9", "Acalabrutinib", "Unknown"]]
    with pytest.raises(SystemExit, match="unexpected"):
        ddinter.rows_from_api("DDInter1951", "Warfarin", [{"drug_id": "DDInter900", "drug_name": "X", "level": 7}])
