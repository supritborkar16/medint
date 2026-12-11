# 04 - Data quality and catalogue findings

Live catalogue counts from read-only SQL on 2026-12-05:

| Metric | Count |
|---|---:|
| Products | 182,343 |
| Ingredients | 1,980 |
| Product-ingredient links | 274,487 |
| Products with at least one ingredient | 165,376 |
| Products with no ingredients | 16,967 |
| `UNVERIFIED` products | 16,967 |
| `AUTO_MAPPED` products | 165,285 |
| `VERIFIED` products | 91 |
| Interaction rules | 426 |
| Rules by source | `PHANSALKAR_2012` 382, `MEDBUDDY_SEED` 44 |
| Rules by review status | `UNREVIEWED` 426 |
| Rules by severity | major 398, moderate 26, minor 2 |
| DDInter rules | 0 |
| Ingredient names containing a dose | 147 |
| Ingredient names containing `/` | 27 |
| Product names longer than 120 characters | 209 |
| Product links with no amount/unit | 9,082 |
| Products with at least one missing amount | 7,216 |

| ID | Severity | Finding |
|---|---|---|
| DQ-01 | **P1** | 16,967 products (9.3%) have no ingredients and can never be assessed |
| DQ-02 | **P1** | Only 91 of 182,343 products are verified; 165,285 are auto-mapped |
| DQ-03 | **P1** | 147 ingredient names contain doses and 27 contain slashes |
| DQ-04 | **P1** | The paracetamol/acetaminophen synonym became a separate ingredient |
| DQ-05 | **P2** | The catalogue contains non-medicines and search returns them as medicines |
| DQ-06 | **P2** | The "Liv 52" placeholder cannot be assessed |
| DQ-07 | **P2** | 44 seed rules have no citation, URL or licence |
| DQ-08 | **P2** | `rx_required` is ignored |
| DQ-09 | **P2** | 7,216 products have at least one ingredient with no amount |
| DQ-10 | **P3** | 209 product names exceed 120 characters |
| DQ-11 | **P2** | Fuzzy search returns unrelated products |
| DQ-12 | **P2** | Seed product matching ignores manufacturer |
| DQ-13 | **P2** | OTC rows with free-text ingredients remain `UNVERIFIED` |
| DQ-14 | **P3** | No category/medicine-type filter in search or check |

---

## DQ-01 - 16,967 products (9.3%) have no ingredients and can never be assessed

**Severity: P1 (coverage).**

### Evidence

```sql
select count(*) from product p
where not exists (select 1 from product_ingredient pi where pi.product_id = p.id);
-- 16967
```

Live API example:

```http
GET /api/search?q=Liv%2052
```

returns 8 products, all `UNVERIFIED`, all with empty `ingredients`. A check with any of them returns `UNABLE_TO_ASSESS`.

### Impact

Nearly one in ten catalogue rows is unusable for the core product. This is not a small edge case: it includes Ayurvedic products, OTC products and products whose composition never parsed.

### Suggested fix

- Report coverage prominently: "X of Y products can be checked."
- Do not let unassessable products look like normal search results without a strong "not checkable" label.
- Prioritise composition ingestion for the most searched products.

---

## DQ-02 - Only 91 of 182,343 products are verified; 165,285 are auto-mapped

**Severity: P1 (evidence quality).**

### Evidence

```text
VERIFIED      91
AUTO_MAPPED   165,285
UNVERIFIED    16,967
```

`AUTO_MAPPED` means the composition was linked by exact/alias name, not reviewed by a human (`.../models.py:18-19`). The checker still uses these rows (SAF-01). The UI labels them "Unverified composition" (`.../static/index.html:199`).

### Impact

The red/amber findings are overwhelmingly based on unreviewed auto-mapped compositions. The "Verified composition" badge is effectively a rarity (0.05% of products), so most users will never see it.

### Suggested fix

- Publish the coverage number in the UI.
- Separate "verified" vs "auto-mapped" result streams.
- Do not allow auto-mapped data to produce a high-confidence finding without a visible, prominent caveat.

---

## DQ-03 - 147 ingredient names contain doses and 27 contain slashes

**Severity: P1 (data integrity).**

### Evidence

```sql
select count(*) from ingredient where canonical_name ~ E'\\([0-9]';  -- 147
select count(*) from ingredient where canonical_name like '%/%';  -- 27
```

Examples:

