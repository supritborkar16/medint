"""Import the scraped 1mg catalogue (medicines.csv, otc_list.csv + otc_details.csv) as bulk products.

Data note: these files were scraped from 1mg.com, whose terms of use forbid scraping. The project owner chose to
publish them anyway (Dec 2026). Every row is tagged source=TATA_1MG_SCRAPE so it can be removed in one statement:
    DELETE FROM product WHERE source = 'TATA_1MG_SCRAPE';

medicines.csv: each composition part is linked to an ingredient by EXACT name or alias only (no fuzzy guesses).
Names the catalogue does not know become new ingredients. Fully parsed products get AUTO_MAPPED, which the checker
runs on but labels as "not verified". OTC rows have free-text ingredients, so they stay UNVERIFIED (unable to assess);
every product in otc_list.csv is imported, with ingredients and maker from otc_details.csv where it has them.
Brands already in the catalogue (same search_name) are skipped.

  python -m medbuddy_interactions.import_1mg "C:/path/to/Scraping"
"""
import csv
import re
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .composition import parse
from .db import SessionLocal
from .matching import normalise
from .models import AUTO_MAPPED, UNVERIFIED, DatasetVersion, Ingredient, IngredientAlias, Product, ProductIngredient

SOURCE, VERSION = "TATA_1MG_SCRAPE", "2026-12-05"
LICENCE = "Scraped from 1mg.com on 2026-12-04/05. 1mg's terms forbid scraping; not licensed for reuse."
CHUNK = 2000

# pack-size word -> (dosage_form, route). Route "oral" lets duplicate doses be summed; others never are.
_FORMS = [
    (r"tablets?|capsules?|syrup|suspension|granules?|expectorant|sachets?|chewable|lozenges?", "oral"),
    (r"injections?|infusion|vials?|ampoules?|prefilled", "parenteral"),
    (r"creams?|gels?|ointments?|lotions?|soaps?|shampoos?|wash|dusting|paste", "topical"),
    (r"inhalers?|respules|rotacaps?|transcaps?", "inhalation"),
    (r"drops?|sprays?|solution|liquid|powder|suppositor(?:y|ies)|kit|patch", "other"),
]


def form_route(pack_size: str) -> tuple[str, str]:
    """'strip of 10 tablet mr' -> ('tablet', 'oral'). Unknown packs -> (last word or 'unknown', 'unknown')."""
    t = (pack_size or "").lower()
    # The last form word wins: "vial of 10 ml Injection" is an injection, not a vial.
    hits = [(m.start(), m[1], route) for pattern, route in _FORMS for m in re.finditer(rf"\b({pattern})\b", t)]
    if hits:
        _, form, route = max(hits)
        form = re.sub(r"ies$", "y", form)
        return (form[:-1] if form.endswith("s") and not form.endswith("ss") else form), route
    return (t.split()[-1] if t.split() else "unknown")[:50], "unknown"


# "<known ingredient> <salt words>" is that ingredient: "dextromethorphan hydrobromide", "zinc sulphate monohydrate".
SALT_WORDS = set("""hydrochloride hcl hydrobromide sodium potassium sulphate sulfate citrate carbonate gluconate
    monohydrate dihydrate trihydrate oxide hydroxide chloride phosphate fumarate maleate besylate besilate mesylate
    tartrate succinate acetate bisulfate bisulphate lactate bicarbonate glycinate bisglycinate orotate aspartate
    picolinate ascorbate dioxide""".split())
SYNONYMS = {"methylergometrine": "methylergonovine", "potassium clavulanate": "clavulanic acid"}


def _known(n: str, by_name: dict[str, int]) -> int | None:
    if n in by_name:
        return by_name[n]
    if SYNONYMS.get(n) in by_name:
        return by_name[SYNONYMS[n]]
    if n.startswith(("ferrous ", "ferric ")) and "iron" in by_name:
        return by_name["iron"]
    words = n.split()
    for k in range(len(words) - 1, 0, -1):
        head = " ".join(words[:k])
        if head in by_name and all(w in SALT_WORDS for w in words[k:]):
            return by_name[head]
    return None


def _amount(a):
    return a if a is not None and a < 1e7 else None  # Numeric(10,3) limit; huge counts are not doses anyway


