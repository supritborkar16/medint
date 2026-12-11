# Consolidated problem index with exact locations

Every catalogued problem in this review, grouped by report. Severity is the assigned severity in the detailed report.

## How to read the locations

- All relative file paths are under the branch worktree:

  `.claude/worktrees/medent-drug-interaction-overview-89f268/`

  For example, `medbuddy_interactions/interactions.py:40` means
  `.claude/worktrees/medent-drug-interaction-overview-89f268/medbuddy_interactions/interactions.py`, line 40.

- `main:` means the file is in the main checkout at `7ea94ce`.
- `live DB` means the live Supabase catalogue inspected read-only on 2026-12-05.
- `live API` means `https://medint-gamma.vercel.app`.
- Line ranges are inclusive.

Totals: **88 entries** - 2 P0, 13 P1, 41 P2, 32 P3.

---

## 01 - Safety-critical (8)

| ID | Sev | Problem | Exact location |
|---|---|---|---|
| SAF-01 | P0 | Unreviewed `AUTO_MAPPED` compositions are used for clinical findings | `medbuddy_interactions/interactions.py:40`; related: `medbuddy_interactions/import_1mg.py:8-9`, `medbuddy_interactions/static/index.html:199`, `README.md:10`; live API `POST /api/check {"product_ids":[104827,39]}` |
| SAF-02 | P0 | Composition parser fragments names, hiding interactions and duplicates | `medbuddy_interactions/composition.py:16`; `medbuddy_interactions/import_1mg.py:114-119`; live DB `ingredient.id=1265`, `product.id=27496`, `interaction_rule.id=16`; live API `POST /api/check {"product_ids":[27496,39]}` and `{"product_ids":[392,62]}` |
| SAF-03 | P1 | All 426 rules are unreviewed, but the headline says "Interaction documented" | `medbuddy_interactions/static/index.html:335-343` and `:367`; live DB `interaction_rule.review_status` = `UNREVIEWED` for 426/426 |
| SAF-04 | P1 | A minor interaction is rendered as an amber "moderate" result | `medbuddy_interactions/static/index.html:336`; live API/browser `POST /api/check {"product_ids":[103,57]}`, rule `25` severity `minor` |
| SAF-05 | P1 | Raw composition is hidden for auto-mapped products, so users cannot verify the parse | `medbuddy_interactions/import_1mg.py:124`; `medbuddy_interactions/matching.py:85`; `medbuddy_interactions/static/index.html:288-290` |
| SAF-06 | P1 | Non-medicines and unrelated fuzzy matches appear in medicine search | `medbuddy_interactions/matching.py:66-73`; live API `GET /api/search`; live DB `product.dosage_form` values `condoms`, `packs`, `gummies`, `oil`, `jar` |
| SAF-07 | P2 | Prescription-only status is imported from the source but never modelled or shown | `tests/test_import_1mg.py:37`; `medbuddy_interactions/import_1mg.py:99-124` (reads only name/composition/pack_size/manufacturer); `medbuddy_interactions/models.py:82-106` (`Product` has no Rx field) |
| SAF-08 | P2 | The "Liv 52" example cannot be assessed; the Ayurvedic claim overpromises | `medbuddy_interactions/static/index.html:155`; live API `GET /api/search?q=Liv%2052` |

---

## 02 - Bugs and behaviour (14)

