"""DDInter importer.

Header checked against the real downloads (DDInter 1.0, last update 2020-09-04; 8 files, one per ATC group A B D
H L P R V; levels Major/Moderate/Minor/Unknown). The importer still refuses any file whose header differs.
Licence: CC BY-NC-SA 4.0 (https://ddinter.scbdd.com/terms/). Non-commercial use with credit; any shared copy of
the data keeps the same licence. Every imported rule carries the licence and source line.

  python -m medbuddy_interactions.ddinter suggest  data/raw/ddinter            -> writes data/ddinter_mapping.csv
  (hand-check the file; set verified=yes on rows that are the same molecule)
  python -m medbuddy_interactions.ddinter import   data/raw/ddinter --version 1.0-2020-09-04

DDInter 2.0 (ddinter2.scbdd.com): its "download" CSVs are byte-identical to the 1.0 files (checked 19 Dec 2026),
so the 2.0 pairs are fetched per mapped drug from the site's own JSON endpoint and written in the same CSV layout:

  python -m medbuddy_interactions.ddinter fetch2   data/raw/ddinter2-api       -> one request per verified drug
  python -m medbuddy_interactions.ddinter import   data/raw/ddinter2-api --version 2.0-2026-12-19

A version starting with "2" is cited as DDInter 2.0. Importing it upgrades rules already stored from 1.0 (severity,
record ID, version); pairs only 1.0 has keep their 1.0 label.

Only drugs mapped in ddinter_mapping.csv with verified=yes are linked, and only rules where both drugs are
linked are imported. Unlinked pairs are counted, never guessed.
"""
import argparse
import csv
import json
import re
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import SessionLocal
from .models import DatasetVersion, ExternalId, Ingredient, IngredientAlias, InteractionRule

HEADER = ["DDInterID_A", "Drug_A", "DDInterID_B", "Drug_B", "Level"]
LEVELS = {"major": 0, "moderate": 1, "minor": 2, "unknown": 3}  # lower = more severe
LICENCE = "CC BY-NC-SA 4.0"
CITATION = "DDInter 1.0 (last update 2020-09-04), ddinter.scbdd.com"
URL = "https://ddinter.scbdd.com/"
CITATION2 = ("DDInter 2.0, ddinter2.scbdd.com. Tian Y, et al. DDInter 2.0: an enhanced drug interaction resource. "
             "Nucleic Acids Res. 2025;53(D1):D1356-D1362 (PMID 39180399)")
URL2 = "https://ddinter2.scbdd.com/"
API2 = "https://ddinter2.scbdd.com/server/interact-with/{}/"
LEVEL2 = {3: "Major", 2: "Moderate", 1: "Minor", 0: "Unknown"}  # the 2.0 site's numeric levels
_ID = re.compile(r"DDInter\d+")
MANAGEMENT = "DDInter lists this pair without a description. Consult your doctor or pharmacist."
MAPPING = Path(__file__).resolve().parents[1] / "data" / "ddinter_mapping.csv"
SOURCE = "DDINTER"


def read_rows(folder: Path):
    files = sorted(folder.glob("*.csv"))
    if not files:
        raise SystemExit(f"No DDInter CSVs in {folder}. Download them from https://ddinter.scbdd.com/download/")
    for f in files:
        with f.open(newline="", encoding="utf-8-sig") as fh:
            r = csv.reader(fh)
            header = next(r, None)
            if header != HEADER:
                raise SystemExit(f"{f.name}: unexpected header {header}; expected {HEADER}. Update the importer.")
            for line in r:
                if len(line) != len(HEADER):
                    raise SystemExit(f"{f.name}:{r.line_num}: expected {len(HEADER)} columns, got {len(line)}")
                yield dict(zip(HEADER, (c.strip() for c in line)))


def rows_from_api(drug_id: str, drug_name: str, records: list[dict]) -> list[list[str]]:
    """One drug's DDInter 2.0 JSON records -> rows in the CSV layout read_rows() expects. Refuses odd values."""
    rows = []
    for r in records:
        if not _ID.fullmatch(str(r.get("drug_id"))) or r.get("level") not in LEVEL2:
            raise SystemExit(f"{drug_id}: unexpected DDInter 2.0 record {r!r}. Update the importer.")
        rows.append([drug_id, drug_name, r["drug_id"], str(r["drug_name"]).strip(), LEVEL2[r["level"]]])
    return rows


