# 05 - Performance, reliability and operational findings

| ID | Severity | Finding |
|---|---|---|
| PERF-01 | **P2** | `product_ingredient` has no index on `ingredient_id`; lookups do a full scan |
| PERF-02 | **P3** | Ingredient matching performs an N+1 `db.get()` per candidate |
| PERF-03 | **P2** | Every request hits Supabase; there is no server-side cache |
| PERF-04 | **P2** | Expensive fuzzy search accepts up to 100 characters with no query budget |
| PERF-05 | **P2** | No migrations; `create_all()` cannot add an enum value to an existing database |
| PERF-06 | **P2** | No health check, monitoring, alerting or documented backup/restore runbook |
| PERF-07 | **P2** | No CI, linting, type checking or coverage gate |
| PERF-08 | **P2** | `seed --reset` is documented but not implemented |
| PERF-09 | **P2** | DDInter import skips existing rules across dataset versions |
| PERF-10 | **P3** | DDInter source IDs are parsed by a fixed 7-character suffix |
| PERF-11 | **P3** | Search docstring says top 5; the API returns 8 |
| PERF-12 | **P3** | Search ties are ordered by row ID, not relevance |
| PERF-13 | **P3** | Unused import and style nits in `seed.py` / `ddinter.py` |
| PERF-14 | **P3** | Several schema models are unused by this application |
| PERF-15 | **P3** | No `.env.example` or setup template |
| PERF-16 | **P3** | DDInter mapping can attach a rule to a salt ingredient that never matches |

---

## PERF-01 - `product_ingredient` has no index on `ingredient_id`; lookups do a full scan

**Severity: P2.**

### Evidence

Live indexes on `product_ingredient`:

```text
product_ingredient_pkey  (product_id, ingredient_id)
```

There is no index whose leading column is `ingredient_id`. The query in `_products_with()` filters on `Ingredient.id`/`base_moiety_id` joined to `ProductIngredient`, which requires scanning the whole link table:

`.../matching.py:40-50`

```python
rows = db.execute(
    select(ProductIngredient.product_id, Ingredient.id, Ingredient.base_moiety_id)
    .join(Ingredient, Ingredient.id == ProductIngredient.ingredient_id)
    .where(or_(Ingredient.id.in_(base_ids), Ingredient.base_moiety_id.in_(base_ids)))
)
```

`EXPLAIN (ANALYZE, BUFFERS)` on the live DB for a single ingredient:

```text
Gather  (cost=1043.72..4616.81 rows=277 width=12) (actual time=4.493..433.773 rows=12542 loops=1)
  Workers Planned: 1
  Workers Launched: 1
  Buffers: shared hit=1593
  ->  Hash Join  (cost=43.73..3589.11 rows=163 width=12) (actual time=1.125..415.223 rows=6271 loops=2)
        ->  Parallel Seq Scan on product_ingredient pi
              (cost=0.00..3120.63 rows=161463 width=8) (actual time=0.011..22.110 rows=137244 loops=2)
              Buffers: shared hit=1506
```

The table has 274,487 rows. The plan scans essentially all of it.

### Impact

- Ingredient-driven search is O(catalogue) instead of O(index).
- The same access pattern feeds every search that is not an exact brand hit.
- As the catalogue grows, latency and Supabase CPU cost grow linearly.

### Suggested fix

Add:

```sql
CREATE INDEX ix_product_ingredient_ingredient_id
  ON product_ingredient (ingredient_id);
```

Then re-run `EXPLAIN` and confirm an index scan/bitmap heap scan. Consider `(ingredient_id) INCLUDE (product_id)` for an index-only path.

---

## PERF-02 - Ingredient matching performs an N+1 `db.get()` per candidate

**Severity: P3.**

### Evidence

`.../matching.py:23-37`

```python
for iid, s in db.execute(q):
    ing = db.get(Ingredient, iid)
    key = ing.base_id if base else ing.id
    out[key] = max(out.get(key, 0), float(s))
```

The query already selects the ingredient ID and name, but the code issues a separate `Session.get()` for every row to obtain `base_id`.

### Impact