| ID | Sev | Problem | Exact location |
|---|---|---|---|
| BUG-01 | P1 | A corrupt `localStorage` value permanently breaks the page | `medbuddy_interactions/static/index.html:193-194`; crash at `:281` (`meds.map`) |
| BUG-02 | P2 | Clearing the search box while a search is in flight reopens stale suggestions | `medbuddy_interactions/static/index.html:227-236`, `:255-258` |
| BUG-03 | P1 | A failed check leaves the previous findings and sources visible under an error | `medbuddy_interactions/static/index.html:312-317` |
| BUG-04 | P1 | One deleted saved product makes the app silently wipe the whole saved list | `medbuddy_interactions/static/index.html:303-307`; `medbuddy_interactions/api.py:42-44` |
| BUG-05 | P2 | A 101+ character search becomes a generic "check your connection" error | `medbuddy_interactions/static/index.html:154` (no `maxlength`); `medbuddy_interactions/api.py:34` (`max_length=100`) |
| BUG-06 | P2 | 31 medicines become a generic "check your connection" error | `medbuddy_interactions/api.py:25` (`max_length=30`); `medbuddy_interactions/static/index.html:261-267` (no cap in `add()`) |
| BUG-07 | P2 | Every API error is reported as a connection problem | `medbuddy_interactions/static/index.html:235`, `:315` |
| BUG-08 | P2 | Fetches have no timeout or cancellation | `medbuddy_interactions/static/index.html:221-225`, `:303-304` |
| BUG-09 | P3 | Expanding a detail then re-rendering collapses it and loses focus | `medbuddy_interactions/static/index.html:279-295` |
| BUG-10 | P3 | No cross-tab synchronisation; two tabs can overwrite each other | `medbuddy_interactions/static/index.html:194` (read once), `:280` (write, no `storage` listener) |
| BUG-11 | P3 | No loading state while search/check is running | `medbuddy_interactions/static/index.html:227-236` (`runSearch`), `:299-317` (`runCheck`); no busy flag |
| BUG-12 | P2 | `citation_url` is placed in `href` without a scheme allowlist | `medbuddy_interactions/static/index.html:365` |
| BUG-13 | P3 | "Composition unavailable" is shown even when raw composition text exists | `medbuddy_interactions/static/index.html:200`; `medbuddy_interactions/import_1mg.py:159-161` |
| BUG-14 | P3 | The example button stays broken after one failed load | `medbuddy_interactions/static/index.html:270-277` |

---

## 03 - Security, privacy and legal (8)

| ID | Sev | Problem | Exact location |
|---|---|---|---|
| SEC-01 | P1 | Live Supabase credentials and a Vercel OIDC token are stored in plaintext local files | `.env` (123 bytes, `DATABASE_URL` with Supabase password); `.env.local` (1,227 bytes, Vercel OIDC token); both at the worktree root |
| SEC-02 | P2 | Root `.gitignore` does not ignore `.env`, `.env.*` or `.vercel` | `main:.gitignore` (only `.venv/`, `__pycache__/`, `.pytest_cache/`, `data/raw/`) |
| SEC-03 | P2 | Public API has no authentication, rate limiting or server-side cache | `medbuddy_interactions/api.py` (no auth dependency); `medbuddy_interactions/app.py` (no rate-limit middleware); live `/api/search`, `/api/check` |
| SEC-04 | P2 | Document is missing CSP, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options` and `Permissions-Policy` | Live response headers of `GET https://medint-gamma.vercel.app/`; no header config in the repository |
| SEC-05 | P1 | 1mg data was scraped against the site's terms and is republished; the data licence does not address it | `README.md:56`; `DATA-LICENSE.md` (no 1mg section); live DB `product.source='TATA_1MG_SCRAPE'` |
| SEC-06 | P3 | No privacy notice or terms of use | `medbuddy_interactions/static/index.html` footer (no privacy/terms link); browser `localStorage` key `medint.meds` at `:192-194` |
| SEC-07 | P2 | Docker Compose exposes Postgres on all interfaces with default credentials | `main:docker-compose.yml`, `ports: "5433:5432"` and `POSTGRES_PASSWORD: medbuddy` |
| SEC-08 | P3 | API docs and OpenAPI schema are public | `medbuddy_interactions/api.py:20` (`FastAPI(..., docs_url="/api/docs")`); live `/api/docs`, `/openapi.json` |

---

## 04 - Data quality (14)

