# Changelog

All notable changes to Heroloom, by [Mosberg](https://github.com/Mosberg).

## Unreleased

### Prompts and renders
- Palette colours that read as places or objects in a prompt now get unambiguous names (`content/color-words/prompt-clarity.json`):
  "forest shirt" used to pull a forest background into SDXL renders. Hair blondes read as "ash / sandy / strawberry blonde".
- Readable phrases for 31 items whose raw names leaked into prompts ("eyepatch right", "bicorne athwart captain"…).
- Tag prompts for adults include `adult`, so anime checkpoints stop drifting young for `1boy` / `1girl`.
- Summary line drops the redundant noun when a role is set ("a hedge knight", not "a man hedge knight").
- ComfyUI live previews: renders ask for per-step previews, so they show even when ComfyUI runs without `--preview-method`.

### LM Studio
- Design from concept maps by meaning (longbow → bow, elf → Human head + Elven ears) and is told which items are only
  drawn for some body types.
- Gear lore: no preamble, and it still writes lore for characters with only basic clothes.
- Quote-wrapped JSON string values from small models are cleaned before they are applied.

### Content and tests
- Example presets fixed: the hedge knight is drawn in full plate (it used items without muscular sprites) and the court
  mage's robe, which has no male sprite, is now a shirt and cape; the wizard hat colour now applies.
- Smoke test checks that every preset item is drawn for its body type and every preset colour hits a recolour channel.
- `npm run test:live` renders the SDXL checkpoint at the family's 28 steps (12 steps produced a halftone artefact).

### GitHub Pages
- Deployed by `.github/workflows/pages.yml` (builds `data/`, runs the smoke test). On a static host the LM Studio /
  ComfyUI clients connect directly instead of through the `serve.mjs` proxy.

## 1.0.0 (2026-12-09)

First public release under the name **Heroloom** (previously developed as "Character Forge").

### Character builder
- All 657 LPC item definitions (104 slots), every body type, variant, recolour channel and palette in `assets/`.
- Animated, recoloured sprite preview. Parent-aware sub-parts (trims, visors, ammo). Asset coverage report.
- Randomizer with themes, locks, undo/redo, share links, presets and JSON import/export.

### Generation
- Detailed descriptions (brief / standard / detailed) and SD prompts for SD 1.5, SDXL, Pony, Illustrious, SD3,
  Flux, Z-Image and Qwen-Image. Tag or natural-language mode, weights and auto-negatives.
- Safety: child and teen characters always get SFW negatives.
- Markdown character card, JSON export (`schema/character.schema.json`), asset credits, batch export.

### Drop-in content system
- Everything except sprites is data in `content/` (29 kinds), validated against `scripts/content-kinds.mjs`.
  Editor schemas are generated in `schema/content/`. Content hot-reloads through `serve.mjs`.
- New: extra appearance **traits** (scars, freckles, tattoos, glowing eyes, aura, condition) and **example
  characters**.
- `npm run new` scaffolder and `npm run validate`.

### LM Studio
- Tasks are Markdown prompt templates (`content/llm-tasks/`) with structured output and apply actions: design from
  concept (catalog-constrained schema), enhance description, SD prompt, persona, voice lines, outfit variants, gear
  lore, custom.

### ComfyUI
- Built-in graphs (checkpoint / Flux / Z-Image), LoRAs, hires, img2img from the sprite, per-node settings editor,
  presets, WebSocket progress, gallery.
- 19 API workflows with `.meta.json`: Z-Image Turbo (basic, transparent PNG, hires, 2× upscale, img2img, pixel art,
  turnaround, **ControlNet pose**, **sprite-guided ControlNet**), Animagine XL (txt2img, hires, DMD2, DMD2
  transparent, img2img, **ControlNet pose**, **IPAdapter face consistency**, **pose + face**, **sprite-guided
  ControlNet**), Qwen-Image 2.1.
- Reference images (`%POSE_IMAGE%`, `%REF_IMAGE%`): upload, use the sprite preview, or send a gallery render (👤 / 🕺).
- `npm run validate[:run]` checks every workflow against the live ComfyUI and renders each one once.

### Project
- Name, logo, favicon, icons, banner and social preview (`brand/`, regenerated with `npm run brand`).
- AGENTS.md and step-by-step agent recipes in `prompts/agents/`. MIT license for Heroloom's own files.