A fuzzy ingredient query that matches dozens of rows generates dozens of extra round trips. On a serverless Supabase connection, each round trip has real latency.

### Suggested fix

Select `Ingredient.base_moiety_id` in the original query and compute the key in Python. One query, no N+1.

---

## PERF-03 - Every request hits Supabase; there is no server-side cache

**Severity: P2.**

### Evidence

- `api.py` has no cache layer.
- `db.py` uses `NullPool` on Vercel (`.../db.py:21-22`), so each request opens a new database connection through the pooler.
- `/api/search` and `/api/check` are dynamic and uncached.

### Measured latency

From this network on 2026-12-05, `GET /api/search?q=warfarin`:

```text
2.152 s (cold)
0.322 s
0.271 s
0.277 s
0.281 s
```

`GET /api/search?q=dolo`:

```text
0.450 s
0.352 s
0.384 s
0.329 s
0.360 s
```

Warm search is usable but not fast, and every request pays the DB round trip.

### Impact

- Supabase connection/CPU cost scales with traffic.
- No protection against repeated identical queries.
- Cold starts are visible.

### Suggested fix

- Cache search results for short TTLs (especially exact brand/ingredient queries).
- Cache the dataset version and product IDs.
- Consider a read replica or an edge cache for read-only search.
- Add a request timeout/statement timeout.

---

## PERF-04 - Expensive fuzzy search accepts up to 100 characters with no query budget

**Severity: P2.**

### Evidence

`.../api.py:34`

```python
def search_products(db: DB, q: Annotated[str, Query(min_length=1, max_length=100)]):
```

The search runs up to four query paths:

1. exact product name;
2. exact ingredient/alias;
3. fuzzy product trigram/prefix;
4. products containing fuzzy-matched ingredients.

`normalise()` only rejects strings shorter than 2 characters after normalisation; it does not cap token count or reject low-information repeated characters (`"a" * 100` is accepted).

### Impact

A caller can force expensive trigram work repeatedly. Combined with no rate limit (SEC-03), this is a cheap denial-of-service/cost vector.

### Suggested fix

- Cap meaningful query length (for example 60 characters) and token count.
- Reject strings with no letters or with extremely low entropy.
- Add per-IP limits and a statement timeout.
- Measure and cache.

---

## PERF-05 - No migrations; `create_all()` cannot add an enum value to an existing database

**Severity: P2.**

### Evidence

- There is no Alembic setup or migration directory.
- The worktree seed runs:

  `.../seed.py:481-483`

  ```python
  with engine.begin() as c:
      c.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
  Base.metadata.create_all(engine)
  ```

- The branch adds `AUTO_MAPPED` to the `verification_status` enum:

  `.../models.py:17-19, 91`

  ```python
  VERIFIED, UNVERIFIED = "VERIFIED", "UNVERIFIED"
  AUTO_MAPPED = "AUTO_MAPPED"
  ```

- `create_all()` creates missing tables, but it does not alter an existing Postgres enum type. An existing database that only knows `VERIFIED, UNVERIFIED` will fail on insert/update of `AUTO_MAPPED` until someone manually runs `ALTER TYPE ... ADD VALUE`.

### Impact

- A deploy to an existing environment can fail at runtime.
- The live database is already in the new state, but there is no reproducible path to get there.
- Local, staging and production schemas can drift silently.

### Suggested fix

- Add Alembic (or another migration tool).
- Commit the enum change and index changes as migrations.
- Add a startup schema-version check.
- Document rollback.

---

## PERF-06 - No health check, monitoring, alerting or documented backup/restore runbook

**Severity: P2.**

### Evidence

- No `/healthz` or `/ready` endpoint.
- No Sentry/OpenTelemetry/log aggregation configuration.
- No uptime or error-rate alerting in the repo.
- No documented Supabase backup/restore procedure.
- No status page or incident runbook.

### Impact

- A failed deploy or DB outage is invisible until a user reports it.
- There is no quick way to distinguish "app down" from "Supabase down".
- A bad data import or accidental delete has no documented recovery path.

### Suggested fix

- Add `GET /healthz` that checks the DB with a short timeout.
- Add error tracking and a simple uptime check.
- Document Supabase backup retention and restore steps.
- Add an alert for 5xx rate and p95 latency.