| ID | Sev | Problem | Exact location |
|---|---|---|---|
| DQ-01 | P1 | 16,967 products (9.3%) have no ingredients and can never be assessed | live DB `product` with no `product_ingredient` row (`16967`); live API `GET /api/search?q=Liv%2052` |
| DQ-02 | P1 | Only 91 of 182,343 products are verified; 165,285 are auto-mapped | live DB `product.verification_status` (`VERIFIED 91`, `AUTO_MAPPED 165285`, `UNVERIFIED 16967`); `medbuddy_interactions/models.py:18-19`; `medbuddy_interactions/static/index.html:199` |
| DQ-03 | P1 | 147 ingredient names contain doses and 27 contain slashes | live DB `ingredient.canonical_name`; examples `ingredient.id` 335, 336, 348, 395, 455, 513, 596, 1265 |
| DQ-04 | P1 | The paracetamol/acetaminophen synonym became a separate ingredient | live DB `ingredient.id=1` (`paracetamol`), `ingredient.id=1265` (`paracetamol/acetaminophen`), `product.id=27496`, `interaction_rule.id=16`; live API `POST /api/check {"product_ids":[27496,39]}` |
| DQ-05 | P2 | Catalogue contains non-medicines and search returns them as medicines | live API `GET /api/search?q=condom`, `?q=gummies`, `?q=zzzzzz`; live DB `product.dosage_form` |
| DQ-06 | P2 | The "Liv 52" placeholder cannot be assessed | `medbuddy_interactions/static/index.html:155`; live API `GET /api/search?q=Liv%2052` |
| DQ-07 | P2 | 44 seed rules have no citation, URL or licence | live DB `interaction_rule.citation_text`, `.citation_url`, `.licence` all null for 44 `MEDBUDDY_SEED` rules; `medbuddy_interactions/static/index.html:365` |
| DQ-08 | P2 | `rx_required` is ignored | `tests/test_import_1mg.py:37`; `medbuddy_interactions/import_1mg.py:99-124`; `medbuddy_interactions/models.py:82-106` |
| DQ-09 | P2 | 7,216 products have at least one ingredient with no amount | live DB `product_ingredient.amount` / `.unit` (`9082` null rows across `7216` products); duplicate handling in `medbuddy_interactions/interactions.py` |
| DQ-10 | P3 | 209 product names exceed 120 characters | live DB `product.brand_name` (`length > 120`, `209` rows); `medbuddy_interactions/static/index.html:244` |
| DQ-11 | P2 | Fuzzy search returns unrelated products | `medbuddy_interactions/matching.py:66-73`; live API `GET /api/search?q=zzzzzz`, `?q=sanitary%20pad`, `?q=condom`; auto-select at `static/index.html:234` |
| DQ-12 | P2 | Seed product matching ignores manufacturer | `medbuddy_interactions/seed.py:452-454`; unique key at `medbuddy_interactions/models.py:100` |
| DQ-13 | P2 | OTC rows with free-text ingredients remain `UNVERIFIED` | `medbuddy_interactions/import_1mg.py:142-161` (specifically `:160`) |
| DQ-14 | P3 | No category/medicine-type filter in search or check | `medbuddy_interactions/matching.py:81-90`; `medbuddy_interactions/api.py` search signature; `medbuddy_interactions/static/index.html` search controls |

---

## 05 - Performance, reliability and operations (16)

| ID | Sev | Problem | Exact location |
|---|---|---|---|
| PERF-01 | P2 | `product_ingredient` has no index on `ingredient_id`; lookups do a full scan | live DB indexes on `product_ingredient` (only PK `(product_id, ingredient_id)`); `medbuddy_interactions/matching.py:40-50`; measured `EXPLAIN (ANALYZE, BUFFERS)` |
| PERF-02 | P3 | Ingredient matching performs an N+1 `db.get()` per candidate | `medbuddy_interactions/matching.py:23-37` |
| PERF-03 | P2 | Every request hits Supabase; no server-side cache | `medbuddy_interactions/api.py` (no cache layer); `medbuddy_interactions/db.py:21-22` (`NullPool` on Vercel) |
| PERF-04 | P2 | Expensive fuzzy search accepts up to 100 characters with no query budget | `medbuddy_interactions/api.py:34` (`max_length=100`); `medbuddy_interactions/matching.py` `normalise()` |
| PERF-05 | P2 | No migrations; `create_all()` cannot add an enum value to an existing database | `medbuddy_interactions/seed.py:481-483` (`create_all`); `medbuddy_interactions/models.py:17-19,91` (enum + `AUTO_MAPPED`) |
| PERF-06 | P2 | No health check, monitoring, alerting or documented backup/restore runbook | repository-wide: no `/healthz` or `/ready`, no Sentry/OpenTelemetry/log config, no backup/restore document |
| PERF-07 | P2 | No CI, linting, type checking or coverage gate | repository root: no `.github/workflows`, no `pyproject.toml`, no Ruff/Flake8/mypy/pyright/coverage config or pre-commit hook |
| PERF-08 | P2 | `seed --reset` is documented but not implemented | `medbuddy_interactions/seed.py:8` (docstring); `medbuddy_interactions/seed.py:478-482` (`__main__` has no `argparse`, ignores `sys.argv`) |
| PERF-09 | P2 | DDInter import skips existing rules across dataset versions | `medbuddy_interactions/ddinter.py:111-116` |
| PERF-10 | P3 | DDInter source IDs are parsed by a fixed 7-character suffix | `medbuddy_interactions/ddinter.py:106` (`int(x[7:])`) |
| PERF-11 | P3 | Search docstring says top 5; the API returns 8 | `medbuddy_interactions/matching.py:1` (docstring), `:53` (`limit: int = 5`); `medbuddy_interactions/api.py:35` (`limit=8`) |
| PERF-12 | P3 | Search ties are ordered by row ID, not relevance | `medbuddy_interactions/matching.py:70-73`, `:76` |
| PERF-13 | P3 | Unused import and style nits in `seed.py` / `ddinter.py` | `medbuddy_interactions/seed.py:10` (unused `sys`), `:464` (`dv =_get_or_add`); `medbuddy_interactions/ddinter.py:73` and `:106` (`ids` rebound) |
| PERF-14 | P3 | Several schema models are unused by this application | `medbuddy_interactions/models.py:154-240` (`Medication`, `InteractionReview`, `JournalEvent`, `BatchAlert`, `DoseLog`); `medbuddy_interactions/seed.py:460-462` |
| PERF-15 | P3 | No `.env.example` or setup template | repository root (no `.env.example`); `medbuddy_interactions/db.py` fallback DSN |
| PERF-16 | P3 | DDInter mapping can attach a rule to a salt ingredient that never matches | `medbuddy_interactions/ddinter.py:73`; `medbuddy_interactions/interactions.py:30`; `data/ddinter_mapping.csv` (141 rows, 0 salt today) |

