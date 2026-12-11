# 07 - Code quality, tests, documentation and process

| ID | Severity | Finding |
|---|---|---|
| CQ-01 | **P2** | The runnable web app is only in a local worktree hidden from `main`; the two branches are different products |
| CQ-02 | **P2** | The README says "Nothing is guessed", but fuzzy search, auto-mapping and hand-written rules all guess |
| CQ-03 | **P2** | The README says unverified products return `UNABLE_TO_ASSESS`; the branch does the opposite for `AUTO_MAPPED` |
| CQ-04 | **P2** | The main README has no web-app, schema, seed, hosted-deployment or environment instructions |
| CQ-05 | **P2** | `DATA-LICENSE.md` does not cover the 1mg scrape |
| CQ-06 | **P2** | No frontend, accessibility, error-path or performance tests |
| CQ-07 | **P2** | The UI ignores `match_type` and `score`, so fuzzy matches look exact |
| CQ-08 | **P3** | `new_product_id` is returned but never used; every add runs a full check |
| CQ-09 | **P3** | No response models / typed API contract |
| CQ-10 | **P3** | Dead frontend constants and unused fields |
| CQ-11 | **P3** | No formatter/linter/type checker configuration |
| CQ-12 | **P3** | Tests miss the exact live failures in this report |
| CQ-13 | **P3** | The commit split makes the hosted app hard to reproduce |
| CQ-14 | **P3** | No `pyproject.toml`, no package metadata, no supported-Python declaration |
| CQ-15 | **P3** | The branch's `__init__.py`/package boundary is not documented |

---

## CQ-01 - The runnable web app is only in a local worktree hidden from `main`; the two branches are different products

**Severity: P2.**

### Evidence

- Main checkout: `main` at `7ea94ce`. It contains the Python library, seed, importers, tests, `docker-compose.yml`, README and data licence.
- Worktree: `.claude/worktrees/medent-drug-interaction-overview-89f268`, branch `claude/medent-drug-interaction-overview-89f268` at `d46e5d3`. It contains `app.py`, `api.py`, the static UI, `import_1mg.py`, branch-specific tests and a `.env`.
- The worktree is excluded through `.git/info/exclude`, so `git status` in the main checkout stays clean. A reviewer can easily miss it.
- The hosted deployment at `https://medint-gamma.vercel.app` is built from the branch, not from `main`.

### Impact

- The "project" has two different behaviours and schemas.
- A bug fix on `main` does not reach the hosted app; a fix in the worktree is not in the main branch.
- No one can reproduce the hosted app from a normal clone of `main`.
- The reviewer/user may think the web app is part of the main repo when it is not.

### Suggested fix

- Merge the web app into `main` (or a proper feature branch with a PR).
- Remove the local `.git/info/exclude` dependency; add the worktree only if it is intentional.
- Add a release note that maps the hosted deployment to a commit.
- Add a smoke test that checks the deployed commit.

---

## CQ-02 - The README says "Nothing is guessed", but fuzzy search, auto-mapping and hand-written rules all guess

**Severity: P2.**

### Evidence

`README.md:3-4` and the branch README:

> Everything it reports comes from a stored, sourced record (source, record ID, dataset version). Nothing is guessed.

What actually happens:

- Search uses `pg_trgm` fuzzy similarity with a 0.3 threshold (`.../matching.py:66-73`). A query like `zzzzzz` returns unrelated products.
- `import_1mg.py` creates a new ingredient when an exact/alias match fails (`.../import_1mg.py:114-119`). That is a guess in the opposite direction: a new ingredient rather than a known one.
- The parser splits on `+` and a simple parentheses regex; the 147 dose-bearing names and 27 slash names are the result.
- 44 seed rules are hand-written and have no external citation (DQ-07).
- The data licence itself says seed rules were "hand-written for development" and are unreviewed.

### Impact

The strongest sentence in the README is false in the ordinary sense of "guess". This is a trust and regulatory problem for a medical app.

### Suggested fix

Replace with precise wording:

> Every result is backed by a stored catalogue row or rule. Catalogue matching can be exact or fuzzy; auto-mapped compositions are not clinically reviewed. The app never claims a combination is safe.

Also show `match_type` in the UI (CQ-07).

---

