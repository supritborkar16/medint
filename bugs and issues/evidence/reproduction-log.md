# Reproduction log

All commands were run on 2026-12-05. The database was read-only. Browser tests were run in the user's Brave browser through the OpenCode browse extension; the user's saved medicine list was restored after each destructive test.

## 1. Environment

```text
Hosted app: https://medint-gamma.vercel.app
Main branch: 7ea94ce (main)
Web branch: d46e5d3 (claude/medent-drug-interaction-overview-89f268)
Worktree: .claude/worktrees/medent-drug-interaction-overview-89f268
```

The branch is excluded from the main checkout via `.git/info/exclude`, so `git status --short` in the main checkout shows only the new `bugs and issues/` folder.

## 2. Database counts (read-only)

```sql
select count(*) from product;                    -- 182343
select count(*) from ingredient;                 -- 1980
select count(*) from interaction_rule;           -- 426
select count(*) from product_ingredient;         -- 274487
select count(*) from product p
 where not exists (select 1 from product_ingredient pi where pi.product_id = p.id);
                                                 -- 16967
select count(*) from product p
 where exists (select 1 from product_ingredient pi where pi.product_id = p.id);
                                                 -- 165376
```

Verification state:

```text
VERIFIED      91
AUTO_MAPPED   165285
UNVERIFIED    16967
```

Rules:

```text
PHANSALKAR_2012  382
MEDBUDDY_SEED     44
review_status: UNREVIEWED 426
severity: major 398, moderate 26, minor 2
DDInter rules: 0
```

Data quality:

```text
ingredient names containing a dose: 147
ingredient names containing '/':    27
product names longer than 120:      209
product_ingredient rows with null amount/unit: 9082
products with at least one null amount: 7216
rules with null citation_text/citation_url/licence: 44 (all MEDBUDDY_SEED)
```

Examples:

```text
ingredient 335  thiamine(vitamin b1) (250mg)
ingredient 336  vitamin b6 (pyridoxine) (50mg)
ingredient 348  vitamin b6 (pyridoxine) (10mg)
ingredient 455  thiamine (vitamin b1) (250mg)
ingredient 1265 paracetamol/acetaminophen
```

DDInter mapping check (read-only):

```text
rows 141
verified 138
missing ingredients 0
mapped to salt/non-base 0
```

The mapping file is clean today; the salt-mapping risk in PERF-16 is latent.

## 3. Live API probes

### Search length

```bash
curl -s -o /dev/null -w '%{http_code}' \
  'https://medint-gamma.vercel.app/api/search?q=<100 a characters>'
# 200

curl -s -o /dev/null -w '%{http_code}' \
  'https://medint-gamma.vercel.app/api/search?q=<101 a characters>'
# 422
```

Response for 101/120 characters:

```json
{"detail":[{"type":"string_too_long","loc":["query","q"],
"msg":"String should have at most 100 characters", ...}]}
```

### API validation matrix

| Input | Result | Assessment |
|---|---|---|
| `POST /api/check {"product_ids":[]}` | `422 too_short` | Correct |
| `POST /api/check` with 31 IDs | `422 too_long` | Correct API, but UI has no cap (BUG-06) |
| `POST /api/check` with 30 copies of ID 1 | `200`, 1 checked product | Correct dedupe |
| `POST /api/check {"product_ids":[-1]}` | `404` unknown ID | Acceptable, but negative IDs are not rejected at validation |
| `POST /api/check {"product_ids":[1.5]}` | `422` integer required | Correct |
| `POST /api/check {"product_ids":["1"]}` | coerced to integer | Acceptable Pydantic behaviour, but inconsistent with a strict API |
| `GET /api/check` | `405` | Correct |
| `GET /api/search?q=` | `422` | Correct |
| `GET /api/search?q=` + 100 chars | `200` | Correct |
| `GET /api/search?q=` + 101 chars | `422` | Correct API, but UI has no maxlength (BUG-05) |

The validation failures are not the bug; the bug is that the UI turns all of them into "Check your connection" (BUG-07).

### Check limits

```bash
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"product_ids":[]}' https://medint-gamma.vercel.app/api/check
# 422 too_short

curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"product_ids":[1,2,...,31]}' https://medint-gamma.vercel.app/api/check
# 422 too_long: "List should have at most 30 items after validation, not 31"
```

### Dismol P + Warf 5 (missed interaction)

```bash
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"product_ids":[27496,39]}' https://medint-gamma.vercel.app/api/check
```

```json
{
  "outcome": "NO_INTERACTION_FOUND_IN_CHECKED_SOURCES",
  "pairs_checked": 1,
  "interactions": [],
  "unable_to_assess": []
}
```

`27496` = `Dismol P 50mg/500mg Injection`, `AUTO_MAPPED`, composition `Paracetamol/Acetaminophen (50mg) + Tramadol (500mg)`.

`39` = `Warf 5`, `VERIFIED`.

Rule `16` is `paracetamol` + `warfarin` (moderate) but is attached to ingredient `1`; Dismol references ingredient `1265` (`paracetamol/acetaminophen`).

### Pacimol MF + Warf 5 (auto-mapped result)

```bash
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"product_ids":[104827,39]}' https://medint-gamma.vercel.app/api/check
```