---

## 06 - Accessibility, UX and SEO (13)

| ID | Sev | Problem | Exact location |
|---|---|---|---|
| A11Y-01 | P2 | Lighthouse accessibility is 0.90 with the empty suggestion state and 0.96 with results | hosted Lighthouse runs against `https://medint-gamma.vercel.app` (empty result state vs normal results) |
| A11Y-02 | P2 | The empty suggestion `<li>` has no role inside a `role="listbox"` | `medbuddy_interactions/static/index.html:157` (listbox), `:247` (bare `<li class="empty">`) |
| A11Y-03 | P2 | Dark-mode `.meta` text has 4.26:1 contrast at 12px (needs 4.5:1) | `medbuddy_interactions/static/index.html:23` (`--faint: #74817b`), `:62` (`.meta { color: var(--faint); font-size: 12px; }`) |
| A11Y-04 | P2 | Search results, check results and errors are not announced with `aria-live` | `medbuddy_interactions/static/index.html:238-253` (`paintSuggest`), `:325-406` (`paint`), `:235` and `:315` (errors); no `aria-live` in file |
| A11Y-05 | P2 | Focus and open/closed state are lost on every re-render | `medbuddy_interactions/static/index.html:279-295` (`changed()` replaces `#meds`) |
| A11Y-06 | P3 | No loading/busy state or `aria-busy` | `medbuddy_interactions/static/index.html:227-236`, `:299-317`; no `aria-busy` attribute in file |
| A11Y-07 | P3 | Error text is not associated with the search input or check result | `medbuddy_interactions/static/index.html:235` (search error), `:315` (check error), input at `:154` |
| A11Y-08 | P3 | No skip link | `medbuddy_interactions/static/index.html:141` (`<body>` start; no skip link before the header) |
| A11Y-09 | P2 | SEO: no meta description, no robots.txt, weak Lighthouse SEO | `medbuddy_interactions/static/index.html:3-140` (`<head>`, no meta description); live `GET /robots.txt` returns 404 JSON; Lighthouse SEO 0.60-0.75 |
| A11Y-10 | P3 | No favicon, Open Graph or Twitter card metadata | `medbuddy_interactions/static/index.html:3-140` (`<head>`, no `link rel="icon"`, `og:*`, `twitter:*`) |
| A11Y-11 | P3 | Long product names and fixed 180-character ingredient summaries | `medbuddy_interactions/static/index.html:244` (`ings.slice(0, 180)`; brand name untruncated) |
| A11Y-12 | P3 | No "clear all" action; removal is one-by-one | `medbuddy_interactions/static/index.html:279-295` (list rendering/removal; no bulk clear control) |
| A11Y-13 | P3 | `aria-activedescendant` is not cleared when suggestions close | `medbuddy_interactions/static/index.html:255-258` (`closeSuggest`; no `removeAttribute`) |

