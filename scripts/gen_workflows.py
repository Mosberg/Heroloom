# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
# Generates the hand-built ComfyUI API workflows in workflows/ (LTX-2.5 and Wan 2.2 video, Qwen-Image edits, utilities,
# SDXL outpaint, ACE-Step / Stable Audio / YuE 2 audio) with their .meta.json files.
#   python scripts/gen_workflows.py workflows      (run from the repo root; then npm run build:content && npm run validate)
# utility_remove_background copies its BiRefNet nodes from z_image_turbo_transparent.json; its node order can change
# between runs, so revert that file if the only diff is ordering.

import json, sys, os

OUT = sys.argv[1] if len(sys.argv) > 1 else "workflows"
AUTHOR = "Mosberg (https://github.com/Mosberg)"
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "workflows")  # existing workflows read as inputs


class G:
    def __init__(self):
        self.n, self.i = {}, 0

    def add(self, cls, title=None, **inputs):
        self.i += 1
        k = str(self.i)
        self.n[k] = {"inputs": inputs, "class_type": cls, "_meta": {"title": title or cls}}
        return k

    @staticmethod
    def o(k, slot=0):
        return [k, slot]


def write(name, g, meta):
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(g.n, f, indent=2)
        f.write("\n")
    meta = {"$schema": "../schema/workflow-meta.schema.json", **meta, "author": AUTHOR}
    with open(os.path.join(OUT, name + ".meta.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
        f.write("\n")


# ------------------------------------------------------------------ LTX-2.5 (distilled, two-stage, with audio)
LTX = {
    "unet": "LTX-2.5-Distilled-Q4_K_M.gguf",
    "clip": "gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
    "vae": "ltx-2.5-video-vae-bf16.safetensors",
    "avae": "ltx-2.5-audio-vae-bf16.safetensors",
    "up": "ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
}
LTX_NEG = "blurry, out of focus, low quality, distorted face, deformed hands, extra limbs, flicker, jitter, morphing, watermark, text, subtitles"
MOTION = (" The character stays in frame and moves naturally: breathing, a slight shift of weight, hair and cloth sway"
          " gently, small idle gestures that suit them. Steady camera with a slow push-in, soft ambient sound.")
SIG1 = "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"
SIG2 = "0.85, 0.7250, 0.4219, 0.0"


def ltx(name, kind, meta):
    """kind: t2v | i2v | flf | zimage (Z-Image still -> i2v)"""
    g = G()
    unet = g.add("UnetLoaderGGUF", "LTX-2.5 distilled (GGUF Q4_K_M)", unet_name=LTX["unet"])
    clip = g.add("CLIPLoader", "Gemma 4 12B text encoder (LTX)", clip_name=LTX["clip"], type="ltxv", device="default")
    vae = g.add("VAELoader", "LTX video VAE", vae_name=LTX["vae"])
    avae = g.add("VAELoader", "LTX audio VAE", vae_name=LTX["avae"])
    upm = g.add("LatentUpscaleModelLoader", "LTX latent upscaler ×2", model_name=LTX["up"])
    W = g.add("PrimitiveInt", "Width", value="%WIDTH%")
    H = g.add("PrimitiveInt", "Height", value="%HEIGHT%")
    secs = g.add("PrimitiveInt", "Duration (seconds)", value=4)
    fps = g.add("PrimitiveInt", "Frame rate", value=24)
    hw = g.add("ComfyMathExpression", "Half width (stage 1)", expression="round(a/64)*32", **{"values.a": G.o(W)})
    hh = g.add("ComfyMathExpression", "Half height (stage 1)", expression="round(a/64)*32", **{"values.a": G.o(H)})
    frames = g.add("ComfyMathExpression", "Frames = s × fps + 1", expression="a * b + 1", **{"values.a": G.o(secs), "values.b": G.o(fps)})
    fpsf = g.add("ComfyMathExpression", "fps", expression="a", **{"values.a": G.o(fps)})
    text = "%POSITIVE%" + MOTION
    if kind in ("i2v", "zimage"):
        text = "Use the provided image as the first frame. " + text
    if kind == "flf":
        text = "Use the provided start image as the first frame and the end image as the final frame; move smoothly between them. %POSITIVE% Steady camera, soft ambient sound."
    pos = g.add("CLIPTextEncode", "Positive prompt", text=text, clip=G.o(clip))
    neg = g.add("CLIPTextEncode", "Negative prompt", text=LTX_NEG, clip=G.o(clip))
    cond = g.add("LTXVConditioning", "LTXV conditioning", positive=G.o(pos), negative=G.o(neg), frame_rate=G.o(fpsf, 0))
    P, N = G.o(cond, 0), G.o(cond, 1)
    one = kind == "flf"  # keyframe guides only hold in a single full-size stage (as in ComfyUI's LTX-2.5 FLF template)
    vlat = g.add("EmptyLTXVLatentVideo", "Empty video latent" + ("" if one else " (half size)"),
                 width=G.o(W) if one else G.o(hw, 1), height=G.o(H) if one else G.o(hh, 1), length=G.o(frames, 1), batch_size=1)
    alat = g.add("LTXVEmptyLatentAudio", "Empty audio latent", frames_number=G.o(frames, 1), frame_rate=G.o(fps), batch_size=1, audio_vae=G.o(avae))

    img = None
    if kind == "i2v":
        img = g.add("LoadImage", "Start frame (%REF_IMAGE%)", image="%REF_IMAGE%")
    if kind == "zimage":
        zu = g.add("UNETLoader", "Z-Image Turbo", unet_name="z_image_turbo_bf16.safetensors", weight_dtype="fp8_e4m3fn")
        zc = g.add("CLIPLoader", "Qwen3 4B (Z-Image)", clip_name="qwen_3_4b.safetensors", type="lumina2", device="default")
        zv = g.add("VAELoader", "Z-Image VAE", vae_name="ae.safetensors")
        zm = g.add("ModelSamplingAuraFlow", shift=3, model=G.o(zu))
        zp = g.add("CLIPTextEncode", "Still: positive", text="%POSITIVE%", clip=G.o(zc))
        zn = g.add("ConditioningZeroOut", "Still: negative (zeroed)", conditioning=G.o(zp))
        zl = g.add("EmptySD3LatentImage", "Still: latent", width="%WIDTH%", height="%HEIGHT%", batch_size=1)
        zk = g.add("KSampler", "Still: KSampler", seed="%SEED%", steps=8, cfg=1, sampler_name="res_multistep", scheduler="simple", denoise=1,
                   model=G.o(zm), positive=G.o(zp), negative=G.o(zn), latent_image=G.o(zl))
        img = g.add("VAEDecode", "Still: decode", samples=G.o(zk), vae=G.o(zv))
        g.add("SaveImage", "Save the still", filename_prefix="%PREFIX%_still", images=G.o(img))
    lat1 = G.o(vlat)
    if img:
        rs = g.add("ImageScale", "Fit start frame", image=G.o(img), upscale_method="lanczos", width=G.o(W), height=G.o(H), crop="center")
        pre = g.add("LTXVPreprocess", "LTXV preprocess", image=G.o(rs), img_compression=18)
        lat1 = G.o(g.add("LTXVImgToVideoInplace", "First frame → latent (stage 1)", vae=G.o(vae), image=G.o(pre), latent=lat1, strength=0.7, bypass=False))
    if kind == "flf":
        a = g.add("LoadImage", "Start frame (%REF_IMAGE%)", image="%REF_IMAGE%")
        b = g.add("LoadImage", "End frame (%END_IMAGE%)", image="%END_IMAGE%")
        ra = g.add("ImageScale", "Fit start", image=G.o(a), upscale_method="lanczos", width=G.o(W), height=G.o(H), crop="center")
        rb = g.add("ImageScale", "Fit end", image=G.o(b), upscale_method="lanczos", width=G.o(W), height=G.o(H), crop="center")
        pa = g.add("LTXVPreprocess", "Preprocess start", image=G.o(ra), img_compression=18)
        pb = g.add("LTXVPreprocess", "Preprocess end", image=G.o(rb), img_compression=18)
        g1 = g.add("LTXVAddGuide", "Guide: first frame", positive=P, negative=N, vae=G.o(vae), latent=lat1, image=G.o(pa), frame_idx=0, strength=0.7)
        g2 = g.add("LTXVAddGuide", "Guide: last frame", positive=G.o(g1, 0), negative=G.o(g1, 1), vae=G.o(vae), latent=G.o(g1, 2), image=G.o(pb), frame_idx=-1, strength=0.7)
        P, N, lat1 = G.o(g2, 0), G.o(g2, 1), G.o(g2, 2)

    av1 = g.add("LTXVConcatAVLatent", "Join video + audio", video_latent=lat1, audio_latent=G.o(alat))
    guide1 = g.add("LTXVDualCFGGuider", "Guider (stage 1)", model=G.o(unet), positive=P, negative=N, video_cfg=1, audio_cfg=1)
    s1 = g.add("SamplerCustomAdvanced", "Sampler (8 steps)" if one else "Stage 1 (half size, 8 steps)", noise=G.o(g.add("RandomNoise", "Seed", noise_seed="%SEED%")),
               guider=G.o(guide1), sampler=G.o(g.add("KSamplerSelect", sampler_name="euler_ancestral")),
               sigmas=G.o(g.add("ManualSigmas", "Stage 1 sigmas", sigmas=SIG1)), latent_image=G.o(av1))
    sep1 = g.add("LTXVSeparateAVLatent", "Split stage 1", av_latent=G.o(s1))
    vid1 = G.o(sep1, 0)
    if kind == "flf":
        crop = g.add("LTXVCropGuides", "Drop guide frames", positive=P, negative=N, latent=vid1)
        P, N, vid1 = G.o(crop, 0), G.o(crop, 1), G.o(crop, 2)
    if one:
        vout, aout = vid1, G.o(sep1, 1)
    else:
        up = g.add("LTXVLatentUpsampler", "Latent upscale ×2", samples=vid1, upscale_model=G.o(upm), vae=G.o(vae))
        lat2 = G.o(up)
        if img:
            lat2 = G.o(g.add("LTXVImgToVideoInplace", "First frame → latent (stage 2)", vae=G.o(vae), image=G.o(pre), latent=lat2, strength=1, bypass=False))
        av2 = g.add("LTXVConcatAVLatent", "Join for refine", video_latent=lat2, audio_latent=G.o(sep1, 1))
        guide2 = g.add("LTXVDualCFGGuider", "Guider (stage 2)", model=G.o(unet), positive=P, negative=N, video_cfg=1, audio_cfg=1)
        s2 = g.add("SamplerCustomAdvanced", "Stage 2 (full size, 3 steps)", noise=G.o(g.add("RandomNoise", "Refine seed", noise_seed=42)),
                   guider=G.o(guide2), sampler=G.o(g.add("KSamplerSelect", sampler_name="euler_ancestral")),
                   sigmas=G.o(g.add("ManualSigmas", "Stage 2 sigmas", sigmas=SIG2)), latent_image=G.o(av2))
        sep2 = g.add("LTXVSeparateAVLatent", "Split result", av_latent=G.o(s2))
        vout, aout = G.o(sep2, 0), G.o(sep2, 1)
    frames_img = g.add("VAEDecodeTiled", "Decode video (tiled)", samples=vout, vae=G.o(vae), tile_size=512, overlap=64, temporal_size=64, temporal_overlap=16)
    audio = g.add("LTXVAudioVAEDecode", "Decode audio", samples=aout, audio_vae=G.o(avae))
    video = g.add("CreateVideo", "Create video", images=G.o(frames_img), audio=G.o(audio), fps=G.o(fpsf, 0))
    g.add("SaveVideo", "Save video", video=G.o(video), filename_prefix="%PREFIX%", format="auto", codec="auto")
    req = {"diffusion_models": [LTX["unet"]], "text_encoders": [LTX["clip"]], "vae": [LTX["vae"], LTX["avae"]], **({} if one else {"latent_upscale_models": [LTX["up"]]})}
    if one:  # drop the unused upscaler loader and half-size maths
        for k in [k for k, v in g.n.items() if v["class_type"] == "LatentUpscaleModelLoader" or v["_meta"]["title"].startswith("Half ")]:
            del g.n[k]
    if kind == "zimage":
        req["diffusion_models"].append("z_image_turbo_bf16.safetensors")
        req["text_encoders"].append("qwen_3_4b.safetensors")
        req["vae"].append("ae.safetensors")
    write(name, g, {**meta, "family": "ltx", "output": "video", "requires": req, "overrideSampling": False})


LTX_NOTE = ("LTX-2.5 22B distilled (GGUF Q4_K_M) with synchronized audio, two stages: 8 steps at half size, ×2 latent upscale, 3 refine steps. "
            "On 8 GB VRAM + 32 GB RAM the weights stream from RAM: keep LM Studio unloaded (GPU sharing on) and expect several minutes per clip. "
            "Length and frame rate are the 'Duration' / 'Frame rate' nodes (Node settings).")
ltx("ltx_2_5_txt2video", "t2v", {
    "name": "LTX-2.5 · text → video (+ audio)",
    "description": "The character description becomes a 4-second clip with sound. " + LTX_NOTE,
    "mode": "txt2img", "tags": ["video", "audio", "ltx"], "recommended": {"width": 512, "height": 768}, "order": 400})
ltx("ltx_2_5_img2video", "i2v", {
    "name": "LTX-2.5 · image → video (+ audio)",
    "description": "Animates the start frame (%REF_IMAGE%: a render via 👤, or any upload) following the description. " + LTX_NOTE,
    "mode": "txt2img", "tags": ["video", "audio", "ltx", "image to video"], "recommended": {"width": 512, "height": 768}, "order": 410,
    "images": {"REF_IMAGE": {"label": "Start frame", "hint": "The first frame of the clip: a render (👤 in Renders) or an upload."}}})
ltx("ltx_2_5_first_last_frame", "flf", {
    "name": "LTX-2.5 · first + last frame → video",
    "description": "Moves from a start frame (%REF_IMAGE%) to an end frame (%END_IMAGE%), e.g. two poses of the same character. Use two images of the same character and style: unrelated frames make LTX cut between them. " + LTX_NOTE.replace("two stages: 8 steps at half size, ×2 latent upscale, 3 refine steps", "one guided full-size stage of 8 steps (as ComfyUI's own first + last frame template)"),
    "mode": "txt2img", "tags": ["video", "audio", "ltx", "keyframes"], "recommended": {"width": 512, "height": 768}, "order": 420,
    "images": {"REF_IMAGE": {"label": "Start frame", "hint": "First frame of the clip."}, "END_IMAGE": {"label": "End frame", "hint": "Last frame of the clip."}}})
ltx("z_image_to_ltx_video", "zimage", {
    "name": "Z-Image still → LTX-2.5 video",
    "description": "One click from description to animated character: Z-Image Turbo renders the still (saved too), then LTX-2.5 animates it with sound. " + LTX_NOTE,
    "mode": "txt2img", "tags": ["video", "audio", "ltx", "zimage", "chain"], "recommended": {"width": 512, "height": 768}, "order": 430})


# ------------------------------------------------------------------ Qwen-Image 2.1 edit (instruction img2img)
def qwen_edit(name, instruction, meta, neg="%NEGATIVE%"):
    g = G()
    u = g.add("UNETLoader", "Qwen-Image 2.1 (int8)", unet_name="qwen_image_2.1_int8_convrot.safetensors", weight_dtype="default")
    m = g.add("QwenImage21Cache", "Qwen Image 2.1 Cache", model=G.o(u), device="auto", dtype="default")
    c = g.add("CLIPLoader", "Qwen3-VL 8B", clip_name="qwen3vl_8b_int8_convrot.safetensors", type="qwen_image", device="default")
    v = g.add("VAELoader", "Qwen-Image VAE", vae_name="qwen_image_2.1_vae_bf16.safetensors")
    im = g.add("LoadImage", "Source image (%REF_IMAGE%)", image="%REF_IMAGE%")
    t = g.add("TextEncodeQwenImage21", "Edit instruction", clip=G.o(c), prompt=instruction, negative_prompt=neg, resolution=1024,
              vae=G.o(v), **{"images.image_1": G.o(im)})
    k = g.add("KSampler", "KSampler", seed="%SEED%", steps=25, cfg=1, sampler_name="euler", scheduler="simple", denoise=1,
              model=G.o(m), positive=G.o(t, 0), negative=G.o(t, 1), latent_image=G.o(t, 2))
    d = g.add("VAEDecode", samples=G.o(k), vae=G.o(v))
    g.add("SaveImage", "Save Image", filename_prefix="%PREFIX%", images=G.o(d))
    write(name, g, {**meta, "family": "qwen", "mode": "txt2img",
                    "requires": {"diffusion_models": ["qwen_image_2.1_int8_convrot.safetensors"], "text_encoders": ["qwen3vl_8b_int8_convrot.safetensors"], "vae": ["qwen_image_2.1_vae_bf16.safetensors"]},
                    "overrideSampling": False})


qwen_edit("qwen_image_2_1_edit", "Redraw this character as described, keeping the same person, pose and framing: %POSITIVE%", {
    "name": "Qwen-Image 2.1 · edit image to match the description",
    "description": "Instruction editing of %REF_IMAGE% (a render or an upload): restyles, recolours or re-equips the character to match the current description while keeping identity, pose and framing. Output keeps the source size (~1 MP).",
    "tags": ["qwen", "edit", "img2img"], "recommended": {"steps": 25, "cfg": 1}, "order": 210,
    "images": {"REF_IMAGE": {"label": "Image to edit", "hint": "A render (👤 in Renders) or an upload."}}})
qwen_edit("qwen_image_2_1_turnaround_sheet", "Create a character reference sheet of this exact character: front view, side view and back view standing side by side on a plain light grey background, same outfit, colours and proportions. %POSITIVE%", {
    "name": "Qwen-Image 2.1 · reference image → turnaround sheet",
    "description": "Turns one image of the character (%REF_IMAGE%) into a front / side / back reference sheet with the same outfit and colours.",
    "tags": ["qwen", "edit", "turnaround", "consistency"], "recommended": {"steps": 25, "cfg": 1}, "order": 220,
    "images": {"REF_IMAGE": {"label": "Character image", "hint": "A render (👤 in Renders) or an upload."}}})


# ------------------------------------------------------------------ utilities on an existing image (no generation)
def util_upscale():
    g = G()
    im = g.add("LoadImage", "Image (%REF_IMAGE%)", image="%REF_IMAGE%")
    um = g.add("UpscaleModelLoader", "4x-AnimeSharp", model_name="4x-AnimeSharp.pth")
    up = g.add("ImageUpscaleWithModel", "Upscale ×4 (model)", upscale_model=G.o(um), image=G.o(im))
    sc = g.add("ImageScaleBy", "Down to ×2 (sharper than a plain ×2)", image=G.o(up), upscale_method="lanczos", scale_by=0.5)
    g.add("SaveImage", "Save Image", filename_prefix="%PREFIX%_x2", images=G.o(sc))
    write("utility_upscale_image", g, {
        "name": "Utility · upscale an image ×2 (4x-AnimeSharp)",
        "description": "Upscales %REF_IMAGE% (a render or an upload) with 4x-AnimeSharp and resamples to ×2. No diffusion, a few seconds.",
        "family": "zimage", "mode": "txt2img", "tags": ["utility", "upscale"], "order": 900,
        "images": {"REF_IMAGE": {"label": "Image to upscale", "hint": "A render (👤 in Renders) or an upload."}},
        "requires": {"upscale_models": ["4x-AnimeSharp.pth"]}, "overrideSampling": False})


def util_rmbg(birefnet):
    g = G()
    im = g.add("LoadImage", "Image (%REF_IMAGE%)", image="%REF_IMAGE%")
    n = json.loads(json.dumps(birefnet))  # filled below by caller with the transparent workflow's nodes
    return g, im, n


def from_transparent():
    """reuse the BiRefNet nodes from z_image_turbo_transparent.json so the utility matches what is installed"""
    src = json.load(open(os.path.join(SRC, "z_image_turbo_transparent.json"), encoding="utf-8"))
    dec = next(k for k, v in src.items() if v["class_type"] == "VAEDecode")
    keep = {}
    # every node downstream of the VAE decode, plus the loaders they use
    down, changed = {dec}, True
    while changed:
        changed = False
        for k, v in src.items():
            if k in down:
                continue
            if any(isinstance(x, list) and x and x[0] in down for x in v["inputs"].values()):
                down.add(k); changed = True
    need, changed = set(down) - {dec}, True
    while changed:
        changed = False
        for k in list(need):
            for x in src[k]["inputs"].values():
                if isinstance(x, list) and x and x[0] not in need and x[0] != dec:
                    need.add(x[0]); changed = True
    g = {k: json.loads(json.dumps(src[k])) for k in need}
    g["100"] = {"inputs": {"image": "%REF_IMAGE%"}, "class_type": "LoadImage", "_meta": {"title": "Image (%REF_IMAGE%)"}}
    for v in g.values():
        for kk, x in v["inputs"].items():
            if isinstance(x, list) and x and x[0] == dec:
                v["inputs"][kk] = ["100", 0]
    gg = G(); gg.n = g
    write("utility_remove_background", gg, {
        "name": "Utility · remove background (BiRefNet → RGBA PNG)",
        "description": "Cuts the character out of %REF_IMAGE% (a render or an upload) as a transparent PNG. No diffusion, a few seconds.",
        "family": "zimage", "mode": "txt2img", "tags": ["utility", "transparent", "game asset"], "order": 910,
        "images": {"REF_IMAGE": {"label": "Image to cut out", "hint": "A render (👤 in Renders) or an upload."}},
        "requires": json.load(open(os.path.join(SRC, "z_image_turbo_transparent.meta.json"), encoding="utf-8")).get("requires", {}).get("background_removal") and
                    {"background_removal": json.load(open(os.path.join(SRC, "z_image_turbo_transparent.meta.json"), encoding="utf-8"))["requires"]["background_removal"]} or {},
        "overrideSampling": False})


# ------------------------------------------------------------------ SDXL outpaint (extend the canvas)
def outpaint():
    g = G()
    ck = g.add("CheckpointLoaderSimple", "Animagine XL 4.0", ckpt_name="animagine-xl-4.0-opt.safetensors")
    cs = g.add("CLIPSetLastLayer", "CLIP skip 2", clip=G.o(ck, 1), stop_at_clip_layer=-2)
    im = g.add("LoadImage", "Image to extend (%REF_IMAGE%)", image="%REF_IMAGE%")
    fit = g.add("ImageScaleToTotalPixels", "Fit to ~0.6 MP", image=G.o(im), upscale_method="lanczos", megapixels=0.6, resolution_steps=8)
    pad = g.add("ImagePadForOutpaint", "Pad (left / top / right / bottom)", image=G.o(fit), left=256, top=0, right=256, bottom=0, feathering=48)
    p = g.add("CLIPTextEncode", "Positive", text="%POSITIVE%", clip=G.o(cs))
    n = g.add("CLIPTextEncode", "Negative", text="%NEGATIVE%", clip=G.o(cs))
    ic = g.add("VAEEncodeForInpaint", "Encode with the new area blanked", pixels=G.o(pad, 0), vae=G.o(ck, 2), mask=G.o(pad, 1), grow_mask_by=16)
    k = g.add("KSampler", "KSampler", seed="%SEED%", steps=28, cfg=5, sampler_name="euler_ancestral", scheduler="normal", denoise=1,
              model=G.o(ck), positive=G.o(p), negative=G.o(n), latent_image=G.o(ic))
    d = g.add("VAEDecode", samples=G.o(k), vae=G.o(ck, 2))
    g.add("SaveImage", "Save Image", filename_prefix="%PREFIX%", images=G.o(d))
    write("sdxl_outpaint", g, {
        "name": "Animagine · outpaint (extend the canvas)",
        "description": "Extends %REF_IMAGE% by 256 px left and right (edit the Pad node for other sides) with Animagine: the new area is painted from the prompt and blended into the original, so a tight portrait becomes a wider scene.",
        "family": "illustrious", "mode": "txt2img", "tags": ["outpaint", "edit"], "order": 330,
        "images": {"REF_IMAGE": {"label": "Image to extend", "hint": "A render (👤 in Renders) or an upload."}},
        "requires": {"checkpoints": ["animagine-xl-4.0-opt.safetensors"]},
        "overrideSampling": False})


util_upscale()
from_transparent()
outpaint()
print("ok")


# ------------------------------------------------------------------ Wan 2.2 (GGUF; 5B TI2V and 14B two-expert + LightX2V 4-step)
WAN_NEG = ("色调艳丽，过曝，静态，细节模糊不清，字幕，静止，整体发灰，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，"
           "画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，杂乱的背景，三条腿，背景人很多，倒着走, "
           "static, blurry, low quality, deformed hands, extra fingers, subtitles, watermark")
WAN_MOTION = (" The character moves naturally and stays in frame: breathing, a slight shift of weight, hair and cloth sway gently,"
              " small gestures that suit them. Smooth, steady camera with a slow push-in.")
UMT5, VAE21, VAE22 = "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "wan_2.1_vae.safetensors", "wan2.2_vae.safetensors"


def wan_common(g, fps_default, secs_default):
    W = g.add("PrimitiveInt", "Width", value="%WIDTH%")
    H = g.add("PrimitiveInt", "Height", value="%HEIGHT%")
    secs = g.add("PrimitiveInt", "Duration (seconds)", value=secs_default)
    fps = g.add("PrimitiveInt", "Frame rate", value=fps_default)
    frames = g.add("ComfyMathExpression", "Frames = s × fps + 1", expression="a * b + 1", **{"values.a": G.o(secs), "values.b": G.o(fps)})
    fpsf = g.add("ComfyMathExpression", "fps", expression="a", **{"values.a": G.o(fps)})
    clip = g.add("CLIPLoader", "UMT5-XXL fp8 (Wan)", clip_name=UMT5, type="wan", device="default")
    return W, H, frames, fpsf, clip


def wan_still(g):
    """Z-Image Turbo still (saved), for the chain workflow"""
    zu = g.add("UNETLoader", "Z-Image Turbo", unet_name="z_image_turbo_bf16.safetensors", weight_dtype="fp8_e4m3fn")
    zc = g.add("CLIPLoader", "Qwen3 4B (Z-Image)", clip_name="qwen_3_4b.safetensors", type="lumina2", device="default")
    zv = g.add("VAELoader", "Z-Image VAE", vae_name="ae.safetensors")
    zm = g.add("ModelSamplingAuraFlow", shift=3, model=G.o(zu))
    zp = g.add("CLIPTextEncode", "Still: positive", text="%POSITIVE%", clip=G.o(zc))
    zn = g.add("ConditioningZeroOut", "Still: negative (zeroed)", conditioning=G.o(zp))
    zl = g.add("EmptySD3LatentImage", "Still: latent", width="%WIDTH%", height="%HEIGHT%", batch_size=1)
    zk = g.add("KSampler", "Still: KSampler", seed="%SEED%", steps=8, cfg=1, sampler_name="res_multistep", scheduler="simple", denoise=1,
               model=G.o(zm), positive=G.o(zp), negative=G.o(zn), latent_image=G.o(zl))
    img = g.add("VAEDecode", "Still: decode", samples=G.o(zk), vae=G.o(zv))
    g.add("SaveImage", "Save the still", filename_prefix="%PREFIX%_still", images=G.o(img))
    return img


def wan5b(name, i2v, meta):
    g = G()
    W, H, frames, fpsf, clip = wan_common(g, 24, 3)
    unet = g.add("UnetLoaderGGUF", "Wan 2.2 TI2V 5B (GGUF Q8_0)", unet_name="Wan2.2-TI2V-5B-Q8_0.gguf")
    model = g.add("ModelSamplingSD3", "Shift 8", model=G.o(unet), shift=8)
    vae = g.add("VAELoader", "Wan 2.2 VAE", vae_name=VAE22)
    text = ("The video starts from the provided image. " if i2v else "") + "%POSITIVE%" + WAN_MOTION
    pos = g.add("CLIPTextEncode", "Positive prompt", text=text, clip=G.o(clip))
    neg = g.add("CLIPTextEncode", "Negative prompt", text=WAN_NEG, clip=G.o(clip))
    extra = {}
    if i2v:
        im = g.add("LoadImage", "Start frame (%REF_IMAGE%)", image="%REF_IMAGE%")
        extra["start_image"] = G.o(g.add("ImageScale", "Fit start frame", image=G.o(im), upscale_method="lanczos", width=G.o(W), height=G.o(H), crop="center"))
    lat = g.add("Wan22ImageToVideoLatent", "Video latent", vae=G.o(vae), width=G.o(W), height=G.o(H), length=G.o(frames, 1), batch_size=1, **extra)
    k = g.add("KSampler", "KSampler (20 steps)", seed="%SEED%", steps=20, cfg=5, sampler_name="uni_pc", scheduler="simple", denoise=1,
              model=G.o(model), positive=G.o(pos), negative=G.o(neg), latent_image=G.o(lat))
    dec = g.add("VAEDecodeTiled", "Decode video (tiled)", samples=G.o(k), vae=G.o(vae), tile_size=512, overlap=64, temporal_size=64, temporal_overlap=8)
    v = g.add("CreateVideo", "Create video", images=G.o(dec), fps=G.o(fpsf, 0))
    g.add("SaveVideo", "Save video", video=G.o(v), filename_prefix="%PREFIX%", format="auto", codec="auto")
    write(name, g, {**meta, "family": "wan", "mode": "txt2img", "output": "video", "overrideSampling": False,
                    "requires": {"diffusion_models": ["Wan2.2-TI2V-5B-Q8_0.gguf"], "text_encoders": [UMT5], "vae": [VAE22]}})


def wan14b(name, kind, meta):
    """kind: t2v | i2v | flf | zimage"""
    g = G()
    W, H, frames, fpsf, clip = wan_common(g, 16, 5)
    mt = "T2V" if kind == "t2v" else "I2V"
    lt = "t2v" if kind == "t2v" else "i2v"
    lv = "v1.1" if kind == "t2v" else "v1"
    hi_f, lo_f = f"Wan2.2-{mt}-A14B-HighNoise-Q4_K_M.gguf", f"Wan2.2-{mt}-A14B-LowNoise-Q4_K_M.gguf"
    hl, ll = f"wan2.2_{lt}_lightx2v_4steps_lora_{lv}_high_noise.safetensors", f"wan2.2_{lt}_lightx2v_4steps_lora_{lv}_low_noise.safetensors"
    hi = g.add("UnetLoaderGGUF", f"Wan 2.2 {mt} 14B high noise (GGUF Q4_K_M)", unet_name=hi_f)
    lo = g.add("UnetLoaderGGUF", f"Wan 2.2 {mt} 14B low noise (GGUF Q4_K_M)", unet_name=lo_f)
    hi = g.add("LoraLoaderModelOnly", "LightX2V 4-step (high)", model=G.o(hi), lora_name=hl, strength_model=1)
    lo = g.add("LoraLoaderModelOnly", "LightX2V 4-step (low)", model=G.o(lo), lora_name=ll, strength_model=1)
    hi = g.add("ModelSamplingSD3", "Shift 5 (high)", model=G.o(hi), shift=5)
    lo = g.add("ModelSamplingSD3", "Shift 5 (low)", model=G.o(lo), shift=5)
    vae = g.add("VAELoader", "Wan 2.1 VAE", vae_name=VAE21)
    pre = {"t2v": "", "i2v": "The video starts from the provided image. ", "zimage": "The video starts from the provided image. ",
           "flf": "The video moves smoothly from the first image to the last image. "}[kind]
    pos = g.add("CLIPTextEncode", "Positive prompt", text=pre + "%POSITIVE%" + WAN_MOTION, clip=G.o(clip))
    neg = g.add("CLIPTextEncode", "Negative prompt", text=WAN_NEG, clip=G.o(clip))
    P, N = G.o(pos), G.o(neg)
    fit = lambda im, t: G.o(g.add("ImageScale", t, image=im, upscale_method="lanczos", width=G.o(W), height=G.o(H), crop="center"))
    if kind == "t2v":
        lat = G.o(g.add("EmptyHunyuanLatentVideo", "Video latent", width=G.o(W), height=G.o(H), length=G.o(frames, 1), batch_size=1))
    elif kind == "flf":
        a = g.add("LoadImage", "Start frame (%REF_IMAGE%)", image="%REF_IMAGE%")
        b = g.add("LoadImage", "End frame (%END_IMAGE%)", image="%END_IMAGE%")
        c = g.add("WanFirstLastFrameToVideo", "First + last frame", positive=P, negative=N, vae=G.o(vae), width=G.o(W), height=G.o(H),
                  length=G.o(frames, 1), batch_size=1, start_image=fit(G.o(a), "Fit start"), end_image=fit(G.o(b), "Fit end"))
        P, N, lat = G.o(c, 0), G.o(c, 1), G.o(c, 2)
    else:
        src = G.o(wan_still(g)) if kind == "zimage" else G.o(g.add("LoadImage", "Start frame (%REF_IMAGE%)", image="%REF_IMAGE%"))
        c = g.add("WanImageToVideo", "Image → video", positive=P, negative=N, vae=G.o(vae), width=G.o(W), height=G.o(H),
                  length=G.o(frames, 1), batch_size=1, start_image=fit(src, "Fit start frame"))
        P, N, lat = G.o(c, 0), G.o(c, 1), G.o(c, 2)
    k1 = g.add("KSamplerAdvanced", "High noise: steps 0–2", model=G.o(hi), add_noise="enable", noise_seed="%SEED%", steps=4, cfg=1,
               sampler_name="euler", scheduler="simple", positive=P, negative=N, latent_image=lat, start_at_step=0, end_at_step=2,
               return_with_leftover_noise="enable")
    k2 = g.add("KSamplerAdvanced", "Low noise: steps 2–4", model=G.o(lo), add_noise="disable", noise_seed=0, steps=4, cfg=1,
               sampler_name="euler", scheduler="simple", positive=P, negative=N, latent_image=G.o(k1), start_at_step=2, end_at_step=4,
               return_with_leftover_noise="disable")
    dec = g.add("VAEDecodeTiled", "Decode video (tiled)", samples=G.o(k2), vae=G.o(vae), tile_size=512, overlap=64, temporal_size=64, temporal_overlap=8)
    v = g.add("CreateVideo", "Create video", images=G.o(dec), fps=G.o(fpsf, 0))
    g.add("SaveVideo", "Save video", video=G.o(v), filename_prefix="%PREFIX%", format="auto", codec="auto")
    req = {"diffusion_models": [hi_f, lo_f], "loras": [hl, ll], "text_encoders": [UMT5], "vae": [VAE21]}
    if kind == "zimage":
        req["diffusion_models"].append("z_image_turbo_bf16.safetensors"); req["text_encoders"].append("qwen_3_4b.safetensors"); req["vae"].append("ae.safetensors")
    write(name, g, {**meta, "family": "wan", "mode": "txt2img", "output": "video", "overrideSampling": False, "requires": req})


W5 = ("Wan 2.2 TI2V 5B (GGUF Q8_0), 20 steps, 24 fps, no audio. Fits 8 GB VRAM with the text encoder in RAM. "
      "Length and frame rate are the 'Duration' / 'Frame rate' nodes (Node settings).")
W14 = ("Wan 2.2 A14B (two GGUF Q4_K_M experts) with the LightX2V 4-step LoRAs: 2 high-noise + 2 low-noise steps at CFG 1, 16 fps, "
       "no audio. The strongest motion and prompt following here, at 480p-class sizes on 8 GB (experts swap through RAM: keep LM Studio "
       "unloaded). Length and frame rate are the 'Duration' / 'Frame rate' nodes.")
REF = {"REF_IMAGE": {"label": "Start frame", "hint": "The first frame of the clip: a render (👤 in Renders) or an upload."}}
wan5b("wan_2_2_5b_txt2video", False, {"name": "Wan 2.2 5B · text → video", "description": "Fast, light text-to-video. " + W5,
      "tags": ["video", "wan"], "recommended": {"width": 704, "height": 1280}, "order": 450})
wan5b("wan_2_2_5b_img2video", True, {"name": "Wan 2.2 5B · image → video", "description": "Animates the start frame (%REF_IMAGE%). " + W5,
      "tags": ["video", "wan", "image to video"], "recommended": {"width": 704, "height": 1280}, "order": 455, "images": REF})
wan14b("wan_2_2_14b_txt2video", "t2v", {"name": "Wan 2.2 14B · text → video (4-step)", "description": "High-quality text-to-video. " + W14,
       "tags": ["video", "wan", "lightx2v"], "recommended": {"width": 480, "height": 832}, "order": 460})
wan14b("wan_2_2_14b_img2video", "i2v", {"name": "Wan 2.2 14B · image → video (4-step)", "description": "High-quality animation of the start frame (%REF_IMAGE%). " + W14,
       "tags": ["video", "wan", "lightx2v", "image to video"], "recommended": {"width": 480, "height": 832}, "order": 465, "images": REF})
wan14b("wan_2_2_14b_first_last_frame", "flf", {"name": "Wan 2.2 14B · first + last frame → video (4-step)",
       "description": "Moves from a start frame (%REF_IMAGE%) to an end frame (%END_IMAGE%). " + W14,
       "tags": ["video", "wan", "lightx2v", "keyframes"], "recommended": {"width": 480, "height": 832}, "order": 470,
       "images": {**REF, "END_IMAGE": {"label": "End frame", "hint": "The last frame of the clip (🏁 in Renders, or an upload)."}}})
wan14b("z_image_to_wan_video", "zimage", {"name": "Z-Image still → Wan 2.2 14B video",
       "description": "One click from description to animated character: Z-Image Turbo renders the still (saved too), then Wan 2.2 14B animates it. " + W14,
       "tags": ["video", "wan", "zimage", "chain"], "recommended": {"width": 480, "height": 832}, "order": 475})
print("wan ok")


# ------------------------------------------------------------------ ACE-Step 1.5 music (turbo, 8 steps)
ACE_VAE, ACE_06 = "ace_1.5_vae.safetensors", "qwen_0.6b_ace15.safetensors"


def ace(name, xl, tags, lyrics, bpm, key, secs, meta):
    g = G()
    dit = "acestep_v1.5_xl_turbo_bf16.safetensors" if xl else "acestep_v1.5_turbo.safetensors"
    lm = "qwen_4b_ace15.safetensors" if xl else "qwen_1.7b_ace15.safetensors"
    u = g.add("UNETLoader", f"ACE-Step 1.5 {'XL ' if xl else ''}turbo", unet_name=dit, weight_dtype="default")
    m = g.add("ModelSamplingAuraFlow", shift=3, model=G.o(u))
    c = g.add("DualCLIPLoader", f"Qwen 0.6B + {'4B' if xl else '1.7B'} (ACE-Step)", clip_name1=ACE_06, clip_name2=lm, type="ace", device="default")
    v = g.add("VAELoader", "ACE-Step 1.5 VAE", vae_name=ACE_VAE)
    d = g.add("PrimitiveFloat", "Duration (seconds)", value=secs)
    t = g.add("TextEncodeAceStepAudio1.5", "Music caption + lyrics", clip=G.o(c), tags=tags, lyrics=lyrics, seed="%SEED%", bpm=bpm,
              duration=G.o(d), timesignature="4", language="en", keyscale=key, generate_audio_codes=True,
              cfg_scale=2, temperature=0.85, top_p=0.9, top_k=0, min_p=0)
    n = g.add("ConditioningZeroOut", "Negative (zeroed)", conditioning=G.o(t))
    lat = g.add("EmptyAceStep1.5LatentAudio", "Audio latent", seconds=G.o(d), batch_size=1)
    k = g.add("KSampler", "KSampler (8 steps)", seed="%SEED%", steps=8, cfg=1, sampler_name="euler", scheduler="simple", denoise=1,
              model=G.o(m), positive=G.o(t), negative=G.o(n), latent_image=G.o(lat))
    a = g.add("VAEDecodeAudio", "Decode audio", samples=G.o(k), vae=G.o(v))
    g.add("SaveAudioMP3", "Save MP3", audio=G.o(a), filename_prefix="%PREFIX%", quality="V0")
    write(name, g, {**meta, "mode": "txt2img", "output": "audio", "overrideSampling": False,
                    "requires": {"diffusion_models": [dit], "text_encoders": [ACE_06, lm], "vae": [ACE_VAE]}})


THEME = ("Instrumental fantasy video game character theme, cinematic orchestral score with folk instruments, a memorable leitmotif "
         "that fits the character, rich dynamics, clean mix, no vocals. The character: %DESCRIPTION%")
BALLAD = ("Medieval fantasy bard ballad, warm male tenor vocals, lute, fiddle, frame drum and soft strings, storytelling folk "
          "melody, tavern atmosphere, clear lyrics.")
ACE_NOTE = ("ACE-Step 1.5 turbo, 8 steps. Its language model plans the song first (generate_audio_codes), so it follows the caption "
            "closely. Length is the 'Duration (seconds)' node; BPM, key, language and the caption are inputs of the encoder node.")
ace("ace_step_1_5_character_theme", False, THEME, "[Instrumental]", 110, "D minor", 60, {
    "name": "ACE-Step 1.5 · character theme (instrumental)",
    "description": "A 60-second instrumental theme written for the current character (from the description), in ~12 s. " + ACE_NOTE,
    "tags": ["music", "audio", "ace-step"], "order": 600})
ace("ace_step_1_5_xl_character_theme", True, THEME, "[Instrumental]", 110, "D minor", 60, {
    "name": "ACE-Step 1.5 XL · character theme (instrumental, best quality)",
    "description": "The character theme on the XL model with the 4B planner: richer arrangement and structure, ~2.5 min for 60 s on 8 GB (turbo: ~12 s). "
                   + ACE_NOTE.replace("turbo,", "XL turbo,"),
    "tags": ["music", "audio", "ace-step", "xl"], "order": 610})
ace("ace_step_1_5_bard_ballad", False, BALLAD, "[Verse 1]\n%DESCRIPTION%\n\n[Chorus]\nSing of the hero, sing of the road,\nSing of the burden, sing of the load.\n\n[Outro]\nSing of the hero.",
    92, "G major", 55, {
    "name": "ACE-Step 1.5 · bard's ballad (song with vocals)",
    "description": "A tavern bard sings the character: the verse is the description, followed by a short chorus. Edit the lyrics in Node settings for your own song. " + ACE_NOTE,
    "tags": ["music", "audio", "ace-step", "vocals"], "order": 620})
print("ace ok")


# ------------------------------------------------------------------ Stable Audio (3 medium distilled, Open 1.0)
def stable_audio(name, sa3, prompt, neg, secs, meta):
    g = G()
    ck = "stable_audio_3_medium.safetensors" if sa3 else "stable-audio-open-1.0.safetensors"
    te = "t5gemma_b_b_ul2.safetensors" if sa3 else "t5-base.safetensors"
    m = g.add("CheckpointLoaderSimple", "Stable Audio 3 medium" if sa3 else "Stable Audio Open 1.0", ckpt_name=ck)
    c = g.add("CLIPLoader", "T5Gemma (Stable Audio 3)" if sa3 else "T5-base (Stable Audio Open)", clip_name=te, type="stable_audio", device="default")
    p = g.add("CLIPTextEncode", "Sound prompt", text=prompt, clip=G.o(c))
    n = g.add("CLIPTextEncode", "Negative", text=neg, clip=G.o(c))
    d = g.add("PrimitiveFloat", "Duration (seconds)", value=secs)
    lat = g.add("EmptyLatentAudio", "Audio latent", seconds=G.o(d), batch_size=1)
    if sa3:
        k = g.add("KSampler", "KSampler (8 steps, distilled)", seed="%SEED%", steps=8, cfg=1, sampler_name="lcm", scheduler="simple", denoise=1,
                  model=G.o(m), positive=G.o(p), negative=G.o(n), latent_image=G.o(lat))
    else:
        k = g.add("KSampler", "KSampler (50 steps)", seed="%SEED%", steps=50, cfg=5, sampler_name="dpmpp_3m_sde_gpu", scheduler="exponential", denoise=1,
                  model=G.o(m), positive=G.o(p), negative=G.o(n), latent_image=G.o(lat))
    a = g.add("VAEDecodeAudio", "Decode audio", samples=G.o(k), vae=G.o(m, 2))
    g.add("SaveAudioMP3", "Save MP3", audio=G.o(a), filename_prefix="%PREFIX%", quality="V0")
    write(name, g, {**meta, "mode": "txt2img", "output": "audio", "overrideSampling": False,
                    "requires": {"checkpoints": [ck], "text_encoders": [te]}})


SA_NEG = "low quality, distorted, clipping, noise, muffled, vocals"
SA_NOTE = " Length is the 'Duration (seconds)' node; the prompt is the 'Sound prompt' node."
stable_audio("stable_audio_3_character_theme", True,
             "Instrumental fantasy video game character theme, cinematic orchestral score with folk instruments, memorable leitmotif, "
             "rich dynamics, clean mix. The character: %DESCRIPTION%", SA_NEG, 60, {
    "name": "Stable Audio 3 · character theme (instrumental)",
    "description": "A 60-second instrumental theme for the current character from Stability's Stable Audio 3 medium (distilled, 8 steps). "
                   "Steadier and less planned than ACE-Step: good for loops and underscore." + SA_NOTE,
    "tags": ["music", "audio", "stable-audio"], "order": 630})
stable_audio("stable_audio_3_ambience", True,
             "Ambient soundscape loop for a fantasy game scene where this character lives: environmental sounds, distant life, "
             "soft atmosphere, no music, no voices. The character: %DESCRIPTION%", "music, melody, vocals, speech, low quality, distorted, clipping", 45, {
    "name": "Stable Audio 3 · ambience (soundscape)",
    "description": "A 45-second ambient soundscape for the character's world (wind, crowds, forest, dungeon…), no music. Stable Audio 3 medium, 8 steps." + SA_NOTE,
    "tags": ["ambience", "audio", "stable-audio", "sfx"], "order": 640})
stable_audio("stable_audio_open_sfx", False,
             "Foley sound effects for a fantasy game character: footsteps, clothing and armour rustle, gear and weapon handling, one after another, "
             "dry studio recording. The character: %DESCRIPTION%", "music, melody, vocals, speech, low quality, distorted, reverb", 10, {
    "name": "Stable Audio Open 1.0 · character foley (sound effects)",
    "description": "10 seconds of foley for the character: footsteps, armour and cloth, weapon handling. Stable Audio Open 1.0 (50 steps, max 47 s) "
                   "is trained on sound effects and field recordings, so it suits SFX better than music." + SA_NOTE,
    "tags": ["sfx", "audio", "stable-audio"], "order": 650})
print("stable audio ok")


# ------------------------------------------------------------------ YuE 2 (lyrics → song, ABC score planning)
def yue(name, style, lyrics, secs, meta):
    g = G()
    ck = "yue2_3b_int8_convrot.safetensors"
    m = g.add("CheckpointLoaderSimple", "YuE 2 3B (int8)", ckpt_name=ck)
    d = g.add("PrimitiveFloat", "Duration (seconds)", value=secs)
    s = g.add("PrimitiveStringMultiline", "Style", value=style)
    l = g.add("PrimitiveStringMultiline", "Lyrics", value=lyrics)
    abc = g.add("YuE2GenerateABC", "Compose score (ABC)", clip=G.o(m, 1), style=G.o(s), lyrics=G.o(l), seed="%SEED%", mode="full",
                max_abc_tokens=8192, temperature=0.7, top_p=0.9, top_k=30, repetition_penalty=1.005, penalty_window=100)
    gm = g.add("YuE2GenerateMusic", "Generate music tokens", clip=G.o(m, 1), style=G.o(s), lyrics=G.o(l), abc=G.o(abc), seed="%SEED%",
               mode="full", max_duration=G.o(d), temperature=1, top_p=0.95, top_k=100, repetition_penalty=1.2)
    n = g.add("ConditioningZeroOut", "Negative (zeroed)", conditioning=G.o(gm))
    lat = g.add("EmptyYuE2LatentAudio", "Audio latent", seconds=G.o(gm, 1), batch_size=1)
    k = g.add("KSampler", "KSampler (32 steps)", seed="%SEED%", steps=32, cfg=1, sampler_name="dpm_2", scheduler="sgm_uniform", denoise=1,
              model=G.o(m), positive=G.o(gm), negative=G.o(n), latent_image=G.o(lat))
    a = g.add("VAEDecodeAudio", "Decode audio", samples=G.o(k), vae=G.o(m, 2))
    g.add("SaveAudioMP3", "Save MP3", audio=G.o(a), filename_prefix="%PREFIX%", quality="V0")
    write(name, g, {**meta, "mode": "txt2img", "output": "audio", "overrideSampling": False, "requires": {"checkpoints": [ck]}})


yue("yue_2_bard_ballad", "medieval folk ballad, warm male tenor vocal, lute, fiddle, frame drum, soft strings, storytelling, tavern",
    "[verse]\n%DESCRIPTION%\n\n[chorus]\nSing of the hero, sing of the road\nSing of the burden, sing of the load\n\n[outro]\nSing of the hero",
    60, {
    "name": "YuE 2 · bard's ballad (song with vocals)",
    "description": "A full song with sung lyrics: YuE 2 first composes a score (ABC notation), then sings the lyrics over it. The verse is the "
                   "character's description; edit 'Style' and 'Lyrics' in Node settings for your own song. Slower than ACE-Step but stronger "
                   "on vocals and song structure. Length is the 'Duration (seconds)' node (a maximum: the song can end earlier).",
    "tags": ["music", "audio", "yue", "vocals"], "order": 660})
print("yue ok")
