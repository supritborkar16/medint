"""Development seed: ingredients, classes, Indian brands, Ayurvedic formulations, interaction rules.

shortcut: compositions were entered from public pack labels by hand and rules are a hand-written
development set (source MEDBUDDY_SEED, review_status UNREVIEWED). Replace the rules with DDInter
imports and have a pharmacist verify every brand before anything ships.

Run:  python -m medbuddy_interactions.seed           (idempotent: rows that already exist are left alone)
"""
from datetime import date

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import must_alert
from .db import SessionLocal
from .matching import normalise
from .models import (
    VERIFIED, DatasetVersion, DrugClass, Ingredient, IngredientAlias, InteractionRule, Product,
    ProductIngredient,
)

CLASSES = {
    "NSAIDs": "M01A", "Anticoagulants": "B01A", "Antiplatelets": "B01AC", "Proton pump inhibitors": "A02BC",
    "Statins": "C10AA", "ACE inhibitors": "C09A", "Angiotensin receptor blockers": "C09C",
    "Beta blockers": "C07", "Calcium channel blockers": "C08", "Antidiabetics": "A10", "Sulfonylureas": "A10BB",
    "Macrolides": "J01FA", "Fluoroquinolones": "J01MA", "Penicillins": "J01C", "SSRIs": "N06AB",
    "Benzodiazepines": "N05BA", "Opioids": "N02A", "Antihistamines": "R06A", "Thyroid hormones": "H03AA",
    "Corticosteroids": "H02AB", "Loop diuretics": "C03C", "Thiazide diuretics": "C03A",
    "Potassium-sparing diuretics": "C03D", "Nitrates": "C01DA", "PDE5 inhibitors": "G04BE",
    "Vitamins": "A11", "Mineral supplements": "A12", "Iron preparations": "B03A",
}