---

## PERF-07 - No CI, linting, type checking or coverage gate

**Severity: P2.**

### Evidence

- No `.github/workflows`.
- No `pyproject.toml`, Ruff/Flake8, mypy/pyright, coverage config or pre-commit hook.
- The only test command in the README is `pytest -q`.

### Impact

- A commit can break the API or parser without anyone noticing.
- Style/type drift is unmanaged.
- There is no coverage floor, so the frontend and error paths remain untested.
- The branch/worktree divergence (CQ-01) is easier to create.

### Suggested fix

- Add CI for tests, lint, type check and coverage.
- Add a secret scan and dependency audit.
- Add a minimum coverage threshold.
- Run the same checks locally via pre-commit.

---

## PERF-08 - `seed --reset` is documented but not implemented

**Severity: P2.**

### Evidence

`medbuddy_interactions/seed.py:8`

```text
python -m medbuddy_interactions.seed --reset   (also wipes personal data: medications, dose logs, "Not listed" products)
```

The `__main__` block has no `argparse` and ignores `sys.argv`:

`medbuddy_interactions/seed.py:478-482`

```python
if __name__ == "__main__":
    with SessionLocal() as s:
        seed(s)
        print("seeded:", ...)
```

There is no `--reset` handling anywhere.

### Impact

- A documented destructive reset does not exist.
- A developer trying to recover a dirty local DB gets the additive seed instead.
- If someone implements it later from the docstring, it could wipe user data unexpectedly.

### Suggested fix

- Either implement `--reset` with an explicit confirmation and a clear list of what is deleted, or remove the documentation.
- Add a test for the reset path.

---

## PERF-09 - DDInter import skips existing rules across dataset versions

**Severity: P2.**

### Evidence

`medbuddy_interactions/ddinter.py:111-116`

```python
exists = db.scalar(select(func.count()).select_from(InteractionRule).filter_by(
    subject_a_type="ingredient", subject_a_id=a, subject_b_type="ingredient", subject_b_id=b, source=SOURCE))
if exists:
    stats["skipped_existing"] += 1
    continue
```

The existence check ignores `dataset_version_id`. A rule that exists from an older DDInter version is treated as current, so an updated severity, mechanism or citation is never imported.

### Impact

- Stale clinical rules persist after an update.
- The UI shows an old dataset version for a new import.
- Severity corrections may never reach production.

### Suggested fix

- Scope the existence check to the dataset version, or upsert and version rules.
- Keep old versions for audit but mark them inactive.
- Add a test that imports version 1 then version 2 with a changed severity.

---

## PERF-10 - DDInter source IDs are parsed by a fixed 7-character suffix

**Severity: P3.**

### Evidence

`medbuddy_interactions/ddinter.py:106`

```python
ids = ":".join(sorted((row["DDInterID_A"], row["DDInterID_B"]), key=lambda x: int(x[7:])))
```

This assumes every DDInter ID is a prefix plus exactly seven characters. A different prefix length or a non-numeric suffix raises `ValueError` or sorts incorrectly.

### Impact

An import from a future DDInter release or a mapping file with a different ID format can crash or produce unstable source record IDs.

### Suggested fix

- Parse the numeric suffix with a regex.
- Validate the format on import and fail with a clear message.
- Add a test with an unexpected ID format.

---

## PERF-11 - Search docstring says top 5; the API returns 8

**Severity: P3.**

### Evidence

`medbuddy_interactions/matching.py:1`

```text
Medicine matching: normalise -> exact (brand or ingredient alias) -> pg_trgm fuzzy top 5.
```

`medbuddy_interactions/matching.py:53`

```python
def search(db: Session, query: str, limit: int = 5)
```

`.../api.py:35`

```python
return search(db, q, limit=8)
```

### Impact

Documentation/behaviour drift. Anyone tuning the UI based on "top 5" will be wrong.

### Suggested fix

- Update the docstring or make the API use the default.
- Document the limit in the API description.

---

## PERF-12 - Search ties are ordered by row ID, not relevance

**Severity: P3.**

### Evidence

`.../matching.py:70-73`

