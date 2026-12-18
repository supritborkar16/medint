"""Alert tiers and per-pair grouping for check results. Pure functions: no database, no network.

Why (PubMed notes, 13 Dec 2026): most interaction alerts get overridden when every warning looks the same
(alert fatigue; JAMIA Open 2021, PMID 33763631), and the paid databases disagree on severity often
(Lexicomp vs Micromedex kappa 0.47; Ann Transl Med 2023, PMID 36760261). So:

- Each finding gets a tier: "serious" (shown loudly), "check" (moderate) or "info" (minor or no severity given).
- Findings are grouped by medicine pair. When sources give the same pair different severities, the pair takes the
  most cautious one, and `sources_disagree` says so, so the page can tell the reader.
"""

import re

SEVERITY_ORDER = {"major": 0, "moderate": 1, "minor": 2, "unknown": 3}
TIER_BY_SEVERITY = {"major": "serious", "moderate": "check", "minor": "info", "unknown": "info"}
TIER_ORDER = {"serious": 0, "check": 1, "info": 2}


def tier(severity: str | None) -> str:
    """'serious', 'check' or 'info'. An unrecognised severity counts as 'info' but never hides the finding."""
    return TIER_BY_SEVERITY.get(severity or "unknown", "info")


def most_cautious(severities) -> str:
    """The most severe of the given severities ('unknown' only when nothing else is given)."""
    known = [s for s in severities if s in SEVERITY_ORDER]
    return min(known, key=SEVERITY_ORDER.__getitem__) if known else "unknown"


def group_by_pair(interactions: list[dict]) -> list[dict]:
    """One entry per medicine pair, most cautious first. Each lists the indexes of its findings in `interactions`."""
    pairs: dict[tuple, dict] = {}
    for i, f in enumerate(interactions):
        key = tuple(sorted((f["a"]["product_id"], f["b"]["product_id"])))
        names = {f["a"]["product_id"]: f["a"]["brand_name"], f["b"]["product_id"]: f["b"]["brand_name"]}
        p = pairs.setdefault(key, {"product_ids": list(key), "brand_names": [names[k] for k in key],
                                   "finding_indexes": [], "severities": []})
        p["finding_indexes"].append(i)
        p["severities"].append(f.get("severity") or "unknown")
    out = []
    for p in pairs.values():
        sev = most_cautious(p["severities"])
        known = {s for s in p["severities"] if s != "unknown"}
        out.append({"product_ids": p["product_ids"], "brand_names": p["brand_names"],
                    "severity": sev, "alert_tier": tier(sev),
                    # Two or more sources rate the same pair differently: show the cautious one and say so.
                    "sources_disagree": len(known) > 1,
                    "finding_indexes": p["finding_indexes"]})
    out.sort(key=lambda p: (SEVERITY_ORDER[p["severity"]], p["brand_names"]))
    return out


# Product-level notes (PubMed notes, finding 5 and the herb table): the risk can be the product itself, not a pair.
PIPERINE_HERBS = {"maricha", "pippali"}  # black pepper and long pepper, e.g. in Trikatu
# shortcut: herbo-mineral products found by name only; add an is_mineral_preparation flag on ingredients when the
# catalogue's Ayurvedic compositions are reviewed.
_MINERAL = re.compile(r"\bbhasma|\bbhasm\b|\brasa\b|sindoor|sindura|parpati|makaradhwaj|makardhwaj", re.I)
HEAVY_METAL_NOTE = {
    "kind": "heavy_metal",
    "text": "This looks like a herbo-mineral preparation (bhasma or rasa). Some such products bought from licensed "
            "shops have contained mercury, arsenic or lead above safe limits. This is about some products, not "
            "Ayurveda as a whole. Tell your doctor you take it.",
    "citation_text": "Heavy metals in 42 over-the-counter Ayurvedic products. Toxicol Res. 2022.",
    "pmid": "35237422", "citation_url": "https://pubmed.ncbi.nlm.nih.gov/35237422/"}
PIPERINE_NOTE = {
    "kind": "bioenhancer",
    "text": "Contains black pepper or long pepper (piperine), which can raise how much of other medicines the body "
            "absorbs. The evidence is mostly from animal studies. Tell your doctor you take it with your other "
            "medicines.",
    "citation_text": "Piperine as a bioenhancer, review of animal studies.",
    "pmid": "30364115", "citation_url": "https://pubmed.ncbi.nlm.nih.gov/30364115/"}


def product_warnings(products: list[dict]) -> list[dict]:
    """Notes about single products. Each product: {product_id, brand_name, ingredients: [base names]}.

    Piperine is only noted when there is another product to be affected. These are notes, never interactions:
    they do not change the check's outcome and carry the "info" tier.
    """
    out = []
    for p in products:
        names = set(p["ingredients"])
        if _MINERAL.search(p["brand_name"]) or any(_MINERAL.search(n) for n in names):
            out.append({"product_id": p["product_id"], "brand_name": p["brand_name"], "alert_tier": "info",
                        **HEAVY_METAL_NOTE})
        if names & PIPERINE_HERBS and len(products) > 1:
            out.append({"product_id": p["product_id"], "brand_name": p["brand_name"], "alert_tier": "info",
                        **PIPERINE_NOTE})
    return out
