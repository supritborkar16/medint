# 06 - Accessibility, UX and SEO findings

| ID | Severity | Finding |
|---|---|---|
| A11Y-01 | **P2** | Lighthouse accessibility is 0.90 with the empty suggestion state and 0.96 with results |
| A11Y-02 | **P2** | The empty suggestion `<li>` has no role inside a `role="listbox"` |
| A11Y-03 | **P2** | Dark-mode `.meta` text has 4.26:1 contrast at 12px (needs 4.5:1) |
| A11Y-04 | **P2** | Search results, check results and errors are not announced with `aria-live` |
| A11Y-05 | **P2** | Focus and open/closed state are lost on every re-render |
| A11Y-06 | **P3** | No loading/busy state or `aria-busy` |
| A11Y-07 | **P3** | Error text is not associated with the search input or check result |
| A11Y-08 | **P3** | No skip link |
| A11Y-09 | **P2** | SEO: no meta description, no robots.txt, weak Lighthouse SEO |
| A11Y-10 | **P3** | No favicon, Open Graph or Twitter card metadata |
| A11Y-11 | **P3** | Long product names and fixed 180-character ingredient summaries |
| A11Y-12 | **P3** | No "clear all" action; removal is one-by-one |
| A11Y-13 | **P3** | `aria-activedescendant` is not cleared when suggestions close |

---

## A11Y-01 - Lighthouse accessibility is 0.90 with the empty suggestion state and 0.96 with results

**Severity: P2.**

### Evidence

Lighthouse runs (mobile defaults) against the hosted app:

| State | Accessibility | SEO |
|---|---:|---:|
| Empty suggestion state (typing a query with no results) | **0.90** | 0.60-0.75 |
| Results / normal app state | **0.96** | 0.60-0.75 |

The drop to 0.90 is consistent with the empty-listbox ARIA violation (A11Y-02). The remaining 0.96 gap includes contrast (A11Y-03) and the live-region issues.

### Impact

A screen-reader user is more likely to hit a broken state exactly when search finds nothing, which is a common path. The app is close to a good score, but 0.90 is below a typical public-sector accessibility target.

### Suggested fix

- Fix A11Y-02 and A11Y-03.
- Re-run Lighthouse in both states and add the check to CI.
- Test with VoiceOver/NVDA and keyboard only.

---

## A11Y-02 - The empty suggestion `<li>` has no role inside a `role="listbox"`

**Severity: P2.**

### Evidence

The container is a listbox:

`.../static/index.html:157`

```html
<ul id="suggest" class="suggest" role="listbox" hidden></ul>
```

When there are no options, the code inserts a plain `<li>`:

`.../static/index.html:247`

```js
: `<li class="empty">${esc(message || "No match in the catalogue. Try the generic name.")}</li>`;
```

A `listbox` may only contain `option`/`group` children. A bare `<li>` (implicit `listitem`) violates `aria-required-children` / `aria-required-parent`.

### Impact

- Lighthouse accessibility 0.90 in the empty state.
- Screen readers may not announce the "no match" message, or may announce a malformed listbox.
- Keyboard users get an open listbox with no valid option, which is confusing.

### Suggested fix

- Render the empty message outside the listbox, in a `role="status"` region.
- Or render a disabled `role="option"` with `aria-disabled="true"` and no click handler.
- Do not leave `aria-expanded="true"` with zero valid options.

---

## A11Y-03 - Dark-mode `.meta` text has 4.26:1 contrast at 12px (needs 4.5:1)

**Severity: P2.**

### Evidence

Dark theme:

`.../static/index.html:23`

```css
--surface: #161c19; --faint: #74817b;
```

The `.meta` style uses the faint colour at 12px. Calculated contrast:

```text
#74817b on #161c19 = 4.26:1
```

WCAG 2.2 AA requires 4.5:1 for normal text (12px is normal text; it is not large text).

Lighthouse reported this as a contrast failure. Other muted text (`#a3b0aa` on `#161c19`) is 7.7:1, so only the faint tone is affected.

### Impact

Small metadata (manufacturer, dosage form, route, match hint) is hard to read in dark mode, especially for low-vision users.

### Suggested fix

- Use a lighter faint tone, for example `#8b9a93` or the existing `--muted` (`#a3b0aa`), for any text under 18.66px bold / 24px normal.
- Or increase the font size/weight enough to qualify as large text (not recommended for this layout).
- Re-run Lighthouse.

---

## A11Y-04 - Search results, check results and errors are not announced with `aria-live`

**Severity: P2.**

### Evidence

There is no `aria-live`, `role="status"` or `role="alert"` in the file. Search suggestions and check results are inserted with `innerHTML`:

- `paintSuggest()` (`.../static/index.html:238-253`);
- `paint()` (`.../static/index.html:325-406`);
- error paths (`.../static/index.html:235`, `315`).

The combobox has `aria-expanded`/`aria-activedescendant`, but the results panel is a separate DOM area with no live announcement.

### Impact

A screen-reader user who presses Enter or changes a medicine may not hear:

- "8 suggestions available";
- "Interaction documented";
- "The check failed";
- "No findings".

They have to navigate manually to discover that something changed.

### Suggested fix

- Add a visually hidden `role="status" aria-live="polite"` region for search result counts and check summaries.
- Use `role="alert"`/`aria-live="assertive"` for errors.
- Add `aria-busy="true"` while loading.

---

## A11Y-05 - Focus and open/closed state are lost on every re-render

**Severity: P2.**

This is the accessibility consequence of BUG-09. Every add/remove replaces `#meds`, so:

- the focused Remove button disappears and focus falls to `body`;
- an expanded "Ingredients" `<details>` collapses;
- scroll position inside the list resets.

### Impact

Keyboard users lose their place after every action. A user who opens ingredients to compare products must reopen the section after removing one.

### Suggested fix

- Preserve focus by ID after render.
- Preserve `<details open>` state in a `Set`.
- Or update only the changed list item.

---

## A11Y-06 - No loading/busy state or `aria-busy`

**Severity: P3.**

Cross-reference BUG-11. There is no visible loading indicator and no `aria-busy` on the search or results section.

### Suggested fix

- Show "Searching..." / "Checking..." text.
- Set `aria-busy="true"` on `#suggest` and `#s-summary`.
- Announce completion in the live region.

---

## A11Y-07 - Error text is not associated with the search input or check result

**Severity: P3.**

The search error is inserted into the listbox as an `<li>`; the check error is inserted into `#outcome` with no `role="alert"`. Neither is connected to the input via `aria-describedby`/`aria-errormessage`.

### Impact

A screen-reader user may not know which control failed or what to do next.

### Suggested fix

- Give the input `aria-describedby="search-error"` and toggle a visible error element.
- Give the outcome container `role="status"`/`aria-live`.
- Use specific messages (see BUG-07).

---

## A11Y-08 - No skip link

**Severity: P3.**

There is no "Skip to main content" link. The page has a sticky amber notice, a header and a long form/results area.

### Impact

Keyboard users must tab through the notice/header controls on every page load. This is a small but standard accessibility gap.

### Suggested fix

Add a visually hidden skip link as the first focusable element, targeting `<main>`.

---

## A11Y-09 - SEO: no meta description, no robots.txt, weak Lighthouse SEO

**Severity: P2.**

### Evidence

- `<head>` has `<title>`, viewport and fonts, but no `<meta name="description">`.
- `GET https://medint-gamma.vercel.app/robots.txt` returns **404** with a JSON body (the FastAPI 404 response), not a robots file.
- Lighthouse SEO score was **0.60-0.75** in the runs.
- No canonical URL, no Open Graph/Twitter metadata, no structured data.

### Impact

- Search engines have no description to show.
- Crawlers get a JSON 404 for robots.txt.
- The app is hard to share/index.
- Lighthouse SEO is below a good public score.

### Suggested fix

- Add a unique meta description.
- Serve a real `robots.txt` (and a sitemap if the app has multiple URLs).
- Add canonical/OG/Twitter tags.
- Re-run Lighthouse.

---

## A11Y-10 - No favicon, Open Graph or Twitter card metadata

**Severity: P3.**

No `<link rel="icon">`, `og:*` or `twitter:*` tags. A shared link has no image/title treatment beyond the page title.

### Suggested fix

Add a small favicon and social preview metadata.

---

## A11Y-11 - Long product names and fixed 180-character ingredient summaries

**Severity: P3.**

`.../static/index.html:244`

```js
const ings = ingList(p).map(...).join(" + ") || p.composition_text || "";
...
<span class="sub">${esc(ings.slice(0, 180)) || "No ingredient list"}</span>
```

The ingredient summary is hard-sliced at 180 characters, which can cut mid-word. The brand name is not truncated at all, and 209 products have names over 120 characters (DQ-10).

### Impact

Cluttered suggestions and confusing truncation. The cut text may hide the ingredient that distinguishes two products.

### Suggested fix

- Use a CSS line clamp with an accessible full-text expansion.
- Truncate on a word boundary.
- Show a shorter `display_name` and keep the raw title in detail.

---

## A11Y-12 - No "clear all" action; removal is one-by-one

**Severity: P3.**

The only way to clear the list is to press Remove on each medicine. There is no "Clear all" button and no confirmation.

### Impact

A user testing several combinations must click many times. Combined with the 404 wipe (BUG-04), the app has no safe bulk-clear path.

### Suggested fix

Add a "Clear all" button with an undo or confirmation.

---

## A11Y-13 - `aria-activedescendant` is not cleared when suggestions close

**Severity: P3.**

`closeSuggest()`:

`.../static/index.html:255-258`

```js
$("#suggest").hidden = true; options = []; active = -1;
$("#q").setAttribute("aria-expanded", "false");
```

It does not remove `aria-activedescendant`. The input can still point to `opt0`, which no longer exists.

### Impact

Some screen readers may announce a stale active option after the list closes.

### Suggested fix

```js
$("#q").removeAttribute("aria-activedescendant");
```
