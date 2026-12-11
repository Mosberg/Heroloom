# AGENTS.md: working on Heroloom

Heroloom is © 2026 [Mosberg](https://github.com/Mosberg) (MIT). Credit new files to Mosberg (`"author"` field in
content and workflow metas, the `// Heroloom · © 2026 Mosberg …` header in code). The LPC art in `assets/` keeps its
original artists and licenses: never re-credit it.

A browser app (vanilla ES modules, zero dependencies, Node 18+) that turns the LPC sprite assets in `assets/`
into character descriptions, Stable Diffusion prompts, LM Studio tasks and ComfyUI renders.
**Most changes are data, not code.** Before touching `app/*.js`, check whether a drop-in file under `content/` or
`workflows/` can do it.

## Map

| Path | What |
| --- | --- |
| `assets/` | LPC sprite definitions, palettes and PNGs. **Read-only** input |
| `content/<kind>/*.json`, `content/llm-tasks/*.md` | Drop-in content: styles, backgrounds, traits, prompt families, presets, LLM tasks… ([content/README.md](content/README.md)) |
| `workflows/*.json` + `*.meta.json` | ComfyUI API workflows and their metadata ([workflows/README.md](workflows/README.md)) |
| `scripts/content-kinds.mjs` | **Single source of truth** for content kinds: schema, docs and scaffold example per kind |
| `scripts/build-content.mjs` | Compiles and validates content and workflows into `data/content.json`, and writes `schema/content/*.schema.json` |
| `scripts/build-catalog.mjs` | Scans `assets/` into `data/catalog.json` (items, slots, palettes, animations) |
| `app/vocab.js` | Live containers filled from content by `applyContent()`, plus phrase helpers and `renderTemplate()` |
| `app/model.js` | Catalog index, state, availability rules, randomizer |
| `app/generator.js` | State → prose, summary, SD prompts, card, JSON, credits |
| `app/llm-tasks.js` / `app/llm-design.js` | LM Studio task requests and the catalog-constrained design schema |
| `app/integrations.js` / `app/integrations-ui.js` | LM Studio, ComfyUI and Voicebox clients (pure) and their UI |
| `app/story.js` | Comic script → panel state, voice delivery per bubble type, LoRA training-set variations (pure) |
| `app/comic.js` | 📖 Comic tab: page layouts, bubbles, SFX, PNG / CBZ export. Fonts in `app/fonts/` (OFL / Apache, keep their credits) |
| `app/wav.js` / `app/zip.js` | Pure WAV joining (voiced pages) and ZIP writing (LoRA dataset, CBZ) |
| `app/app.js`, `app/dom.js`, `index.html`, `app/styles.css` | UI shell |
| `serve.mjs` | Static server, same-origin proxy to LM Studio, ComfyUI and Voicebox, live content compile |
| `prompts/agents/*.md` | Step-by-step recipes for common agent tasks (below) |
| `brand/` | Logo, icons, banner, social preview. Regenerate with `npm run brand` (Python + Pillow, `brand/make_brand.py`) |
| `generated/` | Sprite sheets derived by `scripts/derive_sprites.py` (`npm run sprites`), with `manifest.json` and `quality.json`. Regenerate, don't hand-edit |
| `scripts/lm-setup.mjs` | Writes tuned LM Studio load settings for a model (`npm run lm:setup`) |
| `scripts/gen_workflows.py` | Generates the video, edit, utility and audio workflows (`npm run workflows:gen`): edit it, not their JSON |
| `scripts/hf_download.py` | Parallel downloader for big model files (Hugging Face throttles single connections) |
| `scripts/lora_train.py` | Trains a character LoRA from a downloaded training set with kohya sd-scripts (`npm run lora:train`); work folders go to `lora/` (git-ignored) |
| `PROJECT_LOG.md` | Where the project stands: what's done, how to verify, known limits, next steps |
| `scripts/fixtures/` | Pose and reference images used by `npm run validate:run` for `%POSE_IMAGE%` / `%REF_IMAGE%` |

