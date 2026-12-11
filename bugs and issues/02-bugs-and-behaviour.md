# 02 - Reproducible bugs and behaviour problems

All browser reproductions below were run against <https://medint-gamma.vercel.app> in the user's Brave browser through the OpenCode browse extension. The user's saved medicine list was restored after each destructive test.

| ID | Severity | Finding |
|---|---|---|
| BUG-01 | **P1** | A corrupt `localStorage` value permanently breaks the page |
| BUG-02 | **P2** | Clearing the search box while a search is in flight reopens stale suggestions |
| BUG-03 | **P1** | A failed check leaves the previous findings and sources visible under an error |
| BUG-04 | **P1** | One deleted saved product makes the app silently wipe the whole saved list |
| BUG-05 | **P2** | A 101+ character search becomes a generic "check your connection" error |
| BUG-06 | **P2** | 31 medicines become a generic "check your connection" error |
| BUG-07 | **P2** | Every API error is reported as a connection problem |
| BUG-08 | **P2** | Fetches have no timeout or cancellation |
| BUG-09 | **P3** | Expanding a detail then re-rendering collapses it and loses focus |
| BUG-10 | **P3** | No cross-tab synchronisation; two tabs can overwrite each other |
| BUG-11 | **P3** | No loading state while search/check is running |
| BUG-12 | **P2** | `citation_url` is placed in `href` without a scheme allowlist |
| BUG-13 | **P3** | "Composition unavailable" is shown even when raw composition text exists |
| BUG-14 | **P3** | The example button stays broken after one failed load |

---

## BUG-01 - A corrupt `localStorage` value permanently breaks the page

**Severity: P1.**

### Cause

`.../static/index.html:193-194`

```js
let meds = [];
try { meds = JSON.parse(localStorage.getItem(KEY)) || []; } catch { meds = []; }
```

`JSON.parse("{}")` succeeds. `{}` is truthy, so `meds` becomes an object. `changed()` then calls:

`.../static/index.html:281`

```js
$("#meds").innerHTML = meds.map((m) => `...
```

### Reproduced

1. In the hosted app, set:

   ```js
   localStorage.setItem("medint.meds", "{}");
   location.reload();
   ```

2. Console shows:

   ```text
   TypeError: meds.map is not a function
       at changed (https://medint-gamma.vercel.app/:281:31)
       at https://medint-gamma.vercel.app/:408:1
   ```

3. The medicine list is empty, the "empty" state is hidden, and the page does not recover on reload. It remains broken until the key is cleared.

The same applies to any non-array JSON value (`null` is handled, but `""`, `0`, `"foo"`, `{}` are not).

### Impact

A single corrupt write, an old schema, a browser extension, or a user editing storage makes the app unusable with no in-app recovery path.

### Suggested fix

```js
const raw = localStorage.getItem(KEY);
try {
  const parsed = JSON.parse(raw);
  meds = Array.isArray(parsed) ? parsed : [];
} catch { meds = []; }
```

Also version the storage shape (`version: 1`) and validate each item before rendering.

---

## BUG-02 - Clearing the search box while a search is in flight reopens stale suggestions

**Severity: P2.**

### Cause

`.../static/index.html:227-236`

```js
async function runSearch() {
  const q = $("#q").value.trim();
  if (q.length < 2) return closeSuggest();
  const seq = ++searchSeq;
  ...
}
```

When the input becomes shorter than 2 characters, `closeSuggest()` is called but `searchSeq` is **not** incremented. An older request still has the current sequence and paints when it returns.

`closeSuggest()` (`.../static/index.html:255-258`) also does not cancel the fetch.

### Reproduced

In the hosted page, override `fetch` so `/api/search` is delayed by 1.2 seconds, then:

1. type `dolo`, wait for the request to start;
2. clear the input;
3. wait for the delayed response.

The result is:

```json
{
  "during": { "hidden": false, "options": 8 },
  "afterClear": { "hidden": false, "options": 8 },
  "suggestText": "Dolo 650 ... Dolo 250 Oral Suspension ..."
}
```

The search box is empty, but the suggestion list is open with stale Dolo results.

### Impact

A user who clears the box can accidentally add a medicine from a result for a query they no longer see. On a medical app, that is a wrong-input path.

### Suggested fix

- `closeSuggest()` must increment `searchSeq` and abort any in-flight request.
- Use one `AbortController` per search and abort it on clear/new input.
- Ignore responses unless the current input still equals the query that produced them.

---

## BUG-03 - A failed check leaves the previous findings and sources visible under an error

**Severity: P1.**

### Cause

`.../static/index.html:312-317`

```js
} catch {
  if (seq !== checkSeq) return;
  $("#s-summary").hidden = false;
  $("#outcome").innerHTML = `<p class="err">The check failed. Check your connection and try again.</p>`;
  $("#stats").innerHTML = "";
}
```

Only the summary/outcome and stats are changed. `#s-findings`, `#s-repeated` and `#s-sources` are left as they were.