def fetch2(out: Path, mapping: Path = MAPPING, pause: float = 1.0) -> int:
    """Fetch the DDInter 2.0 partner list of every verified mapped drug into out/ddinter2_api.csv."""
    with mapping.open(newline="", encoding="utf-8") as fh:
        drugs = [(m["ddinter_id"], m["ddinter_name"]) for m in csv.DictReader(fh)
                 if m["verified"].strip().lower() == "yes"]
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with (out / "ddinter2_api.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        for d, name in drugs:
            req = urllib.request.Request(API2.format(d), urlencode({"draw": 1, "start": 0, "length": 10000}).encode(),
                                         headers={"User-Agent": "MedInt-DDInter-importer"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = json.load(r)
            if body["recordsTotal"] != len(body["data"]):
                raise SystemExit(f"{d}: got {len(body['data'])} of {body['recordsTotal']} records")
            rows = rows_from_api(d, name, body["data"])
            w.writerows(rows)
            n += len(rows)
            time.sleep(pause)  # one request a second: it is a free academic service
    return n


def suggest(db: Session, folder: Path, out: Path = MAPPING) -> int:
    """Propose links where a DDInter drug name equals one of our base ingredient names/aliases exactly."""
    drugs = {}
    for row in read_rows(folder):
        drugs[row["DDInterID_A"]] = row["Drug_A"]
        drugs[row["DDInterID_B"]] = row["Drug_B"]
    names = {n.lower(): i for i, n in db.execute(
        select(Ingredient.id, Ingredient.canonical_name).where(Ingredient.base_moiety_id.is_(None)))}
    names |= {a.lower(): i for i, a in db.execute(select(IngredientAlias.ingredient_id, IngredientAlias.alias))
              if a.lower() not in names}
    canon = dict(db.execute(select(Ingredient.id, Ingredient.canonical_name)).all())
    rows = [{"ddinter_id": d, "ddinter_name": n, "ingredient": canon[names[n.lower()]], "verified": "no"}
            for d, n in sorted(drugs.items()) if n.lower() in names]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["ddinter_id", "ddinter_name", "ingredient", "verified"])
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def import_rules(db: Session, folder: Path, version: str, mapping: Path = MAPPING) -> dict:
    ids = {n: i for i, n in db.execute(select(Ingredient.id, Ingredient.canonical_name))}
    with mapping.open(newline="", encoding="utf-8") as fh:
        for m in csv.DictReader(fh):
            if m["verified"].strip().lower() != "yes":
                continue
            if m["ingredient"] not in ids:
                raise SystemExit(f"mapping: unknown ingredient {m['ingredient']!r}")
            if not db.scalars(select(ExternalId).filter_by(system=SOURCE, code=m["ddinter_id"])).first():
                db.add(ExternalId(ingredient_id=ids[m["ingredient"]], system=SOURCE, code=m["ddinter_id"]))
    db.flush()
    linked = dict(db.execute(select(ExternalId.code, ExternalId.ingredient_id).where(ExternalId.system == SOURCE)).all())
    v2 = version.startswith("2")
    citation, url = (CITATION2, URL2) if v2 else (CITATION, URL)
    dv = db.scalars(select(DatasetVersion).filter_by(source=SOURCE, version=version)).first()
    if not dv:
        dv = DatasetVersion(source=SOURCE, version=version, licence_note=(
            f"{citation}. Licence {LICENCE} (https://ddinter.scbdd.com/terms/): non-commercial, credit DDInter, "
            "share copies under the same licence."))
        db.add(dv)
        db.flush()
    stats = {"imported": 0, "updated": 0, "skipped_unlinked": 0, "skipped_existing": 0, "skipped_self": 0, "conflicting_levels": 0}
    # The same pair appears in several ATC files, sometimes with different levels: keep the most severe known one.
    pairs: dict[tuple, dict] = {}
    for row in read_rows(folder):
        level = row["Level"].lower()
        if level not in LEVELS:
            raise SystemExit(f"Unknown Level {row['Level']!r}")
        a, b = linked.get(row["DDInterID_A"]), linked.get(row["DDInterID_B"])
        if a is None or b is None:
            stats["skipped_unlinked"] += 1
            continue
        if a == b:
            stats["skipped_self"] += 1
            continue
        key = tuple(sorted((a, b)))
        ids = ":".join(sorted((row["DDInterID_A"], row["DDInterID_B"]), key=lambda x: int(x[7:])))
        seen = pairs.setdefault(key, {"level": level, "id": ids, "levels": set()})
        seen["levels"].add(level)
        if LEVELS[level] < LEVELS[seen["level"]]:
            seen["level"] = level
    # One query for all stored DDInter rules, not one per pair (a per-pair query also flushes every pending insert).
    stored = {(r.subject_a_id, r.subject_b_id): r for r in db.scalars(select(InteractionRule).filter_by(
        subject_a_type="ingredient", subject_b_type="ingredient", source=SOURCE))}
    for (a, b), p in pairs.items():
        existing = stored.get((a, b))
        if existing and existing.dataset_version_id == dv.id:
            stats["skipped_existing"] += 1
            continue
        conflict = len(p["levels"] - {"unknown"}) > 1
        stats["conflicting_levels"] += conflict
        values = dict(
            severity=p["level"],
            management=MANAGEMENT + (" DDInter files list different severities for this pair; the highest is shown."
                                     if conflict else ""),
            source_record_id=p["id"], dataset_version_id=dv.id, citation_text=citation, citation_url=url)
        if existing:  # a newer DDInter version replaces the older record for the same pair
            for k, v in values.items():
                setattr(existing, k, v)
            stats["updated"] += 1
            continue
        db.add(InteractionRule(
            subject_a_type="ingredient", subject_a_id=a, subject_b_type="ingredient", subject_b_id=b,
            evidence_level=None, clinical_relevance=None, mechanism=None, source=SOURCE,
            review_status="UNREVIEWED", licence=LICENCE, **values))
        stats["imported"] += 1
    db.flush()
    db.commit()
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["suggest", "import", "fetch2"])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--version", default="unknown")
    args = ap.parse_args()
    if args.command == "fetch2":
        print(f"wrote {fetch2(args.folder)} DDInter 2.0 rows to {args.folder}")
    elif args.command == "suggest":
        with SessionLocal() as s:
            print(f"wrote {suggest(s, args.folder)} suggestions to {MAPPING}; set verified=yes after checking")
    else:
        with SessionLocal() as s:
            print(import_rules(s, args.folder, args.version))