## Commands

```
npm start                 build catalog + content, serve http://127.0.0.1:5173
npm run build:content     compile content/ + workflows/ → data/content.json, regenerate schemas
npm run validate          content check + every workflow against the live ComfyUI (/object_info)
npm run validate:run      …and render every workflow once (ComfyUI temp folder, nothing saved)
npm run new -- <kind> <id> [--label "Name"]   scaffold a content file;  npm run new -- list
npm test                  generator smoke test (every item × body type, all content options)
npm run test:ui           headless Chrome end-to-end (server must be running; --render / --video / --audio / --design / --voice / --comic need ComfyUI / LM Studio / Voicebox)
npm run lora:train -- <dataset.zip> --checkpoint <sdxl>   train a character LoRA (kohya sd-scripts)
npm run test:live         LM Studio + ComfyUI through the proxy
npm run brand             regenerate brand/ images and favicon.ico
```

## Recipes

Follow the matching file in `prompts/agents/`:

| Task | Recipe |
| --- | --- |
| New art style / background / lighting / framing / camera / colour mood | [add-art-style.md](prompts/agents/add-art-style.md) |
| New appearance trait (scars, tattoos, aura…) | [add-trait.md](prompts/agents/add-trait.md) |
| New randomizer theme or example character | [add-theme.md](prompts/agents/add-theme.md) |
| New LM Studio task / prompt | [add-llm-task.md](prompts/agents/add-llm-task.md) |
| New ComfyUI workflow (image, edit, utility or video) | [add-workflow.md](prompts/agents/add-workflow.md) |
| New checkpoint / prompt family | [add-model-family.md](prompts/agents/add-model-family.md) |
| New sprite items in `assets/` | [add-sprite-item.md](prompts/agents/add-sprite-item.md) |
| A themed pack touching many kinds | [create-content-pack.md](prompts/agents/create-content-pack.md) |
| A new content **kind** (code change) | see "Adding a content kind" below |

## Rules

- **Never edit `assets/`** or the generated `data/*.json` / `schema/content/*` by hand. Regenerate them.
- Prefer **adding a file** over editing `core.json`. To change a built-in option, override its id from your own file,
  or set `"disabled": true`.
- Keep content ids lower-case `kebab-case`. Slot, animation and item ids must match `data/catalog.json` exactly.
- Phrases are fragments that get slotted into sentences: no leading article for item phrases, no trailing period
  except for `style`-section traits. Tags are comma-separated booru-style tags.
- **Safety is enforced in code** (`app/generator.js`): child and teen body types always get SFW negatives, and content
  must not sexualize characters. Don't add content that works against this.
- Workflows must be API format and run on the target GPU: the reference machine is an **RTX 3070 8 GB, 32 GB RAM**.
  Keep defaults ≤ ~1.3 MP for SDXL and Z-Image, and use fp8/int8 weights for big models. Video (LTX-2.5) uses the
  GGUF Q4_K_M transformer and streams from RAM: ~2.5–3 min per 2–4 s clip at 512×768. Wan 2.2 uses GGUF experts
  (5B Q8_0, 14B Q4_K_M) and the LightX2V 4-step LoRAs. Music and sound (ACE-Step 1.5, YuE 2, Stable Audio)
  save MP3 with `"output": "audio"`. Speech is Voicebox (a REST app, not ComfyUI).
- After any change: `npm run validate && npm test`. For UI changes, also run `npm run test:ui`.
- No new npm dependencies. The app runs from static files.

## Adding a content kind (code)

1. Add it to `KINDS` in `scripts/content-kinds.mjs` (entry schema, `doc`, `example`, `group`).
2. Read it in `app/vocab.js` → `applyContent()` into an exported container.
3. Use the container where needed (generator / UI), and add a check to `scripts/smoke-test.mjs` (section 5).
4. Run `npm run build:content` to regenerate the schema. Document the kind in `content/README.md`.