# name: (classes, aliases [(alias, type)], salt forms)
A = "allopathic"
ALLOPATHIC = {
    "paracetamol": ([], [("acetaminophen", "synonym"), ("paracetmol", "spelling")], []),
    "ibuprofen": (["NSAIDs"], [], []),
    "diclofenac": (["NSAIDs"], [], ["sodium", "potassium", "diethylamine"]),
    "aceclofenac": (["NSAIDs"], [], []),
    "mefenamic acid": (["NSAIDs"], [], []),
    "aspirin": (["NSAIDs", "Antiplatelets"], [("acetylsalicylic acid", "synonym")], []),
    "propyphenazone": ([], [], []),
    "caffeine": ([], [], []),
    "dicyclomine": ([], [("dicycloverine", "synonym")], ["hydrochloride"]),
    "warfarin": (["Anticoagulants"], [], ["sodium"]),
    "apixaban": (["Anticoagulants"], [], []),
    "rivaroxaban": (["Anticoagulants"], [], []),
    "clopidogrel": (["Antiplatelets"], [], ["bisulfate"]),
    "pantoprazole": (["Proton pump inhibitors"], [], ["sodium"]),
    "omeprazole": (["Proton pump inhibitors"], [], []),
    "rabeprazole": (["Proton pump inhibitors"], [], ["sodium"]),
    "esomeprazole": (["Proton pump inhibitors"], [], ["magnesium"]),
    "domperidone": ([], [], []),
    "ondansetron": ([], [], []),
    "atorvastatin": (["Statins"], [], ["calcium"]),
    "rosuvastatin": (["Statins"], [], ["calcium"]),
    "telmisartan": (["Angiotensin receptor blockers"], [], []),
    "losartan": (["Angiotensin receptor blockers"], [], ["potassium"]),
    "amlodipine": (["Calcium channel blockers"], [], ["besylate"]),
    "metoprolol": (["Beta blockers"], [], ["succinate", "tartrate"]),
    "atenolol": (["Beta blockers"], [], []),
    "ramipril": (["ACE inhibitors"], [], []),
    "hydrochlorothiazide": (["Thiazide diuretics"], [("hctz", "common")], []),
    "furosemide": (["Loop diuretics"], [("frusemide", "synonym")], []),
    "spironolactone": (["Potassium-sparing diuretics"], [], []),
    "metformin": (["Antidiabetics"], [], ["hydrochloride"]),
    "glimepiride": (["Antidiabetics", "Sulfonylureas"], [], []),
    "sitagliptin": (["Antidiabetics"], [], []),
    "levothyroxine": (["Thyroid hormones"], [("thyroxine", "synonym")], ["sodium"]),
    "amoxicillin": (["Penicillins"], [("amoxycillin", "spelling")], ["trihydrate"]),
    "clavulanic acid": ([], [("clavulanate", "synonym")], ["potassium"]),
    "azithromycin": (["Macrolides"], [], []),
    "clarithromycin": (["Macrolides"], [], []),
    "ciprofloxacin": (["Fluoroquinolones"], [], ["hydrochloride"]),
    "levofloxacin": (["Fluoroquinolones"], [], []),
    "cetirizine": (["Antihistamines"], [], ["hydrochloride"]),
    "levocetirizine": (["Antihistamines"], [], ["hydrochloride"]),
    "fexofenadine": (["Antihistamines"], [], ["hydrochloride"]),
    "montelukast": ([], [], ["sodium"]),
    "prednisolone": (["Corticosteroids"], [], []),
    "escitalopram": (["SSRIs"], [], ["oxalate"]),
    "sertraline": (["SSRIs"], [], ["hydrochloride"]),
    "alprazolam": (["Benzodiazepines"], [], []),
    "clonazepam": (["Benzodiazepines"], [], []),
    "tramadol": (["Opioids"], [], ["hydrochloride"]),
    "digoxin": ([], [], []),
    "allopurinol": ([], [], []),
    "methotrexate": ([], [], []),
    "sildenafil": (["PDE5 inhibitors"], [], ["citrate"]),
    "isosorbide mononitrate": (["Nitrates"], [("ismn", "common")], []),
    "rifampicin": ([], [("rifampin", "synonym")], []),
    "isoniazid": ([], [], []),
    "pyrazinamide": ([], [], []),
    "ethambutol": ([], [], ["hydrochloride"]),
    # Vitamins and minerals (supplements). Mineral entries are the element, whatever salt the pack uses.
    "vitamin a": (["Vitamins"], [("retinol", "synonym"), ("retinyl acetate", "synonym")], []),
    "thiamine": (["Vitamins"], [("vitamin b1", "synonym"), ("thiamine mononitrate", "synonym")], []),
    "riboflavin": (["Vitamins"], [("vitamin b2", "synonym")], []),
    "niacinamide": (["Vitamins"], [("vitamin b3", "synonym"), ("nicotinamide", "synonym"), ("niacin", "synonym")], []),
    "pantothenic acid": (["Vitamins"], [("vitamin b5", "synonym"), ("calcium pantothenate", "synonym")], []),
    "pyridoxine": (["Vitamins"], [("vitamin b6", "synonym"), ("pyridoxine hydrochloride", "synonym")], []),
    "biotin": (["Vitamins"], [("vitamin b7", "synonym"), ("vitamin h", "synonym")], []),
    "folic acid": (["Vitamins"], [("vitamin b9", "synonym"), ("folate", "synonym")], []),
    "vitamin b12": (["Vitamins"], [("methylcobalamin", "synonym"), ("mecobalamin", "synonym"),
                                   ("cyanocobalamin", "synonym")], []),
    "vitamin c": (["Vitamins"], [("ascorbic acid", "synonym")], []),
    "vitamin d3": (["Vitamins"], [("cholecalciferol", "synonym"), ("colecalciferol", "spelling")], []),
    "vitamin e": (["Vitamins"], [("tocopherol", "synonym"), ("tocopheryl acetate", "synonym")], []),
    "calcium": (["Mineral supplements"], [("calcium carbonate", "synonym")], []),
    "iron": (["Mineral supplements", "Iron preparations"],
             [("ferrous ascorbate", "synonym"), ("ferrous fumarate", "synonym"), ("ferrous sulphate", "synonym")], []),
    "zinc": (["Mineral supplements"], [("zinc sulphate", "synonym"), ("zinc oxide", "synonym")], []),
    "magnesium": (["Mineral supplements"], [("magnesium oxide", "synonym")], []),
    "copper": (["Mineral supplements"], [], []),
    "manganese": (["Mineral supplements"], [], []),
    "selenium": (["Mineral supplements"], [("sodium selenate", "synonym"), ("sodium selenite", "synonym")], []),
    "chromium": (["Mineral supplements"], [("chromium picolinate", "synonym")], []),
    "iodine": (["Mineral supplements"], [], []),
    "molybdenum": (["Mineral supplements"], [], []),
    "phosphorus": (["Mineral supplements"], [], []),
    "potassium": (["Mineral supplements"], [], []),
    "lycopene": ([], [], []),
    "pine bark extract": ([], [], []),
    "grape seed extract": ([], [], []),
    "ginseng": ([], [("panax ginseng", "synonym")], []),
    "l-glutamic acid": ([], [], []),
}
Y = "ayurvedic"
AYURVEDIC = {  # Sanskrit name: aliases (botanical, common)
    "amalaki": [("emblica officinalis", "synonym"), ("amla", "common"), ("indian gooseberry", "common")],
    "bibhitaki": [("terminalia bellirica", "synonym"), ("baheda", "common")],
    "haritaki": [("terminalia chebula", "synonym"), ("harad", "common")],
    "shunthi": [("zingiber officinale", "synonym"), ("dry ginger", "common"), ("sonth", "common")],
    "maricha": [("piper nigrum", "synonym"), ("black pepper", "common"), ("kali mirch", "common")],
    "pippali": [("piper longum", "synonym"), ("long pepper", "common")],
    "ashwagandha": [("withania somnifera", "synonym")],
    "guduchi": [("tinospora cordifolia", "synonym"), ("giloy", "common")],
    "tulsi": [("ocimum sanctum", "synonym"), ("holy basil", "common")],
    "arjuna": [("terminalia arjuna", "synonym")],
    "yashtimadhu": [("glycyrrhiza glabra", "synonym"), ("mulethi", "common"), ("licorice", "common"),
                    ("liquorice", "spelling")],
    "haridra": [("curcuma longa", "synonym"), ("turmeric", "common"), ("haldi", "common")],
    "karavellaka": [("momordica charantia", "synonym"), ("karela", "common"), ("bitter gourd", "common")],
    "methika": [("trigonella foenum-graecum", "synonym"), ("methi", "common"), ("fenugreek", "common")],
    "lashuna": [("allium sativum", "synonym"), ("garlic", "common")],
    "brahmi": [("bacopa monnieri", "synonym")],
    "sitopala": [("mishri", "common"), ("sugar candy", "common")],
    "vamsharochana": [("bambusa arundinacea", "synonym"), ("bamboo manna", "common")],
    "ela": [("elettaria cardamomum", "synonym"), ("cardamom", "common")],
    "tvak": [("cinnamomum zeylanicum", "synonym"), ("dalchini", "common"), ("cinnamon", "common")],
}