```json
{
  "outcome": "INTERACTION_FOUND",
  "checked_products": [
    {"id":104827,"brand_name":"Pacimol MF Tablet","verification_status":"AUTO_MAPPED","source":"TATA_1MG_SCRAPE"},
    {"id":39,"brand_name":"Warf 5","verification_status":"VERIFIED","source":null}
  ],
  "interactions": [
    {"rule_id":1,"severity":"major","matched_on":[{"type":"class","name":"NSAIDs"},{"type":"class","name":"Anticoagulants"}]},
    {"rule_id":16,"severity":"moderate","matched_on":[{"type":"ingredient","name":"paracetamol"},{"type":"ingredient","name":"warfarin"}]}
  ],
  "unable_to_assess": []
}
```

### Alcofix-Gold + Becosules (missed thiamine/pyridoxine duplicate)

```bash
curl -s -X POST -H 'Content-Type: application/json' \
  -d '{"product_ids":[392,62]}' https://medint-gamma.vercel.app/api/check
```

Result: `NO_INTERACTION_FOUND_IN_CHECKED_SOURCES`, only the `riboflavin` duplicate. `thiamine` and `pyridoxine` are not reported because Alcofix stores them under dose-bearing names.

### Minor severity example

`Amoxyclav 625 Tablet` (`103`) + `Zyloric 100` (`57`) returns rule `25`, `severity: minor`.

Browser evaluation after calling the page's `paint()`:

```json
{
  "outcome": "INTERACTION_FOUND",
  "interactions": ["minor"],
  "className": "outcome found moderate",
  "text": "Interaction documented ..."
}
```

This confirms SAF-04: a minor interaction is rendered with the moderate amber class.

## 4. Browser reproductions

### 4.1 Corrupt localStorage

```js
localStorage.setItem("medint.meds", "{}");
location.reload();
```

Console:

```text
TypeError: meds.map is not a function
    at changed (https://medint-gamma.vercel.app/:281:31)
    at https://medint-gamma.vercel.app/:408:1
```

DOM after reload:

```json
{"meds":"","empty":false,"outcome":"","storage":"{}"}
```

The page does not recover until the key is cleared. This confirms BUG-01.

### 4.2 Stale search after clearing the box

A fetch wrapper delayed `/api/search` by 1.2 seconds. Then:

1. type `dolo`;
2. wait 400 ms;
3. clear the input;
4. wait 3 seconds.

Result:

```json
{
  "calls": ["/api/search?q=dolo"],
  "during": {"hidden": false, "options": 8},
  "afterClear": {"hidden": false, "options": 8},
  "suggestText": "Dolo 650 ... Dolo 250 Oral Suspension ..."
}
```

This confirms BUG-02.

### 4.3 Failed check leaves old findings

With a successful 4-medicine result, `/api/check` was monkey-patched to return HTTP 500, then one medicine was removed.

```json
{
  "before": {
    "summary": true, "findings": true, "sources": true,
    "outcome": "Interaction documented ... 4 interaction findings ..."
  },
  "after": {
    "summary": true, "findings": true, "sources": true,
    "outcome": "The check failed. Check your connection and try again.",
    "findingsText": "Major ... Combiflam + Warf 5 ...",
    "sourcesText": "Interaction rules checked: MEDBUDDY_SEED ..."
  }
}
```

This confirms BUG-03.

### 4.4 Missing saved product wipes the list

Saved list:

```json
[
  {"id":1,"brand_name":"Dolo 650","status":"VERIFIED",...},
  {"id":999999,"brand_name":"Deleted Product","status":"VERIFIED",...}
]
```

After reload:

```json
{"count":0,"empty":true,"storage":"[]"}
```

The valid Dolo row was removed along with the stale ID. This confirms BUG-04.

### 4.5 120-character search

```json
{
  "qLen": 120,
  "maxLength": -1,
  "hidden": false,
  "text": "Search failed. Check your connection and try again."
}
```

This confirms BUG-05.

## 5. Response headers

```text
HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
X-Vercel-Cache: MISS
```

Absent:

```text
Content-Security-Policy
X-Content-Type-Options
Referrer-Policy
X-Frame-Options
Permissions-Policy
```

`GET /robots.txt` returns `404` with a FastAPI JSON body.

## 6. `product_ingredient` query plan

Indexes:

```text
product_ingredient_pkey  (product_id, ingredient_id)
```

No leading `ingredient_id` index.

`EXPLAIN (ANALYZE, BUFFERS)` for `i.id = 1 or i.base_moiety_id = 1`:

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

This confirms PERF-01.

## 7. Measured search latency

From this network on 2026-12-05 (`GET /api/search`):

```text
q=warfarin: 2.152s (cold), 0.322s, 0.271s, 0.277s, 0.281s
q=dolo:     0.450s, 0.352s, 0.384s, 0.329s, 0.360s
q=100 a's:  0.300s, 0.303s, 0.365s, 0.342s, 0.341s
```

## 8. Lighthouse

Recorded against the hosted app:

| State | Accessibility | SEO |
|---|---:|---:|
| Empty suggestion state | 0.90 | 0.60-0.75 |
| Results state | 0.96 | 0.60-0.75 |

Contrast calculation:

```text
#74817b on #161c19 = 4.26:1
```

WCAG 2.2 AA normal-text threshold: 4.5:1.
