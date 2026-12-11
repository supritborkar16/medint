# 03 - Security, privacy and legal findings

| ID | Severity | Finding |
|---|---|---|
| SEC-01 | **P1** | Live Supabase credentials and a Vercel OIDC token are stored in plaintext local files |
| SEC-02 | **P2** | The root `.gitignore` does not ignore `.env`, `.env.*` or `.vercel` |
| SEC-03 | **P2** | The public API has no authentication, rate limiting or server-side cache |
| SEC-04 | **P2** | The document is missing CSP, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options` and `Permissions-Policy` |
| SEC-05 | **P1** | 1mg data was scraped against the site's terms and is republished; the data licence does not address it |
| SEC-06 | **P3** | No privacy notice or terms of use |
| SEC-07 | **P2** | Docker Compose exposes Postgres on all interfaces with default credentials |
| SEC-08 | **P3** | API docs and OpenAPI schema are public |

---

## SEC-01 - Live Supabase credentials and a Vercel OIDC token are stored in plaintext local files

**Severity: P1. Rotate and revoke before doing anything else.**

### Evidence

The worktree contains:

- `.claude/worktrees/medent-drug-interaction-overview-89f268/.env` (123 bytes) with a `DATABASE_URL` containing a Supabase password.
- `.claude/worktrees/medent-drug-interaction-overview-89f268/.env.local` (1,227 bytes) containing a Vercel OIDC token.

The credentials are live: read-only SQL against the Supabase database succeeded from this worktree during the review.

The values are intentionally not reproduced in this report.

### Why this matters

- A database password grants direct access to the production catalogue, including the ability to modify or delete 182,343 products and 426 rules.
- A Vercel OIDC token can be used to authenticate to the Vercel project/API depending on its scope.
- The files are in a normal downloads folder, not a secrets manager. They can leak through backups, cloud sync, screen sharing, zip files, support bundles or a mistakenly staged commit.
- The worktree is currently excluded through `.git/info/exclude`, which makes `git status` clean but does not make the files safe.

### Recommended actions

1. Rotate the Supabase database password immediately.
2. Revoke the Vercel OIDC token and issue a new one.
3. Check Supabase/Vercel audit logs for unexpected access.
4. Move secrets to environment variables or a secret manager; delete the local copies after rotation.
5. Add `.env`, `.env.*` and `.vercel` to the root `.gitignore` (see SEC-02).
6. Consider a pre-commit secret scanner.

---

## SEC-02 - The root `.gitignore` does not ignore `.env`, `.env.*` or `.vercel`

**Severity: P2.**

### Evidence

Root `.gitignore`:

```text
.venv/
__pycache__/
.pytest_cache/
data/raw/
```

The worktree `.gitignore` is stronger:

```text
.venv/
__pycache__/
.pytest_cache/
data/raw/
.env
.vercel/
```

The root repository has no guard against committing a `.env` file. It also does not ignore `.vercel`, coverage output, build output or OS/editor files.

### Why this matters

A developer who creates `.env` in the main checkout and runs `git add .` can stage the live database URL. The current worktree is protected only by a local file, not by a repository-level rule.

### Suggested fix

Add at least:

```gitignore
.env
.env.*
!.env.example
.vercel/
.coverage
htmlcov/
dist/
build/
```

Then add a secret-scanning pre-commit hook.

---

## SEC-03 - The public API has no authentication, rate limiting or server-side cache

**Severity: P2.**

### Evidence

- No auth dependency or middleware in `.../medbuddy_interactions/api.py`.
- No rate-limit middleware in `app.py`.
- `/api/check` queries Supabase on every request.
- `/api/search` runs up to several queries and does not cache.
- The endpoint is publicly reachable at <https://medint-gamma.vercel.app/api/search> and `/api/check`.
- A 100-character fuzzy search is accepted, and a 30-medicine check is allowed.

### Why this matters

Anyone can script thousands of requests and:

- consume Supabase connection/CPU quota;
- run expensive `pg_trgm` searches against the 182k-product table;
- cause a bill spike or a denial of service for real users;
- scrape the catalogue.

Vercel may provide some platform-level protection, but the application has no explicit limit, quota or cache.

### Suggested fix

- Add per-IP and global rate limits (for example at the edge or with Redis).
- Cache popular search queries and negative results briefly.
- Add a request budget/timeout on expensive search parameters.
- Consider requiring an API key for non-browser clients, while keeping the browser same-origin flow simple.

---

## SEC-04 - The document is missing CSP, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options` and `Permissions-Policy`