# (brand, strength_text, form, route, manufacturer, [(ingredient or "base salt", amount, unit)])
BRANDS = [
    ("Dolo 650", "650 mg", "tablet", "oral", "Micro Labs", [("paracetamol", 650, "mg")]),
    ("Crocin Advance", "500 mg", "tablet", "oral", "Haleon", [("paracetamol", 500, "mg")]),
    ("Calpol 500", "500 mg", "tablet", "oral", "GSK", [("paracetamol", 500, "mg")]),
    ("Combiflam", "400 mg + 325 mg", "tablet", "oral", "Sanofi",
     [("ibuprofen", 400, "mg"), ("paracetamol", 325, "mg")]),
    ("Brufen 400", "400 mg", "tablet", "oral", "Abbott", [("ibuprofen", 400, "mg")]),
    ("Voveran 50", "50 mg", "tablet", "oral", None, [("diclofenac sodium", 50, "mg")]),
    ("Voveran SR 100", "100 mg", "sustained-release tablet", "oral", None, [("diclofenac sodium", 100, "mg")]),
    ("Voveran Emulgel", "1.16% w/w", "gel", "topical", None, [("diclofenac diethylamine", 1.16, "%")]),
    ("Zerodol-P", "100 mg + 325 mg", "tablet", "oral", "Ipca",
     [("aceclofenac", 100, "mg"), ("paracetamol", 325, "mg")]),
    ("Meftal 500", "500 mg", "tablet", "oral", "Blue Cross", [("mefenamic acid", 500, "mg")]),
    ("Meftal-Spas", "250 mg + 10 mg", "tablet", "oral", "Blue Cross",
     [("mefenamic acid", 250, "mg"), ("dicyclomine hydrochloride", 10, "mg")]),
    ("Saridon", "250 mg + 150 mg + 50 mg", "tablet", "oral", "Bayer",
     [("paracetamol", 250, "mg"), ("propyphenazone", 150, "mg"), ("caffeine", 50, "mg")]),
    ("Ecosprin 75", "75 mg", "tablet", "oral", "USV", [("aspirin", 75, "mg")]),
    ("Ecosprin AV 75", "75 mg + 10 mg", "capsule", "oral", "USV",
     [("aspirin", 75, "mg"), ("atorvastatin calcium", 10, "mg")]),
    ("Pan 40", "40 mg", "gastro-resistant tablet", "oral", "Alkem", [("pantoprazole sodium", 40, "mg")]),
    ("Pan-D", "40 mg + 30 mg", "capsule", "oral", "Alkem",
     [("pantoprazole sodium", 40, "mg"), ("domperidone", 30, "mg")]),
    ("Omez 20", "20 mg", "capsule", "oral", "Dr. Reddy's", [("omeprazole", 20, "mg")]),
    ("Razo 20", "20 mg", "tablet", "oral", "Dr. Reddy's", [("rabeprazole sodium", 20, "mg")]),
    ("Nexpro 40", "40 mg", "tablet", "oral", "Torrent", [("esomeprazole magnesium", 40, "mg")]),
    ("Domstal 10", "10 mg", "tablet", "oral", "Torrent", [("domperidone", 10, "mg")]),
    ("Emeset 4", "4 mg", "tablet", "oral", "Cipla", [("ondansetron", 4, "mg")]),
    ("Telma 40", "40 mg", "tablet", "oral", "Glenmark", [("telmisartan", 40, "mg")]),
    ("Telma-H", "40 mg + 12.5 mg", "tablet", "oral", "Glenmark",
     [("telmisartan", 40, "mg"), ("hydrochlorothiazide", 12.5, "mg")]),
    ("Losacar 50", "50 mg", "tablet", "oral", "Zydus", [("losartan potassium", 50, "mg")]),
    ("Amlong 5", "5 mg", "tablet", "oral", "Micro Labs", [("amlodipine besylate", 5, "mg")]),
    ("Met XL 50", "50 mg", "extended-release tablet", "oral", "Ajanta", [("metoprolol succinate", 50, "mg")]),
    ("Aten 50", "50 mg", "tablet", "oral", "Zydus", [("atenolol", 50, "mg")]),
    ("Cardace 5", "5 mg", "tablet", "oral", "Sanofi", [("ramipril", 5, "mg")]),
    ("Lasix 40", "40 mg", "tablet", "oral", "Sanofi", [("furosemide", 40, "mg")]),
    ("Aldactone 25", "25 mg", "tablet", "oral", None, [("spironolactone", 25, "mg")]),
    ("Glycomet 500", "500 mg", "tablet", "oral", "USV", [("metformin hydrochloride", 500, "mg")]),
    ("Glycomet GP 1", "500 mg + 1 mg", "tablet", "oral", "USV",
     [("metformin hydrochloride", 500, "mg"), ("glimepiride", 1, "mg")]),
    ("Amaryl 1", "1 mg", "tablet", "oral", "Sanofi", [("glimepiride", 1, "mg")]),
    ("Januvia 100", "100 mg", "tablet", "oral", "MSD", [("sitagliptin", 100, "mg")]),
    ("Thyronorm 50", "50 mcg", "tablet", "oral", "Abbott", [("levothyroxine sodium", 50, "mcg")]),
    ("Atorva 10", "10 mg", "tablet", "oral", "Zydus", [("atorvastatin calcium", 10, "mg")]),
    ("Rosuvas 10", "10 mg", "tablet", "oral", "Sun Pharma", [("rosuvastatin calcium", 10, "mg")]),
    ("Clopilet 75", "75 mg", "tablet", "oral", "Sun Pharma", [("clopidogrel bisulfate", 75, "mg")]),
    ("Warf 5", "5 mg", "tablet", "oral", "Cipla", [("warfarin sodium", 5, "mg")]),
    ("Eliquis 5", "5 mg", "tablet", "oral", "Pfizer", [("apixaban", 5, "mg")]),
    ("Xarelto 20", "20 mg", "tablet", "oral", "Bayer", [("rivaroxaban", 20, "mg")]),
    ("Mox 500", "500 mg", "capsule", "oral", None, [("amoxicillin trihydrate", 500, "mg")]),
    ("Augmentin 625 Duo", "500 mg + 125 mg", "tablet", "oral", "GSK",
     [("amoxicillin trihydrate", 500, "mg"), ("clavulanic acid potassium", 125, "mg")]),
    ("Azithral 500", "500 mg", "tablet", "oral", "Alembic", [("azithromycin", 500, "mg")]),
    ("Claribid 500", "500 mg", "tablet", "oral", "Abbott", [("clarithromycin", 500, "mg")]),
    ("Ciplox 500", "500 mg", "tablet", "oral", "Cipla", [("ciprofloxacin hydrochloride", 500, "mg")]),
    ("Levoflox 500", "500 mg", "tablet", "oral", "Cipla", [("levofloxacin", 500, "mg")]),
    ("Okacet 10", "10 mg", "tablet", "oral", "Cipla", [("cetirizine hydrochloride", 10, "mg")]),
    ("Allegra 120", "120 mg", "tablet", "oral", "Sanofi", [("fexofenadine hydrochloride", 120, "mg")]),
    ("Montair LC", "10 mg + 5 mg", "tablet", "oral", "Cipla",
     [("montelukast sodium", 10, "mg"), ("levocetirizine hydrochloride", 5, "mg")]),
    ("Wysolone 10", "10 mg", "tablet", "oral", "Pfizer", [("prednisolone", 10, "mg")]),
    ("Nexito 10", "10 mg", "tablet", "oral", "Sun Pharma", [("escitalopram oxalate", 10, "mg")]),
    ("Restyl 0.25", "0.25 mg", "tablet", "oral", "Cipla", [("alprazolam", 0.25, "mg")]),
    ("Clonotril 0.5", "0.5 mg", "tablet", "oral", "Torrent", [("clonazepam", 0.5, "mg")]),
    ("Ultracet", "37.5 mg + 325 mg", "tablet", "oral", None,
     [("tramadol hydrochloride", 37.5, "mg"), ("paracetamol", 325, "mg")]),
    ("Lanoxin 0.25", "0.25 mg", "tablet", "oral", None, [("digoxin", 0.25, "mg")]),
    ("Zyloric 100", "100 mg", "tablet", "oral", None, [("allopurinol", 100, "mg")]),
    ("Folitrax 7.5", "7.5 mg", "tablet", "oral", "Ipca", [("methotrexate", 7.5, "mg")]),
    ("Manforce 50", "50 mg", "tablet", "oral", "Mankind", [("sildenafil citrate", 50, "mg")]),
    ("Monotrate 20", "20 mg", "tablet", "oral", None, [("isosorbide mononitrate", 20, "mg")]),
    # Combipack: 1 rifampicin capsule, 1 isoniazid tablet, 2 pyrazinamide tablets, 1 ethambutol tablet (per unit).
    ("AKT-4 Kit", "450 mg + 300 mg + 750 mg + 800 mg", "kit", "oral", "Lupin",
     [("rifampicin", 450, "mg"), ("isoniazid", 300, "mg"), ("pyrazinamide", 750, "mg"),
      ("ethambutol hydrochloride", 800, "mg")]),
]

