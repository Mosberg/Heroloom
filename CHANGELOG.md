# Changelog

All notable changes to Heroloom, by [Mosberg](https://github.com/Mosberg).

## Unreleased

### Style library and style modifiers
- **62 new art styles** in `content/styles/style-library.json` (107 in all): photos (casual, DSLR, cinematic, each
  decade from the 1920s to the 1990s, cursed), paintings (digital, painterly, alla prima, realist and pulp oil,
  matte landscape, illuminated manuscript, nihonga), anime (drawn, screencap, kawaii, soft, hand-painted film,
  1990s, neon, 1950s, semi-realistic), animation and 3D (feature film 3D and 2D, figurine, emoji, claymation,
  creature collector), comics, drawing (pencil, crayon, concept sheet, tattoo flash, enamel sign, 16-bit pixel) and
  icons. Converted from a Perchance-style style list. Franchise and living-artist names became descriptions of the
  look, and `1girl` was dropped so the generator still decides the subject. Map styles were left out, since they do
  not show a character.
- **Anime "+" pack** (`content/styles/anime-plus.json`, 19 styles: cinematic, shoujo, dark fantasy, mecha,
  slice of life, watercolor, josei, school life, magical girl, idol stage, sci-fi, cyberpunk, post-apocalyptic,
  historical, noir, oil portrait, poster, fashion editorial, cel-shaded) and 38 more modifier selects
  (`content/style-modifiers/anime-plus.json`: lighting, mood, portrait, fantasy, sci-fi, manga ink, brushwork, retro,
  cute, composition, fashion, action, graphic, finish). Built-in styles (fantasy, storybook, chibi, the manga
  styles…) now offer them too.
- **Character-design pack** (`content/styles/character-design.json`, 10 styles with 16 selects): animated sitcom,
  3D feature, fairytale feature, TV cartoon, game concept, comic book, creature-collector trainer, bright and dark
  superhero comics, clean anime. Franchise names became descriptions; team and versus options were dropped.
- **Style previews:** `npm run previews` (`scripts/style_previews.py`) renders every style on the same knight with
  ComfyUI (Z-Image Turbo, 576×768, seed 1234) into `content/styles/previews/<id>.webp` (300×400, ~15 KB). The
  build sets them as `image`. Both studios show the chosen style's preview and a 🖼 gallery of all of them.
- **Stronger styles in natural-language prompts** (Z-Image, Qwen-Image, Flux): the prompt now opens with the style
  and its tags ("Classic manga in black and white: monochrome, greyscale, screentones, …") and closes with
  "Art style: …". Before, only the one-line style prose was used, and a long description drowned it: B&W manga came
  out in colour and 1920s photos were not sepia. Both studios; parity holds.
- **Styles schema:** new `group` (sections in the select and gallery; every style has one), `image`, and
  `modifiers` items must be kebab-case and unique. The build warns about a missing image file.
- **Style modifiers**, a new content kind (`content/style-modifiers/`, 14 selects, 116 options): shot, colour
  grading, photo effect, genre, anime look and effect, anthro effect, landscape view / tones / effect, concept
  setting, comic effect and variant, cursed twist. A style lists the ones it offers in `modifiers`. The chosen tags
  follow the style tags (and lead natural-language prompts). Both studios show them under Art style (state:
  `scene.styleMods`), the builds reject unknown ids, and the smoke, parity, web and UI tests cover them.

### Python studio and homepage
- **Python studio** (`heroloom/`, `python -m heroloom serve` on :5174, Python 3.11+ with Pillow): the whole app in
  Python, on the same assets, content and workflows. It has the generator, randomizer, palettes, LM Studio tasks
  (vision, design repair, apply), Voicebox, ComfyUI (built-in graph, workflow library, presets, reference images,
  node overrides, renders, LoRA training set and dataset zip), comic pages (Pillow lettering, PNG / CBZ) and batch
  export. Every page is rendered on the server with the app's stylesheet. There is also a CLI (`serve`, `build`,
  `random`, `describe`, `sprite`, `tasks`) and `pyproject.toml`.
- **Parity tests:** `scripts/parity-dump.mjs` + `tests/parity.py` check that the Python generator matches the JS
  generator exactly across random characters, every item × body type, every LLM task request and the ComfyUI
  workflow builder. The Python build writes the same `data/*.json` as the Node build. `tests/web_test.py` drives the
  Python studio over HTTP (`--live` against LM Studio, ComfyUI and Voicebox). `npm run test:py` runs both.
- **Homepage:** the site root is a landing page with screenshots, features, the comic and LoRA flows, and "run it
  locally" for both studios. The app moved to `/app/`, and old `/#s=` share links are forwarded there.
- `build-content.mjs` also writes `schema/content/kinds.json` (the content kinds table, for the Python build).
- Fix: `scriptLines` returned `""` instead of `false` for `narrator` when a bubble had no speaker.
- Docs and brand: the README badges and counts are current (49 workflows, 15 tasks, Python 3.11+). AGENTS.md covers
  both studios, the test scripts and doc rules, and a new recipe, `prompts/agents/port-to-python.md`, keeps the
  ports in step. The LLM-task, workflow, sprite and model-family recipes cover the newer fields and generators. The
  banner and social preview list comics, speech, LoRAs and both studios, and the web manifest has an id, scope
  and a fuller description.

### Manga Studio integration: stories, comics, consistency, character LoRAs (49 workflows in all)
Features ported from Mosberg's Manga Studio (a Python manga app) into Heroloom's drop-in content and browser app.
- **28 manga, comic and cartoon art styles**, each in black & white and colour (classic manga, seinen, shonen,
  shoujo, chibi, webtoon, superhero, golden age, noir, ligne claire, indie webcomic, Saturday-morning and modern
  cartoon, storybook watercolor). There are also storyboard shot sizes (extreme close-up, medium close-up, wide,
  establishing), camera angles (bird's eye, worm's eye, over the shoulder, from behind, profile) and a "No panels /
  lettering" negative preset.