## CQ-03 - The README says unverified products return `UNABLE_TO_ASSESS`; the branch does the opposite for `AUTO_MAPPED`

**Severity: P2.**

### Evidence

README:

> `UNABLE_TO_ASSESS`: a medicine is unverified or its ingredients are unknown.

Branch code:

`.../interactions.py:40`

```python
unable = [p for p in everyone if p.verification_status not in (VERIFIED, AUTO_MAPPED) or not p.ingredients]
```

So `AUTO_MAPPED` (unverified) is assessable. This is SAF-01; it is repeated here because it is also a documentation/contract defect.

### Suggested fix

Pick one contract and enforce it in code, tests and docs. If the intended behaviour is "auto-mapped is assessable but caveated", rewrite the README and add an outcome/flag that says so.

---

## CQ-04 - The main README has no web-app, schema, seed, hosted-deployment or environment instructions

**Severity: P2.**

### Evidence

Main `README.md` stops at the DDInter import. The branch README adds:

- web app run instructions;
- hosted version and Supabase project;
- `DATABASE_URL` note;
- 1mg refresh.

The main README also does not explain:

- `CREATE EXTENSION pg_trgm`;
- the `.env` variables;
- the test database `interactions_test`;
- how to run the API;
- the hosted deploy;
- the difference between `VERIFIED`, `UNVERIFIED` and `AUTO_MAPPED`.

### Impact

A new contributor cannot run the product from the main branch. The schema and enum contract are undocumented.

### Suggested fix

Make the branch README the main README after merging. Add a `docs/` page for the data model and a `.env.example`.

---

## CQ-05 - `DATA-LICENSE.md` does not cover the 1mg scrape

**Severity: P2.**

See SEC-05. The licence file covers DDInter, the mapping CSV, Phansalkar and seed rules, but not the `TATA_1MG_SCRAPE` data that makes up most of the live catalogue.

### Suggested fix

Either add a clear 1mg section with the legal basis and restrictions, or remove the data from the public deployment.

---

## CQ-06 - No frontend, accessibility, error-path or performance tests

**Severity: P2.**

### Evidence

The branch has 34 pytest tests, including API tests:

- `tests/test_api.py` (6 tests);
- `tests/test_composition.py`;
- `tests/test_ddinter.py`;
- `tests/test_import_1mg.py`;
- `tests/test_interactions.py`.

There are no tests for:

- `static/index.html` JavaScript;
- `localStorage` corruption;
- failed-check stale content;
- 404 list wipe;
- search race;
- 422 error mapping;
- keyboard/screen-reader behaviour;
- Lighthouse/contrast;
- query plans/latency.

### Impact

Every P1/P2 frontend bug in this report would have been caught by a small jsdom/Playwright test suite.

### Suggested fix

- Add Playwright tests for the five browser reproductions.
- Add axe-core checks.
- Add a backend test for the 100/101-character search and 30/31-medicine check.
- Add a query-plan assertion for the ingredient index.
- Add a coverage gate.

---

## CQ-07 - The UI ignores `match_type` and `score`, so fuzzy matches look exact

**Severity: P2.**

### Evidence

The API returns:

`.../matching.py:78`

```python
return [{**product_out(products[pid]), "match_type": match_type, "score": round(s, 3)} for pid, s in ranked]
```

The UI's `add()` stores only `id`, `brand_name`, `status`, `ings`, `text` and `sub` (`.../static/index.html:261-265`). It never reads `match_type` or `score`.

### Impact

A fuzzy match such as `Sanitus D Syrup` for `sanitary pad`, or a fuzzy brand match for a typo, is displayed exactly like an exact match. The user cannot tell that the app guessed. The first result is auto-selected (`active = data.length ? 0 : -1`), so this is a wrong-product risk.

### Suggested fix

- Show a "fuzzy match" badge and score when `match_type === "fuzzy"`.
- Require confirmation for fuzzy matches.
- Do not auto-select the first fuzzy result.

---

## CQ-08 - `new_product_id` is returned but never used; every add runs a full check

**Severity: P3.**

### Evidence

`check_interactions()` supports an incremental `new` parameter and returns `new_product_id` (`.../interactions.py:38-43`, `.../interactions.py:119-122`). The UI sends all IDs and never uses `new_product_id`:

`.../static/index.html:303-304`

```js
body: JSON.stringify({product_ids: meds.map((m) => m.id)})
```

### Impact

Every add re-checks all pairs. For 30 medicines that is 435 pairs instead of 29 new pairs. The incremental feature is dead code from the UI's perspective.

### Suggested fix

- Send the new product ID separately and use the incremental path.
- Or remove the unused API field.
- Add a test for the incremental path from the UI.

---

## CQ-09 - No response models / typed API contract

**Severity: P3.**

### Evidence

`api.py` returns raw dicts from `search()` and `check_interactions()`. There is no `response_model` and no Pydantic schema for the response. The OpenAPI docs show a generic object.

### Impact

- No compile-time/type-checked contract between backend and frontend.
- A field rename silently breaks the UI.
- The docs are less useful for API consumers.

### Suggested fix

Define Pydantic response models (`SearchResult`, `CheckResponse`, `Interaction`, `Duplicate`, etc.) and use `response_model=`. Generate a TypeScript client or at least a shared JSON schema.

---

## CQ-10 - Dead frontend constants and unused fields

**Severity: P3.**

### Evidence

- `const SEV_ORDER = ["major", "moderate", "minor", "unknown"];` (`.../static/index.html:320`) is never used.
- `match_type` and `score` are ignored (CQ-07).
- `new_product_id` is ignored (CQ-08).
- The input `aria-controls`/`aria-autocomplete` are used, but `aria-activedescendant` is not cleared (A11Y-13).

### Impact

Dead code makes the UI look more complete than it is and hides missing features. `SEV_ORDER` suggests severity handling that does not exist (SAF-04).

### Suggested fix

Remove dead constants or use them. Add linting for unused variables.

---

## CQ-11 - No formatter/linter/type checker configuration

**Severity: P3.**

No Ruff, Flake8, mypy, pyright, Prettier or ESLint config. The code style is mostly consistent, but there are obvious nits (PERF-13), and no tool prevents regressions.

### Suggested fix

Add Ruff + mypy (or pyright) for Python and Prettier/ESLint for the inline JS. Run in CI.

---

## CQ-12 - Tests miss the exact live failures in this report

**Severity: P3.**

### Evidence

Grepping the tests shows no test names or assertions for:

- `AUTO_MAPPED` + unverified contract (the import test actually asserts `FOUND`, which contradicts the README);
- `Paracetamol/Acetaminophen` slash parsing;
- nested `Thiamine(Vitamin B1) (250mg)` parsing;
- minor severity UI class;
- 101-character search;
- 31-medicine check;
- localStorage corruption;
- 404 list wipe;
- stale search race;
- failed-check stale content.

### Suggested fix

Add the regressions listed above. Each finding in this folder should become at least one test.

---

## CQ-13 - The commit split makes the hosted app hard to reproduce

**Severity: P3.**

The branch commit `d46e5d3` includes the web app, but the main branch at `7ea94ce` does not. There is no tag, release note or deployment manifest tying `https://medint-gamma.vercel.app` to a commit.

### Suggested fix

- Deploy from a tagged commit.
- Add a `/version` endpoint or build metadata.
- Add a `DEPLOYMENT.md` with the project, region and env vars.

---

## CQ-14 - No `pyproject.toml`, no package metadata, no supported-Python declaration

**Severity: P3.**

The package has no `pyproject.toml`; dependencies are in `requirements.txt`. There is no `requires-python`, no package name/version, no entry points. The README uses `python -m` module execution.

### Impact

- Harder to install/test as a package.
- No consistent Python version.
- No build metadata for a release.

### Suggested fix

Add a minimal `pyproject.toml` with project metadata, dependencies and `requires-python`, or document that this is a source checkout only.

---

## CQ-15 - The branch's `__init__.py`/package boundary is not documented

**Severity: P3.**

`medbuddy_interactions/__init__.py` exists, but the README does not explain the public API of the package, the versioning of the seed dataset (`dev-seed-1`), or how the branch's API layer relates to the main library.

### Suggested fix

Add a short "Package API" section and a `GLOSSARY.md`/ADR for `VERIFIED`/`UNVERIFIED`/`AUTO_MAPPED`.