# Supplements. Simple products carry label amounts (as printed, salt amount where the label gives one).
# shortcut: the big multivitamins list ingredients without amounts: pharmacy listings disagree on the
# figures and variants change (A to Z NS vs NS+ vs "New"). Enter amounts from the carton when verifying.
_B = ["thiamine", "riboflavin", "niacinamide", "pantothenic acid", "pyridoxine"]
def _multi(*names):  # noqa: E302
    return [(n, None, None) for n in names]
BRANDS += [
    ("Becosules", "B-complex + 150 mg vitamin C", "capsule", "oral", "Pfizer",
     [("thiamine", 10, "mg"), ("riboflavin", 10, "mg"), ("pyridoxine", 3, "mg"), ("vitamin b12", 15, "mcg"),
      ("niacinamide", 100, "mg"), ("pantothenic acid", 50, "mg"), ("folic acid", 1.5, "mg"),
      ("biotin", 100, "mcg"), ("vitamin c", 150, "mg")]),  # Pfizer label (labeling.pfizer.com id 14807)
    ("Neurobion Forte", "B-complex", "tablet", "oral", "P&G Health",
     [("thiamine", 10, "mg"), ("riboflavin", 10, "mg"), ("pyridoxine", 3, "mg"), ("vitamin b12", 15, "mcg"),
      ("niacinamide", 45, "mg"), ("pantothenic acid", 50, "mg")]),
    ("Shelcal 500", "500 mg + 250 IU", "tablet", "oral", "Torrent", [("calcium", 500, "mg"), ("vitamin d3", 250, "IU")]),
    ("Cipcal 500", "500 mg + 250 IU", "tablet", "oral", "Cipla", [("calcium", 500, "mg"), ("vitamin d3", 250, "IU")]),
    ("Uprise-D3 60K", "60000 IU", "capsule", "oral", "Alkem", [("vitamin d3", 60000, "IU")]),
    ("D-Rise 60K", "60000 IU", "capsule", "oral", "USV", [("vitamin d3", 60000, "IU")]),
    ("Tayo 60K", "60000 IU", "tablet", "oral", "Eris", [("vitamin d3", 60000, "IU")]),
    ("Calcirol", "60000 IU", "granules", "oral", "Cadila Pharmaceuticals", [("vitamin d3", 60000, "IU")]),
    ("Evion 400", "400 mg", "capsule", "oral", "Merck", [("vitamin e", 400, "mg")]),
    ("Limcee", "500 mg", "chewable tablet", "oral", "Abbott", [("vitamin c", 500, "mg")]),
    ("Celin 500", "500 mg", "tablet", "oral", "GSK", [("vitamin c", 500, "mg")]),
    ("Folvite 5", "5 mg", "tablet", "oral", "Pfizer", [("folic acid", 5, "mg")]),
    ("Methycobal 500", "500 mcg", "tablet", "oral", "Wockhardt", [("vitamin b12", 500, "mcg")]),
    ("Orofer XT", "100 mg + 1.5 mg", "tablet", "oral", "Emcure", [("iron", 100, "mg"), ("folic acid", 1.5, "mg")]),
    ("Ferium XT", "100 mg + 1.5 mg", "tablet", "oral", "Emcure", [("iron", 100, "mg"), ("folic acid", 1.5, "mg")]),
    ("Livogen", "152 mg + 1.5 mg", "tablet", "oral", "P&G Health", [("iron", None, None), ("folic acid", 1.5, "mg")]),  # 152 mg is ferrous fumarate, not elemental iron
    ("A to Z NS", "multivitamin + multimineral", "tablet", "oral", "Alkem",
     _multi(*_B, "vitamin a", "vitamin c", "vitamin e", "vitamin b12", "folic acid",
            "zinc", "copper", "manganese", "selenium", "pine bark extract")),
    ("A to Z NS+", "multivitamin + multimineral + lycopene", "tablet", "oral", "Alkem",
     _multi(*_B, "vitamin a", "vitamin c", "vitamin e", "vitamin d3", "vitamin b12", "folic acid", "biotin",
            "zinc", "copper", "manganese", "selenium", "chromium", "iodine", "lycopene")),
    ("Supradyn Daily", "multivitamin + multimineral", "tablet", "oral", None,
     _multi(*_B, "vitamin a", "vitamin c", "vitamin e", "vitamin d3", "vitamin b12", "folic acid", "biotin",
            "magnesium", "zinc", "copper", "manganese", "selenium", "chromium", "molybdenum", "l-glutamic acid")),
    ("Zincovit", "multivitamin + multimineral", "tablet", "oral", "Apex",
     _multi(*_B, "vitamin a", "vitamin c", "vitamin e", "vitamin d3", "vitamin b12", "folic acid",
            "zinc", "magnesium", "manganese", "iodine", "copper", "selenium", "chromium") + [("grape seed extract", 50, "mg")]),
    ("Revital H", "multivitamin + multimineral + ginseng", "capsule", "oral", "Sun Pharma",
     _multi(*[b for b in _B if b != "pantothenic acid"], "vitamin a", "vitamin c", "vitamin e", "vitamin d3",
            "vitamin b12", "folic acid", "calcium", "phosphorus", "iron", "zinc", "magnesium", "potassium",
            "manganese", "copper", "iodine", "ginseng")),
]