**Severity: P2.**

### Evidence

Response headers from `GET https://medint-gamma.vercel.app`:

```text
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
```

HSTS is present (provided by Vercel). The following are absent:

```text
Content-Security-Policy
X-Content-Type-Options
Referrer-Policy
X-Frame-Options
Permissions-Policy
```

### Why this matters

- Without CSP, the `citation_url` injection path (BUG-12) has no browser-side mitigation.
- Without `X-Content-Type-Options: nosniff`, MIME confusion is easier.
- Without `Referrer-Policy`, search queries and page URLs can leak to third parties through the Referer header.
- Without `X-Frame-Options`/`frame-ancestors`, the app can be framed and clickjacked.
- Without `Permissions-Policy`, unnecessary browser features are available to the page.

### Suggested fix

Add headers at the Vercel edge or in FastAPI. A CSP must allow the Google Fonts stylesheet and font host, or self-host the fonts. Start in report-only mode.

---

## SEC-05 - 1mg data was scraped against the site's terms and is republished; the data licence does not address it

**Severity: P1 (legal risk; not legal advice).**

### Evidence

The branch README admits the source:

`.claude/worktrees/medent-drug-interaction-overview-89f268/README.md:56`

> The 1mg catalogue was scraped against 1mg's terms; every row carries `source = 'TATA_1MG_SCRAPE'` and can be removed with `DELETE FROM product WHERE source = 'TATA_1MG_SCRAPE';`.

The live database contains 182,343 products, most from this source. `DATA-LICENSE.md` covers DDInter, Phansalkar and hand-written seed data, but does **not** mention the 1mg scrape or its terms.

### Why this matters

- Publishing scraped catalogue data can breach the source site's terms and potentially database/copyright rights.
- A public deployment that serves 1mg-derived product names, compositions and manufacturer data is not covered by the current data licence.
- The "delete in one statement" escape hatch does not cure the distribution that already happened.

### Suggested fix

- Obtain legal advice before public distribution.
- Seek a licence or use an openly licensed catalogue.
- If permission is not available, remove the 1mg-derived rows from the public deployment and document the restriction in `DATA-LICENSE.md`.
- Keep a provenance/attribution record for every source.

---

## SEC-06 - No privacy notice or terms of use

**Severity: P3.**

### Evidence

The app has a prototype banner and a medical disclaimer in "Sources and limitations", but no privacy notice or terms page.

The app stores the medicine list in browser `localStorage`. The API receives product IDs and standard request metadata (IP, user agent, timestamps) in Vercel/Supabase logs. A medicine list is health-related data even without an account.

### Why this matters

Users should know:

- what is stored locally vs sent to the server;
- how long logs are retained;
- who processes the data (Vercel, Supabase);
- that the service is not a medical record and is not clinically validated.

### Suggested fix

Add a short privacy page and terms page, linked from the footer. State that the app is a prototype, does not provide medical advice, and stores the list only in the browser unless the user clears it.

---

## SEC-07 - Docker Compose exposes Postgres on all interfaces with default credentials

**Severity: P2 (development environment).**

### Evidence

`docker-compose.yml`:

```yaml
services:
  db:
    image: postgres:17
    environment:
      POSTGRES_USER: medbuddy
      POSTGRES_PASSWORD: medbuddy
      POSTGRES_DB: interactions
    ports:
      - "5433:5432"
```

### Why this matters

`"5433:5432"` binds on `0.0.0.0`, not `127.0.0.1`. On a laptop on a shared network, another machine can reach the database. The password is the well-known default from the README.

### Suggested fix

- Bind to loopback: `"127.0.0.1:5433:5432"`.
- Use a non-default password from an env file.
- Add a note that this Compose file is development-only.

---

## SEC-08 - API docs and OpenAPI schema are public

**Severity: P3.**

### Evidence

`.../api.py:20`

```python
app = FastAPI(title="MedInt", docs_url="/api/docs")
```

`/api/docs` and `/openapi.json` are publicly reachable.

### Why this matters

The schema is not secret and this is a public API, so the direct risk is low. It does make automated abuse easier and exposes internal field names. If the API later gains admin or review endpoints, this would become more serious.

### Suggested fix

- Keep public docs if intended.
- Disable or protect docs in production if admin/review endpoints are added.
- Document the public rate limits and data contract.