- **Story tasks** for LM Studio: comic page script, story outline (✍ writes any beat as a page), panel lettering,
  character voice sheet, and a continuity check with a multi-line input.
- **Vision tasks**: a likeness check scores the newest render 0–10 against the sprite. Describe a reference image turns
  a picture into an identity sheet, and ✦ then designs the sprite character from it. Tasks can attach images
  (`images`), put 🔊 on any field (`speak`) and chain into another task (`then`).
- **Comic pages**: ▶ renders every panel of a script with its framing, camera, expression and location. 🔊 voices the
  page with Voicebox, using a narrator voice and Manga Studio's delivery per bubble type, joined into one WAV. The
  new **📖 Comic** tab lays the page out with speech, thought, shout, whisper and narration bubbles and SFX. It
  supports right-to-left reading, bundled OFL lettering fonts and true-greyscale B&W, and exports PNG and CBZ.
- **Character LoRA**: the ComfyUI tab renders a captioned training set in varied shots, angles and expressions.
  You curate it and download a kohya dataset. `npm run lora:train` (kohya sd-scripts, SDXL, sized for 8 GB) trains
  it and installs the LoRA into ComfyUI.
- **8 workflows**: face detail (Impact Pack FaceDetailer), likeness lock (IPAdapter face + face detail), DMD2 fast +
  face detail, B&W manga (true greyscale), sketch → illustration (anime lineart guide), depth guide (Depth Anything
  V2), plus utilities to fix faces and convert to greyscale.

### Speech, songs and sound: Voicebox, YuE 2, Stable Audio (41 workflows in all)
- **Voicebox** (local voice studio) in the LM Studio tab: pick a voice or design one from the character, a 🔊 button
  for every Voice lines result (its voice direction becomes the delivery instruction), and free text to speak. Speech
  plays inline and in the Renders gallery. It goes through the local proxy; `npm run test:ui -- --voice` tests it.
- **YuE 2** bard's ballad: composes a score, then sings the character's description (a 49 s song in ~24 s).
- **Stable Audio 3** medium character theme (60 s in ~8 s) and **ambience** soundscape; **Stable Audio Open 1.0**
  character foley (footsteps, armour, gear).

### Music: ACE-Step 1.5 (37 workflows in all)
- Character theme (instrumental, 60 s in ~12 s), an XL version with the 4B planner, and a bard's ballad that sings the
  character's description. The Renders gallery plays audio; `.meta.json` `"output": "audio"`.
- `npm run test:ui -- --audio` makes a theme in the app and checks it plays; `validate:run` renders 30-second clips.

### Wan 2.2 video (34 workflows in all)
- Wan 2.2 TI2V 5B (GGUF Q8_0, 20 steps, 24 fps): text → video and image → video.
- Wan 2.2 A14B (high + low-noise GGUF Q4_K_M experts with the LightX2V 4-step LoRAs, CFG 1, 16 fps): text → video,
  image → video, first + last frame, and a Z-Image still → video chain. New `wan` prompt family.

### Workflows: video, edits and utilities (28 in all)
- **Video with sound** on LTX-2.5 22B distilled (GGUF Q4_K_M, two stages, tiled decode): text → video, image → video
  (`%REF_IMAGE%` start frame), first + last frame (`%END_IMAGE%`, new placeholder) and a one-click Z-Image still →
  video chain. A 2-second 512×768 clip takes ~2.7 min on the RTX 3070 including model load. New `ltx` prompt family.
- **Edits**: Qwen-Image 2.1 instruction edit (an image redrawn to match the description), image → turnaround sheet,
  and Animagine outpainting.
- **Utilities** without diffusion: upscale ×2 (4x-AnimeSharp) and background removal (BiRefNet) of any image.
- The Renders gallery plays videos; 🏁 sets a render as the end frame. GGUF diffusion models and latent upscalers are
  discovered for the "missing models" check. `.meta.json` gains `"output": "video"`.
- `npm run test:ui -- --video` generates a clip from the sprite in the app (4 s at 512×768 in ~3 min) and checks it plays.

### Local LLM (Qwen3.5 9B on 8 GB)
- Default model `qwen3.5-9b-uncensored-hauhaucs-aggressive` with Qwen's non-thinking sampling (0.7 / top-p 0.8 / top-k 20).
- `npm run lm:setup`: 8192 context, full GPU offload, flash attention, q8_0 KV cache as the model's LM Studio defaults
  (~49 tok/s instead of ~8 tok/s when the default 16k context spilled into shared memory).
- GPU sharing (ComfyUI tab, auto on ≤ 10 GB): LM Studio is unloaded before renders and ComfyUI freed before LM tasks.
- Design from concept: a `features` checklist comes first in the schema, clothes may be "None" for shirtless
  concepts (guarded against misuse), and missed features (dress, wings, shield, weapon…) trigger one repair round.
  Feature recall on 15 test concepts: 4B 84 % → 98–100 %, 9B 95 % → 98–100 %.

### Sprites
- `npm run sprites` derives missing animation sheets for head-attached items into `generated/` by following the head's
  per-frame offset, gated by measured accuracy against the real art. The preview falls back to them.
- Tails and wings are derived the same way (wolf tails in combat idle), and bows get a walk cycle that carries the
  bow in its first shoot pose and bobs with the body: 120 derived sheets in all. `--slots` limits a run to some slots.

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