# Classical formulations (Ayurvedic Formulary of India). (name, form, [(herb, parts, part_used)])
FORMULATIONS = [
    ("Triphala Churna", "churna", [("amalaki", 1, "fruit pericarp"), ("bibhitaki", 1, "fruit pericarp"),
                                   ("haritaki", 1, "fruit pericarp")]),
    ("Trikatu Churna", "churna", [("shunthi", 1, "rhizome"), ("maricha", 1, "fruit"), ("pippali", 1, "fruit")]),
    ("Sitopaladi Churna", "churna", [("sitopala", 16, None), ("vamsharochana", 8, None),
                                     ("pippali", 4, "fruit"), ("ela", 2, "seed"), ("tvak", 1, "stem bark")]),
    ("Ashwagandha Churna", "churna", [("ashwagandha", 1, "root")]),
    ("Guduchi Churna", "churna", [("guduchi", 1, "stem")]),
    ("Yashtimadhu Churna", "churna", [("yashtimadhu", 1, "root")]),
    ("Haridra Churna", "churna", [("haridra", 1, "rhizome")]),
    ("Arjuna Churna", "churna", [("arjuna", 1, "stem bark")]),
    ("Brahmi Churna", "churna", [("brahmi", 1, "whole plant")]),
]

C, I = "class", "ingredient"
# (subject_a, subject_b, severity, evidence, relevance, mechanism, management)
# Published sources for seed rules (PubMed notes, 13 Dec 2026). Abstract-level evidence; the rule stays UNREVIEWED.
ASHWAGANDHA_REVIEW = {
    "citation_text": "Tandon N, Yadav SS. Safety and clinical effectiveness of Withania somnifera (Linn.) Dunal root in "
                     "human ailments. J Ethnopharmacol. 2020;255:112768. Systematic review; the CNS and thyroid "
                     "effects come from some pre-clinical studies.",
    "citation_url": "https://pubmed.ncbi.nlm.nih.gov/32201301/", "pmid": "32201301"}
