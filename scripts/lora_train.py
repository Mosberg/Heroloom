# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
# Trains a character LoRA from a Heroloom training set (ComfyUI tab → Character LoRA training set → ⬇ Dataset) with
# kohya-ss/sd-scripts, then installs it into ComfyUI's models/loras/heroloom/. Ported from Manga Studio's
# ms/lora_train.py: SDXL, UNet only, rank 16, AdamW8bit, fp8 base, cached latents and captions, which fits an
# 8 GB card at 1024 px (~1.7 s/step on an RTX 3070, 20–40 min).
#
#   npm run lora:train -- my-hero-lora-dataset.zip --checkpoint animagine-xl-4.0-opt.safetensors
#   python scripts/lora_train.py <dataset.zip | folder> [--checkpoint NAME|PATH] [--trigger WORD] [--steps N]
#          [--rank 16] [--resolution 1024] [--lr 1e-4] [--kohya DIR] [--models DIR] [--dry-run]
#
# One-time setup (Windows, Python 3.10/3.11), anywhere; point --kohya (or KOHYA_DIR) at it, or put it next to Heroloom:
#   git clone https://github.com/kohya-ss/sd-scripts kohya-sd-scripts
#   cd kohya-sd-scripts && py -3.11 -m venv venv
#   venv\Scripts\python -m pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
#   venv\Scripts\python -m pip install -r requirements.txt

import argparse, glob, json, os, re, shutil, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUBDIR = "heroloom"  # trained LoRAs land in <loras>/heroloom/
TQDM = re.compile(r"(\d+)/(\d+) \[([0-9:]+)<([0-9:?]+)")
LOSS = re.compile(r"avr_loss=([0-9.]+)")


def model_bases(extra):
    """ComfyUI model folders: --models, ComfyUI Desktop's extra_model_paths, the usual install places."""
    bases = [extra] if extra else []
    appdata, local, home = os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", ""), Path.home()
    for y in glob.glob(os.path.join(appdata, "Comfy Desktop", "instance-model-paths", "*.yaml")) + glob.glob(os.path.join(appdata, "ComfyUI", "extra_models_config.yaml")):
        try:
            bases += [m.group(1).strip() for m in re.finditer(r"base_path:\s*['\"]?([^'\"\n]+)['\"]?", Path(y).read_text(encoding="utf-8"))]
        except OSError:
            pass
    bases += [os.path.join(local, "Comfy-Desktop", "ComfyUI-Shared", "models"), str(home / "Documents" / "ComfyUI" / "models"),
              str(ROOT.parent / "ComfyUI" / "models"), str(ROOT.parent / "ComfyUI_windows_portable" / "ComfyUI" / "models")]
    seen, out = set(), []
    for b in bases:
        k = os.path.normcase(os.path.abspath(b))
        if k not in seen and os.path.isdir(b):
            seen.add(k); out.append(b)
    return out


def find_checkpoint(name, bases):
    if os.path.isfile(name):
        return name
    for b in bases:
        for sub in ("checkpoints", "Stable-diffusion"):
            p = os.path.join(b, sub, name.replace("/", os.sep))
            if os.path.isfile(p):
                return p
    sys.exit(f"Cannot find the checkpoint '{name}'. Pass a full path or --models <ComfyUI models folder>.")


def loras_dir(bases):
    for b in bases:
        if os.path.isdir(os.path.join(b, "loras")):
            return os.path.join(b, "loras")
    sys.exit("Cannot find ComfyUI's models/loras folder. Pass --models <ComfyUI models folder>.")


def kohya_dir(arg):
    cands = [arg, os.environ.get("KOHYA_DIR", "")]
    for up in (ROOT.parent, ROOT.parent.parent, ROOT.parent.parent.parent):
        cands += [str(up / "kohya-sd-scripts"), str(up / "sd-scripts"), str(up / "AI" / "kohya-sd-scripts")]
    for d in cands:
        if d and os.path.isfile(os.path.join(d, "sdxl_train_network.py")):
            for rel in (("venv", "Scripts", "python.exe"), (".venv", "Scripts", "python.exe"), ("venv", "bin", "python"), (".venv", "bin", "python")):
                if os.path.isfile(os.path.join(d, *rel)):
                    return d, os.path.join(d, *rel)
            sys.exit(f"kohya sd-scripts found in {d}, but it has no venv: create one and install its requirements (see the top of this file).")
    sys.exit("kohya-ss/sd-scripts not found. Install it (see the top of this file) and pass --kohya <folder> or set KOHYA_DIR.")