### Reproduced

With a successful 4-medicine result on screen, monkey-patch `fetch` so `/api/check` returns HTTP 500, then remove one medicine. The DOM becomes:

```json
{
  "summary": true,
  "findings": true,
  "sources": true,
  "outcome": "The check failed. Check your connection and try again.",
  "findingsText": "Major ... Combiflam + Warf 5 ...",
  "sourcesText": "Interaction rules checked: MEDBUDDY_SEED ..."
}
```

The red error is immediately above the **old** findings and the old sources.

### Impact

A user can read the old findings as if they apply to the new medicine list. This is a dangerous mismatch: the list changed, the check failed, but the old result remains.

### Suggested fix

- On any error, hide/clear `#s-findings`, `#s-repeated` and `#s-sources`.
- Or mark the whole result area stale and require a successful re-check before showing findings again.
- Keep the old result only if it is explicitly labelled with the medicine list it belongs to.

---

## BUG-04 - One deleted saved product makes the app silently wipe the whole saved list

**Severity: P1.**

### Cause

`.../static/index.html:303-307`

```js
if (r.status === 404) {  // a saved medicine no longer exists in the catalogue
  meds = []; try { localStorage.removeItem(KEY); } catch {}
  changed(); return;
}
```

The API returns the missing IDs in the error detail:

`.../api.py:42-44`

```python
missing = [i for i in ids if i not in found]
if missing:
    raise HTTPException(404, f"Unknown medicine id(s): {missing}")
```

The UI ignores that detail and removes everything.

### Reproduced

Set the saved list to one valid product (`Dolo 650`, id `1`) plus one stale id (`999999`), reload, and wait for the check. Result:

```json
{
  "medCount": 0,
  "emptyState": true,
  "localStorage": "[]"
}
```

All user selections are gone.

### Impact

A catalogue refresh, a product merge/delete or a stale saved list destroys the user's entire medicine list without asking. The user has no way to know which item was missing.

### Suggested fix

- Parse the 404 detail and remove only the missing IDs.
- Show "These saved products are no longer available: ..." and keep the valid ones.
- Never mutate saved state silently on an HTTP error.

---

## BUG-05 - A 101+ character search becomes a generic "check your connection" error

**Severity: P2.**

### Cause

- UI input has no `maxlength`: `.../static/index.html:154`.
- API enforces `max_length=100`: `.../api.py:34`.

### Reproduced

In the hosted app, set the search input to 120 `a` characters. After the request:

```json
{
  "qLen": 120,
  "maxLength": -1,
  "hidden": false,
  "text": "Search failed. Check your connection and try again."
}
```

API confirms `GET /api/search?q=` + 120 chars returns `422` (`string_too_long`).

### Impact

The user is told their connection is broken when the actual problem is the input length. They cannot discover the limit from the UI.

### Suggested fix

- Add `maxlength="100"` to the input.
- Show "Search is limited to 100 characters" for a 422.
- Normalise/truncate before sending.

---

## BUG-06 - 31 medicines become a generic "check your connection" error

**Severity: P2.**

### Cause

- API: `product_ids: list[int] = Field(min_length=1, max_length=30)` (`.../api.py:25`).
- UI: no cap. `add()` only prevents the same product ID twice; it does not cap distinct products (`.../static/index.html:261-267`).

### Reproduced

```http
POST /api/check
{"product_ids":[1,2,...,31]}
```

returns `422` with:

```json
{"loc":["body","product_ids"],"msg":"List should have at most 30 items after validation, not 31"}
```

In the UI, the catch block reports "The check failed. Check your connection and try again."

### Impact

A user can build a 31-medicine list (polypharmacy is exactly the use case) and then get a connection error. The UI gives no hint that 30 is the limit.

### Suggested fix

- Enforce the cap in `add()` and show "You can check up to 30 medicines at once."
- Or raise the API limit for the intended use case.
- Show the actual 422 message.

---

## BUG-07 - Every API error is reported as a connection problem

**Severity: P2.**

### Evidence

Search:

`.../static/index.html:235`

```js
} catch { options = []; paintSuggest("Search failed. Check your connection and try again."); }
```

Check:

`.../static/index.html:315`

```js
$("#outcome").innerHTML = `<p class="err">The check failed. Check your connection and try again.</p>`;
```

The code throws away `r.status` and the response body. The same message covers:

- network failure;
- 422 validation failure;
- 404 missing product;
- 429 rate limit (if one is ever added);
- 500 server failure;
- a malformed JSON response.

### Impact

Users cannot tell whether to retry, change their input, remove a medicine or contact support.

### Suggested fix

- Map status codes to messages.
- Include a short request ID for 500s.
- Keep the raw detail out of the UI, but log it.

---

## BUG-08 - Fetches have no timeout or cancellation

