"""check_interactions: deterministic lookup against stored, sourced rules. Never says "safe".

Outcomes: INTERACTION_FOUND | NO_INTERACTION_FOUND_IN_CHECKED_SOURCES | UNABLE_TO_ASSESS
"""
import re
from itertools import combinations

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session, selectinload

from .alerts import group_by_pair, product_warnings, tier
from .models import AUTO_MAPPED, VERIFIED, DatasetVersion, DrugClass, Ingredient, InteractionRule, Product

FOUND = "INTERACTION_FOUND"
NONE_FOUND = "NO_INTERACTION_FOUND_IN_CHECKED_SOURCES"
UNABLE = "UNABLE_TO_ASSESS"
_SEVERITY_ORDER = {"major": 0, "moderate": 1, "minor": 2, "unknown": 3}


_SUPPLEMENT_CLASSES = {"Vitamins", "Mineral supplements", "Iron preparations"}
# shortcut: name pattern for 1mg ingredients that carry no drug class yet; replace with ATC classes when mapped.
_SUPPLEMENT_NAME = re.compile(r"vitamin|zinc|calcium|iron|ferrous|magnesium|copper|manganese|selenium|chromium|"
                              r"iodine|molybdenum|phosphorus|folic|biotin|niacin|riboflavin|thiamine|pyridoxine|"
                              r"cobalamin|tocopher|calciferol|ascorbic|lycopene|pantothen|boron|omega")


def _kind(ing: Ingredient) -> str:
    """'medicine' or 'supplement' (vitamin/mineral): repeated supplements usually matter less than repeated drugs."""
    if {c.name for c in ing.classes} & _SUPPLEMENT_CLASSES or _SUPPLEMENT_NAME.search(ing.canonical_name):
        return "supplement"
    return "medicine"


def _num(x):
    return float(x) if x is not None else None