```text
335  thiamine(vitamin b1) (250mg)
336  vitamin b6 (pyridoxine) (50mg)
348  vitamin b6 (pyridoxine) (10mg)
395  vitamin b6 (pyridoxine) (20mg/5ml)
455  thiamine (vitamin b1) (250mg)
513  docosahexanoic acid(dha) (200mg)
596  progesterone (natural micronized) (300mg)
1265 paracetamol/acetaminophen
```

These are not ingredients. They are raw composition fragments that the parser failed to split.

### Impact

- Duplicate detection misses the same molecule at different strengths.
- Interaction rules attach to the canonical ingredient, so these rows never match.
- The ingredient table grows with near-duplicates instead of aliases.
- Search by ingredient is polluted.

### Suggested fix

- Clean the catalogue (merge to the base ingredient, move dose to `product_ingredient.amount`).
- Add a validation rule that canonical names cannot contain digits or parentheses.
- Add a review queue for names that could not be mapped exactly.
- Regression-test the parser before importing another catalogue.

---

## DQ-04 - The paracetamol/acetaminophen synonym became a separate ingredient

**Severity: P1 (missed interaction).**

### Evidence

- `paracetamol` is ingredient `1`; `acetaminophen` is an alias of ingredient `1`.
- A separate ingredient `1265` is named `paracetamol/acetaminophen`.
- `Dismol P 50mg/500mg Injection` (`27496`) references `1265`, not `1`.
- The paracetamol-warfarin rule is `interaction_rule.id = 16` on ingredient `1`.
- `POST /api/check {"product_ids":[27496,39]}` returns `NO_INTERACTION_FOUND_IN_CHECKED_SOURCES`.

### Impact

A known paracetamol-warfarin rule is missed for a real product because the synonym was not split. This is a direct false negative.

### Suggested fix

- Split slash-separated synonyms when both sides resolve to the same ingredient.
- Add `paracetamol/acetaminophen` to the alias table as a raw-text alias, not a new ingredient.
- Add a test for this product and rule.

---

## DQ-05 - The catalogue contains non-medicines and search returns them as medicines

**Severity: P2.**

### Evidence

Live search:

- `condom` returns Manforce condoms.
- `gummies` returns vitamin/probiotic gummies.
- `zzzzzz` returns Whisper sanitary pads + ZzzQuil gummies.
- The catalogue has `dosage_form` values such as `condoms`, `packs`, `gummies`, `oil`, `jar`.

The UI has no category filter and no "not a medicine" warning.

### Impact

Wrong-product selection and loss of trust. A user searching a drug name can pick a non-medicine fuzzy match.

### Suggested fix

- Filter to medicine dosage forms for the checker.
- Add a separate "wellness" catalogue if needed.
- Require an explicit category or confirmation for fuzzy results.

---

## DQ-06 - The "Liv 52" placeholder cannot be assessed

**Severity: P2.**

### Evidence

`.../static/index.html:155` uses `Liv 52` as an example. The API returns 8 `UNVERIFIED` products with no ingredients. See SAF-08.

### Impact

The first example in the search box is a dead end.

### Suggested fix

- Replace the example with an assessable product.
- Or ingest and verify the composition for Liv 52 first.

---

## DQ-07 - 44 seed rules have no citation, URL or licence

**Severity: P2 (source quality).**

### Evidence

```sql
select count(*) from interaction_rule where citation_text is null;  -- 44
select count(*) from interaction_rule where citation_url is null;   -- 44
select count(*) from interaction_rule where licence is null;        -- 44
```

All 44 are `MEDBUDDY_SEED` rules. The UI falls back to showing only the source name:

`.../static/index.html:365`

```js
${esc(s.citation_text || s.source)} ...
```

A finding card can therefore show "MEDBUDDY_SEED · version dev-seed-1 · Record SEED-0001" with no external citation.

### Impact

The README says "Everything it reports comes from a stored, sourced record". For 44 rules, the "source" is the project's own hand-written seed, not a publication or label. The UI's "documented" wording (SAF-03) makes this more misleading.

### Suggested fix

- Add a citation or explicitly label these as "internal development rule, no external citation".
- Do not call them "documented" without a citation.
- Prefer the 382 Phansalkar rules for any demo, and show the DOI/PMID.

---

## DQ-08 - `rx_required` is ignored

**Severity: P2.**

See SAF-07. The source CSV fixture includes the field, but the model, importer and UI drop it.

---

## DQ-09 - 7,216 products have at least one ingredient with no amount

**Severity: P2 (duplicate totals and display quality).**