---

## 07 - Code quality, tests, documentation and process (15)

| ID | Sev | Problem | Exact location |
|---|---|---|---|
| CQ-01 | P2 | The runnable web app is only in a local worktree hidden from `main`; the two branches are different products | `main@7ea94ce` vs worktree branch `d46e5d3`; `.git/info/exclude`; deployed app `https://medint-gamma.vercel.app` |
| CQ-02 | P2 | README says "Nothing is guessed", but fuzzy search, auto-mapping and hand-written rules all guess | `README.md:3-4`; `medbuddy_interactions/matching.py:66-73`; `medbuddy_interactions/import_1mg.py:114-119`; `medbuddy_interactions/composition.py:16`; `DATA-LICENSE.md` |
| CQ-03 | P2 | README says unverified products return `UNABLE_TO_ASSESS`; the branch does the opposite for `AUTO_MAPPED` | `README.md:10`; `medbuddy_interactions/interactions.py:40` |
| CQ-04 | P2 | Main README has no web-app, schema, seed, hosted-deployment or environment instructions | `main:README.md` (stops at DDInter import); `README.md` in the worktree adds the missing sections |
| CQ-05 | P2 | `DATA-LICENSE.md` does not cover the 1mg scrape | `DATA-LICENSE.md`; `README.md:56` |
| CQ-06 | P2 | No frontend, accessibility, error-path or performance tests | `tests/` (34 pytest tests only; no JS/Playwright/axe/performance tests) |
| CQ-07 | P2 | The UI ignores `match_type` and `score`, so fuzzy matches look exact | `medbuddy_interactions/matching.py:78`; `medbuddy_interactions/static/index.html:261-265` (`add()` stores no match metadata), auto-select at `:234` |
| CQ-08 | P3 | `new_product_id` is returned but never used; every add runs a full check | `medbuddy_interactions/interactions.py:38-43`, `:119-122`; `medbuddy_interactions/static/index.html:303-304` (sends all IDs) |
| CQ-09 | P3 | No response models / typed API contract | `medbuddy_interactions/api.py` (raw dicts; no `response_model` / Pydantic response schema) |
| CQ-10 | P3 | Dead frontend constants and unused fields | `medbuddy_interactions/static/index.html:320` (`SEV_ORDER` unused); `medbuddy_interactions/matching.py:78` (`match_type`/`score` ignored); `medbuddy_interactions/interactions.py:119-122` (`new_product_id` ignored) |
| CQ-11 | P3 | No formatter/linter/type checker configuration | repository-wide: no Ruff, Flake8, mypy, pyright, Prettier or ESLint config |
| CQ-12 | P3 | Tests miss the exact live failures in this report | `tests/` (no tests for `AUTO_MAPPED` contract, slash/nested parsing, minor UI class, 101-character search, 31-medicine check, localStorage corruption, 404 wipe, search race, stale failed-check content) |
| CQ-13 | P3 | The commit split makes the hosted app hard to reproduce | `main@7ea94ce` vs branch `d46e5d3`; no tag, release note, `/version` endpoint or deployment manifest |
| CQ-14 | P3 | No `pyproject.toml`, package metadata or supported-Python declaration | repository root (dependencies only in `requirements.txt`) |
| CQ-15 | P3 | The branch's `__init__.py`/package boundary is not documented | `medbuddy_interactions/__init__.py`; `README.md` (no package API section) |

---

## Cross-references between duplicate findings

These IDs describe the same underlying defect from different angles and are not independent bugs:

- `SAF-01` = `CQ-03`
- `SAF-02` = `DQ-03` = `DQ-04`
- `SAF-06` = `DQ-05` = `DQ-11` = `CQ-07`
- `SAF-07` = `DQ-08`
- `SAF-08` = `DQ-06`
- `SAF-05` = `BUG-13` (related display gap)
- `BUG-03` = `A11Y-04` / `A11Y-07` (stale/error announcement)
- `BUG-09` = `A11Y-05`
- `BUG-11` = `A11Y-06`
- `SEC-05` = `CQ-05`
- `PERF-03` = `SEC-03` (no cache / no rate limit share the same exposure)
- `PERF-07` = `CQ-11` (missing CI vs missing lint config)
