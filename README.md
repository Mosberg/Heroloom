<p align="center"><img src="brand/banner.png" alt="Heroloom: weave sprite heroes into words, prompts & art" width="100%"></p>

<p align="center">
  <b>Heroloom</b> builds characters from every LPC sprite asset and weaves them into detailed visual descriptions,
  Stable Diffusion prompts, local-LLM writing, ComfyUI renders, speech and comic pages.<br>
  by <a href="https://github.com/Mosberg">Mosberg</a> · MIT · no npm dependencies · JavaScript and Python studios<br>
  <a href="https://mosberg.github.io/Heroloom/"><b>Homepage</b></a> · <a href="https://mosberg.github.io/Heroloom/app/"><b>▶ Try the studio live on GitHub Pages</b></a>
</p>

<p align="center">
  <img alt="Node 18+" src="https://img.shields.io/badge/Node-%E2%89%A518-5cc8b8">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-%E2%89%A53.11-5cc8b8">
  <img alt="No NPM dependencies" src="https://img.shields.io/badge/NPM%20dependencies-0-f0b35a">
  <img alt="ComfyUI" src="https://img.shields.io/badge/ComfyUI-49%20Workflows-5cc8b8">
  <img alt="LM Studio" src="https://img.shields.io/badge/LM%20Studio-15%20Tasks-f0b35a">
  <img alt="Voicebox" src="https://img.shields.io/badge/Voicebox-3%20Voices-f0b35a">
  <img alt="License MIT" src="https://img.shields.io/badge/license-MIT-9aa0ab">
</p>

```
npm start                   # JavaScript studio: build data/, then serve http://127.0.0.1:5173/app/
python -m heroloom serve    # Python studio (pip install pillow): http://127.0.0.1:5174
```

