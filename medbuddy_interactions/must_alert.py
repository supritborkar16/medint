"""Expert must-alert list: Phansalkar S et al., JAMIA 2012;19(5):735-743 (PMID 22539083), Table 2.

Each accepted pair is expanded to ingredient-level rules over the members the paper lists for each side (its
"suggested membership", which it says is not every member of the class). Stored as UNREVIEWED with the citation.
The pairs are facts from the paper; the short texts below are MedBuddy's own wording of the table's grouping.

Not imported: pair 8 (QT-prolonging + QT-prolonging), which names no drugs and points to the CredibleMeds list
(its own licence). Not added: St John's wort (pair 10), which the ingredient model has no system for yet.
Pair 7 lists no tricyclic antidepressants; its members here come from WHO ATC group N06AA, not from the paper.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DatasetVersion, Ingredient, IngredientAlias, InteractionRule

SOURCE, VERSION = "PHANSALKAR_2012", "jamia-2012-table2"
CITATION = ("Phansalkar S et al. High-priority drug-drug interactions for use in electronic health records. "
            "J Am Med Inform Assoc 2012;19(5):735-743, Table 2")
URL = "https://pmc.ncbi.nlm.nih.gov/articles/PMC3422823/"
PMID = "22539083"
LICENCE = "Cited fact; article (c) 2012 BMJ Publishing Group"
MANAGEMENT = "Listed as an interaction that should always alert. Consult your doctor or pharmacist."

MAOI = ["tranylcypromine", "phenelzine", "isocarboxazid", "procarbazine", "selegiline"]
PIS = ["ritonavir", "nelfinavir", "atazanavir", "indinavir", "saquinavir", "amprenavir", "darunavir", "lopinavir",
       "tipranavir", "fosamprenavir"]
# Paper spellings "Esmoprazole", "Voreconazole", "Lisdexamefetamine", "Moclobamide" and "Rifampin" are entered as
# esomeprazole, voriconazole, lisdexamfetamine, moclobemide and rifampicin (rifampin is already a stored synonym).
PAIRS = [
    (1, "An amphetamine-type stimulant with an MAO inhibitor.",
     ["dexmethylphenidate", "dextroamphetamine", "methylphenidate", "lisdexamfetamine", "methamphetamine",
      "phendimetrazine", "pseudoephedrine", "amphetamine", "benzphetamine", "diethylpropion", "phentermine",
      "atomoxetine"], MAOI),
    (2, "Proton pump inhibitors lower stomach acid, which atazanavir needs to be absorbed.",
     ["atazanavir"], ["omeprazole", "lansoprazole", "pantoprazole", "rabeprazole", "esomeprazole"]),
    (3, "Febuxostat with azathioprine or mercaptopurine.", ["febuxostat"], ["azathioprine", "mercaptopurine"]),
    (4, "An SSRI or SNRI with an MAO inhibitor.",
     ["fluoxetine", "paroxetine", "citalopram", "escitalopram", "sertraline", "fluvoxamine", "duloxetine",
      "nefazodone", "desvenlafaxine", "milnacipran", "venlafaxine"], MAOI),
    (5, "A CYP3A4 inhibitor with irinotecan.", ["irinotecan"],
     PIS + ["clarithromycin", "erythromycin", "telithromycin", "amiodarone", "verapamil", "diltiazem",
            "ketoconazole", "itraconazole", "fluconazole", "voriconazole", "nefazodone", "aprepitant", "cimetidine"]),
    (6, "An opioid or dextromethorphan with an MAO inhibitor.",
     ["meperidine", "methadone", "tapentadol", "fentanyl", "tramadol", "dextromethorphan"], MAOI),
    (7, "A tricyclic antidepressant with an MAO inhibitor.",
     ["amitriptyline", "nortriptyline", "imipramine", "clomipramine", "dosulepin", "doxepin"], MAOI),
    (9, "A CYP1A2 inhibitor with ramelteon.", ["ramelteon"], ["fluvoxamine", "amiodarone", "ticlopidine", "ciprofloxacin"]),
    (10, "A strong CYP3A4 inducer with a protease inhibitor.",
     ["bosentan", "rifapentine", "carbamazepine", "rifabutin", "rifampicin"], PIS),
    (11, "A CYP3A4 inhibitor with simvastatin or lovastatin.", ["simvastatin", "lovastatin"],
     [p for p in PIS if p != "fosamprenavir"] + ["clarithromycin", "erythromycin", "telithromycin", "amiodarone",
                                                  "verapamil", "diltiazem", "ketoconazole", "itraconazole",
                                                  "fluconazole", "voriconazole", "nefazodone"]),
    (12, "A CYP3A4 inhibitor with an ergot alkaloid.",
     [p for p in PIS if p != "fosamprenavir"] + ["clarithromycin", "erythromycin", "telithromycin", "ketoconazole",
                                                  "itraconazole", "voriconazole"],
     ["ergotamine", "methylergonovine", "dihydroergotamine", "ergonovine"]),
    (13, "A CYP1A2 inhibitor with tizanidine.", ["tizanidine"],
     ["ciprofloxacin", "fluvoxamine", "mexiletine", "propafenone", "zileuton", "amiodarone", "ticlopidine"]),
    (14, "Tranylcypromine with procarbazine.", ["tranylcypromine"], ["procarbazine"]),
    (15, "A triptan with an MAO inhibitor.", ["sumatriptan", "zolmitriptan", "rizatriptan"],
     ["tranylcypromine", "phenelzine", "isocarboxazid", "moclobemide", "methylene blue"]),
]


def load(db: Session) -> int:
    """Idempotent: add missing ingredients and the rules. Returns the number of rules for this source."""
    by_name = {n: i for n, i in db.execute(select(Ingredient.canonical_name, Ingredient.id))}
    by_name |= {a.lower(): i for a, i in db.execute(select(IngredientAlias.alias, IngredientAlias.ingredient_id))
                if a.lower() not in by_name}

    def iid(name):
        if name not in by_name:
            ing = Ingredient(canonical_name=name, system="allopathic")
            db.add(ing)
            db.flush()
            by_name[name] = ing.id
        return by_name[name]

    dv = db.scalars(select(DatasetVersion).filter_by(source=SOURCE, version=VERSION)).first()
    if not dv:
        dv = DatasetVersion(source=SOURCE, version=VERSION, licence_note=f"{CITATION}. PMID {PMID}. {LICENCE}.")
        db.add(dv)
        db.flush()
    existing = set(db.execute(select(InteractionRule.subject_a_id, InteractionRule.subject_b_id)
                              .where(InteractionRule.source == SOURCE)).all())
    for num, text, side_a, side_b in PAIRS:
        for x in side_a:
            for y in side_b:
                a, b = sorted((iid(x), iid(y)))
                if a == b or (a, b) in existing:
                    continue  # a pair listed under two table rows is stored once (first row wins)
                existing.add((a, b))
                db.add(InteractionRule(
                    subject_a_type="ingredient", subject_a_id=a, subject_b_type="ingredient", subject_b_id=b,
                    severity="major", evidence_level="expert_consensus", clinical_relevance="high",
                    mechanism=text, management=MANAGEMENT, source=SOURCE,
                    source_record_id=f"T2-{num:02d}:{x}+{y}", dataset_version_id=dv.id, review_status="UNREVIEWED",
                    citation_text=CITATION, citation_url=URL, pmid=PMID, licence=LICENCE))
    db.flush()
    return len(existing)
