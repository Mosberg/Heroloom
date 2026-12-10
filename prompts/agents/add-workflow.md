# Recipe: add a ComfyUI workflow

**Goal:** a workflow in `workflows/` that the app can fill with the character's prompt and run, with a ⚙ preset button.

1. Build the graph in ComfyUI and export it with **Workflow → Export (API)**. Only the API format works.
   You can also start from a shipped one: `npm run new -- workflow <id> --from workflows/z_image_turbo_hires.json`.
2. Insert placeholders (see `workflows/README.md`):
   - Positive prompt text: `%POSITIVE%`. Negative prompt: `%NEGATIVE%`. Seed: `%SEED%`.
   - Latent width, height and batch: `%WIDTH%`, `%HEIGHT%`, `%BATCH%`. SaveImage prefix: `%PREFIX%`.
   - img2img: LoadImage `image`: `%INIT_IMAGE%`, KSampler `denoise`: `%DENOISE%`.
   - Reference images: LoadImage `image`: `%POSE_IMAGE%` (pose for ControlNet) or `%REF_IMAGE%` (character or face for
     IPAdapter, a video start frame or an image to edit), and `%END_IMAGE%` (last frame of a video). See
     `sdxl_pose_face_consistent.json` for two at once.
   - Video: end in `CreateVideo` → `SaveVideo` (`filename_prefix`: `%PREFIX%`) and set `"output": "video"` in the meta.
     Title the clip-length node "Duration (seconds)" so `validate:run` can shorten it. See `ltx_2_5_img2video.json`.
   - Music / audio: end in `SaveAudioMP3` (or `SaveAudio`) and set `"output": "audio"`; take the character from
     `%DESCRIPTION%`. Title the length node "Duration (seconds)" as well. See `ace_step_1_5_character_theme.json`,
     `stable_audio_3_ambience.json` (sound) and `yue_2_bard_ballad.json` (lyrics in a *Lyrics* node).
   - Leave steps, CFG and sampler as literal values tuned for the model, unless you want the Prompt tab to control them.
3. Write `<id>.meta.json`: `name`, `description`, `family` (a `content/models` id), `mode`, `tags`,
   `recommended` (width, height, steps, cfg, denoise), `requires` (folder → files), `order`, `author`, and
   `images` (`{ "POSE_IMAGE": { "label", "hint" } }`) for each reference image the user must supply, and
   `output` (`"video"` or `"audio"`).
4. **Fit the hardware:** the reference GPU has 8 GB of VRAM. Use fp8 `weight_dtype` for 6B+ UNETs and int8 or GGUF for
   larger models. Keep ≤ ~1.3 MP per pass, and upscale with a model or tiles rather than a bigger latent.
5. `npm run validate` checks node types, required inputs, installed model files and links against the live ComfyUI.
   `npm run validate:run -- <id>` renders it once, and you must see "rendered N image(s)". Reference images come from
   `scripts/fixtures/` (or pass `--pose` / `--ref`).
6. If it needs new models, download them into ComfyUI's model folders and add their URLs to the table in
   `workflows/README.md`. If it needs a custom node pack, prefer core nodes. Otherwise install the pack through
   ComfyUI-Manager and note it in the README.