def check_interactions(db: Session, products: list[Product], new: Product | None = None) -> dict:
    """Check `products`. With `new`, only pairs (new, each of products) are checked: n-1 pairs, not all."""
    everyone = products + ([new] if new else [])
    unable = [p for p in everyone if p.verification_status not in (VERIFIED, AUTO_MAPPED) or not p.ingredients]
    ok = [p for p in everyone if p not in unable]
    pairs = [(new, p) for p in products] if new else list(combinations(everyone, 2))
    pairs = [(p, q) for p, q in pairs if p in ok and q in ok and p.id != q.id]

    # Base moieties per product (losartan, not losartan potassium).
    bases = {p.id: {pi.ingredient.base_id: pi for pi in p.ingredients} for p in ok}
    base_ids = {b for d in bases.values() for b in d}
    base_ings = {i.id: i for i in db.scalars(
        select(Ingredient).where(Ingredient.id.in_(base_ids)).options(selectinload(Ingredient.classes)))}

    def subjects(base_id):
        return [("ingredient", base_id)] + [("class", c.id) for c in base_ings[base_id].classes]

    # Duplicate ingredients: same base moiety in two products of a checked pair.
    dup: dict[int, dict[int, object]] = {}
    for p, q in pairs:
        for b in bases[p.id].keys() & bases[q.id].keys():
            dup.setdefault(b, {})[p.id] = (p, bases[p.id][b])
            dup[b][q.id] = (q, bases[q.id][b])
    duplicates = []
    for b, entries in dup.items():
        rows = [{"product_id": p.id, "brand_name": p.brand_name, "route": p.route,
                 "ingredient": pi.ingredient.canonical_name, "amount": _num(pi.amount), "unit": pi.unit}
                for p, pi in entries.values()]
        units = {r["unit"] for r in rows}
        same = len(units) == 1 and all(r["amount"] is not None for r in rows) and all(r["route"] == "oral" for r in rows)
        duplicates.append({"ingredient_id": b, "ingredient": base_ings[b].canonical_name, "products": rows,
                           "kind": _kind(base_ings[b]),
                           # Sum of listed strengths only: the schedule (units per dose, timing) is not known.
                           "total_per_dose": {"amount": sum(r["amount"] for r in rows), "unit": units.pop()}
                           if same else None,
                           "source": {"source": "MEDBUDDY_CATALOGUE", "note": "Product compositions"}})
    duplicates.sort(key=lambda d: (d["kind"] != "medicine", d["ingredient"]))

    # Interactions: every (subject of x, subject of y) key, looked up in one query.
    wanted: dict[tuple, list] = {}
    for p, q in pairs:
        for x in bases[p.id]:
            for y in bases[q.id]:
                if x == y:
                    continue  # same moiety is a duplicate, not an interaction
                for sa in subjects(x):
                    for sb in subjects(y):
                        key = tuple(sa + sb) if sa <= sb else tuple(sb + sa)
                        wanted.setdefault(key, []).append((p, x, q, y))
    rules = db.scalars(select(InteractionRule).where(tuple_(
        InteractionRule.subject_a_type, InteractionRule.subject_a_id,
        InteractionRule.subject_b_type, InteractionRule.subject_b_id).in_(list(wanted)))).all() if wanted else []

    class_names = dict(db.execute(select(DrugClass.id, DrugClass.name)).all())
    seen, interactions = set(), []
    for r in rules:
        for p, x, q, y in wanted[(r.subject_a_type, r.subject_a_id, r.subject_b_type, r.subject_b_id)]:
            k = (r.id, frozenset([(p.id, x), (q.id, y)]))
            if k in seen:
                continue
            seen.add(k)
            interactions.append({
                "rule_id": r.id,
                "a": {"product_id": p.id, "brand_name": p.brand_name, "route": p.route,
                      "ingredient": base_ings[x].canonical_name},
                "b": {"product_id": q.id, "brand_name": q.brand_name, "route": q.route,
                      "ingredient": base_ings[y].canonical_name},
                "matched_on": [_subject_name(t, i, base_ings, class_names) for t, i in
                               ((r.subject_a_type, r.subject_a_id), (r.subject_b_type, r.subject_b_id))],
                # False when either product's ingredients were auto-matched from a listing, not checked by a person.
                "composition_verified": p.verification_status == VERIFIED and q.verification_status == VERIFIED,
                "severity": r.severity, "alert_tier": tier(r.severity), "evidence_level": r.evidence_level,
                "clinical_relevance": r.clinical_relevance, "mechanism": r.mechanism, "management": r.management,
                "source": {"source": r.source, "source_record_id": r.source_record_id,
                           "dataset_version": r.dataset_version.version, "review_status": r.review_status,
                           "citation_text": r.citation_text, "citation_url": r.citation_url, "pmid": r.pmid,
                           "licence": r.licence, "reviewed_by": r.reviewed_by,
                           "reviewed_on": r.reviewed_on.isoformat() if r.reviewed_on else None},
            })
    interactions.sort(key=lambda f: (_SEVERITY_ORDER.get(f["severity"], 9), f["a"]["brand_name"]))

    outcome = FOUND if interactions else UNABLE if unable else NONE_FOUND
    return {
        "outcome": outcome,
        "checked_products": [{"id": p.id, "brand_name": p.brand_name, "verification_status": p.verification_status,
                              "source": p.source} for p in everyone],
        "new_product_id": new.id if new else None,
        "pairs_checked": len(pairs),
        "interactions": interactions,
        # One entry per medicine pair, most cautious severity across sources; the page shows "serious" pairs loudly
        # and the rest in a quieter list (alerts.py).
        "pairs": group_by_pair(interactions),
        "duplicates": duplicates,
        # Notes about a product itself (herbo-mineral, piperine): not interactions, so the outcome ignores them.
        "product_warnings": product_warnings([
            {"product_id": p.id, "brand_name": p.brand_name,
             "ingredients": [base_ings[b].canonical_name for b in bases[p.id]]} for p in ok]),
        "unable_to_assess": [{"product_id": p.id, "brand_name": p.brand_name,
                              "reason": "No ingredient data." if p.verification_status in (VERIFIED, AUTO_MAPPED)
                              else "Unverified product: composition entered by you, waiting for review."
                              if p.source is None else
                              "Unverified product from an online catalogue: its composition has not been checked."}
                             for p in unable],
        # Only datasets that hold interaction rules (not the product catalogue).
        "checked_sources": [{"source": d.source, "version": d.version} for d in db.scalars(
            select(DatasetVersion).where(DatasetVersion.id.in_(select(InteractionRule.dataset_version_id).distinct()))
            .order_by(DatasetVersion.id))],
        "disclaimer": "MedInt supports your decisions and does not replace advice. Do not start, stop or "
                      "change a medicine on your own. Consult your doctor or pharmacist.",
    }


def _subject_name(t, i, base_ings, class_names):
    return {"type": t, "name": class_names[i] if t == "class" else base_ings[i].canonical_name}