WARFARIN_HERB_REVIEW = {
    "citation_text": "Tan CSS, Lee SWH. Warfarin and food, herbal or dietary supplement interactions: a systematic "
                     "review. Br J Clin Pharmacol. 2021;87(2):352-374.",
    "citation_url": "https://pubmed.ncbi.nlm.nih.gov/32478963/", "pmid": "32478963"}

RULES = [
    ((C, "NSAIDs"), (C, "Anticoagulants"), "major", "established", "high",
     "NSAIDs irritate the stomach lining and affect platelets, adding to the bleeding risk of anticoagulants.",
     "Ask your doctor or pharmacist before using a painkiller while on a blood thinner."),
    ((C, "NSAIDs"), (C, "NSAIDs"), "moderate", "established", "high",
     "Two NSAIDs together raise the risk of stomach bleeding and kidney harm without adding pain relief.",
     "Consult your doctor or pharmacist about which painkiller to use."),
    ((I, "ibuprofen"), (I, "aspirin"), "major", "established", "high",
     "Ibuprofen may reduce the heart-protective effect of low-dose aspirin and raises the risk of stomach bleeding.",
     "Consult your doctor or pharmacist, especially if aspirin was prescribed for your heart."),
    ((C, "NSAIDs"), (C, "SSRIs"), "moderate", "established", "medium",
     "SSRIs reduce platelet serotonin; with NSAIDs this raises the risk of stomach bleeding.",
     "Consult your doctor or pharmacist."),
    ((C, "Anticoagulants"), (C, "SSRIs"), "major", "established", "high",
     "SSRIs impair platelet function and add to the bleeding risk of anticoagulants.",
     "Consult your doctor or pharmacist."),
    ((C, "Anticoagulants"), (C, "Antiplatelets"), "major", "established", "high",
     "Combining an anticoagulant with an antiplatelet medicine increases bleeding risk.",
     "This combination is sometimes prescribed deliberately. Confirm with your doctor."),
    ((C, "Angiotensin receptor blockers"), (C, "NSAIDs"), "moderate", "established", "medium",
     "NSAIDs can blunt the blood-pressure effect of ARBs and stress the kidneys.",
     "Consult your doctor or pharmacist."),
    ((C, "ACE inhibitors"), (C, "NSAIDs"), "moderate", "established", "medium",
     "NSAIDs can blunt the blood-pressure effect of ACE inhibitors and stress the kidneys.",
     "Consult your doctor or pharmacist."),
    ((C, "Angiotensin receptor blockers"), (C, "Potassium-sparing diuretics"), "major", "established", "high",
     "Both raise blood potassium; together they can cause dangerous hyperkalaemia.",
     "Your doctor may want to check potassium levels. Consult them."),
    ((C, "ACE inhibitors"), (C, "Potassium-sparing diuretics"), "major", "established", "high",
     "Both raise blood potassium; together they can cause dangerous hyperkalaemia.",
     "Your doctor may want to check potassium levels. Consult them."),
    ((I, "clopidogrel"), (I, "omeprazole"), "major", "established", "high",
     "Omeprazole blocks CYP2C19, which clopidogrel needs to become active, weakening its effect.",
     "Consult your doctor or pharmacist."),
    ((I, "clopidogrel"), (I, "esomeprazole"), "major", "established", "high",
     "Esomeprazole blocks CYP2C19, which clopidogrel needs to become active, weakening its effect.",
     "Consult your doctor or pharmacist."),
    ((I, "atorvastatin"), (I, "clarithromycin"), "major", "established", "high",
     "Clarithromycin blocks CYP3A4 and raises atorvastatin levels, increasing the risk of muscle damage.",
     "Consult your doctor or pharmacist before taking both."),
    ((I, "warfarin"), (C, "Fluoroquinolones"), "moderate", "established", "high",
     "Fluoroquinolones can raise warfarin's effect (INR) and bleeding risk.",
     "Your doctor may want to check your INR. Consult them."),
    ((I, "warfarin"), (C, "Macrolides"), "moderate", "established", "high",
     "Macrolide antibiotics can raise warfarin's effect (INR) and bleeding risk.",
     "Your doctor may want to check your INR. Consult them."),
    ((I, "paracetamol"), (I, "warfarin"), "moderate", "probable", "medium",
     "Regular paracetamol use over several days can raise INR in people taking warfarin.",
     "Consult your doctor or pharmacist about regular use."),
    ((C, "Benzodiazepines"), (C, "Opioids"), "major", "established", "high",
     "Both depress breathing and alertness; together they can cause severe sedation or stopped breathing.",
     "Consult your doctor before taking both."),
    ((C, "Opioids"), (C, "SSRIs"), "major", "established", "high",
     "Tramadol with SSRIs can cause serotonin syndrome and lowers the seizure threshold.",
     "Consult your doctor or pharmacist."),
    ((C, "Nitrates"), (C, "PDE5 inhibitors"), "major", "established", "high",
     "Both widen blood vessels; together they can cause a dangerous fall in blood pressure.",
     "Do not combine without your doctor's advice."),
    ((C, "NSAIDs"), (I, "methotrexate"), "major", "established", "high",
     "NSAIDs reduce methotrexate clearance by the kidneys, raising its toxicity.",
     "Consult your doctor or pharmacist."),
    ((C, "Macrolides"), (I, "digoxin"), "major", "established", "high",
     "Some macrolides raise digoxin levels (P-glycoprotein), risking digoxin toxicity.",
     "Consult your doctor or pharmacist."),
    ((C, "Loop diuretics"), (I, "digoxin"), "moderate", "established", "medium",
     "Loop diuretics lower potassium, which makes digoxin toxicity more likely.",
     "Your doctor may want to check potassium levels."),
    ((I, "clarithromycin"), (I, "domperidone"), "major", "established", "high",
     "Clarithromycin raises domperidone levels (CYP3A4) and both prolong the QT interval.",
     "Consult your doctor or pharmacist."),
    ((C, "Fluoroquinolones"), (C, "Sulfonylureas"), "moderate", "established", "medium",
     "Fluoroquinolones can cause low or high blood sugar with sulfonylureas.",
     "Consult your doctor or pharmacist."),
    ((I, "allopurinol"), (I, "amoxicillin"), "minor", "probable", "low",
     "Skin rash is more common when amoxicillin is taken with allopurinol.",
     "Tell your doctor if you get a rash."),
    # Herb–drug: lower evidence, needs expert review.
    ((C, "Antidiabetics"), (I, "guduchi"), "moderate", "limited", "medium",
     "Guduchi may lower blood sugar and add to the effect of diabetes medicines.",
     "Tell your doctor you take guduchi; they may want to monitor blood sugar."),
    ((C, "Antidiabetics"), (I, "karavellaka"), "moderate", "limited", "medium",
     "Bitter gourd may lower blood sugar and add to the effect of diabetes medicines.",
     "Tell your doctor you take it; they may want to monitor blood sugar."),
    ((C, "Antidiabetics"), (I, "methika"), "moderate", "limited", "medium",
     "Fenugreek may lower blood sugar and add to the effect of diabetes medicines.",
     "Tell your doctor you take it; they may want to monitor blood sugar."),
    ((C, "Thyroid hormones"), (I, "ashwagandha"), "moderate", "limited", "medium",
     "Ashwagandha may raise thyroid hormone levels, adding to levothyroxine.",
     "Tell your doctor you take ashwagandha.", ASHWAGANDHA_REVIEW),
    ((C, "Benzodiazepines"), (I, "ashwagandha"), "moderate", "theoretical", "low",
     "Ashwagandha has sedative effects that may add to benzodiazepines.",
     "Tell your doctor you take ashwagandha.", ASHWAGANDHA_REVIEW),
    ((C, "Loop diuretics"), (I, "yashtimadhu"), "moderate", "probable", "medium",
     "Licorice lowers potassium and adds to the potassium loss from loop diuretics.",
     "Tell your doctor you take licorice."),
    ((C, "Thiazide diuretics"), (I, "yashtimadhu"), "moderate", "probable", "medium",
     "Licorice lowers potassium and adds to the potassium loss from thiazide diuretics.",
     "Tell your doctor you take licorice."),
    ((C, "Corticosteroids"), (I, "yashtimadhu"), "moderate", "probable", "medium",
     "Licorice can increase corticosteroid effects and potassium loss.",
     "Tell your doctor you take licorice."),
    ((I, "digoxin"), (I, "yashtimadhu"), "moderate", "probable", "medium",
     "Licorice lowers potassium, which makes digoxin toxicity more likely.",
     "Tell your doctor you take licorice."),
    ((C, "Anticoagulants"), (I, "lashuna"), "moderate", "limited", "medium",
     "Garlic supplements may affect platelets and add to bleeding risk.",
     "Tell your doctor you take garlic supplements."),
    ((C, "Anticoagulants"), (I, "haridra"), "moderate", "case_report", "medium",
     "Turmeric supplements have been reported to raise bleeding risk with anticoagulants.",
     "Tell your doctor you take turmeric supplements."),
    ((C, "Anticoagulants"), (I, "methika"), "minor", "case_report", "low",
     "Fenugreek has been reported to raise INR with warfarin.",
     "Tell your doctor you take fenugreek."),
    # New rules go at the end: source_record_id is the position in this list.
    ((C, "Anticoagulants"), (I, "rifampicin"), "major", "established", "high",
     "Rifampicin strongly speeds up the breakdown of warfarin, apixaban and rivaroxaban, so they may stop working.",
     "Consult your doctor before taking these together; the blood thinner or its monitoring may need to change."),
    # Minerals bind these medicines in the gut (chelation) and cut how much is absorbed.
    *[((I, m), (I, "levothyroxine"), "moderate", "established", "high",
       f"{m.capitalize()} binds levothyroxine in the gut and can stop part of the dose being absorbed.",
       "Ask your doctor or pharmacist how far apart to take them.") for m in ("calcium", "iron")],
    *[((I, m), (C, "Fluoroquinolones"), "moderate", "established", "high",
       f"{m.capitalize()} binds fluoroquinolone antibiotics in the gut, so less of the antibiotic is absorbed.",
       "Ask your doctor or pharmacist how far apart to take them.") for m in ("calcium", "iron", "zinc", "magnesium")],
    # Herb-drug from the warfarin systematic review: ginger is one of the herbs it lists as raising bleeding risk.
    ((I, "warfarin"), (I, "shunthi"), "moderate", "limited", "medium",
     "Ginger (shunthi, also in Trikatu) is reported to add to warfarin's effect and raise the risk of bleeding.",
     "Tell your doctor you take ginger or Trikatu; they may want to check your INR.", WARFARIN_HERB_REVIEW),
]

