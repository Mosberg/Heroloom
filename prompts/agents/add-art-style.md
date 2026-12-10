# Recipe: add an art style (or background, lighting, framing, camera, colour mood)

**Goal:** a new option in Scene & Style that affects the description, the positive and negative prompts, and LLM tasks.

1. Pick the kind: `styles`, `backgrounds`, `lighting`, `framings`, `cameras` or `color-moods`.
2. Scaffold it: `npm run new -- styles <id> --label "<Label>"`. This creates `content/styles/<id>.json`.
   For several entries at once, write one pack file with `{ "entries": { "<id>": {…}, … } }`.
3. Fill in the fields. The descriptions are in `schema/content/<kind>.schema.json`:
   - `tags`: comma-separated booru-style SD tags, most important first. Medium and technique words, not subject words.
   - `prose`: a fragment that completes the sentence the generator builds:
     - styles: "The image is **rendered as an ukiyo-e woodblock print**."
     - backgrounds: "…**on a floating island high above the clouds**." Start with in/on/against/inside/among/beneath/amid.
     - lighting: "…lit by **warm golden-hour sunlight**."
     - framings: "He is **framed from the thighs up**."
   - `neg` (styles only): tags that fight the style, such as `3d render, photo` for a painted style.
   - `order`: a position near related entries. The built-ins use steps of 10, so use e.g. 155 to land between 150 and 160.
4. Run `npm run validate && npm test`. The smoke test renders every option and fails on leftovers like `undefined` or `{{`.
5. Reload the page (with `serve.mjs` running, no build is needed), then check the Description and Positive tabs.

**Example** (`content/styles/ukiyo-e.json`):
```json
{ "$schema": "../../schema/content/styles.schema.json", "id": "ukiyo-e", "label": "Ukiyo-e woodblock",
  "tags": "ukiyo-e, woodblock print, flat colors, bold outlines, japanese art",
  "prose": "rendered as an ukiyo-e woodblock print", "neg": "3d render, photo, gradient shading", "order": 155 }
```
