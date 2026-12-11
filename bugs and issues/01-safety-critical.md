# 01 - Safety-critical findings

| ID | Severity | Finding |
|---|---|---|
| SAF-01 | **P0** | Unreviewed `AUTO_MAPPED` compositions are used for clinical findings |
| SAF-02 | **P0** | Composition parser fragments names, hiding interactions and duplicates |
| SAF-03 | **P1** | All 426 rules are unreviewed, but the headline says "Interaction documented" |
| SAF-04 | **P1** | A minor interaction is rendered as an amber "moderate" result |
| SAF-05 | **P1** | The raw composition is hidden for auto-mapped products, so users cannot verify the parse |
| SAF-06 | **P1** | Non-medicines and unrelated fuzzy matches appear in medicine search |
| SAF-07 | **P2** | Prescription-only status is imported from the source but never modelled or shown |
| SAF-08 | **P2** | The "Liv 52" example cannot be assessed; the Ayurvedic claim overpromises |

---

## SAF-01 - Unreviewed `AUTO_MAPPED` compositions are used for clinical findings

**Severity: P0 (clinical safety / false confidence).**

### Evidence

- The worktree checker explicitly treats `AUTO_MAPPED` as assessable:

  `.claude/worktrees/medent-drug-interaction-overview-89f268/medbuddy_interactions/interactions.py:40`

  ```python
  unable = [p for p in everyone if p.verification_status not in (VERIFIED, AUTO_MAPPED) or not p.ingredients]
  ```

- The importer describes the same behaviour:

  `.claude/worktrees/medent-drug-interaction-overview-89f268/medbuddy_interactions/import_1mg.py:8-9`

  > Fully parsed products get `AUTO_MAPPED`, which the checker runs on but labels as "not verified".

- The UI labels these products "Unverified composition":

  `.claude/worktrees/medent-drug-interaction-overview-89f268/medbuddy_interactions/static/index.html:199`

  ```js
  AUTO_MAPPED: ["auto", "Unverified composition"],
  ```

- The README says an unverified product returns `UNABLE_TO_ASSESS`:

  `.claude/worktrees/medent-drug-interaction-overview-89f268/README.md:10`

  > `UNABLE_TO_ASSESS`: a medicine is unverified or its ingredients are unknown.

- Live API example:

  ```http
  POST https://medint-gamma.vercel.app/api/check
  {"product_ids":[104827,39]}
  ```

  `104827` is `Pacimol MF Tablet` (`AUTO_MAPPED`, `TATA_1MG_SCRAPE`). `39` is `Warf 5` (`VERIFIED`).

  The API returns `INTERACTION_FOUND` with two findings:

  - `mefenamic acid` + `warfarin`, major, NSAIDs/Anticoagulants class rule (`SEED-0001`);
  - `paracetamol` + `warfarin`, moderate (`SEED-0016`).

  Neither product is in `unable_to_assess`.

- A second browser screenshot shows the same pattern for auto-mapped products after the user adds them: a finding is displayed, with a small "One or both compositions unverified" note.

### Why this matters

The user sees a red/amber finding and the words "Interaction documented". The composition behind the finding was never checked by a person. If the auto-mapping attached the wrong ingredient, the finding can be false; if it missed one, the result can be falsely reassuring. This is the core safety contract of the product and it is currently inconsistent with the documentation.

### Suggested fix

- Do not include `AUTO_MAPPED` in `ok` for clinical checks until a reviewer verifies it.
- Or change the outcome to a distinct `UNVERIFIED_COMPOSITION` state and never label the result "documented".
- If auto-mapped ingredients are shown, show them only as "possible ingredients, not assessed" and do not use them to generate interaction cards.
- Add a contract test asserting that README outcome rules and `check_interactions()` agree.

---

## SAF-02 - Composition parser fragments names, hiding interactions and duplicates

**Severity: P0 (missed interaction / missed duplicate).**

### Root cause

`composition.py` uses a single regex that cannot handle nested parentheses or a slash-separated synonym:

`medbuddy_interactions/composition.py:16`

```python
_PART = re.compile(r"^(?P<name>[^()]+?)\s*(?:\((?P<dose>[^()]*)\))?$")
```

When a name is not found by exact or alias match, `import_1mg.py` creates a new ingredient from the whole raw name:

`.claude/worktrees/medent-drug-interaction-overview-89f268/medbuddy_interactions/import_1mg.py:114-119`

```python
iid = _known(n, by_name)
if iid is None:
    ing = Ingredient(canonical_name=n, system="allopathic")
    db.add(ing)
    ...
```

### Live evidence 1 - missed paracetamol-warfarin interaction

- Product `27496`, `Dismol P 50mg/500mg Injection`, composition:

  ```text
  Paracetamol/Acetaminophen  (50mg) +  Tramadol (500mg)
  ```

