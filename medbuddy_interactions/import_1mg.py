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
  python -m medbuddy_interactions.import_1mg relink     (re-parse stored compositions after a parser fix)
  python -m medbuddy_interactions.import_1mg enrich "C:/path/to/Scraping/dataset/products.jsonl"
                                                       (fill system/category/price/pack/uses from the cleaned dataset)
"""
import csv
import json
import re
import sys
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .composition import parse
from .db import SessionLocal
from .matching import normalise
from .models import AUTO_MAPPED, UNVERIFIED, DatasetVersion, Ingredient, IngredientAlias, Product, ProductIngredient

SOURCE, VERSION = "TATA_1MG_SCRAPE", "2026-12-08"
LICENCE = "Scraped from 1mg.com on 2026-12-04/08. 1mg's terms forbid scraping; not licensed for reuse."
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


def _variants(n: str) -> list[str]:
    """Names to try, cleaned pieces first and the raw full name last, so an earlier bad import of the full name
    ('paracetamol/acetaminophen') never wins over the real ingredient ('paracetamol').
    'vitamin b6 (pyridoxine)' -> 'vitamin b6', 'pyridoxine', itself."""
    bare = re.sub(r"\s*\([^()]*\)", "", n).strip()
    out = []
    for x in [bare] + [x.strip() for x in re.findall(r"\(([^()]*)\)", n)]:
        for y in [s.strip() for s in x.split("/")] + [x]:
            if y and y not in out:
                out.append(y)
    return out + ([n] if n not in out else [])


def _ingredient_for(db: Session, n: str, by_name: dict[str, int]) -> tuple[int, bool]:
    """(ingredient id, created?) for one composition name. Exact name/alias/salt matches only, never fuzzy."""
    for v in _variants(n):
        iid = _known(v, by_name)
        if iid is not None:
            return iid, False
    # qualifier and synonyms dropped: 'progesterone (natural micronized)' -> 'progesterone'
    canonical = re.sub(r"\s*\([^()]*\)", "", n).split("/")[0].strip() or n
    if canonical in by_name:
        return by_name[canonical], False
    ing = Ingredient(canonical_name=canonical[:200], system="allopathic")
    db.add(ing)
    db.flush()
    by_name[canonical] = ing.id
    return ing.id, True


def _map_parts(db: Session, parts: list[dict], by_name: dict[str, int]) -> tuple[list | None, int]:
    """[(ingredient_id, amount, unit)] for a parsed composition, or None if a part has no name; plus new count."""
    mapped, new = [], 0
    for p in parts:
        n = " ".join(p["name"].lower().split())[:200]
        if not n:
            return None, new
        iid, created = _ingredient_for(db, n, by_name)
        new += created
        mapped.append((iid, _amount(p["amount"]), (p["unit"] or None) and p["unit"][:20]))
    return (mapped if parts else None), new


def _link_rows(pid: int, mapped: list) -> list[dict]:
    seen, rows = set(), []
    for iid, amount, unit in mapped:
        if iid not in seen:  # a composition naming one ingredient twice keeps the first
            seen.add(iid)
            rows.append({"product_id": pid, "ingredient_id": iid, "amount": amount, "unit": unit})
    return rows


def _name_index(db: Session) -> dict[str, int]:
    by_name = {n.lower(): i for n, i in db.execute(select(Ingredient.canonical_name, Ingredient.id))}
    by_name |= {a.lower(): i for a, i in db.execute(select(IngredientAlias.alias, IngredientAlias.ingredient_id))
                if a.lower() not in by_name}
    return by_name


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
    by_name = _name_index(db)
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
            mapped, new = _map_parts(db, parse(r["composition"]), by_name)
            new_ings += new
            ok = mapped is not None
            products.append({"brand_name": name, "search_name": sn, "dosage_form": form, "route": route,
                             "manufacturer": maker, "strength_text": None, "composition_text": r["composition"],
                             "verification_status": AUTO_MAPPED if ok else UNVERIFIED, "source": SOURCE})
            if ok:
                links[(name, form, route, maker)] = mapped
    ids = _insert_products(db, products)
    pi_rows = [row for key, mapped in links.items() if key in ids for row in _link_rows(ids[key], mapped)]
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


def _record_version(db: Session) -> None:
    if not db.scalars(select(DatasetVersion).filter_by(source=SOURCE, version=VERSION)).first():
        db.add(DatasetVersion(source=SOURCE, version=VERSION, licence_note=LICENCE))


def run(db: Session, folder: Path) -> dict:
    _record_version(db)
    known = set(db.scalars(select(Product.search_name)))
    out = import_medicines(db, folder / "medicines.csv", known)
    out["otc"] = import_otc(db, folder, known)
    db.commit()
    return out


def relink(db: Session) -> dict:
    """Re-parse every AUTO_MAPPED product's stored composition and replace its ingredient links (after parser
    fixes), then delete ingredients nothing refers to any more (no product, rule, alias, class, salt or external ID)."""
    by_name = _name_index(db)
    rows = db.execute(select(Product.id, Product.composition_text)
                      .where(Product.source == SOURCE, Product.verification_status == AUTO_MAPPED)).all()
    pi_rows, new = [], 0
    for pid, comp in rows:
        mapped, n = _map_parts(db, parse(comp), by_name)
        new += n
        if mapped:
            pi_rows += _link_rows(pid, mapped)
    db.execute(text("DELETE FROM product_ingredient pi USING product p WHERE pi.product_id = p.id "
                    "AND p.source = :s AND p.verification_status = 'AUTO_MAPPED'"), {"s": SOURCE})
    for i in range(0, len(pi_rows), CHUNK * 2):
        db.execute(insert(ProductIngredient).values(pi_rows[i:i + CHUNK * 2]))
    removed = db.execute(text("""
        DELETE FROM ingredient i WHERE i.base_moiety_id IS NULL
          AND NOT EXISTS (SELECT 1 FROM product_ingredient x WHERE x.ingredient_id = i.id)
          AND NOT EXISTS (SELECT 1 FROM ingredient_alias x WHERE x.ingredient_id = i.id)
          AND NOT EXISTS (SELECT 1 FROM ingredient_class x WHERE x.ingredient_id = i.id)
          AND NOT EXISTS (SELECT 1 FROM external_id x WHERE x.ingredient_id = i.id)
          AND NOT EXISTS (SELECT 1 FROM ingredient s WHERE s.base_moiety_id = i.id)
          AND NOT EXISTS (SELECT 1 FROM interaction_rule r WHERE (r.subject_a_type = 'ingredient' AND r.subject_a_id = i.id)
                                                            OR (r.subject_b_type = 'ingredient' AND r.subject_b_id = i.id))
        RETURNING i.id""")).all()
    db.commit()
    return {"products": len(rows), "links": len(pi_rows), "new_ingredients": new, "removed_ingredients": len(removed)}


_CAT_COLS = ["sn", "maker", "catalogue_id", "system", "category", "subcategory", "pack_size", "price_inr",
             "rx_required", "uses", "ingredients", "manufacturer"]
_SET_DISPLAY = """catalogue_id = c.catalogue_id, system = c.system, category = c.category, subcategory = c.subcategory,
    pack_size = c.pack_size, price_inr = c.price_inr, rx_required = c.rx_required, uses = c.uses,
    composition_text = CASE WHEN p.source = :s THEN COALESCE(p.composition_text, c.ingredients) ELSE p.composition_text END,
    manufacturer = CASE WHEN p.source = :s THEN COALESCE(p.manufacturer, c.manufacturer) ELSE p.manufacturer END"""


def _maker_key(m: str | None) -> str:
    return " ".join((m or "").lower().split())


def enrich(db: Session, path: Path) -> dict:
    """Fill the display-only catalogue columns from the cleaned dataset (one JSON product per line). A product
    matches on search_name + manufacturer, else on search_name when exactly one dataset row has that name (a name
    shared by several makers is never guessed). For 1mg rows it also fills ingredients/maker the first import lacked.
    Ingredient links, verification status and names are never changed."""
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            rows.append((normalise(r["name"][:200])[:200], _maker_key(r["manufacturer"]), r["id"], r["system"],
                         r["category"][:100], (r["subcategory"] or "")[:200] or None, (r["pack_size"] or "")[:200] or None,
                         r["price_inr"], r["rx_required"], json.dumps(r["uses"], ensure_ascii=False) if r["uses"] else None,
                         (r["ingredients"] or "")[:4000] or None, (r["manufacturer"] or "")[:200] or None))
    db.execute(text("""CREATE TEMP TABLE cat (sn text, maker text, catalogue_id bigint, system text, category text,
        subcategory text, pack_size text, price_inr numeric(10,2), rx_required boolean, uses jsonb, ingredients text,
        manufacturer text) ON COMMIT DROP"""))
    with db.connection().connection.cursor() as cur, cur.copy(f"COPY cat ({', '.join(_CAT_COLS)}) FROM STDIN") as cp:
        for row in rows:
            cp.write_row(row)
    db.execute(text("CREATE INDEX ON cat (sn, maker)"))
    db.execute(text("ANALYZE cat"))
    by_maker = db.execute(text(f"""UPDATE product p SET {_SET_DISPLAY}
        FROM cat c WHERE p.search_name = c.sn AND c.maker <> '' AND lower(regexp_replace(p.manufacturer, '[[:space:]]+', ' ', 'g')) = c.maker"""),
        {"s": SOURCE}).rowcount
    by_name = db.execute(text(f"""UPDATE product p SET {_SET_DISPLAY}
        FROM (SELECT * FROM cat WHERE sn IN (SELECT sn FROM cat GROUP BY sn HAVING count(*) = 1)) c
        WHERE p.catalogue_id IS NULL AND p.search_name = c.sn"""), {"s": SOURCE}).rowcount
    _record_version(db)
    db.commit()
    return {"dataset_rows": len(rows), "matched_by_name_and_maker": by_maker, "matched_by_unique_name": by_name}


if __name__ == "__main__":
    with SessionLocal() as s:
        cmd = sys.argv[1]
        print(relink(s) if cmd == "relink" else enrich(s, Path(sys.argv[2])) if cmd == "enrich" else run(s, Path(cmd)))