### Evidence

```text
product_ingredient rows: 274,487
rows with null amount:    9,082
rows with null unit:      9,082
products with at least one null amount: 7,216
```

The duplicate report correctly refuses to sum when amounts/forms differ (`interactions.py`), but the UI then says "Not added up: amounts missing or forms differ" without telling the user which value is missing.

### Impact

The duplicate section is less useful for a large part of the catalogue. Users cannot tell whether a missing amount is a parser failure or a genuinely unstated strength.

### Suggested fix

- Show "amount not listed" per product.
- Add a review queue for missing amounts.
- Prefer verified seed products when a duplicate exists.

---

## DQ-10 - 209 product names exceed 120 characters

**Severity: P3.**

### Evidence

```sql
select count(*) from product where length(brand_name) > 120;  -- 209
```

Examples include long marketplace titles such as:

```text
Himalaya Liv. 52 Tablet | For Liver Care
Liv.52 DS Syrup | Protect the Liver | Enhance Liver Functions | Supports Liver Health
Vicks ZzzQuil Natura Sleep Gummies | 5mg Melatonin + 50mg Natural Ashwagandha | ...
```

The search suggestion shows the full brand name, which can dominate the row. The ingredient summary is sliced to 180 characters (`.../static/index.html:244`), but the brand name is not.

### Impact

Cluttered suggestions, hard-to-scan results, and a higher chance of picking the wrong similarly named product.

### Suggested fix

- Split marketplace title into brand + marketing suffix.
- Truncate or clamp long names in the suggestion list, with a title attribute/full text on detail.
- Add a `display_name` field separate from the raw brand name.

---

## DQ-11 - Fuzzy search returns unrelated products

**Severity: P2.**

### Evidence

- `zzzzzz` returns Whisper pads and ZzzQuil.
- `sanitary pad` returns `Sanitus` products because of substring/trigram similarity, not sanitary pads.
- `condom` returns condoms, which are in the catalogue but not medicines.

The search uses `pg_trgm` similarity/word similarity with a 0.3 threshold and a prefix boost (`.../matching.py:66-73`). There is no category/medicine filter.

### Impact

False positives can lead to the wrong product being added. The top result is auto-selected (`active = data.length ? 0 : -1`), so pressing Enter can add an unrelated product.

### Suggested fix

- Require a minimum similarity plus category agreement.
- Do not auto-select the first fuzzy result; require an explicit click/Enter.
- Show "No medicine match" when only unrelated products match.
- Add a category filter.

---

## DQ-12 - Seed product matching ignores manufacturer

**Severity: P2.**

### Evidence

`medbuddy_interactions/seed.py:452-454`

```python
for brand, strength, form, route, maker, parts in products:
    if db.scalars(select(Product).filter_by(brand_name=brand, dosage_form=form, route=route)).first():
        continue
```

The unique constraint is on `(brand_name, dosage_form, route, manufacturer)` (`models.py:100`), but the seed check omits `manufacturer`. If a catalogue row has the same brand/form/route from a different manufacturer, the verified seed product is skipped.

### Impact

A verified composition may never be inserted, leaving the auto-mapped/unverified row in its place. This can weaken data quality for exactly the products the seed is meant to fix.

### Suggested fix

- Match on the full unique key, including manufacturer.
- Or explicitly replace/merge the catalogue row and log the decision.

---

## DQ-13 - OTC rows with free-text ingredients remain `UNVERIFIED`

**Severity: P2.**

### Evidence

`.../import_1mg.py:142-161` imports OTC rows with `ingredients` as `composition_text`, but sets `verification_status=UNVERIFIED`. The parser is not run on that free text.

### Impact

A large OTC/Ayurvedic segment is visible in search but cannot be checked. This is the "Ayurvedic products included" gap (SAF-08).

### Suggested fix

- Run the same parser where the free text is structured enough, and queue the rest for review.
- Or label these rows "catalogue only" and exclude them from interaction search results by default.

---

## DQ-14 - No category/medicine-type filter in search or check

**Severity: P3.**

### Evidence

`product_out()` exposes `dosage_form` and `route` (`.../matching.py:81-90`), but the API does not accept a category filter and the UI has no filter control.

### Impact

Users cannot restrict search to tablets/capsules, exclude wellness products, or search only prescription medicines.

### Suggested fix

- Add `dosage_form`/`category` filters.
- Use them by default to exclude non-medicines.
- Show the filter in the UI near the search box.
