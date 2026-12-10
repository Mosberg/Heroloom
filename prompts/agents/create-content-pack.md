# Recipe: create a themed content pack

**Goal:** a coherent set of additions (e.g. "steampunk", "eldritch horror", "cozy farm") spread across several kinds,
all in files named after the pack so it can be removed by deleting them.

1. Run `npm run new -- pack <pack-id>`. It creates empty `content/{styles,backgrounds,lighting,framings,themes,traits}/<pack-id>.json`.
2. Fill in what the theme needs, usually:
   - 1–3 **styles** and 3–6 **backgrounds** / **lighting** setups.
   - 1–2 **traits** (pack-specific details, e.g. "Clockwork augment").
   - 1 **theme** whose slot regexes pick existing sprite items that fit (check names in `data/catalog.json`).
   - 1–2 **character-presets** showing the pack off.
   - Optionally an **llm-task** (e.g. "Steampunk gadget lore") and a **comfy-preset** or workflow tuned for the look.
3. Delete any pack files you left empty.
4. Run `npm run validate && npm test`, then check in the app: pick the theme, randomize, and look at the description and prompt.