def free_gpu():
    """training needs the whole card: unload ComfyUI, LM Studio and Voicebox models (best effort)"""
    def post(url, body):
        try:
            urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"content-type": "application/json"}), timeout=30).read()
        except Exception:
            pass
    post("http://127.0.0.1:8188/free", {"unload_models": True, "free_memory": True})
    try:
        d = json.load(urllib.request.urlopen("http://127.0.0.1:1234/api/v1/models", timeout=5))
        for m in d.get("models", []):
            for i in m.get("loaded_instances", []):
                post("http://127.0.0.1:1234/api/v1/models/unload", {"instance_id": i["id"]})
    except Exception:
        pass
    post("http://127.0.0.1:17493/models/unload", {})
    time.sleep(2)


def main():
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to a legacy code page
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Train a character LoRA from a Heroloom training set.")
    ap.add_argument("dataset", help="the .zip from Heroloom, or a folder with img/ (+ train.json)")
    ap.add_argument("--checkpoint", help="SDXL checkpoint file name in ComfyUI's models/checkpoints, or a path (default: from train.json)")
    ap.add_argument("--trigger"); ap.add_argument("--steps", type=int); ap.add_argument("--rank", type=int)
    ap.add_argument("--resolution", type=int); ap.add_argument("--lr", type=float); ap.add_argument("--repeats", type=int, default=10)
    ap.add_argument("--kohya"); ap.add_argument("--models"); ap.add_argument("--dry-run", action="store_true", help="prepare and print the command, don't train")
    a = ap.parse_args()

    src = Path(a.dataset)
    if not src.exists():
        sys.exit(f"{src} not found")
    info = {}
    if src.is_file():
        with zipfile.ZipFile(src) as z:
            info = json.loads(z.read("train.json")) if "train.json" in z.namelist() else {}
    elif (src / "train.json").is_file():
        info = json.loads((src / "train.json").read_text(encoding="utf-8"))
    trigger = re.sub(r"[^a-z0-9_]", "", (a.trigger or info.get("trigger") or "").lower()) or "heroloom_char"
    name = f"hl_{trigger}"
    root = ROOT / "lora" / name
    img = root / "img"
    if img.exists():
        shutil.rmtree(img)
    img.mkdir(parents=True)
    # copy the images + captions (from the zip, or from <folder>/img or <folder>)
    if src.is_file():
        with zipfile.ZipFile(src) as z:
            for n in z.namelist():
                if re.match(r"^img/[^/]+\.(png|jpe?g|webp|txt)$", n, re.I):
                    (img / Path(n).name).write_bytes(z.read(n))
    else:
        base = src / "img" if (src / "img").is_dir() else src
        for f in base.iterdir():
            if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".txt"):
                shutil.copyfile(f, img / f.name)
    images = sorted(f for f in img.iterdir() if f.suffix.lower() != ".txt")
    for f in images:  # every caption starts with the trigger word
        cap = f.with_suffix(".txt")
        t = cap.read_text(encoding="utf-8").strip() if cap.is_file() else ""
        if not t.lower().startswith(trigger):
            cap.write_text(f"{trigger}, {t}" if t else trigger, encoding="utf-8")
    n = len(images)
    if n < 4:
        sys.exit(f"Only {n} training images: use at least 8 (15–30 is best).")

    res = a.resolution or int(info.get("resolution") or 1024)
    rank = a.rank or int(info.get("rank") or 16)
    steps = a.steps or max(600, min(2000, n * 60))
    lr = a.lr or float(info.get("lr") or 1e-4)
    bases = model_bases(a.models)
    ckpt = find_checkpoint(a.checkpoint or info.get("checkpoint") or "animagine-xl-4.0-opt.safetensors", bases)
    loras = loras_dir(bases)
    kdir, py = kohya_dir(a.kohya)
    (root / "dataset.toml").write_text(
        "[general]\nshuffle_caption = false\ncaption_extension = '.txt'\nkeep_tokens = 1\n\n"
        f"[[datasets]]\nresolution = {res}\nbatch_size = 1\nenable_bucket = true\nmin_bucket_reso = 512\nmax_bucket_reso = 1536\nbucket_no_upscale = true\n\n"
        f"  [[datasets.subsets]]\n  image_dir = '{img.as_posix()}'\n  num_repeats = {a.repeats}\n", encoding="utf-8")
    out = root / "out"
    out.mkdir(exist_ok=True)
    args = [py, "-u", os.path.join(kdir, "sdxl_train_network.py"),
            "--pretrained_model_name_or_path", ckpt, "--dataset_config", str(root / "dataset.toml"),
            "--output_dir", str(out), "--output_name", name, "--save_model_as", "safetensors",
            "--network_module", "networks.lora", "--network_dim", str(rank), "--network_alpha", str(max(1, rank // 2)),
            "--network_train_unet_only", "--cache_text_encoder_outputs", "--cache_latents", "--cache_latents_to_disk",
            "--gradient_checkpointing", "--mixed_precision", "bf16", "--save_precision", "fp16", "--fp8_base", "--sdpa",
            "--optimizer_type", "AdamW8bit", "--learning_rate", str(lr), "--lr_scheduler", "cosine",
            "--lr_warmup_steps", str(steps // 20), "--max_train_steps", str(steps), "--max_data_loader_n_workers", "0",
            "--seed", "42", "--no_half_vae", "--save_every_n_steps", str(max(200, steps // 3)), "--save_last_n_steps", str(steps)]
    (root / "command.json").write_text(json.dumps(args, indent=1), encoding="utf-8")
    print(f"{n} images · trigger “{trigger}” · {steps} steps · rank {rank} · {res}px · lr {lr}\ncheckpoint {ckpt}\nwork folder {root}")
    if a.dry_run:
        print("dry run: command written to", root / "command.json"); return

    free_gpu()
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    t0, tail, phase = time.time(), [], "loading model"
    with open(root / "train.log", "w", encoding="utf-8", errors="replace") as log:
        p = subprocess.Popen(args, cwd=kdir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        buf = b""
        try:
            while True:
                ch = p.stdout.read(1)
                if not ch:
                    break
                if ch not in (b"\r", b"\n"):
                    buf += ch; continue
                line, buf = buf.decode("utf-8", "replace").strip(), b""
                if not line:
                    continue
                log.write(line + "\n"); tail = (tail + [line])[-25:]
                low = line.lower()
                if "caching latents" in low: phase = "caching latents"
                elif "text encoder outputs" in low: phase = "caching captions"
                elif low.startswith("steps:") or "running training" in low: phase = "training"
                m = TQDM.search(line)
                if m:
                    loss = LOSS.search(line)
                    print(f"\r{phase} {m.group(1)}/{m.group(2)} · {m.group(4)} left" + (f" · loss {float(loss.group(1)):.4f}" if loss else "") + "   ", end="", flush=True)
        except KeyboardInterrupt:
            p.terminate(); sys.exit("\nstopped")
        p.wait()
    print()
    final = out / f"{name}.safetensors"
    if p.returncode != 0 or not final.is_file():
        err = next((t for t in reversed(tail) if "error" in t.lower() or "exception" in t.lower()), tail[-1] if tail else "")
        if "out of memory" in " ".join(tail).lower():
            err = "CUDA out of memory: close other GPU programs, or train with --resolution 768 --rank 8."
        sys.exit(f"Trainer stopped (exit {p.returncode}): {err[:300]}\nFull log: {root / 'train.log'}")
    dest = Path(loras) / SUBDIR
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(final, dest / final.name)
    print(f"✓ {n} images, {steps} steps in {(time.time() - t0) / 60:.1f} min → {dest / final.name}")
    print(f"  In Heroloom: ComfyUI tab → LoRAs → {SUBDIR}/{final.name} (0.8), and put “{trigger}” in Prompt → extra positive.")
    others = sorted(x.name for x in out.glob(f"{name}-step*.safetensors"))
    if others:
        print("  Earlier checkpoints (try one if the final one is overcooked):", ", ".join(others))


if __name__ == "__main__":
    main()
