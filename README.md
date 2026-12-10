<p align="center"><img src="brand/banner.png" alt="Heroloom: weave sprite heroes into words, prompts & art" width="100%"></p>

<p align="center">
  <b>Heroloom</b> builds characters from every LPC sprite asset and weaves them into detailed visual descriptions,
  Stable Diffusion prompts, local-LLM writing and ComfyUI renders.<br>
  by <a href="https://github.com/Mosberg">Mosberg</a> · MIT · zero dependencies<br>
  <a href="https://mosberg.github.io/Heroloom/"><b>▶ Try it live on GitHub Pages</b></a>
</p>

<p align="center">
  <img alt="Node 18+" src="https://img.shields.io/badge/node-%E2%89%A518-5cc8b8">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-0-f0b35a">
  <img alt="ComfyUI" src="https://img.shields.io/badge/ComfyUI-19%20workflows-5cc8b8">
  <img alt="LM Studio" src="https://img.shields.io/badge/LM%20Studio-8%20tasks-f0b35a">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-9aa0ab">
</p>

```
npm start        # build data/ from assets/ + content/, then serve http://127.0.0.1:5173
```

Requires Node 18+ and no npm packages. Open the page through the server, not as a file. LM Studio and ComfyUI are
optional: everything except AI writing and rendering works without them.

## Features

**Build.** Heroloom covers all 657 item definitions in `assets/` (104 slots, every body type, variant, colour channel
and palette) and shows an animated, recoloured sprite preview in every pose and direction. Sub-parts are checked
against their parent (trims only appear on hats they fit), and there are **extra traits** with no sprite layer:
scars, freckles, tattoos, glowing eyes, aura and condition. You also get a themed randomizer with locks, undo/redo,
share links, presets with **example characters**, and JSON import/export.

**Describe & prompt.** Descriptions come in three detail levels, plus a summary line. Prompts target SD 1.5, SDXL,
Pony, Illustrious/NoobAI, SD3, Flux, Z-Image and Qwen-Image, as tags or natural language, with weights,
auto-negatives, embeddings and size presets. Other outputs: an A1111 parameters block, tag cloud, Markdown character
card, JSON export ([schema](schema/character.schema.json)), per-character **asset credits**, and batch export
(txt / jsonl / csv / md). Child and teen characters always get SFW negatives.

**LM Studio** (local LLM, streaming, structured output). Available tasks:
- **Design from concept**: the JSON schema is built from the real catalog, so the result is equipped directly.
- Enhance description.
- Write SD prompt.
- Invent persona.
- Voice lines.
- Outfit variants.
- Gear lore.
- Custom instructions.

Every task is a Markdown file you can edit or add to.

**ComfyUI.** Built-in graphs (checkpoint, Flux, Z-Image) with LoRAs, hires and img2img from the sprite. There are
**19 ready workflows**, each a one-click preset, and an editor for every input of every node. Reference images
(pose, face) can be uploaded or taken from the sprite or a gallery render. You get live progress and a gallery. Every
call goes through `serve.mjs`'s same-origin proxy, so no CORS flags are needed.

| Z-Image Turbo (fast, natural language) | Animagine XL 4.0 (anime, tags) | Other |
| --- | --- | --- |
| basic · **transparent PNG** · hires ×1.5 · 2× upscale · sprite → illustration · **pixel art** · **turnaround sheet** · **ControlNet pose** · **sprite-guided ControlNet** | txt2img · hires + upscale · DMD2 6-step · DMD2 transparent · img2img · **ControlNet pose** · **IPAdapter face consistency** · **same character, new pose** · **sprite-guided ControlNet** | Qwen-Image 2.1 |

Every workflow is tested on an **RTX 3070 8 GB / 32 GB RAM**. See [workflows/README.md](workflows/README.md) for
timings, placeholders and model download links.

## Make it yours: everything is a drop-in file

| Add… | Where | Docs |
| --- | --- | --- |
| art styles, backgrounds, lighting, framings, poses, cameras, colour moods | `content/<kind>/*.json` | [content/README.md](content/README.md) |
| traits, roles, randomizer themes, example characters, species, item wording | `content/<kind>/*.json` | 〃 |
| prompt families (checkpoints), negative presets, sizes, ComfyUI presets | `content/<kind>/*.json` | 〃 |
| LM Studio tasks | `content/llm-tasks/*.md` | 〃 |
| ComfyUI workflows | `workflows/*.json` + `.meta.json` | [workflows/README.md](workflows/README.md) |

With the server running, a new or edited file shows up when you reload the page.

```
npm run new -- list                                        every kind you can add
npm run new -- styles art-nouveau --label "Art nouveau"    scaffold a file (with editor autocompletion)
npm run new -- workflow my_flow --from workflows/sdxl_controlnet_pose.json
npm run validate                                           content + workflows vs. your live ComfyUI
npm run validate:run                                       …and render every workflow once
```

**AI agents** start at [AGENTS.md](AGENTS.md), which links step-by-step recipes in [prompts/agents/](prompts/agents/).

## Commands

| Command | |
| --- | --- |
| `npm start` | build + serve on http://127.0.0.1:5173 (`node serve.mjs --port 8080 --host 0.0.0.0` to change) |
| `npm run build` / `build:content` | rebuild `data/catalog.json` (from `assets/`) / `data/content.json` (from `content/`, `workflows/`) |
| `npm test` | generator smoke test: every item × body type, every content option, random characters |
| `npm run validate` / `validate:run` | content + ComfyUI workflow checks / plus one real render each |
| `npm run test:ui` | headless Chrome end-to-end (`-- --render --design` also renders and runs an LLM design) |
| `npm run test:live` | LM Studio + ComfyUI through the proxy |
| `npm run new` | scaffold content / workflows |
| `npm run brand` | regenerate logo, icons and banners from `brand/make_brand.py` (Python + Pillow) |

## Project layout

```
app/          browser app (vanilla ES modules)       content/    drop-in data (29 kinds) + LLM tasks
assets/       LPC sprites, palettes (third-party)    workflows/  ComfyUI API workflows + .meta.json
scripts/      build, validate, scaffold, tests       schema/     JSON Schemas (character export, content, workflow meta)
brand/        logo, icons, banner, generator         prompts/    agent recipes
serve.mjs     static server + LM Studio/ComfyUI proxy + live content compile
```

## Credits

- **Heroloom**: code, content, workflows, docs and brand by **[Mosberg](https://github.com/Mosberg)**.
- **Sprite art** in `assets/`: the [Liberated Pixel Cup](https://lpc.opengameart.org/) and
  [Universal LPC Spritesheet Character Generator](https://github.com/LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator)
  contributors, under CC-BY-SA / GPL / OGA-BY / CC-BY / CC0. Each item lists its authors and license, and the
  **Credits** tab produces the attribution list for any character you make.
- **AI models** used by the workflows belong to their authors and are downloaded separately. See
  [workflows/README.md](workflows/README.md#models-used-here).
- The banner art was rendered with Heroloom's own `z_image_turbo_hires` workflow.

## License

[MIT](LICENSE) © 2026 [Mosberg](https://github.com/Mosberg). This covers Heroloom's own files. `assets/` keeps its
original licenses; see [LICENSE](LICENSE) for the details.
