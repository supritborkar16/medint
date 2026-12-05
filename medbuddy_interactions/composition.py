"""Composition mapper: turns a catalogue product's composition text into SUGGESTED ingredient links.

    "Ibuprofen (400mg) + Paracetamol (325mg)" -> two parts, each with scored ingredient candidates.

Nothing is written here. A reviewer confirms the mapping through POST /review-queue/{id}/verify; until then the
product stays UNVERIFIED and checks involving it return UNABLE_TO_ASSESS.
"""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .matching import _ingredient_ids
from .models import Ingredient, Product

# The dose is the LAST parenthetical, and only if it holds a digit: "Vitamin B6 (Pyridoxine) (50mg)" ->
# name "Vitamin B6 (Pyridoxine)", dose "50mg". Earlier parentheticals stay in the name (synonyms, qualifiers).
_PART = re.compile(r"^(?P<name>.*?)\s*\((?P<dose>[^()]*\d[^()]*)\)\s*$")
_DOSE = re.compile(r"^(?P<amount>\d+(?:\.\d+)?)\s*(?P<unit>mg|mcg|g|gm|iu|%)(?P<per>\s*/\s*\d*(?:\.\d+)?\s*(?:ml|g|gm))?",
                   re.I)
_KIT = re.compile(r"\b(kit|combi\s*pack|combipack)\b", re.I)
_SLASHED = re.compile(r"\d+(?:\.\d+)?\s*(?:mg|mcg)?(?:\s*/\s*\d+(?:\.\d+)?\s*(?:mg|mcg)?)+", re.I)  # "231mg/69mg/4mg"


def parse(text: str) -> list[dict]:
    """Split composition text into {text, name, amount, unit} parts. Units: mg, mcg, g, IU, % (with /5ml etc.)."""
    out = []
    for raw in (t.strip() for t in (text or "").split("+")):
        if not raw:
            continue
        m = _PART.match(raw)
        name, dose = (m["name"].strip(), m["dose"].strip()) if m else (raw, "")
        d = _DOSE.match(dose)
        unit = None
        if d:
            unit = {"gm": "g"}.get(d["unit"].lower(), d["unit"].lower())
            if unit == "iu":
                unit = "IU"
            if d["per"]:
                unit += "/" + re.sub(r"\s|/", "", d["per"]).lower().replace("gm", "g")
        out.append({"text": raw, "name": name, "amount": float(d["amount"]) if d else None, "unit": unit,
                    "dose_text": dose or None})
    return out


def _candidates(db: Session, name: str) -> tuple[str, list[dict]]:
    n = " ".join(name.lower().split())
    found, how = _ingredient_ids(db, n, fuzzy=False, base=False), "exact"
    if not found:
        found, how = _ingredient_ids(db, n, fuzzy=True, base=False), "fuzzy"
    ings = {i.id: i for i in db.scalars(select(Ingredient).where(Ingredient.id.in_(found)))}
    ranked = sorted(found.items(), key=lambda kv: (-kv[1], ings[kv[0]].canonical_name))[:5]
    return how, [{"ingredient_id": i, "canonical_name": ings[i].canonical_name, "salt": ings[i].salt,
                  "system": ings[i].system, "score": round(s, 3)} for i, s in ranked]


def suggest(db: Session, p: Product) -> dict:
    """Suggested mapping for one product, with flags for everything a reviewer must look at. Never saves."""
    parts, flags = parse(p.composition_text), []
    if not parts:
        flags.append("No composition text to map.")
    if p.source == "IN_MEDICINE_DATASET" and (
            _KIT.search(p.brand_name)
            or any(len(re.findall(r"\d+(?:\.\d+)?", s)) > len(parts) for s in _SLASHED.findall(p.brand_name))):
        flags.append("The name suggests more ingredients than listed: this dataset keeps at most two composition "
                     "parts. Check the full composition on the pack.")
    salts: dict[int, list[str]] = {}
    for base, name in db.execute(select(Ingredient.base_moiety_id, Ingredient.canonical_name)
                                 .where(Ingredient.base_moiety_id.is_not(None)).order_by(Ingredient.canonical_name)):
        salts.setdefault(base, []).append(name)
    for part in parts:
        part["match"], part["candidates"] = _candidates(db, part["name"])
        part["flags"] = []
        top = part["candidates"][0] if part["candidates"] else None
        if not top:
            part["flags"].append("No matching ingredient in the catalogue.")
        elif part["match"] == "fuzzy":
            part["flags"].append(f"Not an exact name match: confirm \"{part['name']}\" is {top['canonical_name']}.")
        elif len(part["candidates"]) > 1:
            part["flags"].append("More than one ingredient matches this name exactly: pick one.")
        if top and top["ingredient_id"] in salts:
            part["flags"].append(f"Salt form not given: check the pack ({', '.join(salts[top['ingredient_id']])} "
                                 f"or the base drug).")
        if part["amount"] is None:
            part["flags"].append("Amount not read: enter it from the pack.")
    ids = [x["candidates"][0]["ingredient_id"] for x in parts if x["candidates"]]
    if len(set(ids)) != len(ids):
        flags.append("Two parts map to the same ingredient.")
    ready = bool(parts) and not flags and all(not x["flags"] for x in parts)
    return {
        "product_id": p.id, "brand_name": p.brand_name, "composition_text": p.composition_text,
        "verification_status": p.verification_status, "parts": parts, "flags": flags,
        "ready_to_verify": ready,
        # The body a reviewer would POST to /review-queue/{id}/verify after checking it. Not applied here.
        "proposed_verify": {"ingredients": [{"ingredient_id": x["candidates"][0]["ingredient_id"],
                                             "amount": x["amount"], "unit": x["unit"]}
                                            for x in parts if x["candidates"]]},
    }
