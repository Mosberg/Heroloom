# Recipe: add a checkpoint / prompt family

**Goal:** the Prompt tab can target a new model's prompt conventions (quality tags, natural language or tags,
default size, steps and CFG).

1. Scaffold it with `npm run new -- models <id> --label "<Label>"`. Example: `content/models/qwen-image.json`.
2. Fields:
   - `natural`: `true` if the model reads sentences (Flux, Z-Image, Qwen-Image, SD3), `false` for tag models
     (SD 1.5, SDXL, Pony, Illustrious/NoobAI).
   - `quality` / `negQuality`: the model's documented quality tags (e.g. Pony: `score_9, score_8_up…`).
   - `size`: native bucket `[w, h]`. `cfg`, `steps`, `sampler` (A1111 name).
     `comfySampler: [sampler_name, scheduler]` when ComfyUI should use something specific.
3. To make a ComfyUI preset auto-pick the files, add a `content/comfy-presets` entry with `match` regexes such as
   `{ "ckpt": "noob|illustrious" }` and `prompt: { "model": "<id>" }`.
4. Run `npm run validate && npm test`. The smoke test generates prompts for every family.
5. Only `flux`, `sd3` and `zimage` change the **built-in** ComfyUI graph (`buildWorkflow` in `app/integrations.js`
   and `heroloom/integrations.py`). A new family that needs its own graph is a code change in both: follow
   [port-to-python.md](port-to-python.md).
