"""DDInter importer.

Header checked against the real downloads (DDInter 1.0, last update 2020-09-04; 8 files, one per ATC group A B D
H L P R V; levels Major/Moderate/Minor/Unknown). The importer still refuses any file whose header differs.
Licence: CC BY-NC-SA 4.0 (https://ddinter.scbdd.com/terms/). Non-commercial use with credit; any shared copy of
the data keeps the same licence. Every imported rule carries the licence and source line.

  python -m medbuddy_interactions.ddinter suggest  ../data/raw/ddinter            -> writes data/ddinter_mapping.csv
  (hand-check the file; set verified=yes on rows that are the same molecule)
  python -m medbuddy_interactions.ddinter import   ../data/raw/ddinter --version 1.0-2020-09-04

Only drugs mapped in ddinter_mapping.csv with verified=yes are linked, and only rules where both drugs are
linked are imported. Unlinked pairs are counted, never guessed.
"""
import argparse
import csv
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import SessionLocal
from .models import DatasetVersion, ExternalId, Ingredient, IngredientAlias, InteractionRule

HEADER = ["DDInterID_A", "Drug_A", "DDInterID_B", "Drug_B", "Level"]
LEVELS = {"major": 0, "moderate": 1, "minor": 2, "unknown": 3}  # lower = more severe
LICENCE = "CC BY-NC-SA 4.0"
CITATION = "DDInter 1.0 (last update 2020-09-04), ddinter.scbdd.com"
URL = "https://ddinter.scbdd.com/"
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
    dv = db.scalars(select(DatasetVersion).filter_by(source=SOURCE, version=version)).first()
    if not dv:
        dv = DatasetVersion(source=SOURCE, version=version, licence_note=(
            f"{CITATION}. Licence {LICENCE} (https://ddinter.scbdd.com/terms/): non-commercial, credit DDInter, "
            "share copies under the same licence."))
        db.add(dv)
        db.flush()
    stats = {"imported": 0, "skipped_unlinked": 0, "skipped_existing": 0, "skipped_self": 0, "conflicting_levels": 0}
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
    for (a, b), p in pairs.items():
        exists = db.scalar(select(func.count()).select_from(InteractionRule).filter_by(
            subject_a_type="ingredient", subject_a_id=a, subject_b_type="ingredient", subject_b_id=b, source=SOURCE))
        if exists:
            stats["skipped_existing"] += 1
            continue
        conflict = len(p["levels"] - {"unknown"}) > 1
        stats["conflicting_levels"] += conflict
        db.add(InteractionRule(
            subject_a_type="ingredient", subject_a_id=a, subject_b_type="ingredient", subject_b_id=b,
            severity=p["level"], evidence_level=None, clinical_relevance=None, mechanism=None,
            management=MANAGEMENT + (" DDInter files list different severities for this pair; the highest is shown."
                                     if conflict else ""),
            source=SOURCE, source_record_id=p["id"], dataset_version_id=dv.id, review_status="UNREVIEWED",
            citation_text=CITATION, citation_url=URL, licence=LICENCE))
        stats["imported"] += 1
    db.flush()
    db.commit()
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["suggest", "import"])
    ap.add_argument("folder", type=Path)
    ap.add_argument("--version", default="unknown")
    args = ap.parse_args()
    with SessionLocal() as s:
        if args.command == "suggest":
            print(f"wrote {suggest(s, args.folder)} suggestions to {MAPPING}; set verified=yes after checking")
        else:
            print(import_rules(s, args.folder, args.version))
