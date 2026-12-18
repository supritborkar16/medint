<p align="center">
  <a href="https://medint-gamma.vercel.app/"><img src="media/banner.svg" alt="MedInt: interaction checks for Indian medicines, every finding traced to its source" width="100%"></a>
</p>

<p align="center">
  <a href="https://medint-gamma.vercel.app/check"><img alt="Live checker" src="https://img.shields.io/badge/live%20checker-open-ff5a2e?style=for-the-badge&labelColor=141013"></a>
  <img alt="Prototype" src="https://img.shields.io/badge/prototype-not%20clinically%20validated-ffc857?style=for-the-badge&labelColor=141013">
  <img alt="FastAPI and PostgreSQL" src="https://img.shields.io/badge/fastapi%20%C2%B7%20postgresql-python-ff8a66?style=for-the-badge&labelColor=141013">
  <img alt="Hosted on Vercel" src="https://img.shields.io/badge/hosted%20on-vercel-5fd29a?style=for-the-badge&labelColor=141013">
</p>

<p align="center"><b>A drug–drug and herb–drug interaction checker for Indian medicines</b>, split out of the MedBuddy app.<br>
Type the brands you take. MedInt breaks them into ingredients, checks every pair against stored rules,<br>and shows the source, record ID and dataset version behind each finding.</p>

---

## One check, start to finish

<p align="center"><img src="media/method-hero.jpg" alt="The MedInt method page: Combiflam plus Warf 5 goes to three ingredients, three rule sources, a match on ibuprofen with warfarin, and the result Found" width="100%"></p>

| | What you do | What MedInt does |
|---|---|---|
| 🔎 | Type a brand, like *Combiflam* or *Warf 5* | Finds the exact product. Close spellings are offered as suggestions, never picked for you |
| 🧪 | Add two or more medicines | Breaks each product into its ingredients, salt forms reduced to the base drug |
| 📚 | Wait a moment | Checks every pair against the hand-written seed rules, DDInter and the Phansalkar 2012 high-priority list |
| 🧾 | Read the result | Each finding shows severity, source, record ID, dataset version and review status |
| ➕ | Take the same drug twice | Flags repeated ingredients, like *Dolo 650* with *Crocin*, with the listed strengths added up |

It never says "safe". Every check ends in one of three outcomes:

- **Found** (`INTERACTION_FOUND`): a stored rule matches two of your medicines. Products whose composition was parsed rather than hand-checked are flagged on every finding.
- **None listed** (`NO_INTERACTION_FOUND_IN_CHECKED_SOURCES`): no stored rule matched. That is a gap in the rulebook, not a clearance.
- **Can't assess** (`UNABLE_TO_ASSESS`): a medicine has no usable ingredient list.

> MedInt is decision support only. It is not clinically reviewed, and no rule has been checked by a pharmacist yet. Never start, stop or change a medicine because of it: ask your doctor or pharmacist.

## The site

<p align="center"><img src="media/your-turn.jpg" alt="The closing panel of the method page on a grainy ember gradient, inviting readers to point out a flaw on GitHub" width="100%"></p>

**[medint-gamma.vercel.app](https://medint-gamma.vercel.app/)** has two pages: the method (`/`), which writes out every step so anyone can find the flaws, and the checker (`/check`).

- **Graphite and ember.** Warm near-black `#141013`, safety orange `#ff5a2e` where you act, rose for major, yellow for moderate. Geist and Geist Mono.
- **A live grain gradient.** The hero, the checker header and the closing panel share one small WebGL shader that the cursor can stir. Without WebGL it falls back to a CSS gradient.
- **A check you can watch.** The hero tree runs a real check row by row, and its connectors are drawn from layout positions, so they stay attached to the boxes.
- **No AI in the loop.** We don't let AI decide what is dangerous: every warning comes from a stored record, never from a language model.
- **Locked down.** A strict Content Security Policy, local scripts only, no cookies and no analytics.

## Run it locally

```powershell
docker compose up -d
python -m venv .venv; .venv/Scripts/pip install -r requirements.txt
docker compose exec db psql -U medbuddy -c "CREATE DATABASE interactions"
.venv/Scripts/python -m medbuddy_interactions.seed
.venv/Scripts/python -m uvicorn medbuddy_interactions.api:app --reload
```

Then open http://localhost:8000 for the method page and http://localhost:8000/check for the checker. The checker uses two endpoints:

- `GET /api/search?q=`: 1 to 100 characters.
- `POST /api/check {"product_ids": [...]}`: 1 to 30 IDs. Unknown IDs come back as a 404 that lists them in `detail.missing`.

The interactive API docs are switched off.

**Tests:**

```powershell
docker compose exec db psql -U medbuddy -c "CREATE DATABASE interactions_test"
.venv/Scripts/python -m pytest -q
```

## Layout

```
app.py                         Vercel entry point (the ASGI app)
medbuddy_interactions/
  api.py                       FastAPI routes, security headers, the two pages
  interactions.py              check_interactions(): pairs, class rules, repeated ingredients
  models.py                    PostgreSQL schema: product, ingredient, interaction_rule, dataset_version
  matching.py                  brand search: normalise, exact match, then pg_trgm fuzzy match
  composition.py               parses "Paracetamol (500mg) + Caffeine (30mg)" into ingredients
  ddinter.py                   DDInter importer, using data/ddinter_mapping.csv
  must_alert.py                the Phansalkar 2012 high-priority pairs as ingredient rules
  seed.py                      dev seed: ~130 ingredients, ~80 Indian brands, Ayurvedic formulations
  import_1mg.py                bulk catalogue import from online pharmacy listings
  static/                      index.html (method), check.html (checker), site.css, site.js,
                               method.js (hero tree, footer wordmark), grainient.js, logo SVGs
brand/                         the MedInt logo: mark and wordmark, dark and light
media/                         the banner and screenshots in this README
tests/                         pytest suite (needs PostgreSQL)
```

## Data

- **DDInter 2.0:** `python -m medbuddy_interactions.ddinter fetch2 data/raw/ddinter2-api` fetches the 2.0 pairs for every verified drug in the mapping (the site's own CSV download is still the 1.0 data), then `ddinter import data/raw/ddinter2-api --version 2.0-<date>` upgrades the stored DDInter rules.
- **DDInter 1.0:** download the CSVs from https://ddinter.scbdd.com/ into `data/raw/ddinter/`. Then run `python -m medbuddy_interactions.ddinter suggest data/raw/ddinter`, hand-check `data/ddinter_mapping.csv`, and import it with `python -m medbuddy_interactions.ddinter import data/raw/ddinter --version <version>`.
- **Catalogue:** `python -m medbuddy_interactions.import_1mg "<folder>"`, then `import_1mg relink` after changing the parser or name matching. The rows were scraped against the source site's terms. Each one carries `source = 'TATA_1MG_SCRAPE'`, and `DELETE FROM product WHERE source = 'TATA_1MG_SCRAPE';` removes them all.

Read [DATA-LICENSE.md](DATA-LICENSE.md) before you use or share any data. DDInter is CC BY-NC-SA 4.0.

## Deploys

The site is hosted on Vercel (project `medint`) with its database on Supabase (Mumbai). `DATABASE_URL` lives in a git-ignored `.env` locally and as a Vercel secret. To deploy by hand, run `npx vercel deploy --prod`.

## Questions and flaws

[Open an issue](https://github.com/supritborkar16/medint/issues). A wrong rule, a missing pair or a better source all get answered in the open. MedInt is non-commercial and began at the Solvathon 2026 hackathon, from a problem raised by hospital doctors.