def _insert_products(db: Session, rows: list[dict]) -> dict[tuple, int]:
    """Insert in chunks, skipping identity clashes. Returns {(brand, form, route, maker): id} for inserted rows."""
    ids = {}
    for i in range(0, len(rows), CHUNK):
        stmt = (insert(Product).values(rows[i:i + CHUNK]).on_conflict_do_nothing(constraint="uq_product_identity")
                .returning(Product.id, Product.brand_name, Product.dosage_form, Product.route, Product.manufacturer))
        for pid, b, f, r, m in db.execute(stmt):
            ids[(b, f, r, m)] = pid
    return ids


def import_medicines(db: Session, path: Path, known: set[str]) -> dict:
    by_name = {n.lower(): i for n, i in db.execute(select(Ingredient.canonical_name, Ingredient.id))}
    by_name |= {a.lower(): i for a, i in db.execute(select(IngredientAlias.alias, IngredientAlias.ingredient_id))
                if a.lower() not in by_name}
    products, links, new_ings = [], {}, 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            name = r["name"].strip()[:200]
            sn = normalise(name)[:200]
            if not name or sn in known:
                continue
            known.add(sn)
            form, route = form_route(r["pack_size"])
            maker = r["manufacturer"].strip()[:200] or None
            parts = parse(r["composition"])
            mapped = []
            for p in parts:
                n = " ".join(p["name"].lower().split())[:200]
                if not n:
                    mapped = None
                    break
                iid = _known(n, by_name)
                if iid is None:
                    ing = Ingredient(canonical_name=n, system="allopathic")
                    db.add(ing)
                    db.flush()
                    iid = by_name[n] = ing.id
                    new_ings += 1
                mapped.append((iid,_amount(p["amount"]), (p["unit"] or None) and p["unit"][:20]))
            ok = bool(parts) and mapped is not None
            products.append({"brand_name": name, "search_name": sn, "dosage_form": form, "route": route,
                             "manufacturer": maker, "strength_text": None, "composition_text": r["composition"],
                             "verification_status": AUTO_MAPPED if ok else UNVERIFIED, "source": SOURCE})
            if ok:
                links[(name, form, route, maker)] = mapped
    ids = _insert_products(db, products)
    pi_rows = []
    for key, mapped in links.items():
        if key in ids:
            seen = set()
            for iid, amount, unit in mapped:
                if iid not in seen:  # a composition naming one ingredient twice keeps the first
                    seen.add(iid)
                    pi_rows.append({"product_id": ids[key], "ingredient_id": iid, "amount": amount, "unit": unit})
    for i in range(0, len(pi_rows), CHUNK * 2):
        db.execute(insert(ProductIngredient).values(pi_rows[i:i + CHUNK * 2]))
    return {"medicines": len(ids), "auto_mapped": sum(1 for k in links if k in ids), "new_ingredients": new_ings}


def import_otc(db: Session, folder: Path, known: set[str]) -> int:
    details = {}
    with (folder / "otc_details.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            details[r["url"]] = r
    products = []
    with (folder / "otc_list.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            # Listed products the detail scraper has not reached yet still go in, without ingredients or maker.
            d = details.pop(r["url"], None) or {"manufacturer": "", "ingredients": ""}
            name = r["name"].strip()[:200]
            sn = normalise(name)[:200]
            if not name or sn in known:
                continue
            known.add(sn)
            form, route = form_route(r["pack_size"])
            products.append({"brand_name": name, "search_name": sn, "dosage_form": form, "route": route,
                             "manufacturer": d["manufacturer"].strip()[:200] or None, "strength_text": None,
                             "composition_text": (d["ingredients"] or "").strip()[:4000] or None,
                             "verification_status": UNVERIFIED, "source": SOURCE})
    return len(_insert_products(db, products))


def run(db: Session, folder: Path) -> dict:
    if not db.scalars(select(DatasetVersion).filter_by(source=SOURCE, version=VERSION)).first():
        db.add(DatasetVersion(source=SOURCE, version=VERSION, licence_note=LICENCE))
    known = set(db.scalars(select(Product.search_name)))
    out = import_medicines(db, folder / "medicines.csv", known)
    out["otc"] = import_otc(db, folder, known)
    db.commit()
    return out


if __name__ == "__main__":
    with SessionLocal() as s:
        print(run(s, Path(sys.argv[1])))
