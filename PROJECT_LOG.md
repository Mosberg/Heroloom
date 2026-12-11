# Project log: where Heroloom stands

Status on **2026-12-11**: the Manga Studio integration (`126be9e`), then the homepage, the Python studio and a
docs and brand refresh (the commit after it). The released history is in [CHANGELOG.md](CHANGELOG.md).
This file explains how to pick up the work again.

## Where it runs

- **Live site:** https://mosberg.github.io/Heroloom/ (GitHub Pages, deployed by Actions on every push to `main`).
  The root is the homepage (`index.html`, `home.css`, screenshots in `brand/screens/`); the static app is at `/app/`
  (`app/index.html`). Old share links (`/#s=…`) are forwarded to `/app/`. LM Studio, ComfyUI and Voicebox only work
  when you run it locally with `npm start` (http://127.0.0.1:5173/app/), because the local server proxies them.
- **Python studio:** `python -m heroloom serve` (http://127.0.0.1:5174), local only. It is a full Python port that
  reads the same content and talks to the services directly, so it needs no proxy. Its state is in `~/.heroloom/`.
- **Reference PC:** RTX 3070 8 GB, 32 GB RAM, Ryzen 5 3600, Windows 11. Every workflow default is sized for it.
- **Local services:**

  | Service | Address | Details |
  | --- | --- | --- |
  | LM Studio | `:1234` | default model `qwen3.5-9b-uncensored-hauhaucs-aggressive` (`npm run lm:setup`) |
  | ComfyUI desktop 0.48.1 | `:8188` | models in `%LOCALAPPDATA%\Comfy-Desktop\ComfyUI-Shared\models` |
  | Voicebox 0.7.2, CUDA build | `:17493` | 4 voice profiles |

## What is done

| Area | State |
| --- | --- |
| **Manga Studio integration** (2026-12-11) | Done. Ported from `..\..\AI\manga_studio` (Python app, not a git repo): see "Manga Studio integration" below |
| **Style library + style modifiers** (2026-12-12) | Done. 136 styles in 10 sections, 68 modifier selects (`style-modifiers` kind), a rendered preview per style (`npm run previews`, ~65 s each on the 3070 because ComfyUI swaps the text encoder and the model) and a gallery in both studios. A Perchance NSFW style pack was not converted (content must not sexualize characters) |
| Sprite → description / SD prompts / card / JSON / credits | Done. 657 LPC assets; all content is drop-in files under `content/` |
| Derived sprites (`npm run sprites`) | 120 extra animation sheets in `generated/`: head accessories, tails, wings, held weapons (bow walk uses the carry pose) |
| LM Studio tasks | 15 tasks: design from concept (catalog-constrained, feature recall checked), describe, SD prompt, persona, voice lines, outfit variants, gear lore, custom, plus 5 story tasks and 2 vision tasks from Manga Studio |
| ComfyUI image | 22 workflows: Z-Image Turbo (9), Animagine / SDXL (10, incl. ControlNet, IPAdapter, outpaint), Qwen-Image 2.1 (3) |
| ComfyUI video | 10 workflows: LTX-2.5 with sound (4), Wan 2.2 5B and A14B (6) |
| ComfyUI audio | 7 workflows: ACE-Step 1.5 (3), YuE 2 ballad, Stable Audio 3 theme and ambience, Stable Audio Open foley |
| Utilities | upscale ×2, background removal |
| Speech | Voicebox in the LM Studio tab: voice picker, "design a voice for this character", 🔊 per voice line, free text; clips go to the gallery |
| Renders gallery | Shows images and plays video and audio. Any render can become the reference image, pose or end frame |
| GitHub | Pushed to `main`; Pages deploy green |
| **Homepage** (2026-12-11) | Done. Landing page at the site root with real screenshots; the app moved to `app/` (`<base href="../">`), the manifest starts at `app/`, and the Pages workflow copies `home.css` |
| **Python studio** (2026-12-11) | Done. `heroloom/`: every JS module ported (generator output matches the JS exactly, `tests/parity.py`), the Python build writes the same `data/*.json`, the sprites and comic are drawn with Pillow, and a server-rendered web UI has all tabs plus a CLI. Verified live against LM Studio, ComfyUI and Voicebox (`tests/web_test.py --live`) |

That is **49 workflows** in all (41 + 8 from Manga Studio), each rendered at least once on the reference PC and checked. Images and video
frames were checked by eye. Audio was checked for length, loudness and its spectrogram. Timings are in
[workflows/README.md](workflows/README.md).

## How to check everything still works

```
npm start                          # serve on :5173 (leave running)
npm run validate                   # content + all 49 workflows vs. live ComfyUI
npm test                           # generator smoke test
npm run test:ui                    # headless Chrome end-to-end
npm run test:ui -- --render --video --audio --design --voice   # also needs ComfyUI, LM Studio, Voicebox
npm run test:ui -- --voice --comic # Manga Studio flow: script → panel renders → comic page → voiced page → training set
npm run validate:run               # renders every workflow once (long: video takes minutes each)
npm run test:py                    # Python ⇄ JS parity (757 characters) + Python studio web test
python tests/web_test.py --live    # …with a real LM task, render, comic panel and spoken line
```

All of these passed on 2026-12-11, except `validate:run` on the full set: each new workflow was rendered on its own
when it was added.

## Tools in the repo

- `scripts/gen_workflows.py` (`npm run workflows:gen`): builds the hand-written video, edit, utility and audio
  workflows and their metas. Change workflows here and regenerate, not by hand. Afterwards revert
  `utility_remove_background.json` if its only change is node order.
- `scripts/hf_download.py`: parallel downloader for big model files. Hugging Face throttles single connections to
  ~1 MB/s; this fetches ~750 Mbit/s.
- `scripts/derive_sprites.py`, `scripts/lm-setup.mjs`, `brand/make_brand.py`: see the README.

## Manga Studio integration

What came over from Manga Studio and where it lives:

| Manga Studio feature | In Heroloom |
| --- | --- |
| 14 art styles × B&W / colour (`PRESETS` in `static/app.js`) | `content/styles/manga-comics.json` (28 styles); shots and angles in `content/framings/manga-shots.json` and `content/cameras/manga-angles.json` |
| Script, outline, page text, continuity and voice prompts (`ms/story.py`) | LLM tasks `comic-page`, `story-outline`, `panel-lettering`, `continuity-check`, `character-voice` |
| Likeness check and describe reference (vision, `ms/story.py`) | LLM tasks `likeness-check`, `describe-reference` (new task fields `images`, `speak`, `then`) |
| Panels from the script, page editor, lettering fonts, B&W pages, CBZ export (`static/pages.js`, `ms/export.py`) | `app/story.js` (panel → state), the script view in the AI tab, the 📖 Comic tab (`app/comic.js`), `app/fonts/` |
| VoiceBox chapter voicing with a delivery per bubble type and a narrator (`ms/voicebox.py`, `ms/audio.py`) | 🔊 Voice the page, plus a narrator voice in the Voicebox section (`app/wav.js` joins the clips) |
| Face detail, ⚡ fast mode, ControlNet preprocessors, greyscale (`ms/comfy.py`) | 8 workflows in `scripts/gen_workflows.py`, plus Face detail and True greyscale checkboxes for the built-in graph |
| Character LoRA training set and kohya training (`ms/lora_train.py`) | ComfyUI tab → Character LoRA training set (`trainVariants` in `app/story.js`, dataset zip from `app/zip.js`) and `scripts/lora_train.py` (`npm run lora:train`) |

Not ported: multi-character panels with regional prompts and per-character IPAdapter masks (Heroloom has one
character at a time), Manga Studio's project files and backups, PDF export, MP4 export, and the LM Studio model
manager (Heroloom has `npm run lm:setup`, and now marks vision models with 👁).

Verified on the reference PC (2026-12-11): `npm run validate` (49 workflows), `npm test`, `npm run test:ui`, and
`test:ui --voice --comic`: a 5-panel script, 5 panel renders, a 1600×2263 page, a 21 s voiced page from 6 lines and a
4-image training set. The 8 new workflows rendered via `validate:run`. The built-in graph with Face detail + True
greyscale rendered neutral grey (0 channel spread). `npm run lora:train` trained a 20-step test LoRA from a 10-image
set in 1.8 min. The vision tasks `likeness-check` and `describe-reference` were run against Qwen3.5 9B in LM Studio.

## Known limits

- **LTX first + last frame** reaches the end frame but can cut to it rather than morph. Wan 2.2 14B first + last
  frame morphs smoothly, so prefer it.
- **ACE-Step** instrumentals under ~30 s can come out silent, because it plans an intro. `validate:run` uses 30 s.
- **YuE 2** and **Stable Audio Open** have length caps: YuE's *Duration* is a maximum (songs often end earlier), and
  Stable Audio Open stops at 47 s.
- **Voicebox** refuses browser origins it doesn't know, so it works only through the local proxy (or from the Python
  studio), not on the Pages site.
- **Kokoro** voices ignore the voice direction; Qwen voices (designed, custom) follow it.
- **GitHub Pages** deploys sometimes fail with a GitHub-side HTTP 500. Re-run the failed job
  (`gh run rerun <id> --failed`).
- **Line endings:** Git prints LF→CRLF warnings on commit. They are harmless.

- **Comic tab** bubble placement is automatic (stacked from the top, alternating sides in reading order). There is no
  drag-to-move like Manga Studio's page editor yet.
- **Python studio** keeps renders in memory (lost on restart; download what you keep) and shows ComfyUI progress by
  polling `/history` and `/queue`, so there is no live latent preview or per-step bar as in the browser.
  It has no share links (use ⬇ Save / Import JSON, which both studios read).
- **Two implementations:** logic changes must land in `app/*.js` and `heroloom/*.py`. `npm run test:py` catches drift
  in the generator, tasks and workflow builder, but not in the UI.
- **Comic scripts** come from small local models: Qwen3.5 9B sometimes slips a Chinese word into a panel. Read the
  script before rendering.

## Ideas for next steps

- Not yet built:
  - A Voicebox "speak the whole character" action: description narration, plus all voice lines in one go.
  - Batch rendering of a voice pack (all lines × chosen voice) into a zip.
- Not yet tested: the "Design a voice" button in the browser test. The Voicebox call behind it was tested directly.
- Possible additions:
  - Sound-effect presets per item class (bow, staff, plate armour), using the equipped items instead of the whole description.
  - Tests that check audio objectively (length, loudness) inside `validate:run`, like the manual checks used so far.
