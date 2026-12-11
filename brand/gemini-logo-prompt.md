# MedInt logo: prompt for Gemini (Nano Banana)

Paste everything inside the box as one message. Run it 3–4 times and keep the best; then use the follow-up prompts below to refine.

```
Design a logo for MedInt, a web tool that checks Indian medicines (brand-name tablets, syrups, and Ayurvedic products) for drug–drug and herb–drug interactions. A user types in the medicines they take; MedInt tells them which pairs have a documented interaction, with the source for each one. It never says "safe". It is careful, honest, evidence-first, and built for ordinary people and pharmacists, not hospitals.

WHAT TO MAKE
One flat vector-style logo: a symbol (icon mark) on the left and the wordmark "MedInt" on the right, on a single plain background. Present it centered on a 16:9 canvas with lots of empty space around it, like a brand-guidelines page. No mockups, no business cards, no phone screens, no 3D render, no perspective.

THE SYMBOL (the core idea)
Two medicine capsules crossing each other in an X shape, each tilted about 35 degrees from vertical. The capsules are drawn as clean outlines only (no fill), with even, medium-weight strokes and fully rounded ends. The small diamond-shaped area where the two capsules overlap is filled solid safety-orange. That orange overlap is the whole message: the place where two medicines meet is where the risk is. Everything else in the mark is quiet; only the overlap is colored.
- Geometric and precise, like it was built on a grid in Figma: perfect symmetry, consistent stroke width, no hand-drawn wobble.
- Must still read clearly at 16×16 pixels as a favicon, so keep it to these few shapes. No tiny details, no capsule split lines, no highlights, no sparkles.

THE WORDMARK
"MedInt" in a modern geometric grotesk sans-serif in the style of Geist, Inter or Söhne, semibold weight, tight letter-spacing, sentence case exactly as written: capital M, lowercase "ed", capital I, lowercase "nt". Off-white text. Spell it exactly "MedInt": 6 letters, no extra letters, no tagline, no other words anywhere in the image.

COLORS (use only these)
- Background: graphite near-black #161719
- Capsule outlines and wordmark: off-white #F1F2F3
- Overlap fill: safety orange #FF5A2E
Nothing else: no gradients, no glow, no shadows, no texture, no green, no blue, no teal.

STYLE
Minimal, confident, Swiss-modernist, in the spirit of tech brand identities like Linear, Vercel, Stripe and Cursor rather than a typical pharmacy or hospital logo. Flat 2D, crisp edges, generous negative space, balanced proportions between symbol and wordmark (symbol height about equal to the capital-letter height plus a little).

AVOID
No red cross or green cross (these are protected medical emblems). No caduceus, no snake, no rod of Asclepius, no stethoscope, no heart, no heartbeat/ECG line, no DNA helix, no leaf, no shield, no checkmark, no tick (the product never claims "safe"), no pill bottle, no syringe, no circle badge around the mark, no mascot, no clip art, no stock-logo look.
```

## Follow-up prompts (send after picking the best result)

1. Variants: `Keep this exact logo. Now show three versions side by side on separate panels: (1) the current dark version, (2) a light version on #FFFFFF with #161719 outlines and text and the same orange overlap, (3) the symbol alone inside a rounded-square app icon at large size.`
2. If the text is misspelled: `The wordmark must read exactly "MedInt". Keep everything else identical and fix only the lettering.`
3. If it's too busy: `Simplify: thinner layout, remove every element except the two capsule outlines, the orange overlap and the word "MedInt".`
4. If the capsules don't read as pills: `Make the two shapes clearly look like medicine capsules: long rounded rectangles about 2.5 times as long as they are wide.`

## Tips
- Image models still fumble lettering sometimes. Treat Gemini's output as a direction and rebuild the final as vector (an SVG in Figma, Illustrator or by hand) before using it on the site; logos need to scale cleanly.
- Ask for the symbol alone on a plain background as well; that's what becomes the favicon.