SEED_SOURCE, SEED_VERSION = "MEDBUDDY_SEED", "dev-seed-1"
def _get_or_add(db: Session, model, where: dict, **extra):
    row = db.scalars(select(model).filter_by(**where)).first()
    if row is None:
        row = model(**where, **extra)
        db.add(row)
        db.flush()
    return row


def seed(db: Session) -> None:
    classes = {n: _get_or_add(db, DrugClass, {"name": n}, atc_code=atc) for n, atc in CLASSES.items()}
    ing: dict[str, Ingredient] = {}
    for name, (cls, aliases, salts) in ALLOPATHIC.items():
        base = ing[name] = _get_or_add(db, Ingredient, {"canonical_name": name}, system=A)
        base.classes = [classes[c] for c in cls]
        for alias, kind in aliases:
            _get_or_add(db, IngredientAlias, {"ingredient_id": base.id, "alias": alias}, alias_type=kind)
        for salt in salts:
            ing[f"{name} {salt}"] = _get_or_add(db, Ingredient, {"canonical_name": f"{name} {salt}"},
                                                system=A, salt=salt, base_moiety_id=base.id)
    for name, aliases in AYURVEDIC.items():
        herb = ing[name] = _get_or_add(db, Ingredient, {"canonical_name": name}, system=Y)
        for alias, kind in aliases + [(name, "sanskrit")]:
            _get_or_add(db, IngredientAlias, {"ingredient_id": herb.id, "alias": alias}, alias_type=kind)

    products = [(b, s, f, r, m, [(n, a, u, None) for n, a, u in parts]) for b, s, f, r, m, parts in BRANDS]
    products += [(n, " : ".join(str(p) for _, p, _ in herbs) + " parts", f, "oral", None,
                  [(h, p, "part", used) for h, p, used in herbs]) for n, f, herbs in FORMULATIONS]
    for brand, strength, form, route, maker, parts in products:
        if db.scalars(select(Product).filter_by(brand_name=brand, dosage_form=form, route=route)).first():
            continue
        db.add(Product(brand_name=brand, search_name=normalise(brand), strength_text=strength, dosage_form=form,
                       route=route, manufacturer=maker, verification_status=VERIFIED,
                       ingredients=[ProductIngredient(ingredient_id=ing[n].id, amount=a, unit=u, part_used=used)
                                    for n, a, u, used in parts]))
    # A seed product replaces the bulk-catalogue row with the same name (the seed's composition is complete).
    db.execute(text("DELETE FROM product p WHERE p.source IS NOT NULL AND p.search_name IN "
                    "(SELECT search_name FROM product WHERE source IS NULL AND verification_status = 'VERIFIED') "
                    "AND NOT EXISTS (SELECT 1 FROM medication m WHERE m.product_id = p.id)"))

    dv =_get_or_add(db, DatasetVersion, {"source": SEED_SOURCE, "version": SEED_VERSION},
                     licence_note="Hand-written development rules. Not clinically reviewed.")
    for n, (a, b, sev, ev, rel, mech, mgmt, *cite) in enumerate(RULES, 1):
        (at, ak), (bt, bk) = sorted([(t, (classes if t == C else ing)[k].id) for t, k in (a, b)])
        rule = _get_or_add(db, InteractionRule, {"subject_a_type": at, "subject_a_id": ak, "subject_b_type": bt,
                                                 "subject_b_id": bk, "source": SEED_SOURCE},
                           severity=sev, evidence_level=ev, clinical_relevance=rel, mechanism=mech, management=mgmt,
                           source_record_id=f"SEED-{n:04d}", dataset_version_id=dv.id, review_status="UNREVIEWED")
        if cite and rule.citation_text is None:  # fill a citation found later; never overwrite one already stored
            for k, v in cite[0].items():
                setattr(rule, k, v)

    must_alert.load(db)  # after the seed ingredients, so shared drugs (tramadol, rifampicin, ...) are reused

    db.commit()


if __name__ == "__main__":
    from .db import engine
    from .models import Base
    with engine.begin() as c:  # first run on an empty database: extension and tables
        c.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        seed(s)
        print("seeded:", s.query(Product).count(), "products,", s.query(Ingredient).count(), "ingredients,",
              s.query(InteractionRule).count(), "rules")