**Severity: P2.**

### Evidence

`.../static/index.html:221-225` and `303-304` call `fetch()` with no `signal` and no timeout.

In-flight searches are not cancelled when the input is cleared or a new search starts. In-flight checks are not cancelled when the medicine list changes (the `checkSeq` guard discards the result, but the request still runs).

### Impact

- A slow/hung request can leave the page waiting indefinitely with no loading state.
- Rapid add/remove actions can pile up API calls against Supabase.
- The UI can appear frozen.
- On mobile, switching apps can leave requests running.

### Suggested fix

- Add `AbortController` per search/check.
- Abort the previous request when a new one starts.
- Add a client-side timeout (for example 10-15 seconds) and a retry affordance.

---

## BUG-09 - Expanding a detail then re-rendering collapses it and loses focus

**Severity: P3.**

### Cause

Every add/remove calls `changed()`, which replaces all of `#meds` (`.../static/index.html:279-295`). The browser therefore loses:

- any open `<details>` state;
- focus on the Remove button;
- scroll position inside the list.

The same replacement happens after a check result or a failed request.

### Impact

Keyboard and screen-reader users lose their place after every action. A user inspecting ingredients has to reopen the section each time.

### Suggested fix

- Preserve `open` state and focus across renders.
- Use a keyed DOM update or update only the affected item.
- After Remove, move focus to the next Remove button or the search box.

---

## BUG-10 - No cross-tab synchronisation; two tabs can overwrite each other

**Severity: P3.**

### Evidence

The page reads `localStorage` once at load (`.../static/index.html:194`) and writes it on every change (`.../static/index.html:280`). There is no `storage` event listener.

If tab A and tab B are both open:

1. both start with the same list;
2. tab A adds a medicine and writes;
3. tab B still has the old list and then adds/removes something;
4. tab B overwrites tab A's change.

### Impact

Lost updates and inconsistent results across tabs. Users may compare two lists and not realise one overwrote the other.

### Suggested fix

- Listen for `window.addEventListener("storage", ...)` and merge/reload.
- Or store a revision number and detect conflicts.

---

## BUG-11 - No loading state while search/check is running

**Severity: P3.**

### Evidence

`runSearch()` and `runCheck()` never set a busy/loading flag. The outcome area is initially empty while a check runs. The search list simply stays as-is until a response arrives.

### Impact

On a slow connection, users cannot tell whether their action registered. They may add a medicine twice or hit the example button repeatedly.

### Suggested fix

- Show a skeleton/spinner in `#outcome` and `#suggest`.
- Disable the example button while loading.
- Announce "Checking..." through an `aria-live` region (see A11Y-04).

---

## BUG-12 - `citation_url` is placed in `href` without a scheme allowlist

**Severity: P2 (defence in depth).**

### Cause

`.../static/index.html:365`

```js
${s.citation_url ? ` · <a href="${esc(s.citation_url)}" target="_blank" rel="noopener">...` : ""}
```

`esc()` escapes HTML entities but does not validate the URL scheme. `javascript:alert(1)` survives escaping and is placed in `href`.

### Impact

If the database is compromised, an imported dataset contains a malicious citation URL, or a future admin editor allows arbitrary URLs, a user can be exposed to script execution. The current UI does not let users edit citations, so this is not remotely exploitable today, but it is a stored-XSS sink in a safety-critical app.

### Suggested fix

- Only allow `https://` (and maybe `http://` for old references).
- Reject `javascript:`, `data:`, `vbscript:` and protocol-relative URLs.
- Add `rel="noopener noreferrer"` (already has `noopener`; add `noreferrer`).

---

## BUG-13 - "Composition unavailable" is shown even when raw composition text exists

**Severity: P3.**

### Evidence

`.../static/index.html:200`

```js
UNVERIFIED: ["none", "Composition unavailable"],
```

But OTC rows can be `UNVERIFIED` with `composition_text` set to free text (`.../import_1mg.py:159-161`). The UI then says "Composition unavailable" while it actually has label text, just not parsed ingredients.

### Impact

The user is told data is absent when it is present but unusable. This discourages them from checking the label text (which is hidden for these rows in the card) and makes the catalogue look emptier than it is.

### Suggested fix

- Use separate statuses for "no composition text", "free-text composition, not parsed" and "parsed but unreviewed".
- Show the raw text for free-text rows.

---

## BUG-14 - The example button stays broken after one failed load

**Severity: P3.**

### Cause

`.../static/index.html:270-277`

```js
$("#example").addEventListener("click", async () => {
  try { ... } catch { $("#example").textContent = "Couldn't load the example. Try searching instead."; }
});
```

The handler does not restore the button text or offer a retry. A single transient failure leaves the button permanently changed until reload.

### Impact

Minor, but it is the first-run path and a bad first impression.

### Suggested fix

- Reset the label after a timeout or on the next click.
- Or show a retry button.
