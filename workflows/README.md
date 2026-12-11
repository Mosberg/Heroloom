# workflows/

*Part of [Heroloom](https://github.com/Mosberg/heroloom), © 2026 [Mosberg](https://github.com/Mosberg), MIT.*

ComfyUI **API-format** workflows. Every `*.json` here appears in the app under
*ComfyUI → Workflow library*. If it has a `*.meta.json` sidecar, it also gets a ⚙ preset button that loads it with
the right prompt family, size, steps and mode. No rebuild is needed while `serve.mjs` is running: reload the page.

| Workflow | What it does | Family | Measured (RTX 3070 8 GB, 512×768) |
| --- | --- | --- | --- |
| `z_image_turbo_api` | Your original Z-Image Turbo graph (8 steps) | zimage | 25 s incl. first model load |
| `z_image_turbo_transparent` | Z-Image + BiRefNet background removal → **RGBA PNG** | zimage | ~8 s (estimate: the test run reused cached sampling) |
| `z_image_turbo_hires` | Base pass + latent ×1.5 + 6-step refine | zimage | 11 s |
| `z_image_turbo_upscale` | Render + 4x-AnimeSharp → 2× output | zimage | 5 s |
| `z_image_turbo_img2img` | Sprite preview → illustration (`%INIT_IMAGE%`, `%DENOISE%`) | zimage | 9 s |
| `z_image_turbo_pixel_art` | Snap to 8-px grid, quantize to 32 colours, 1:1 + ×8 outputs | zimage | 7 s |
| `z_image_turbo_turnaround` | Wide front / side / back reference sheet | zimage | 12 s |
| `sdxl_animagine_txt2img` | Animagine XL 4.0, Euler a 28 steps, CFG 5, CLIP skip 2 | illustrious | 16 s |
| `sdxl_animagine_hires_upscale` | Animagine + 4x-AnimeSharp ×1.5 + 0.35 refine | illustrious | 14 s |
| `sdxl_dmd2_fast` | Animagine + DMD2 LoRA, LCM 6 steps, CFG 1 | illustrious | 6 s |
| `sdxl_dmd2_transparent` | DMD2 fast + BiRefNet → RGBA PNG | illustrious | 10 s |
| `sdxl_animagine_img2img` | Sprite preview → anime illustration | illustrious | 10 s |
| `qwen_image_2_1_txt2img` | Qwen-Image 2.1 int8, natural language, strong prompt following | qwen | 20 s |
| `z_image_turbo_controlnet_pose` | Z-Image + Fun ControlNet Union (OpenPose from `%POSE_IMAGE%`) | zimage | 40 s incl. patch load |
| `z_image_turbo_controlnet_sprite` | Z-Image guided by canny edges of the sprite preview | zimage | 14 s |
| `sdxl_controlnet_pose` | Animagine + xinsir Union ProMax, OpenPose from `%POSE_IMAGE%` | illustrious | 29 s |
| `sdxl_controlnet_sprite` | Animagine guided by anime lineart of the sprite preview | illustrious | 16 s |
| `sdxl_ipadapter_face` | Animagine + IPAdapter Plus Face: keeps the face from `%REF_IMAGE%` | illustrious | 20 s |
| `sdxl_pose_face_consistent` | **Same character, new pose**: IPAdapter face + ControlNet pose | illustrious | 37 s |
| `sdxl_outpaint` | Extends `%REF_IMAGE%` left and right (edit the Pad node for other sides) | illustrious | 42 s |
| `sdxl_face_detail` | Animagine + **face detail** pass: every face re-drawn at 768 px (Impact Pack FaceDetailer) | illustrious | 18 s |
| `sdxl_likeness_lock` | **Likeness lock**: IPAdapter face from `%REF_IMAGE%` on the render and in the face-detail pass | illustrious | 17 s |
| `sdxl_dmd2_face_detail` | DMD2 fast mode (8 steps, Euler a / sgm_uniform, CFG 1) + face detail | illustrious | 7 s |
| `sdxl_manga_bw` | **B&W manga**: face detail, then true greyscale (luma), for the · B&W art styles | illustrious | ~18 s |
| `sdxl_controlnet_sketch` | **Sketch → illustration**: anime lineart from `%POSE_IMAGE%` via the Union ControlNet | illustrious | 20 s |
| `sdxl_controlnet_depth` | **Depth guide**: Depth Anything V2 map of `%POSE_IMAGE%` keeps the composition | illustrious | 15 s |
| `qwen_image_2_1_edit` | **Edit an image** to match the description, keeping identity, pose and framing | qwen | 46 s |
| `qwen_image_2_1_turnaround_sheet` | One image of the character → front / side / back reference sheet | qwen | 40 s |
| `ltx_2_5_txt2video` | **Text → video with sound** (LTX-2.5 22B distilled, two stages) | ltx | 161 s for 2 s* |
| `ltx_2_5_img2video` | **Image → video**: animates the start frame `%REF_IMAGE%` | ltx | 163 s for 2 s* |
| `ltx_2_5_first_last_frame` | **First + last frame → video**: `%REF_IMAGE%` to `%END_IMAGE%` | ltx | 141 s for 2 s* |
| `z_image_to_ltx_video` | One click: Z-Image still (saved) → animated with LTX-2.5 | ltx | 160 s for 2 s* |
| `wan_2_2_5b_txt2video` | Wan 2.2 TI2V 5B: light text → video, 24 fps | wan | 210 s for 2 s* |
| `wan_2_2_5b_img2video` | Wan 2.2 TI2V 5B: animates `%REF_IMAGE%` | wan | 327 s for 2 s* |
| `wan_2_2_14b_txt2video` | **Wan 2.2 A14B text → video**, LightX2V 4 steps (best motion) | wan | 122 s for 2 s* |
| `wan_2_2_14b_img2video` | **Wan 2.2 A14B image → video**, 4 steps | wan | 112 s for 2 s* |
| `wan_2_2_14b_first_last_frame` | Wan 2.2 A14B first + last frame → video | wan | 123 s for 2 s* |
| `z_image_to_wan_video` | One click: Z-Image still (saved) → Wan 2.2 A14B video | wan | 142 s for 2 s* |
| `ace_step_1_5_character_theme` | **Music**: 60 s instrumental theme for the character (ACE-Step 1.5 turbo) | – | 12 s for 60 s |
| `ace_step_1_5_xl_character_theme` | Character theme on ACE-Step 1.5 XL (4B planner): richer arrangement | – | 144 s for 60 s |
| `ace_step_1_5_bard_ballad` | **Song with vocals**: a bard sings the character's description | – | 16 s for 55 s |
| `yue_2_bard_ballad` | **Song with vocals** on YuE 2: composes a score (ABC), then sings the lyrics | – | 24 s for a 49 s song |
| `stable_audio_3_character_theme` | Instrumental theme on Stable Audio 3 medium (distilled, 8 steps) | – | 8 s for 60 s |
| `stable_audio_3_ambience` | **Ambience**: a soundscape of the character's world, no music | – | 8 s for 45 s |
| `stable_audio_open_sfx` | **Sound effects**: the character's foley (steps, armour, gear) on Stable Audio Open 1.0 | – | 12 s for 10 s |
| `utility_upscale_image` | Upscale `%REF_IMAGE%` ×2 with 4x-AnimeSharp, no diffusion | – | 5 s |
| `utility_remove_background` | Cut `%REF_IMAGE%` out as an RGBA PNG (BiRefNet), no diffusion | – | 27 s incl. load |
| `utility_face_detail` | Re-draw every face in `%REF_IMAGE%` (face detail at denoise 0.35), the rest untouched | – | a few s |
| `utility_greyscale` | `%REF_IMAGE%` → neutral greyscale (B&W manga print), no diffusion | – | < 1 s |

\* Video times are for a 2-second 512×768 clip, including model load (the default clip is 4 s; set *Duration (seconds)*
and *Frame rate* in Node settings). LTX-2.5 needs about 31 GB of weights (transformer GGUF Q4_K_M 15.7 GB + Gemma 4 12B
text encoder 15.4 GB) that ComfyUI streams from RAM on 8 GB VRAM: keep LM Studio unloaded (**Share the GPU** does this)
and close other memory-hungry apps. Videos play in the Renders gallery; 🏁 on a render sets it as `%END_IMAGE%`. First + last frame works best with two
images that share framing and background (e.g. a render and a Qwen edit of it); with different backgrounds LTX tends to
cut to the end frame instead of morphing. Wan 2.2 14B blends between the two frames smoothly, so use
`wan_2_2_14b_first_last_frame` for transitions. Of the Wan workflows the 14B ones (4 steps) are both the best and the
fastest; the 5B ones run 20 full steps and are slower and weaker, but need far less RAM.

Times come from one `npm run validate:run` pass at 512×768 (~0.4 MP), with models already loaded where the previous
workflow used them. At 832×1216 (~1 MP), expect roughly 2–2.5× longer. The first run after a model switch adds load time
(Z-Image ~15 s, Qwen-Image longer).

Check everything against your ComfyUI with `npm run validate` (node types, model files, inputs, links). To render
each one once, use `npm run validate:run`. Its output goes to ComfyUI's temp folder, not your output folder.

## Placeholders

Put these strings anywhere in node inputs. Names are case-insensitive, and a whole-string placeholder in a numeric
input becomes a number.

| Placeholder | Value | Aliases |
| --- | --- | --- |
| `%POSITIVE%` | positive prompt (or the AI prompt when enabled) | `%PROMPT%` `%TEXT%` `%POS%` |
| `%NEGATIVE%` | negative prompt | `%NEG%` `%NEGATIVE_PROMPT%` |
| `%SEED%` | seed (random per image when the Prompt tab seed is -1) | `%NOISE_SEED%` |
| `%WIDTH%` `%HEIGHT%` | Prompt-tab size | |
| `%BATCH%` | batch size | `%BATCH_SIZE%` |
| `%STEPS%` `%CFG%` `%SAMPLER%` `%SCHEDULER%` | Prompt-tab sampling (avoid these to keep the workflow's own tuned values) | `%GUIDANCE%` `%SAMPLER_NAME%` |
| `%DENOISE%` | img2img denoise (ComfyUI tab) | |
| `%INIT_IMAGE%` | uploaded sprite preview (img2img and sprite-guided workflows) | `%IMAGE%` |
| `%POSE_IMAGE%` | pose reference image (ComfyUI → Reference images, or 🕺 on a render) | `%POSE%` `%CONTROL_IMAGE%` |
| `%REF_IMAGE%` | character / face reference, video start frame or image to edit (Reference images, or 👤 on a render) | `%FACE_IMAGE%` `%REFERENCE_IMAGE%` `%START_IMAGE%` |
| `%END_IMAGE%` | last frame for first + last frame video (Reference images, or 🏁 on a render) | `%LAST_IMAGE%` `%END_FRAME%` |
| `%PREFIX%` | output filename prefix | `%FILENAME_PREFIX%` |
| `%CHECKPOINT%` | checkpoint chosen in the ComfyUI tab | `%CKPT%` |
| `%DESCRIPTION%` | the written description | |

Inputs without a placeholder are **auto-patched**: KSampler seed, the CLIPTextEncode nodes wired to its
positive and negative inputs, `Empty*LatentImage` size and batch, and `LoadImage` in img2img mode. Every input of
every node can also be overridden in *ComfyUI → Node settings*. Overrides are stored per workflow.

## The `.meta.json` sidecar

Optional, but it is what turns a file into a one-click preset. Schema: `schema/workflow-meta.schema.json`.

```json
{
  "$schema": "../schema/workflow-meta.schema.json",
  "name": "Z-Image Turbo · transparent PNG",
  "description": "What it does and when to use it (shown in the app).",
  "family": "zimage",
  "mode": "txt2img",
  "tags": ["transparent", "game asset"],
  "recommended": { "width": 832, "height": 1216, "steps": 8, "cfg": 1 },
  "requires": { "diffusion_models": ["z_image_turbo_bf16.safetensors"], "background_removal": ["birefnet.safetensors"] },
  "overrideSampling": false,
  "order": 20,
  "author": "Mosberg (https://github.com/Mosberg)"
}
```

- `family`: an id from `content/models` (`zimage`, `illustrious`, `sdxl`, `pony`, `flux`, `qwen`…). It selects the prompt style (tags or natural language).
- `mode: "img2img"`: the app uploads the sprite preview and fills `%INIT_IMAGE%`.
- `requires`: files per model folder. The app warns when one isn't installed, and `npm run validate` reports it.
- `overrideSampling: true`: Prompt-tab steps, CFG and sampler replace the workflow's own.
- `images`: label and hint per reference-image placeholder, e.g.
  `{ "POSE_IMAGE": { "label": "Pose reference", "hint": "A full-body image in the pose you want" } }`.
  The app shows an upload slot for each (Upload… / Sprite preview / Latest render) and refuses to queue while one is empty.
  Placeholders used in the graph get a slot even without this field.
- `author`: who made the workflow. `npm run new` fills it from `package.json`.

## Adding a workflow

1. Build it in ComfyUI. Enable *Settings → Dev mode*, then use *Workflow → Export (API)*.
2. Save the file here, or scaffold one: `npm run new -- workflow my_workflow --from workflows/z_image_turbo_api.json`.
3. Replace the prompt text with `%POSITIVE%` (and `%NEGATIVE%`), and the seed with `%SEED%`. Do the same for width
   and height, or let auto-patch handle them. Set `SaveImage.filename_prefix` to `%PREFIX%`.
4. For reference images, put `%POSE_IMAGE%` or `%REF_IMAGE%` in a `LoadImage.image` input and describe them under
   `images` in the meta.
5. Add a `.meta.json`, then run `npm run validate`. `npm run validate:run` uploads `scripts/fixtures/pose.png` and
   `reference.png` for these placeholders (override with `--pose <file>` / `--ref <file>`).

## Models used here

The download URLs are the official ones referenced by ComfyUI's bundled templates.

| File | Folder | Source |
| --- | --- | --- |
| `z_image_turbo_bf16.safetensors` | diffusion_models | https://huggingface.co/Comfy-Org/z_image_turbo/resolve/main/split_files/diffusion_models/z_image_turbo_bf16.safetensors |
| `qwen_3_4b.safetensors` | text_encoders | https://huggingface.co/Comfy-Org/z_image_turbo/resolve/main/split_files/text_encoders/qwen_3_4b.safetensors |
| `ae.safetensors` | vae | https://huggingface.co/Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors |
| `animagine-xl-4.0-opt.safetensors` | checkpoints | https://huggingface.co/cagliostrolab/animagine-xl-4.0 |
| `dmd2_sdxl_4step_lora_fp16.safetensors` | loras | https://huggingface.co/tianweiy/DMD2/resolve/main/dmd2_sdxl_4step_lora_fp16.safetensors |
| `4x-AnimeSharp.pth` | upscale_models | https://huggingface.co/Kim2091/AnimeSharp/resolve/main/4x-AnimeSharp.pth |
| `birefnet.safetensors` | background_removal | https://huggingface.co/Comfy-Org/BiRefNet/resolve/main/background_removal/birefnet.safetensors |
| `qwen_image_2.1_int8_convrot.safetensors` | diffusion_models | https://huggingface.co/Comfy-Org/Qwen-Image-2.1/resolve/main/diffusion_models/qwen_image_2.1_int8_convrot.safetensors |
| `qwen3vl_8b_int8_convrot.safetensors` | text_encoders | https://huggingface.co/Comfy-Org/Qwen-Image-2.1/resolve/main/text_encoders/qwen3vl_8b_int8_convrot.safetensors |
| `qwen_image_2.1_vae_bf16.safetensors` | vae | https://huggingface.co/Comfy-Org/Qwen-Image-2.1/resolve/main/vae/qwen_image_2.1_vae_bf16.safetensors |
| `Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2602-8steps.safetensors` | model_patches | https://huggingface.co/alibaba-pai/Z-Image-Turbo-Fun-Controlnet-Union-2.1/resolve/main/Z-Image-Turbo-Fun-Controlnet-Union-2.1-lite-2602-8steps.safetensors |
| `xinsir-controlnet-union-sdxl-promax.safetensors` | controlnet | https://huggingface.co/xinsir/controlnet-union-sdxl-1.0/resolve/main/diffusion_pytorch_model_promax.safetensors (rename) |
| `ip-adapter-plus-face_sdxl_vit-h.safetensors` | ipadapter | https://huggingface.co/h94/IP-Adapter/resolve/main/sdxl_models/ip-adapter-plus-face_sdxl_vit-h.safetensors |
| `CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors` | clip_vision | https://huggingface.co/h94/IP-Adapter/resolve/main/models/image_encoder/model.safetensors (rename) |
| `face_yolov8m.pt` | ultralytics/bbox | https://huggingface.co/Bingsu/adetailer/resolve/main/face_yolov8m.pt |

The background-removal nodes (`LoadBackgroundRemovalModel`, `RemoveBackground`) and the Z-Image ControlNet nodes
(`ModelPatchLoader`, `ZImageFunControlnet`) are core ComfyUI nodes (0.4x+). Everything up to `qwen_image_2_1_txt2img`
needs no custom nodes. The reference-image workflows need two widely used node packs (install them with ComfyUI Manager):

| Pack | Used for | Workflows |
| --- | --- | --- |
| [comfyui_controlnet_aux](https://github.com/Fannovel16/comfyui_controlnet_aux) | `OpenposePreprocessor`, `AnimeLineArtPreprocessor`, `CannyEdgePreprocessor`, `DepthAnythingV2Preprocessor` (downloads `depth_anything_v2_vits.pth` on first use) | all `*controlnet*`, `sdxl_pose_face_consistent` |
| [ComfyUI_IPAdapter_plus](https://github.com/cubiq/ComfyUI_IPAdapter_plus) | `IPAdapterUnifiedLoader`, `IPAdapterAdvanced`, `PrepImageForClipVision` | `sdxl_ipadapter_face`, `sdxl_pose_face_consistent`, `sdxl_likeness_lock` |
| [ComfyUI-Impact-Pack](https://github.com/ltdrdata/ComfyUI-Impact-Pack) + [Impact-Subpack](https://github.com/ltdrdata/ComfyUI-Impact-Subpack) | `FaceDetailer`, `UltralyticsDetectorProvider` (+ `face_yolov8m.pt` above) | `*face_detail*`, `sdxl_likeness_lock`, `sdxl_manga_bw` |

The face-detail, B&W, sketch / depth and likeness-lock graphs come from Mosberg's Manga Studio and are generated by
`scripts/gen_workflows.py` like the other hand-built workflows. `utility_greyscale` uses core nodes only (luma
0.299 R + 0.587 G + 0.114 B from three channel masks and two blends).

The video workflows use [ComfyUI-GGUF](https://github.com/city96/ComfyUI-GGUF) (`UnetLoaderGGUF`) for the LTX-2.5
transformer; everything else in them is core ComfyUI. Their models (ComfyUI's built-in *LTX-2.5* video templates link
the official files):
`LTX-2.5-Distilled-Q4_K_M.gguf` (unet / diffusion_models), `gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors`
(text_encoders), `ltx-2.5-video-vae-bf16.safetensors` and `ltx-2.5-audio-vae-bf16.safetensors` (vae),
`ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors` (latent_upscale_models). The int8 transformer works too
(swap the loader for `UNETLoader`) but is 6 GB larger, leaving little headroom in 32 GB of RAM.

Wan 2.2 (no audio, also through ComfyUI-GGUF). The text encoder, VAEs and LoRAs are Comfy-Org's repackaged files; the
video models are [QuantStack](https://huggingface.co/QuantStack)'s GGUF conversions, which fit 8 GB far better than the
14 GB fp8 experts the stock templates use:

| File | Folder | Download |
| --- | --- | --- |
| `umt5_xxl_fp8_e4m3fn_scaled.safetensors` | text_encoders | https://huggingface.co/Comfy-Org/Wan_2.1_ComfyUI_repackaged/resolve/main/split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors |
| `wan_2.1_vae.safetensors`, `wan2.2_vae.safetensors` | vae | https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/tree/main/split_files/vae |
| `wan2.2_{t2v,i2v}_lightx2v_4steps_lora_*_{high,low}_noise.safetensors` (4 files) | loras | https://huggingface.co/Comfy-Org/Wan_2.2_ComfyUI_Repackaged/tree/main/split_files/loras |
| `Wan2.2-TI2V-5B-Q8_0.gguf` | diffusion_models | https://huggingface.co/QuantStack/Wan2.2-TI2V-5B-GGUF |
| `Wan2.2-I2V-A14B-{HighNoise,LowNoise}-Q4_K_M.gguf` | diffusion_models | https://huggingface.co/QuantStack/Wan2.2-I2V-A14B-GGUF (HighNoise/, LowNoise/) |
| `Wan2.2-T2V-A14B-{HighNoise,LowNoise}-Q4_K_M.gguf` | diffusion_models | https://huggingface.co/QuantStack/Wan2.2-T2V-A14B-GGUF (HighNoise/, LowNoise/) |

ACE-Step 1.5 (music, core ComfyUI nodes), all from
[Comfy-Org/ace_step_1.5_ComfyUI_files](https://huggingface.co/Comfy-Org/ace_step_1.5_ComfyUI_files/tree/main/split_files):
`acestep_v1.5_turbo.safetensors` and `acestep_v1.5_xl_turbo_bf16.safetensors` (diffusion_models),
`qwen_0.6b_ace15.safetensors`, `qwen_1.7b_ace15.safetensors` and `qwen_4b_ace15.safetensors` (text_encoders),
`ace_1.5_vae.safetensors` (vae). The music workflows take the character from `%DESCRIPTION%`; caption, lyrics, BPM,
key and language are inputs of the *Music caption + lyrics* node (Node settings), and length is *Duration (seconds)*.
Keep instrumentals at 30 s or more: ACE-Step plans an intro, so very short clips can come out silent.

Stable Audio and YuE 2 (core ComfyUI nodes; check each model card for its license):

| File | Folder | From |
| --- | --- | --- |
| `stable_audio_3_medium.safetensors` | checkpoints | https://huggingface.co/Comfy-Org/stable-audio-3 (checkpoints/) |
| `t5gemma_b_b_ul2.safetensors` | text_encoders | https://huggingface.co/Comfy-Org/stable-audio-3 (text_encoders/) |
| `stable-audio-open-1.0.safetensors` | checkpoints | https://huggingface.co/Comfy-Org/stable-audio-open-1.0_repackaged |
| `t5-base.safetensors` | text_encoders | https://huggingface.co/ComfyUI-Wiki/t5-base |
| `yue2_3b_int8_convrot.safetensors` | checkpoints | https://huggingface.co/Comfy-Org/YuE2 (checkpoints/) |

Stable Audio takes its prompt in the *Sound prompt* node and the length in *Duration (seconds)*. Stable Audio Open 1.0
stops at 47 s and is best at sound effects and field recordings, Stable Audio 3 medium at music and ambience. YuE 2's
*Style* and *Lyrics* nodes hold the song (`[verse]`, `[chorus]`, `[outro]` sections); its *Duration* is a maximum,
and the song usually ends on its own.

**Speech** is not a ComfyUI workflow: the app talks to [Voicebox](https://voicebox.sh), a local voice studio, from the
LM Studio tab (see the main README).

Hugging Face throttles single downloads (~1 MB/s here); a downloader with parallel connections is many times faster.

The preprocessor (annotator) weights download themselves on first use. `npm run validate` names any missing node or model.
