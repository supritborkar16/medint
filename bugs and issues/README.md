# MedInt review: bugs, flaws and risks

Review date: 2026-12-05

Reviewed targets:

- Main branch `main` at `7ea94ce` (Python library, seed, importers, tests).
- Branch `claude/medent-drug-interaction-overview-89f268` at `d46e5d3` (FastAPI API, static web UI, 1mg importer, extra tests).
- Hosted deployment: <https://medint-gamma.vercel.app>
- Live Supabase catalogue (read-only queries only).

No source file was modified. The only new files are inside this `bugs and issues` folder.

## How this was tested

- Static review of all Python modules, tests, README, licence notes, Docker Compose, dependency list and the single-page UI.
- Read-only SQL against the live catalogue for row counts, review states, mapping quality and query plans.
- Live API probes with `curl` and Python `requests` (search, check, error cases, headers).
- Real-browser testing through the OpenCode browse extension (Brave) on the hosted deployment, including:
  - corrupt `localStorage`;
  - failed-check state;
  - stale search result race;
  - 120-character search;
  - saved product that no longer exists;
  - minor-severity rendering.
- Lighthouse accessibility and SEO runs from the in-app Chromium browser.
- A full-page screenshot of the current hosted result is included at `evidence/hosted-app-results.png`.

Important limitation: the OpenCode browse extension was initially offline in this session. It was reconnected later, and the browser checks above were then run in the user's Brave browser. Lighthouse was run in the in-app browser. No production data was written.

## Severity legend

| Severity | Meaning |
|---|---|
| **P0 - Critical** | Can produce a clinically misleading result, hide a real interaction, or show a fabricated interaction as if it were sourced. |
| **P1 - High** | Safety, privacy, legal or data-integrity issue that should block a public launch. |
| **P2 - Medium** | User-visible bug, reliability/performance problem, accessibility failure or operational gap. |
| **P3 - Low** | Minor UX, maintainability, documentation or polish issue. |

Totals across the seven reports: **88 catalogued entries** - 2 P0, 13 P1, 41 P2, 32 P3. A few entries are deliberate cross-references to the same underlying defect (for example `SAF-01` and `CQ-03`), not independent issues.

## Top risks

1. **Unreviewed auto-mapped compositions are used for clinical findings.** `AUTO_MAPPED` products are labelled "Unverified composition" in the UI but are still treated as assessable. A sample (`Pacimol MF` + `Warf 5`) returns two findings. This contradicts the README contract that an unverified product returns `UNABLE_TO_ASSESS` (`SAF-01`).
2. **The composition parser fragments real ingredient names, which can hide interactions.** `Paracetamol/Acetaminophen` becomes its own ingredient, so `Dismol P 50mg/500mg Injection` + `Warf 5` returns `NO_INTERACTION_FOUND_IN_CHECKED_SOURCES` even though a paracetamol-warfarin rule exists. `Thiamine(Vitamin B1)` and `Vitamin B6 (Pyridoxine)` are stored as dose-bearing ingredient names, so duplicate thiamine/pyridoxine is missed (`SAF-02`, `DQ-03`, `DQ-04`).
3. **All 426 interaction rules are `UNREVIEWED`, but the UI headline says "Interaction documented".** 398 of the 426 are major. The detail panel does admit "Not yet reviewed by a pharmacist", but the headline and ordering give a stronger impression than the evidence supports (`SAF-03`).
4. **A corrupt saved list permanently breaks the page** with `TypeError: meds.map is not a function` until storage is manually cleared (`BUG-01`).
5. **A saved product deleted from the catalogue silently wipes the user's entire saved medicine list** (`BUG-04`).
6. **The live database is 91 verified products out of 182,343, with 16,967 products that have no ingredients at all** (`DQ-01`, `DQ-02`).

## Files in this folder

| File | Contents |
|---|---|
| `00-problem-index.md` | All 88 findings in one table, each with severity and exact file/line, database object or live endpoint. |
| `01-safety-critical.md` | Findings that can change a clinical interpretation: auto-mapping, parser failures, unreviewed rules, severity labels, prescription status. |
| `02-bugs-and-behaviour.md` | Reproducible UI and API bugs. |
| `03-security-privacy-legal.md` | Secrets, public API abuse, headers, scraping terms, privacy. |
| `04-data-quality.md` | Live catalogue coverage, ingredient quality, search pollution, review state. |
| `05-performance-reliability.md` | Query plans, indexes, caching, migrations, operations, importer bugs. |
| `06-accessibility-ux-seo.md` | Lighthouse, keyboard/screen-reader issues, contrast, SEO. |
| `07-code-quality-tests-docs.md` | Branch divergence, tests, documentation claims, dead code and miscellaneous nits. |
| `evidence/hosted-app-results.png` | Full-page screenshot of the hosted app with a real interaction result (the app's example/test list; no patient identity is shown). |
| `evidence/reproduction-log.md` | Commands, API responses, browser evaluations, query plan and header evidence for the findings. |

## What is already good

These are not defects and should not be regressed:

- The UI never uses the word "safe" for a negative result. It shows "This does not mean the combination is safe."
- The prototype banner is visible at the top.
- Findings carry severity, evidence, relevance, source, record ID, dataset version and review state.
- Duplicate ingredients are separated into active medicines and supplements, and a dose total is only shown when units/forms are compatible.
- SQL is parameterised; the search path is not injectable.
- The API rejects empty lists, more than 30 IDs, non-integer IDs and over-long search strings with `422`.
- `tests/conftest.py` has a guard that refuses a database name without `test`.

## Suggested launch gate

At minimum, before calling this a public medicine checker:

1. Do not run interaction checks on `AUTO_MAPPED` products until they are verified, or make the UI outcome explicitly "unverified, not assessed".
2. Fix composition parsing for slashes and nested parentheses, and add regression tests for the live examples in this folder.
3. Require pharmacist review for any rule shown as "documented", or change the wording to "stored, unreviewed rule".
4. Fix the localStorage, 404-wipe, stale-result and error-state bugs.
5. Rotate the exposed Supabase password and Vercel OIDC token; add `.env` and `.vercel` to the root `.gitignore`.
6. Add a missing index on `product_ingredient.ingredient_id`, then re-measure search latency.
7. Add frontend tests and accessibility checks to CI.