```python
.order_by(score.desc(), Product.id).limit(limit * 4))  # ties: seed rows first (lowest ids)
```

The comment says the tie-break is intentional ("seed rows first"), but after the top `limit * 4` it sorts only by score (`.../matching.py:76`), which is stable in Python and preserves the ID order. Prefix matches and seed products with the same score are ranked by insertion order, not by product quality, verification status or exactness.

### Impact

A less relevant but older product can outrank a better match. This is not a bug in the mathematical sense, but it is a relevance flaw in a search box where the first result is auto-selected.

### Suggested fix

- Add tie-breakers: exactness, verification status, ingredient match, dosage-form match, then ID.
- Do not auto-select the first fuzzy result (DQ-11).

---

## PERF-13 - Unused import and style nits in `seed.py` / `ddinter.py`

**Severity: P3.**

### Evidence

- `medbuddy_interactions/seed.py:10` imports `sys` but never uses it.
- `medbuddy_interactions/seed.py:464` has `dv =_get_or_add` (missing space; valid Python, style defect).
- `medbuddy_interactions/ddinter.py:73` defines `ids` as the ingredient-name mapping, then line 106 rebinds `ids` to a string of source IDs. This works only because the mapping is no longer needed; it is a latent readability bug.

### Impact

Low. These are exactly the kinds of nits a linter would catch, and their presence shows CI/lint is absent.

### Suggested fix

Remove the unused import, fix spacing, rename the second variable (`source_pair`).

---

## PERF-14 - Several schema models are unused by this application

**Severity: P3.**

### Evidence

`models.py` defines `Medication`, `DoseLog`, `InteractionReview`, `JournalEvent` and `BatchAlert`. The interaction checker only uses `DatasetVersion`, `DrugClass`, `Ingredient`, `IngredientAlias`, `InteractionRule`, `Product` and `ProductIngredient`.

The seed even deletes catalogue rows only when no `medication` references them:

`medbuddy_interactions/seed.py:460-462`

This is legacy from the MedBuddy app.

### Impact

- Dead schema increases migration surface and confusion.
- A future `--reset` or cascade could affect data the app does not use.
- The single-user/no-auth comment in the models is a security assumption that is not enforced.

### Suggested fix

- Document which models are legacy/future.
- Remove unused models from this package or move them to the parent app.
- Add an ADR/GLOSSARY entry.

---

## PERF-15 - No `.env.example` or setup template

**Severity: P3.**

### Evidence

No `.env.example` in the main checkout or the worktree. `db.py` falls back to `postgresql+psycopg://medbuddy:medbuddy@localhost:5433/interactions`, but the hosted setup needs a `DATABASE_URL` with the Supabase pooler URL and `prepare_threshold=None`.

### Impact

A new contributor can run the wrong database, leak a local password, or not know which env vars are required.

### Suggested fix

Add `.env.example` with placeholders and comments:

```dotenv
DATABASE_URL=postgresql+psycopg://user:password@host:5432/dbname
# VERCEL=1 for the serverless pooler path
```

---

## PERF-16 - DDInter mapping can attach a rule to a salt ingredient that never matches

**Severity: P3 (latent; not present in the current mapping).**

### Evidence

`ddinter.py` builds `ids` from all ingredients, including salt forms:

`medbuddy_interactions/ddinter.py:73`

```python
ids = {n: i for i, n in db.execute(select(Ingredient.id, Ingredient.canonical_name))}
```

A mapping row can therefore point at a salt such as `warfarin sodium` instead of the base `warfarin`. The imported rule is stored with `subject_a_id`/`subject_b_id` on the salt ID, while the checker resolves products to base moieties (`interactions.py:30-...`). Such a rule would never match.

The current `data/ddinter_mapping.csv` happens to be clean:

```text
rows 141, verified 138, missing ingredients 0, mapped to salt/non-base 0
```

So this is latent, not an active data defect. It will bite when someone verifies a mapping row against a salt.

### Suggested fix

- Resolve mapping rows to `base_id` before creating the `ExternalId`/`InteractionRule`.
- Reject a mapping row whose `Ingredient.base_moiety_id` is not null.
- Add a test using a salt mapping row.