- Live ingredient rows include a separate `paracetamol/acetaminophen` ingredient (`ingredient.id = 1265`) instead of `paracetamol` (`ingredient.id = 1`).
- The paracetamol-warfarin rule exists as `interaction_rule.id = 16`.
- Live API:

  ```http
  POST https://medint-gamma.vercel.app/api/check
  {"product_ids":[27496,39]}
  ```

  returns:

  ```json
  {
    "outcome": "NO_INTERACTION_FOUND_IN_CHECKED_SOURCES",
    "pairs_checked": 1,
    "interactions": [],
    "unable_to_assess": []
  }
  ```

The UI therefore says no interaction is documented for a paracetamol-containing injection plus warfarin.

### Live evidence 2 - missed thiamine/pyridoxine duplicate

- `Alcofix-Gold Tablet` (`392`) composition:

  ```text
  Thiamine(Vitamin B1) (250mg) + Vitamin B2 (4mg) + Vitamin B6 (Pyridoxine) (50mg)
  ```

- The live ingredient table contains these separate names:

  ```text
  335  thiamine(vitamin b1) (250mg)
  336  vitamin b6 (pyridoxine) (50mg)
  348  vitamin b6 (pyridoxine) (10mg)
  455  thiamine (vitamin b1) (250mg)
  ...
  ```

  There are 147 ingredient names that contain a dose in the name and 27 that contain `/`.

- `Becosules` (`62`) contains proper `thiamine` (10 mg) and `pyridoxine` (3 mg).

- Live API `POST /api/check {"product_ids":[392,62]}` returns only the riboflavin duplicate. It does **not** report thiamine or pyridoxine as repeated, and returns `NO_INTERACTION_FOUND_IN_CHECKED_SOURCES`.

### Why this matters

This is not cosmetic. It produces a false negative for a well-known interaction (paracetamol + warfarin) and silently undercounts duplicate active ingredients. The user is told "no interaction documented" with no `UNABLE_TO_ASSESS` warning.

### Suggested fix

- Parse the innermost dose parentheses first, or use a tokenizer rather than one regex.
- Split `/` names only when both sides are known synonyms for the same ingredient; otherwise keep the raw name for review and mark the product unverified.
- Reject auto-mapping when the parsed name still contains digits, units or parentheses.
- Add regression tests for:
  - `Paracetamol/Acetaminophen (50mg)`;
  - `Thiamine(Vitamin B1) (250mg)`;
  - `Vitamin B6 (Pyridoxine) (50mg)`;
  - `Progesterone (natural micronized) (25mg)`.
- Backfill/clean the 147 dose-bearing ingredient names and the 27 slash names.

---

## SAF-03 - All 426 rules are unreviewed, but the headline says "Interaction documented"

**Severity: P1 (clinical governance).**

### Evidence

Live database:

```text
rules: 426
by source: PHANSALKAR_2012 382, MEDBUDDY_SEED 44
by review status: UNREVIEWED 426
by severity: major 398, moderate 26, minor 2
DDInter rules: 0
```

UI:

`.../static/index.html:335-343`

```js
INTERACTION_FOUND: [`found ...`, "Interaction documented",
  `The checked sources list ${d.interactions.length} interaction finding...`],
```

The finding card does include:

`.../static/index.html:367`

```js
${s.review_status === "REVIEWED" ? `Reviewed by ...` : "Not yet reviewed by a pharmacist"}
```

So the detail is honest, but the top-line summary and the red/amber visual treatment are stronger than "stored, unreviewed rule".

### Why this matters

A patient or clinician may read "Interaction documented" as "verified by a pharmacist". Every rule is currently unreviewed. The four findings shown in the screenshot (two major, two moderate) all came from the seed and Phansalkar datasets, not from a pharmacist-reviewed rule set.

### Suggested fix

- Change the outcome text to "Stored interaction rule found (not clinically reviewed)".
- Show the review state next to the headline, not only inside a collapsed detail.
- Add a filter/flag so unreviewed rules cannot be presented as established clinical advice.
- Do not ship a public checker with 0 reviewed rules.

---

## SAF-04 - A minor interaction is rendered as an amber "moderate" result

**Severity: P1 (misleading severity).**

### Evidence

The UI maps every non-major top severity to "moderate":

`.../static/index.html:336`

```js
INTERACTION_FOUND: [`found ${top === "major" ? "" : "moderate"}`, "Interaction documented", ...]
```

That produces the class `found moderate`, which is styled amber (`--amber`), even when the top severity is `minor`.

Real-browser confirmation with `Amoxyclav 625 Tablet` (`103`) + `Zyloric 100` (`57`), which has rule `25`, severity `minor`:

```json
{
  "outcome": "INTERACTION_FOUND",
  "interactions": ["minor"],
  "className": "outcome found moderate",
  "text": "Interaction documented ..."
}
```

(Executed through the OpenCode browse extension on the hosted app.)

### Why this matters

A minor interaction is presented with the same amber warning as a moderate one. The word "moderate" is factually wrong. Minor findings should not be over-escalated, and moderate findings should not be diluted.

### Suggested fix

- Map severity explicitly: `major -> found`, `moderate -> found moderate`, `minor -> found minor`, `unknown -> found unknown`.
- Give minor its own neutral/soft treatment rather than the moderate amber.
- Add a UI test that asserts the class and label for each severity.

