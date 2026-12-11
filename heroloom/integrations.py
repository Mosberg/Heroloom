# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""LM Studio (OpenAI-compatible), ComfyUI and Voicebox clients + the ComfyUI API-workflow builder.

Python port of app/integrations.js, standard library only (urllib). The Python app talks to the services directly
(no browser, so no CORS proxy is needed).
"""
from __future__ import annotations

import copy
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from .jsutil import js_round, js_str


class ServiceError(Exception):
    def __init__(self, msg: str, status: int = 0, data=None):
        super().__init__(msg)
        self.status, self.data = status, data


# ------------------------------------------------------------------ transport
def _req(service: str, cfg: dict, path: str, method: str = "GET", body=None, raw: bool = False, timeout: float = 60,
         headers: dict | None = None, data: bytes | None = None):
    url = cfg["url"].rstrip("/") + path
    h = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        h["content-type"] = "application/json"
    r = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        resp = urllib.request.urlopen(r, timeout=timeout)  # noqa: S310 (local services the user configured)
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            d = json.loads(text) if text else None
        except ValueError:
            d = text
        msg = None
        if isinstance(d, dict):
            err = d.get("error")
            msg = (err.get("message") if isinstance(err, dict) else err) or d.get("detail")
        msg = msg or (d if isinstance(d, str) else e.reason)
        raise ServiceError(f"{service} {e.code}: {msg if isinstance(msg, str) else json.dumps(msg)}", e.code, d) from None
    except urllib.error.URLError as e:
        raise ServiceError(f"{service}: cannot reach {cfg['url']} ({e.reason})") from None
    if raw:
        return resp
    text = resp.read().decode("utf-8", "replace")
    try:
        return json.loads(text) if text else None
    except ValueError:
        return text


# ================================================================== LM Studio
LM_SYSTEM = ("You are an expert character artist and prompt engineer. You receive a structured JSON sheet describing a character built from "
             "layered 2D fantasy sprite parts, plus the art direction. Treat every listed item, colour, species and body trait as ground truth: "
             "never drop, contradict or replace them, and never add clothing, gear or features that are not listed (you may describe texture, "
             "material, wear, fit, lighting and posture). Never sexualize characters, and never describe a child or teen in a mature way.")


def lm_models(cfg: dict) -> list:
    """LM Studio's native REST API (/api/v1, 0.4+) adds capabilities (vision); /api/v0 reports type & load state;
    falls back to the OpenAI route."""
    try:
        d = _req("lmstudio", cfg, "/api/v1/models", timeout=10)
        if isinstance(d, dict) and isinstance(d.get("models"), list):
            return [{"id": m.get("key"), "loaded": len(m.get("loaded_instances") or []) > 0, "type": m.get("type"), "arch": m.get("architecture"),
                     "ctx": m.get("max_context_length"), "vision": bool((m.get("capabilities") or {}).get("vision"))}
                    for m in d["models"] if m.get("type") not in ("embedding", "embeddings")]
    except ServiceError:
        pass
    try:
        d = _req("lmstudio", cfg, "/api/v0/models", timeout=10)
        if isinstance(d, dict) and isinstance(d.get("data"), list):
            return [{"id": m.get("id"), "loaded": m.get("state") == "loaded", "type": m.get("type"), "arch": m.get("arch"), "ctx": m.get("max_context_length")}
                    for m in d["data"] if m.get("type") != "embeddings"]
    except ServiceError:
        pass
    d = _req("lmstudio", cfg, "/v1/models", timeout=10)
    return [{"id": m["id"], "loaded": None} for m in (d or {}).get("data") or [] if not re.search("embed", m["id"], re.I)]


def strip_think(s: str) -> str:
    return re.sub(r"<think>[\s\S]*?(</think>|$)", "", s).strip()


def extract_json(text: str):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", strip_think(text))
    try:
        return json.loads(t)
    except ValueError:
        pass
    m = re.search(r"\{[\s\S]*\}", t)
    if m:
        try:
            return json.loads(m.group(0))
        except ValueError:
            pass
    return None


def lm_chat(cfg: dict, messages: list, schema=None, on_token=None, on_reasoning=None, cancel=None) -> str:
    """Streaming chat completion. on_token(full_text_so_far, delta). Returns the final text. cancel() → True stops."""
    body = {"model": cfg.get("model") or None, "messages": messages, "temperature": float(cfg["temperature"]),
            "max_tokens": int(float(cfg["maxTokens"] or 0)) or -1, "stream": True}
    if body["model"] is None:
        del body["model"]
    if cfg.get("reasoning"):
        body["reasoning_effort"] = cfg["reasoning"]  # reasoning models otherwise spend the whole budget in reasoning_content
    if 0 < float(cfg.get("topP") or 0) < 1:
        body["top_p"] = float(cfg["topP"])
    if float(cfg.get("topK") or 0) > 0:
        body["top_k"] = float(cfg["topK"])
    if schema and cfg.get("structured"):
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": "result", "strict": True, "schema": schema}}
    try:
        resp = _req("lmstudio", cfg, "/v1/chat/completions", "POST", body, raw=True, timeout=600)
    except ServiceError:
        if "response_format" not in body:
            raise
        del body["response_format"]
        resp = _req("lmstudio", cfg, "/v1/chat/completions", "POST", body, raw=True, timeout=600)
    full, reasoning, finish = "", 0, None
    for raw_line in resp:
        if cancel and cancel():
            resp.close()
            raise ServiceError("Stopped.")
        line = raw_line.decode("utf-8", "replace").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            continue
        try:
            j = json.loads(data)
        except ValueError:
            continue
        if j.get("error"):
            e = j["error"]
            raise ServiceError(f"LM Studio: {e.get('message') if isinstance(e, dict) else e}")
        ch = (j.get("choices") or [{}])[0]
        d = ch.get("delta") or {}
        if ch.get("finish_reason"):
            finish = ch["finish_reason"]
        if d.get("reasoning_content"):
            reasoning += len(d["reasoning_content"])
            if on_reasoning:
                on_reasoning(reasoning)
            continue
        if d.get("content"):
            full += d["content"]
            if on_token:
                on_token(full, d["content"])
    if not strip_think(full):
        if reasoning:
            raise ServiceError(f"The model spent all {cfg['maxTokens']} tokens reasoning ({reasoning} chars) and wrote no answer. "
                               "Set Reasoning to “none”/“low” or raise Max tokens.")
        raise ServiceError(f"The model returned an empty answer{f' (finish_reason: {finish})' if finish else ''}.")
    return full


def lm_unload(cfg: dict) -> int:
    """Unload every model LM Studio has loaded (frees VRAM for a ComfyUI render). Returns how many were unloaded."""
    d = _req("lmstudio", cfg, "/api/v1/models", timeout=10)
    ids = [i["id"] for m in (d or {}).get("models") or [] for i in m.get("loaded_instances") or []]
    for id_ in ids:
        _req("lmstudio", cfg, "/api/v1/models/unload", "POST", {"instance_id": id_})
    return len(ids)


# ================================================================== Voicebox (local voice studio, https://voicebox.sh)
VOICE_LANGS = ["en", "da", "de", "es", "fr", "it", "ja", "ko", "nl", "no", "pl", "pt", "ru", "sv", "zh"]


def vb_profiles(cfg: dict) -> list:
    """voice profiles: [{id, name, type: cloned|preset|designed, engine}]"""
    d = _req("voicebox", cfg, "/profiles", timeout=10)
    lst = d if isinstance(d, list) else (d or {}).get("items") or []
    return [{"id": p.get("id"), "name": p.get("name"), "type": p.get("voice_type"), "engine": p.get("default_engine") or p.get("preset_engine") or "",
             "language": p.get("language")} for p in lst]


def vb_design_voice(cfg: dict, name: str, prompt: str):
    """create a "designed" voice (Qwen3-TTS VoiceDesign) from a plain-language description"""
    return _req("voicebox", cfg, "/profiles", "POST", {"name": name[:100], "voice_type": "designed", "design_prompt": prompt[:2000],
                                                       "default_engine": "qwen_voice_design", "language": cfg.get("language") or "en"})


def vb_speak(cfg: dict, text: str, instruct: str = "", seed=None, profile: str | None = None, on_status=None) -> dict:
    """speak text with the chosen profile: generate → poll history → export WAV. Returns {wav, id, duration, engine}."""
    profile = profile or cfg.get("profile")
    if not profile:
        raise ServiceError("Choose a Voicebox voice first")
    body = {"profile_id": profile, "text": str(text).strip(), "language": cfg.get("language") or "en"}
    if instruct:
        body["instruct"] = str(instruct)[:500]  # delivery hint; engines without instruct support ignore it
    if isinstance(seed, int) and seed >= 0:
        body["seed"] = seed
    g = _req("voicebox", cfg, "/generate", "POST", body)
    t0 = time.time()
    while True:
        hst = _req("voicebox", cfg, f"/history/{urllib.parse.quote(str(g['id']))}")
        if on_status:
            on_status(hst.get("status"), time.time() - t0)
        if hst.get("status") == "completed":
            r = _req("voicebox", cfg, f"/history/{urllib.parse.quote(str(g['id']))}/export-audio", raw=True, timeout=120)
            return {"wav": r.read(), "id": g["id"], "duration": hst.get("duration"), "engine": hst.get("engine")}
        if hst.get("error") or re.search(r"fail|error|cancel", str(hst.get("status")), re.I):
            raise ServiceError(f"Voicebox: {hst.get('error') or hst.get('status')}")
        if time.time() - t0 > 600:
            raise ServiceError("Voicebox: no result after 10 minutes")
        time.sleep(0.8)


# ================================================================== ComfyUI
SAMPLER_MAP = {  # A1111 sampler label → [comfy sampler_name, scheduler]
    "Euler a": ["euler_ancestral", "normal"], "Euler": ["euler", "normal"], "DPM++ 2M Karras": ["dpmpp_2m", "karras"],
    "DPM++ 2M SDE Karras": ["dpmpp_2m_sde", "karras"], "DPM++ SDE Karras": ["dpmpp_sde", "karras"], "DDIM": ["ddim", "ddim_uniform"],
    "UniPC": ["uni_pc", "normal"], "LCM": ["lcm", "sgm_uniform"],
}


def _combo_options(spec) -> list:
    """object_info input spec: [["a","b"], {...}]  or  ["COMBO", {options:[...]}]"""
    if not spec:
        return []
    if isinstance(spec[0], list):
        return spec[0]
    if spec[0] == "COMBO" and len(spec) > 1 and (spec[1] or {}).get("options"):
        return spec[1]["options"]
    return []


def comfy_discover(cfg: dict) -> dict:
    info = _req("comfy", cfg, "/object_info", timeout=30) or {}

    def inp(node, name):
        i = (info.get(node) or {}).get("input") or {}
        return _combo_options((i.get("required") or {}).get(name) or (i.get("optional") or {}).get(name))

    try:
        stats = _req("comfy", cfg, "/system_stats", timeout=10)
    except ServiceError:
        stats = None
    return {
        "checkpoints": inp("CheckpointLoaderSimple", "ckpt_name"),
        "unets": inp("UNETLoader", "unet_name") + inp("UnetLoaderGGUF", "unet_name"),
        "latentUpscalers": inp("LatentUpscaleModelLoader", "model_name"),
        "clips": inp("DualCLIPLoader", "clip_name1"),
        "singleClips": inp("CLIPLoader", "clip_name"),
        "singleClipTypes": inp("CLIPLoader", "type"),
        "auraSampling": inp("ModelSamplingAuraFlow", "sampling"),
        "hasAuraFlow": "ModelSamplingAuraFlow" in info,
        "clipTypes": inp("DualCLIPLoader", "type"),
        "weightDtypes": inp("UNETLoader", "weight_dtype"),
        "vaes": inp("VAELoader", "vae_name"),
        "loras": inp("LoraLoader", "lora_name"),
        "samplers": inp("KSampler", "sampler_name"),
        "schedulers": inp("KSampler", "scheduler"),
        "upscaleMethods": inp("LatentUpscaleBy", "upscale_method"),
        "upscalers": inp("UpscaleModelLoader", "model_name"),
        "bgRemoval": inp("LoadBackgroundRemovalModel", "bg_removal_name"),
        "controlnets": inp("ControlNetLoader", "control_net_name"),
        "modelPatches": inp("ModelPatchLoader", "name"),
        "clipVisions": inp("CLIPVisionLoader", "clip_name"),
        "ipadapters": inp("IPAdapterModelLoader", "ipadapter_file"),
        "hasFluxGuidance": "FluxGuidance" in info,
        "hasSD3Latent": "EmptySD3LatentImage" in info,
        "nodeCount": len(info),
        "raw": info,
        "system": (stats or {}).get("system"),
        "devices": (stats or {}).get("devices") or [],
    }


def gpu_share_on(cfg: dict, info: dict | None) -> bool:
    """On cards up to ~10 GB, LM Studio and ComfyUI cannot both stay resident: unload one before using the other."""
    if cfg.get("gpuShare") is True:
        return True
    vram = (((info or {}).get("devices") or [{}])[0] or {}).get("vram_total") or math.inf
    return cfg.get("gpuShare") == "auto" and vram <= 10.5 * 2 ** 30


def comfy_queue(cfg: dict, workflow: dict, client_id: str, preview: str = "auto"):
    body = {"prompt": workflow, "client_id": client_id}
    if preview:
        body["extra_data"] = {"preview_method": preview}
    return _req("comfy", cfg, "/prompt", "POST", body)


def comfy_history(cfg: dict, id_: str):
    return _req("comfy", cfg, f"/history/{urllib.parse.quote(id_)}")


def comfy_interrupt(cfg: dict):
    return _req("comfy", cfg, "/interrupt", "POST", {})


def comfy_queue_state(cfg: dict):
    return _req("comfy", cfg, "/queue")


def comfy_free(cfg: dict):
    return _req("comfy", cfg, "/free", "POST", {"unload_models": True, "free_memory": True})


def comfy_upload(cfg: dict, data: bytes, name: str) -> dict:
    """multipart upload into ComfyUI's input folder"""
    boundary = "----heroloom" + uuid.uuid4().hex
    parts = [
        (f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: image/png\r\n\r\n').encode() + data + b"\r\n",
        f'--{boundary}\r\nContent-Disposition: form-data; name="type"\r\n\r\ninput\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'.encode(),
        f"--{boundary}--\r\n".encode(),
    ]
    return _req("comfy", cfg, "/upload/image", "POST", data=b"".join(parts), headers={"content-type": f"multipart/form-data; boundary={boundary}"})


def comfy_image(cfg: dict, filename: str, subfolder: str = "", type_: str = "output") -> bytes:
    q = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": type_})
    return _req("comfy", cfg, f"/view?{q}", raw=True, timeout=120).read()


def _num(v):
    """JavaScript unary + on a workflow value: numbers stay, numeric strings convert, anything else → NaN"""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return v
    try:
        f = float(str(v).strip()) if str(v).strip() else 0
    except ValueError:
        return math.nan
    return int(f) if f.is_integer() else f


def build_workflow(c: dict, p: dict) -> dict:
    """Build a ComfyUI API-format workflow. p = {positive, negative, seed, steps, cfg, width, height, sampler, scheduler, family, initImage?}"""
    wf: dict = {}
    n = [1]

    def node(class_type, inputs, title=None):
        id_ = str(n[0])
        n[0] += 1
        wf[id_] = {"class_type": class_type, "inputs": inputs, "_meta": {"title": title or class_type}}
        return id_

    flux = p.get("family") == "flux"
    sd3 = p.get("family") == "sd3"
    single = c.get("loader") == "zimage"
    if single:
        u = node("UNETLoader", {"unet_name": c.get("unet"), "weight_dtype": c.get("weightDtype") or "default"}, "Load Diffusion Model")
        cl = node("CLIPLoader", {"clip_name": c.get("clip"), "type": c.get("clipSingleType") or "lumina2", "device": "default"}, "Load CLIP")
        vae = [node("VAELoader", {"vae_name": c.get("vae")}, "Load VAE"), 0]
        ms = {"model": [u, 0], "shift": _num(c.get("shift")) or 3}
        if c.get("auraSampling"):
            ms["sampling"] = c["auraSampling"]
        model = [node("ModelSamplingAuraFlow", ms, "ModelSamplingAuraFlow"), 0]
        clip = [cl, 0]
    elif c.get("loader") == "unet":
        u = node("UNETLoader", {"unet_name": c.get("unet"), "weight_dtype": c.get("weightDtype") or "default"}, "Load Diffusion Model")
        cl = node("DualCLIPLoader", {"clip_name1": c.get("clip1"), "clip_name2": c.get("clip2"), "type": c.get("clipType") or "flux"}, "Load CLIPs")
        model, clip = [u, 0], [cl, 0]
        vae = [node("VAELoader", {"vae_name": c.get("vae")}, "Load VAE"), 0]
    else:
        ck = node("CheckpointLoaderSimple", {"ckpt_name": c.get("ckpt")}, "Load Checkpoint")
        model, clip, vae = [ck, 0], [ck, 1], [ck, 2]
        if c.get("vae"):
            vae = [node("VAELoader", {"vae_name": c["vae"]}, "Load VAE"), 0]
    for l in c.get("loras") or []:
        if not l.get("name") or l.get("enabled") is False:
            continue
        id_ = node("LoraLoader", {"model": model, "clip": clip, "lora_name": l["name"], "strength_model": _num(l.get("model")),
                                  "strength_clip": _num(l.get("clip"))}, f"LoRA {l['name']}")
        model, clip = [id_, 0], [id_, 1]
    if _num(c.get("clipSkip")) > 1 and c.get("loader") == "checkpoint":
        clip = [node("CLIPSetLastLayer", {"clip": clip, "stop_at_clip_layer": -js_round(_num(c["clipSkip"]))}, "CLIP Skip"), 0]
    pos = [node("CLIPTextEncode", {"text": p.get("positive"), "clip": clip}, "Positive"), 0]
    # Z-Image Turbo is CFG-distilled: negative = zeroed-out positive (as in the reference workflow)
    neg = ([node("ConditioningZeroOut", {"conditioning": pos}, "Conditioning Zero Out"), 0] if single
           else [node("CLIPTextEncode", {"text": "" if flux else p.get("negative"), "clip": clip}, "Negative"), 0])
    cfg_scale = _num(p.get("cfg"))
    if flux:
        pos = [node("FluxGuidance", {"conditioning": pos, "guidance": _num(p.get("cfg"))}, "Flux Guidance"), 0]
        cfg_scale = 1
    denoise = 1
    if c.get("mode") == "img2img" and p.get("initImage"):
        li = node("LoadImage", {"image": p["initImage"]}, "Init image (sprite)")
        sc = node("ImageScale", {"image": [li, 0], "upscale_method": "nearest-exact", "width": _num(p.get("width")), "height": _num(p.get("height")), "crop": "center"}, "Scale init")
        latent = [node("VAEEncode", {"pixels": [sc, 0], "vae": vae}, "Encode init"), 0]
        if _num(c.get("batch")) > 1:
            latent = [node("RepeatLatentBatch", {"samples": latent, "amount": _num(c["batch"])}, "Batch"), 0]
        denoise = _num(c.get("denoise"))
    else:
        latent = [node("EmptySD3LatentImage" if flux or sd3 or single else "EmptyLatentImage",
                       {"width": _num(p.get("width")), "height": _num(p.get("height")), "batch_size": _num(c.get("batch")) or 1}, "Empty Latent"), 0]
    samples = [node("KSampler", {"model": model, "positive": pos, "negative": neg, "latent_image": latent, "seed": _num(p.get("seed")), "steps": _num(p.get("steps")),
                                 "cfg": cfg_scale, "sampler_name": p.get("sampler"), "scheduler": p.get("scheduler"), "denoise": denoise}, "KSampler"), 0]
    if c.get("hires"):
        up = node("LatentUpscaleBy", {"samples": samples, "upscale_method": "nearest-exact", "scale_by": _num(c.get("hiresScale"))}, "Hires upscale")
        samples = [node("KSampler", {"model": model, "positive": pos, "negative": neg, "latent_image": [up, 0], "seed": _num(p.get("seed")),
                                     "steps": max(8, js_round(_num(p.get("steps")) / 2)), "cfg": cfg_scale, "sampler_name": p.get("sampler"),
                                     "scheduler": p.get("scheduler"), "denoise": _num(c.get("hiresDenoise"))}, "Hires KSampler"), 0]
    img = [node("VAEDecode", {"samples": samples, "vae": vae}, "VAE Decode"), 0]
    # Manga Studio's face-detail pass: every detected face re-drawn in a 768 px crop (Impact Pack + Subpack, face_yolov8m.pt)
    if c.get("faceDetail"):
        det = node("UltralyticsDetectorProvider", {"model_name": "bbox/face_yolov8m.pt"}, "Face detector")
        img = [node("FaceDetailer", {
            "image": img, "model": model, "clip": clip, "vae": vae, "guide_size": 768, "guide_size_for": True, "max_size": 1024, "seed": _num(p.get("seed")),
            "steps": max(8, js_round(_num(p.get("steps")) * 0.7)), "cfg": cfg_scale, "sampler_name": p.get("sampler"), "scheduler": p.get("scheduler"),
            "positive": pos, "negative": neg, "denoise": _num(c.get("faceDenoise")) or 0.4, "feather": 5, "noise_mask": True, "force_inpaint": True,
            "bbox_threshold": 0.5, "bbox_dilation": 10, "bbox_crop_factor": 3, "sam_detection_hint": "center-1", "sam_dilation": 0, "sam_threshold": 0.93,
            "sam_bbox_expansion": 0, "sam_mask_hint_threshold": 0.7, "sam_mask_hint_use_negative": "False", "drop_size": 24, "bbox_detector": [det, 0],
            "wildcard": "", "cycle": 1,
        }, "Face detail"), 0]
    # true greyscale (luma) from core nodes, for black & white manga styles
    if c.get("greyscale"):
        ch = {}
        for k in ("red", "green", "blue"):
            m = node("ImageToMask", {"image": img, "channel": k}, f"{k} channel")
            ch[k] = [node("MaskToImage", {"mask": [m, 0]}, f"{k} channel"), 0]
        rg = node("ImageBlend", {"image1": ch["red"], "image2": ch["green"], "blend_factor": 0.6625, "blend_mode": "normal"}, "R·0.299 + G·0.587")
        img = [node("ImageBlend", {"image1": [rg, 0], "image2": ch["blue"], "blend_factor": 0.114, "blend_mode": "normal"}, "+ B·0.114 → greyscale"), 0]
    if c.get("save"):
        node("SaveImage", {"images": img, "filename_prefix": c.get("prefix") or "Heroloom"}, "Save Image")
    else:
        node("PreviewImage", {"images": img}, "Preview Image")
    return wf


PLACEHOLDERS = ["POSITIVE", "NEGATIVE", "SEED", "STEPS", "CFG", "WIDTH", "HEIGHT", "SAMPLER", "SCHEDULER", "DENOISE", "CHECKPOINT", "BATCH", "PREFIX",
                "INIT_IMAGE", "POSE_IMAGE", "REF_IMAGE", "END_IMAGE", "DESCRIPTION"]
IMAGE_SLOTS = {  # reference-image placeholders a workflow can ask for (besides %INIT_IMAGE%, which is always the sprite preview)
    "POSE_IMAGE": {"label": "Pose reference", "hint": "Any image of a person in the pose you want (photo, drawing, mannequin). A pose skeleton is extracted from it."},
    "REF_IMAGE": {"label": "Character / face reference", "hint": "An earlier render of this character or any portrait: its face and look are carried over."},
    "END_IMAGE": {"label": "End frame", "hint": "The last frame of a video (first + last frame workflows): e.g. the same character in another pose."},
}
ALIASES = {"PROMPT": "POSITIVE", "POSITIVE_PROMPT": "POSITIVE", "POS": "POSITIVE", "TEXT": "POSITIVE", "NEGATIVE_PROMPT": "NEGATIVE", "NEG": "NEGATIVE",
           "SAMPLER_NAME": "SAMPLER", "FILENAME_PREFIX": "PREFIX", "IMAGE": "INIT_IMAGE", "POSE": "POSE_IMAGE", "CONTROL_IMAGE": "POSE_IMAGE",
           "FACE_IMAGE": "REF_IMAGE", "REFERENCE_IMAGE": "REF_IMAGE", "START_IMAGE": "REF_IMAGE", "LAST_IMAGE": "END_IMAGE", "END_FRAME": "END_IMAGE",
           "CKPT": "CHECKPOINT", "BATCH_SIZE": "BATCH", "GUIDANCE": "CFG", "NOISE_SEED": "SEED"}
_NUMERIC = {"SEED", "STEPS", "CFG", "WIDTH", "HEIGHT", "DENOISE", "BATCH"}


def fill_workflow(src, values: dict, override_sampling: bool = False) -> dict:
    """Fill a user-supplied API-format workflow. Supports %PLACEHOLDER% strings anywhere; when the workflow has none,
    falls back to patching the usual nodes (KSampler*, the CLIPTextEncode nodes wired to its positive/negative inputs,
    Empty*LatentImage, SaveImage, CheckpointLoaderSimple)."""
    from .build import js_object
    wf = json.loads(src, object_pairs_hook=js_object) if isinstance(src, str) else copy.deepcopy(src)
    if isinstance(wf, dict) and wf.get("nodes") and wf.get("links"):
        raise ValueError("This is a UI-format workflow. In ComfyUI use Workflow → Export (API) and paste that instead.")

    def canon(name):
        u = name.upper()
        return ALIASES.get(u, u)

    used: list = []
    handled: set = set()

    def use(c):
        if c not in used:
            used.append(c)

    for id_, nd in wf.items():
        def walk(o, top):
            for k in list(o.keys()):
                v = o[k]
                if isinstance(v, str):
                    whole = re.fullmatch(r"%([A-Za-z_]+)%", v)
                    if whole and canon(whole.group(1)) in values:
                        c = canon(whole.group(1))
                        o[k] = _num(values[c]) if c in _NUMERIC else values[c]
                        use(c)
                        if top:
                            handled.add(f"{id_}.{k}")
                    elif re.search(r"%[A-Za-z_]+%", v):
                        def rep(m):
                            c = canon(m.group(1))
                            if c not in values:
                                return m.group(0)
                            use(c)
                            if top:
                                handled.add(f"{id_}.{k}")
                            return js_str(values[c])
                        o[k] = re.sub(r"%([A-Za-z_]+)%", rep, v)
                elif isinstance(v, dict):
                    walk(v, False)
        if isinstance(nd, dict) and isinstance(nd.get("inputs"), dict):
            walk(nd["inputs"], True)

    patched = [0]

    def set_(id_, key, val):
        if val is None or val == "" or (isinstance(val, float) and math.isnan(val)):
            return
        if f"{id_}.{key}" in handled:
            return
        ins = (wf.get(id_) or {}).get("inputs")
        if isinstance(ins, dict) and key in ins and not isinstance(ins[key], list):
            ins[key] = val
            patched[0] += 1

    def text_node(ref):
        cur = ref
        for _ in range(6):
            if not isinstance(cur, list):
                break
            x = wf.get(cur[0])
            if not x:
                return None
            ins = x.get("inputs") or {}
            if "text" in ins and not isinstance(ins["text"], list):
                return cur[0]
            cur = ins.get("conditioning") or ins.get("conditioning_1") or ins.get("positive")
        return None

    for id_, nd in wf.items():
        t = nd.get("class_type") or ""
        if t.startswith("KSampler") or t in ("SamplerCustom", "RandomNoise"):
            if "SEED" not in used:
                set_(id_, "seed", _num(values.get("SEED")))
                set_(id_, "noise_seed", _num(values.get("SEED")))
            if override_sampling:
                set_(id_, "steps", _num(values.get("STEPS")))
                set_(id_, "cfg", _num(values.get("CFG")))
                set_(id_, "sampler_name", values.get("SAMPLER"))
                set_(id_, "scheduler", values.get("SCHEDULER"))
            if "POSITIVE" not in used and nd.get("inputs"):
                pid, nid = text_node(nd["inputs"].get("positive")), text_node(nd["inputs"].get("negative"))
                if pid:
                    set_(pid, "text", values.get("POSITIVE"))
                if nid and nid != pid and "NEGATIVE" not in used:
                    set_(nid, "text", values.get("NEGATIVE"))
        if re.fullmatch(r"Empty.*LatentImage", t) and "WIDTH" not in used:
            set_(id_, "width", _num(values.get("WIDTH")))
            set_(id_, "height", _num(values.get("HEIGHT")))
            set_(id_, "batch_size", _num(values.get("BATCH")))
        if t == "LoadImage" and values.get("INIT_IMAGE") and "INIT_IMAGE" not in used:
            set_(id_, "image", values["INIT_IMAGE"])
    if not used and not patched[0]:
        raise ValueError("No %placeholders% and no recognizable KSampler / CLIPTextEncode nodes found in the workflow.")
    mode = ("placeholders + auto-patch" if patched[0] else "placeholders") if used else "auto-patch"
    return {"workflow": wf, "mode": mode, "patched": len(used) + patched[0], "used": used}


# ------------------------------------------------------------------ per-node overrides
def node_keys(wf: dict, mode: str) -> dict:
    """stable key per node: ids for user workflows, titles for the generated built-in graph (ids shift with LoRAs)"""
    keys, seen = {}, {}
    for id_, nd in wf.items():
        if mode != "builtin":
            keys[id_] = id_
            continue
        base = (nd.get("_meta") or {}).get("title") or nd.get("class_type")
        seen[base] = seen.get(base, 0) + 1
        keys[id_] = f"{base} #{seen[base]}" if seen[base] > 1 else base
    return keys


def is_link(v) -> bool:
    return isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and isinstance(v[1], int) and not isinstance(v[1], bool)


def apply_overrides(wf: dict, overrides: dict | None, mode: str) -> int:
    """apply {nodeKey: {input: value}} overrides; returns count applied"""
    if not overrides:
        return 0
    keys = node_keys(wf, mode)
    n = 0
    for id_, nd in wf.items():
        o = overrides.get(keys[id_])
        if not o or not nd.get("inputs"):
            continue
        for k, v in o.items():
            if not is_link(nd["inputs"].get(k)):
                nd["inputs"][k] = v
                n += 1
    return n


def input_spec(raw: dict, class_type: str, inp: str):
    """input spec from object_info → {kind, options?, min?, max?, step?, multiline?}"""
    d = ((raw or {}).get(class_type) or {}).get("input") or {}
    spec = (d.get("required") or {}).get(inp) or (d.get("optional") or {}).get(inp)
    if not spec:
        return None
    t, o = spec[0], (spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {})
    if isinstance(t, list):
        return {"kind": "combo", "options": t}
    if t == "COMBO":
        return {"kind": "combo", "options": o.get("options") or []}
    if t in ("INT", "FLOAT"):
        step = o.get("step") if o.get("step") is not None else (1 if t == "INT" else o.get("round") or 0.01)
        return {"kind": "number", "int": t == "INT", "min": o.get("min"), "max": o.get("max"), "step": step}
    if t == "BOOLEAN":
        return {"kind": "bool"}
    if t == "STRING":
        return {"kind": "string", "multiline": bool(o.get("multiline"))}
    return {"kind": "other", "type": t}


VIDEO_EXT = re.compile(r"\.(mp4|webm|mov|mkv)$", re.I)
AUDIO_EXT = re.compile(r"\.(mp3|flac|wav|ogg|opus|m4a)$", re.I)


def media_of(o: dict | None) -> list:
    """images, videos and audio of one ComfyUI node output (SaveImage → images, SaveVideo → images + animated, VHS → gifs)"""
    if not o:
        return []
    out = [{**x, "video": bool(VIDEO_EXT.search(x.get("filename") or "")), "audio": bool(AUDIO_EXT.search(x.get("filename") or ""))} for x in o.get("images") or []]
    out += [{**x, "video": bool(VIDEO_EXT.search(x.get("filename") or "")), "audio": False} for x in (o.get("gifs") or o.get("videos") or o.get("video") or [])]
    out += [{**x, "video": False, "audio": True} for x in o.get("audio") or []]
    return [x for x in out if x.get("filename")]
