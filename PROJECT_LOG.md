# Project log: where Heroloom stands

Status on **2026-12-11**, at commit `e5e8a8c` plus this log. The released history is in [CHANGELOG.md](CHANGELOG.md).
This file explains how to pick up the work again.

## Where it runs

- **Live site:** https://mosberg.github.io/Heroloom/ (GitHub Pages, deployed by Actions on every push to `main`).
  The site is the static app. LM Studio, ComfyUI and Voicebox only work when you run it locally with `npm start`
  (http://127.0.0.1:5173), because the local server proxies them.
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
| Sprite → description / SD prompts / card / JSON / credits | Done. 657 LPC assets; all content is drop-in files under `content/` |
| Derived sprites (`npm run sprites`) | 120 extra animation sheets in `generated/`: head accessories, tails, wings, held weapons (bow walk uses the carry pose) |
| LM Studio tasks | 8 tasks: design from concept (catalog-constrained, feature recall checked), describe, SD prompt, persona, voice lines, outfit variants, gear lore, custom |
| ComfyUI image | 22 workflows: Z-Image Turbo (9), Animagine / SDXL (10, incl. ControlNet, IPAdapter, outpaint), Qwen-Image 2.1 (3) |
| ComfyUI video | 10 workflows: LTX-2.5 with sound (4), Wan 2.2 5B and A14B (6) |
| ComfyUI audio | 7 workflows: ACE-Step 1.5 (3), YuE 2 ballad, Stable Audio 3 theme and ambience, Stable Audio Open foley |
| Utilities | upscale ×2, background removal |
| Speech | Voicebox in the LM Studio tab: voice picker, "design a voice for this character", 🔊 per voice line, free text; clips go to the gallery |
| Renders gallery | Shows images and plays video and audio. Any render can become the reference image, pose or end frame |
| GitHub | Pushed to `main`; Pages deploy green |

That is **41 workflows** in all, each rendered at least once on the reference PC and checked. Images and video
frames were checked by eye. Audio was checked for length, loudness and its spectrogram. Timings are in
[workflows/README.md](workflows/README.md).

## How to check everything still works

```
npm start                          # serve on :5173 (leave running)
npm run validate                   # content + all 41 workflows vs. live ComfyUI
npm test                           # generator smoke test
npm run test:ui                    # headless Chrome end-to-end
npm run test:ui -- --render --video --audio --design --voice   # also needs ComfyUI, LM Studio, Voicebox
npm run validate:run               # renders every workflow once (long: video takes minutes each)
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

## Known limits

- **LTX first + last frame** reaches the end frame but can cut to it rather than morph. Wan 2.2 14B first + last
  frame morphs smoothly, so prefer it.
- **ACE-Step** instrumentals under ~30 s can come out silent, because it plans an intro. `validate:run` uses 30 s.
- **YuE 2** and **Stable Audio Open** have length caps: YuE's *Duration* is a maximum (songs often end earlier), and
  Stable Audio Open stops at 47 s.
- **Voicebox** refuses browser origins it doesn't know, so it works only through the local proxy, not on the Pages site.
- **Kokoro** voices ignore the voice direction; Qwen voices (designed, custom) follow it.
- **GitHub Pages** deploys sometimes fail with a GitHub-side HTTP 500. Re-run the failed job
  (`gh run rerun <id> --failed`).
- **Line endings:** Git prints LF→CRLF warnings on commit. They are harmless.

## Ideas for next steps

- Not yet built:
  - A Voicebox "speak the whole character" action: description narration, plus all voice lines in one go.
  - Batch rendering of a voice pack (all lines × chosen voice) into a zip.
- Not yet tested: the "Design a voice" button in the browser test. The Voicebox call behind it was tested directly.
- Possible additions:
  - Sound-effect presets per item class (bow, staff, plate armour), using the equipped items instead of the whole description.
  - Tests that check audio objectively (length, loudness) inside `validate:run`, like the manual checks used so far.
