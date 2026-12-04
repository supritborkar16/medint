# medbuddy-interactions

A drug–drug and herb–drug interaction checker for Indian medicines, split out of the MedBuddy app.
Everything it reports comes from a stored, sourced record (source, record ID, dataset version). Nothing is guessed.

It never says "safe". A check returns one of three outcomes:

- `INTERACTION_FOUND`: a stored rule matches two of the medicines.
- `NO_INTERACTION_FOUND_IN_CHECKED_SOURCES`: no stored rule matched. That is not the same as safe.
- `UNABLE_TO_ASSESS`: a medicine is unverified or its ingredients are unknown.

It also reports duplicate ingredients (for example two products that both contain paracetamol) with per-dose totals.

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

To use real data:
1. Download the DDInter CSVs from https://ddinter.scbdd.com/ into `data/raw/ddinter/`.
2. Run `python -m medbuddy_interactions.seed`, then
   `python -m medbuddy_interactions.ddinter suggest data/raw/ddinter`, hand-check `data/ddinter_mapping.csv`, then
   `python -m medbuddy_interactions.ddinter import data/raw/ddinter --version <version>`.

See `DATA-LICENSE.md` before using or sharing any data.
