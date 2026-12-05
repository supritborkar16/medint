"""Medicine matching: normalise -> exact (brand or ingredient alias) -> pg_trgm fuzzy, top `limit`.

Results are suggestions only; match_type tells the page whether they are exact or closest-looking guesses.
The user picks the exact product.
"""
import re

from sqlalchemy import case, func, literal, literal_column, or_, select, text
from sqlalchemy.orm import Session

from .models import COMPACT_SQL, Ingredient, IngredientAlias, Product, ProductIngredient

_NOISE = {"tablet", "tablets", "tab", "tabs", "capsule", "capsules", "cap", "caps", "ip", "bp", "usp",
          "mg", "mcg", "ml", "syrup", "strip", "churna", "powder"}


def normalise(text: str) -> str:
    t = text.lower()
    t = re.sub(r"(\d)\s*(mg|mcg|ml)\b", r"\1", t)  # "650mg" -> "650"
    t = re.sub(r"[^a-z0-9.%]+", " ", t)  # "Pan-D" -> "pan d"; never merges it with "pan"
    return " ".join(w for w in t.split() if w not in _NOISE)


COMPACT_NAME = literal_column(COMPACT_SQL)  # literal, not bound, so the planner matches the expression index


def compact(normalised: str) -> str:
    return re.sub(r"[ .]", "", normalised)


def _ingredient_ids(db: Session, n: str, fuzzy: bool, base: bool = True) -> dict[int, float]:
    """Base-moiety ids (or, with base=False, the matched ingredient's own id) whose name or alias matches, scored."""
    names = (select(Ingredient.id.label("iid"), func.lower(Ingredient.canonical_name).label("name"))
             .union_all(select(IngredientAlias.ingredient_id, func.lower(IngredientAlias.alias))).subquery())
    if fuzzy:
        score = func.greatest(func.similarity(names.c.name, n), func.word_similarity(n, names.c.name))
        q = select(names.c.iid, score).where(score > 0.6)
    else:
        q = select(names.c.iid, literal(1.0)).where(names.c.name == n)
    hits = db.execute(q).all()
    ings = {i.id: i for i in db.scalars(select(Ingredient).where(Ingredient.id.in_({iid for iid, _ in hits})))}
    out: dict[int, float] = {}
    for iid, s in hits:
        key = ings[iid].base_id if base else iid
        out[key] = max(out.get(key, 0), float(s))
    return out


def _products_with(db: Session, base_ids: dict[int, float]) -> dict[int, float]:
    if not base_ids:
        return {}
    rows = db.execute(
        select(ProductIngredient.product_id, Ingredient.id, Ingredient.base_moiety_id)
        .join(Ingredient, Ingredient.id == ProductIngredient.ingredient_id)
        .where(or_(Ingredient.id.in_(base_ids), Ingredient.base_moiety_id.in_(base_ids))))
    out: dict[int, float] = {}
    for pid, iid, base in rows:
        out[pid] = max(out.get(pid, 0), base_ids[base or iid])
    return out


def search(db: Session, query: str, limit: int = 5) -> list[dict]:
    n = normalise(query)
    if len(n) < 2:
        return []
    # 1-2. Exact: brand name, or a product containing an ingredient called exactly this.
    exact = {p: 1.0 for p in db.scalars(select(Product.id).where(Product.search_name == n))}
    exact |= {p: 0.99 for p in _products_with(db, _ingredient_ids(db, n, fuzzy=False)) if p not in exact}
    match_type = "exact"
    scores = exact
    if not exact:
        # 3. Fuzzy: brand trigram/prefix similarity, plus products containing fuzzily-matched ingredients.
        match_type = "fuzzy"
        # Index-friendly form of "similarity or word_similarity > 0.3, or prefix" (GIN trigram index on search_name).
        db.execute(text("SET LOCAL pg_trgm.word_similarity_threshold = 0.3"))
        prefix = Product.search_name.startswith(n, autoescape=True)
        # Spaces and dots ignored, so "liv52" finds "Liv. 52" (same expression as ix_product_search_compact_trgm).
        cq = compact(n)
        score = (func.greatest(func.similarity(Product.search_name, n), func.word_similarity(n, Product.search_name),
                               func.word_similarity(cq, COMPACT_NAME))
                 + case((prefix, 0.3), else_=0)
                 + case((func.strpos(COMPACT_NAME, cq) > 0, 0.3), else_=0)).label("s")  # typed text found whole
        scores = {pid: float(s) for pid, s in db.execute(
            select(Product.id, score)
            .where(or_(Product.search_name.op("%")(n), Product.search_name.op("%>")(n), prefix,
                       COMPACT_NAME.op("%>")(cq)))
            .order_by(score.desc(), Product.id).limit(limit * 4))}  # ties: seed rows first (lowest ids)
        for pid, s in _products_with(db, _ingredient_ids(db, n, fuzzy=True)).items():
            scores[pid] = max(scores.get(pid, 0), s * 0.9)
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])[:limit]
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_([pid for pid, _ in ranked])))}
    return [{**product_out(products[pid]), "match_type": match_type, "score": round(s, 3)} for pid, s in ranked]


def product_out(p: Product) -> dict:
    return {
        "id": p.id, "brand_name": p.brand_name, "strength_text": p.strength_text, "dosage_form": p.dosage_form,
        "route": p.route, "manufacturer": p.manufacturer, "verification_status": p.verification_status,
        "composition_text": p.composition_text, "source": p.source,
        "ingredients": [{"ingredient_id": pi.ingredient_id, "name": pi.ingredient.canonical_name,
                         "system": pi.ingredient.system,
                         "amount": float(pi.amount) if pi.amount is not None else None,
                         "unit": pi.unit, "part_used": pi.part_used} for pi in p.ingredients],
    }