The JavaScript studio needs Node 18+ and no npm packages. Open it through the server, not as a file. The
[Python studio](#python-studio) is a full second implementation of the same app on the same content. LM Studio,
ComfyUI and Voicebox are optional: everything except AI writing, rendering and speech works without them.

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

**LM Studio** (local LLM, streaming, structured output). 15 tasks:
- **Design from concept**: the JSON schema is built from the real catalog, so the result is equipped directly.
- **Character**: enhance description, write SD prompt, invent persona, voice lines, outfit variants, gear lore and
  custom instructions.
- **Stories** (from Manga Studio): **comic page script**, story outline (✍ turns any beat into a page), panel
  lettering, character voice sheet, and a continuity check for pasted scripts.
- **Vision**: a **likeness check** that scores the newest render 0–10 against the sprite, and **describe a reference
  image**, which turns any picture into an identity sheet and then designs the matching sprite character.

Every task is a Markdown file you can edit or add to.

**Comics** (from Manga Studio). The *Comic page script* task writes a 4–5 panel page starring the character, with
shot sizes, camera angles, expressions, speech, thought, shout, whisper and narration bubbles, and sound effects.
▶ renders every panel in ComfyUI with that panel's framing, camera, expression and location. 🔊 voices the page with
Voicebox, with a narrator voice and a delivery per bubble type, joined into one WAV. The **📖 Comic** tab lays the
panels out on a manga or comic page: layouts, right-to-left or left-to-right reading, bundled lettering fonts,
true-greyscale B&W. Export it as PNG or CBZ. There are 30 **manga, comic and cartoon art styles** (classic manga,
shonen, shoujo, seinen, webtoon, superhero, golden age, noir, ligne claire, Saturday-morning cartoon, storybook…),
each in black & white and in colour.

**198 art styles** in all, sorted into sections (photo, painting, anime, manga & comics, character design,
animation & 3D, illustration, icons…), each with a **preview image** of the same knight, and a 🖼 gallery to pick
from. Many offer **style modifiers** (209 selects): shot, colour grading, lighting, mood, fantasy or sci-fi theme,
ink, brushwork, era, finish and more.

**Character LoRA** (from Manga Studio). The ComfyUI tab renders a **training set**: the character in varied shots,
angles, expressions and backgrounds, captioned so that the trigger word absorbs the identity. Untick the images that
drifted and download the dataset. `npm run lora:train` trains it with kohya sd-scripts (SDXL, sized for 8 GB) and
installs the LoRA into ComfyUI.

**Voicebox** (speech). Connect [Voicebox](https://voicebox.sh), a local voice studio (Qwen3-TTS, Kokoro, Chatterbox…),
in the LM Studio tab and pick a voice, or let **✦ Design a voice for this character** create one from the character
(or from the Voice lines task's voice direction). Each line of the Voice lines task gets a 🔊 button, and you can
type any line to speak. The task's voice direction is sent as the delivery instruction, and the speech also lands in the
Renders gallery as a WAV. This needs a local studio (`npm start` or the Python studio): Voicebox refuses direct
calls from other web pages, so it can't work from GitHub Pages.

**ComfyUI.** Built-in graphs (checkpoint, Flux, Z-Image) with LoRAs, hires and img2img from the sprite. There are
**49 ready workflows** (images, edits, utilities, **video**: LTX-2.5 with sound and Wan 2.2, **music**: ACE-Step
1.5, YuE 2 and Stable Audio 3, and **sound**: ambience and foley). Each is a one-click preset, and there is an editor
for every input of every node. Reference images
(pose, face, video start and end frames) can be uploaded or taken from the sprite or a gallery render. You get live
progress and a gallery that plays videos and music. The JavaScript studio sends every call through `serve.mjs`'s
same-origin proxy, and the Python studio calls the services directly, so neither needs CORS flags.

| Z-Image Turbo (fast, natural language) | Animagine XL 4.0 (anime, tags) | Qwen-Image 2.1 | LTX-2.5 video + audio | Wan 2.2 video | Music and sound | Utilities |
| --- | --- | --- | --- | --- | --- | --- |
| basic · **transparent PNG** · hires ×1.5 · 2× upscale · sprite → illustration · **pixel art** · **turnaround sheet** · **ControlNet pose** · **sprite-guided ControlNet** | txt2img · hires + upscale · DMD2 6-step · DMD2 transparent · img2img · **ControlNet pose** · **IPAdapter face consistency** · **same character, new pose** · **sprite-guided ControlNet** · **outpaint** · **face detail** · **likeness lock** (IPAdapter + face detail) · DMD2 fast + face detail · **B&W manga** · **sketch → illustration** · **depth guide** | txt2img · **edit an image to match the description** · **image → turnaround sheet** | **text → video** · **image → video** · **first + last frame → video** · **Z-Image still → video** | 5B text → video · 5B image → video · **14B text → video** · **14B image → video** · 14B first + last frame · **Z-Image still → video** (14B: LightX2V 4 steps) | ACE-Step 1.5: **character theme** · XL character theme · **bard's ballad** (vocals) · YuE 2: **bard's ballad** (vocals) · Stable Audio 3: character theme · **ambience** · Stable Audio Open: **foley / sound effects** | upscale ×2 · remove background · fix faces · true greyscale |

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
| `npm start` | build + serve on http://127.0.0.1:5173 (studio at `/app/`; `node serve.mjs --port 8080 --host 0.0.0.0` to change) |
| `npm run build` / `build:content` | rebuild `data/catalog.json` (from `assets/`) / `data/content.json` (from `content/`, `workflows/`) |
| `npm test` | generator smoke test: every item × body type, every content option, random characters |
| `npm run validate` / `validate:run` | content + ComfyUI workflow checks / plus one real render each |
| `npm run test:ui` | headless Chrome end-to-end (`-- --render --design --video --audio --voice --comic` also renders an image, runs an LLM design, renders a video, makes music, speaks voice lines with Voicebox, and runs the comic flow: script → panels → page → voiced page → LoRA training set) |
| `npm run previews` | render a preview image for every art style that has none (ComfyUI + Z-Image Turbo, ~1 min each on 8 GB; `-- --force` redoes all, `-- --only id,id` picks some), then `npm run build:content` |
| `npm run lora:train` | train a character LoRA from a downloaded training set (`-- <dataset.zip> --checkpoint <sdxl.safetensors>`; needs kohya sd-scripts, see the top of `scripts/lora_train.py`) |
| `npm run test:live` | LM Studio + ComfyUI through the proxy |
| `npm run py` / `test:py` | the [Python studio](#python-studio) / its parity check and web test |
| `npm run new` | scaffold content / workflows |
| `npm run brand` | regenerate logo, icons and banners from `brand/make_brand.py` (Python + Pillow) |
| `npm run lm:setup` | write tuned LM Studio load settings for the default model (`-- <model> --ctx 8192 --gpu max --kv q8_0 --load`, `--restore` to undo) |
| `npm run workflows:gen` | regenerate the scripted video / edit / utility / audio workflows from `scripts/gen_workflows.py` (Python) |
| `npm run sprites` | derive missing head-accessory animation sheets into `generated/` (Python + Pillow + numpy; `-- --validate` re-measures quality) |

## Python studio

`heroloom/` is the whole app again in Python (3.11+, Pillow only), reading the same `assets/`, `content/` and
`workflows/`:

```
pip install -r requirements.txt
python -m heroloom serve [--port 5174] [--open]   # the studio in your browser
python -m heroloom random --theme pirate --json    # a random character as Heroloom JSON
python -m heroloom describe my-character.json      # description + prompts for a saved character
python -m heroloom sprite hero.gif my-character.json --size 256
python -m heroloom build                           # data/catalog.json + data/content.json, like npm run build
```

- **Same output.** The generator, randomizer, palettes, LM Studio tasks, design schema, story and ComfyUI workflow
  builder are ports of `app/*.js`. `python tests/parity.py` runs the JS generator on hundreds of random characters
  (every item × body type, every task, workflow builds and fills) and checks the Python output matches it exactly.
  The Python build writes the same `data/*.json` as the Node build.
- **Same studio.** Every tab is there: character, appearance, scene, prompt, batch, LM Studio (all tasks, vision,
  design repair, Voicebox), ComfyUI (presets, workflow library, reference images, node settings, renders, LoRA
  training set), assets and the 📖 Comic page with PNG / CBZ export. The pages are rendered on the server with the
  browser app's stylesheet. The sprite preview is an animated GIF drawn with Pillow, and the comic is lettered with
  the bundled fonts.
- **Differences.** The Python studio talks to LM Studio, ComfyUI and Voicebox directly, so it needs no proxy. It
  keeps one character, saved with its presets in `~/.heroloom/` (`HEROLOOM_HOME` to move it). Renders stay in memory
  until you download them. It runs only locally; GitHub Pages serves the JavaScript studio.
- **Tests.** `npm run test:py` runs the parity check and `tests/web_test.py`, which drives the server over HTTP
  (`--live` also runs an LM task, a render, a comic panel and a spoken line).

## Local models on an 8 GB GPU

Measured on an RTX 3070 8 GB with `qwen3.5-9b-uncensored-hauhaucs-aggressive` (Q4_K_M), the default LM Studio model:

| Load settings | VRAM | Speed |
| --- | --- | --- |
| 16384 or 8192 context, f16 KV cache (LM Studio's default here) | spills into shared memory | ~8 tok/s |
| **8192 context, all layers on GPU, flash attention, q8_0 KV cache** (`npm run lm:setup`) | 7.6 GB | **~49 tok/s** |
| same, 95 % of layers on GPU | 7.3 GB | ~30 tok/s |

- `npm run lm:setup` stores these as the model's LM Studio defaults, so loads that Heroloom triggers use them too.
  8192 tokens fit every task, including a design plus its repair round (~5k).
- LM Studio and ComfyUI cannot both stay in 8 GB. **Share the GPU with LM Studio** (ComfyUI tab, on automatically for
  GPUs up to ~10 GB) unloads the LM before a render and frees ComfyUI's models before an LM task; the model is back
  at full speed after a ~7 s reload. Without it, a render leaves the LM at 10–20 tok/s.
- Sampling defaults follow Qwen's non-thinking recommendation (temperature 0.7, top-p 0.8, top-k 20) and reasoning is
  off, which these models otherwise spend the whole token budget on.
- Design from concept, on 15 test concepts: the 9B model includes 98–100 % of the requested features (the 4B 98–100 %
  at about half the time). It writes a feature checklist first, and a missed dress, shield, wing, weapon… triggers
  one automatic repair round.

## Derived sprites

Some LPC items lack animations the rest of the set has. Heads are never redrawn per animation, only moved, so
`scripts/derive_sprites.py` rebuilds missing sheets for head-attached items (hats, hair, glasses, masks, beards,
horns…) by following the head's offset frame by frame. Every slot × animation is first checked by rebuilding sheets
that *do* exist and comparing them with the real art (`generated/quality.json`); only combinations at ≥ 0.90 IoU are
derived, and only for body types that have the animation. The sheets live in `generated/`, never in `assets/`; the
preview falls back to them and the HUD counts them as "derived". They are rearranged copies of the original frames and
keep the original item's authors and licences.

Tails and wings ride on the upper body, so they follow the head too (wolf tails in combat idle). Their missing climb
sheets are the back layer, which is correctly empty when the character faces away. Held weapons follow the whole body:
bows, which only have shoot and hurt art, get a walk cycle that carries the bow as in the first shoot frame and bobs
with the steps. Sleeves and other parts animated independently of the head still need drawing.

## Project layout

```
index.html    homepage (home.css)                    app/        browser studio (vanilla ES modules), served at /app/
heroloom/     Python studio (python -m heroloom)     tests/      Python parity + web tests
content/      drop-in data (29 kinds) + LLM tasks
assets/       LPC sprites, palettes (third-party)    workflows/  ComfyUI API workflows + .meta.json
scripts/      build, validate, scaffold, tests       schema/     JSON Schemas (character export, content, workflow meta)
brand/        logo, icons, banner, generator         prompts/    agent recipes
serve.mjs     static server + LM Studio/ComfyUI proxy + live content compile
generated/    sprite sheets derived by scripts/derive_sprites.py (fallback for assets/)
```

## Credits

- **Heroloom**: code, content, workflows, docs and brand by **[Mosberg](https://github.com/Mosberg)**.
- **Sprite art** in `assets/`: the [Liberated Pixel Cup](https://lpc.opengameart.org/) and
  [Universal LPC Spritesheet Character Generator](https://github.com/LiberatedPixelCup/Universal-LPC-Spritesheet-Character-Generator)
  contributors, under CC-BY-SA / GPL / OGA-BY / CC-BY / CC0. Each item lists its authors and license, and the
  **Credits** tab produces the attribution list for any character you make.
- **AI models** used by the workflows belong to their authors and are downloaded separately. See
  [workflows/README.md](workflows/README.md#models-used-here).
- The banner art was rendered with Heroloom's own `z_image_turbo_hires` workflow. The homepage screenshots in
  `brand/screens/` are captures of the studio.
- The story, comic, consistency and LoRA features come from Mosberg's Manga Studio. The lettering fonts in
  `app/fonts/` (Comic Neue, Bangers, Patrick Hand, Permanent Marker, Special Elite) keep their authors and their
  SIL OFL / Apache 2.0 licenses; see [app/fonts/README.md](app/fonts/README.md).

## License

[MIT](LICENSE) © 2026 [Mosberg](https://github.com/Mosberg). This covers Heroloom's own files. `assets/` keeps its
original licenses; see [LICENSE](LICENSE) for the details.