---

## SAF-05 - The raw composition is hidden for auto-mapped products, so users cannot verify the parse

**Severity: P1 (safety / informed use).**

### Evidence

The importer stores the original composition:

`.../import_1mg.py:124`

```python
"composition_text": r["composition"],
```

The API exposes it:

`medbuddy_interactions/matching.py:85`

```python
"composition_text": p.composition_text,
```

But the UI only shows the raw "Label text" when there are **no** parsed ingredients:

`.../static/index.html:288-290`

```js
${m.ings?.length ? `<details><summary>Ingredients (...)</summary> ... </details>`
  : m.text ? `<details><summary>Label text</summary> ... </details>` : ""}
```

For an `AUTO_MAPPED` product with ingredients, the user sees only the parsed ingredient list. The source UI says "Check the ingredients against the pack", but the original composition is not shown.

### Why this matters

Auto-mapping is exactly the case where the user needs to compare the parsed list to the pack/listing. Hiding the raw text makes that impossible in the app.

### Suggested fix

- Always show `composition_text` for `AUTO_MAPPED` and `UNVERIFIED` products.
- Label parsed ingredients as "parsed from" the raw text and let the user expand both.
- Highlight tokens that were newly created or fuzzily matched.

---

## SAF-06 - Non-medicines and unrelated fuzzy matches appear in medicine search

**Severity: P1 (wrong-product selection / trust).**

### Evidence

Live `GET /api/search` results:

| Query | Result sample |
|---|---|
| `condom` | `Manforce 1500 Dots Xotic Condom`, `Manforce Overtime Condom`, ... |
| `gummies` | `Nutrazee Pre + Probiotic Gummies`, `What's Up Wellness ... Gummies`, ... |
| `zzzzzz` | `Combo Pack of Whisper Bindazzz Nights Pads ... & Vicks Zzz Quil ...`, `Vicks ZzzQuil ... Gummies`, `Herb Tantra Zznooze Roll On` |
| `sanitary pad` | `Sanitus D Syrup`, `Sanitus LS Syrup`, `Saniglic-M ...`, `Sanigaba-N ...` (fuzzy name match, not pads) |

The live catalogue has `dosage_form` values such as `condoms`, `packs`, `gummies`, `oil`, `jar`. The UI does not filter to medicines or warn that the top fuzzy match may be unrelated.

### Why this matters

If a user searches for a medicine name and picks the first fuzzy result, they can add a condom, a pad, a gummy or a similarly spelled but different brand. The interaction checker then produces a result for a product that has nothing to do with the medicine they take.

### Suggested fix

- Restrict the catalogue used by the checker to actual medicines, or add a product-type filter.
- Display the dosage form/category prominently and require confirmation for fuzzy matches.
- Suppress fuzzy matches that are not the same category when the query looks like a medicine.
- Remove non-medicine rows from the public search index or mark them "not a medicine".

---

## SAF-07 - Prescription-only status is imported from the source but never modelled or shown

**Severity: P2 (safety / regulatory context).**

### Evidence

The 1mg test fixture includes a `rx_required` column:

`.claude/worktrees/.../tests/test_import_1mg.py:37`

```python
med = ["name", "composition", "pack_size", "manufacturer", "price_inr", "rx_required", ...]
```

The importer only reads `name`, `composition`, `pack_size` and `manufacturer`; `rx_required` is never used. The `Product` model has no prescription field, and the UI shows no Rx/OTC badge.

### Why this matters

In India, Schedule H/H1 prescription-only medicines have legal and safety implications. A user should not see a prescription medicine presented exactly like an OTC vitamin. This is especially relevant when the app encourages self-checking.

### Suggested fix

- Add `rx_required` (or a schedule field) to the product model and API response.
- Show an Rx/OTC badge and a "do not start/stop without a doctor" note for prescription items.
- Do not imply a user can manage a prescription medicine without clinical oversight.

---

## SAF-08 - The "Liv 52" example cannot be assessed; the Ayurvedic claim overpromises

**Severity: P2 (misleading coverage claim).**

### Evidence

The search placeholder suggests `Liv 52`:

`.../static/index.html:155`

```html
placeholder="Search a brand or ingredient, e.g. Dolo 650, Liv 52, warfarin"
```

Live API `GET /api/search?q=Liv%2052` returns 8 products, all `UNVERIFIED`:

- `Himalaya Liv. 52 Tablet | For Liver Care`
- `Liv.52 DS Syrup | ...`
- `Himalaya Liv.52 Oral Drops`
- etc.

The search/ingredient data has no parsed ingredient list for these products, so the checker returns `UNABLE_TO_ASSESS`. The page header says "Ayurvedic products included", but in practice the Ayurvedic products cannot be checked.

### Why this matters

The first example a user may try is a product the app cannot assess. That is a poor first-run experience and overstates Ayurvedic coverage.

### Suggested fix

- Use an example that returns an assessable product.
- Label Ayurvedic products with what is available ("catalogue only, composition not checked").
- Add composition data or remove the "Ayurvedic products included" claim until it is true.
