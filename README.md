# medbuddy-interactions

A drug–drug and herb–drug interaction checker for Indian medicines, split out of the MedBuddy app.
Every interaction it reports comes from a stored rule with a source, record ID and dataset version; no rule is
invented. What is *not* hand-checked: medicine compositions in the bulk catalogue (linked to ingredients by exact
name match, status `AUTO_MAPPED`) and search results (fuzzy matches are suggestions the user picks from).

It never says "safe". A check returns one of three outcomes:

- `INTERACTION_FOUND`: a stored rule matches two of the medicines. Each finding says whether both compositions were
  verified (`composition_verified`); auto-mapped products are checked but flagged.
- `NO_INTERACTION_FOUND_IN_CHECKED_SOURCES`: no stored rule matched. That is not the same as safe.
- `UNABLE_TO_ASSESS`: a medicine has no usable ingredient list (status `UNVERIFIED`).

It also reports repeated ingredients (for example two products that both contain paracetamol) with the sum of the
listed strengths. That sum is not a dose: the schedule is unknown.

Decision support only. It is not clinically reviewed and must not be used to start, stop or change medicines.
Users should consult a doctor or pharmacist.

## What's inside

| Module | What it does |
|---|---|
| `interactions.py` | `check_interactions(db, products, new=None)`: checks base moieties, ingredient-level and class-level rules, and duplicates. With `new`, it checks only n-1 pairs. |
| `models.py` | PostgreSQL schema: product, ingredient (+ salts, aliases, classes), interaction_rule, dataset_version. |
| `matching.py` | Brand search: normalise, then exact match, then a `pg_trgm` fuzzy match. |
| `ddinter.py` | DDInter CSV importer. It uses `data/ddinter_mapping.csv` (which DDInter drug is which ingredient). |
| `must_alert.py` | The Phansalkar 2012 high-priority pairs, expanded to ingredient rules. |
| `composition.py` | Parses composition text such as "Paracetamol (500mg) + Caffeine (30mg)" into suggested ingredients. |
| `seed.py` | A development seed: ~130 ingredients, ~80 Indian brands, Ayurvedic formulations and hand-written rules. |

## Run

```bash
docker compose up -d
python -m venv .venv && .venv/Scripts/pip install -r requirements.txt     # Windows; bin/ elsewhere
docker compose exec db psql -U medbuddy -c "CREATE DATABASE interactions_test"
.venv/Scripts/python -m pytest -q
```

Web app (search medicines, check them together in the browser):

```bash
docker compose exec db psql -U medbuddy -c "CREATE DATABASE interactions"
.venv/Scripts/python -m medbuddy_interactions.seed          # creates tables, loads the seed + must-alert rules
.venv/Scripts/python -m uvicorn medbuddy_interactions.api:app --reload
```

Open http://localhost:8000 for the method page (how a check works, with a GitHub link for reporting flaws) and
http://localhost:8000/check for the checker. The checker uses two endpoints: `GET /api/search?q=` (1–100 characters) and
`POST /api/check {"product_ids": [...]}` (1–30 IDs; unknown IDs come back as a 404 listing `detail.missing`).
Interactive API docs are switched off.

Hosted version: https://medint-gamma.vercel.app (Vercel project `medint`, database: Supabase project `medint`, Mumbai).
`DATABASE_URL` lives in a git-ignored `.env` locally and as a Vercel secret. To refresh:

```bash
.venv/Scripts/python -m medbuddy_interactions.import_1mg "<folder with medicines.csv, otc_list.csv, otc_details.csv>"
.venv/Scripts/python -m medbuddy_interactions.import_1mg relink   # after changing composition.py / name matching
npx vercel deploy --prod
```

The 1mg catalogue was scraped against 1mg's terms; every row carries `source = 'TATA_1MG_SCRAPE'` and can be removed
with `DELETE FROM product WHERE source = 'TATA_1MG_SCRAPE';`.

To use real data:
1. Download the DDInter CSVs from https://ddinter.scbdd.com/ into `data/raw/ddinter/`.
2. Run `python -m medbuddy_interactions.seed`, then
   `python -m medbuddy_interactions.ddinter suggest data/raw/ddinter`, hand-check `data/ddinter_mapping.csv`, then
   `python -m medbuddy_interactions.ddinter import data/raw/ddinter --version <version>`.

See `DATA-LICENSE.md` before using or sharing any data.
