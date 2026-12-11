# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
# Parallel ranged downloader for big model files. Hugging Face throttles single connections (~1 MB/s); this splits
# each file into up to 48 parts fetched 16 at a time (~750 Mbit/s here). Parts are held in RAM while fetched.
#   python scripts/hf_download.py <models/folder> <url> [<folder> <url> ...]
# Files already present are skipped; leftover *.part files are git-ignored.

import os, sys, urllib.request, concurrent.futures as cf
def size(url):
    r = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60); return int(r.headers["Content-Length"])
def chunk(url, a, b, path):
    for _ in range(8):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers={"Range": f"bytes={a}-{b}"}), timeout=120).read()
            if len(data) == b - a + 1: open(path, "wb").write(data); return
        except Exception: pass
    raise RuntimeError(f"{url} {a}-{b}")
args = sys.argv[1:]
for d, url in zip(args[::2], args[1::2]):
    name = url.split("?")[0].rsplit("/", 1)[1]; final = os.path.join(d, name)
    if os.path.exists(final): print("have", name, flush=True); continue
    total = size(url); n = max(1, min(48, total // (64 << 20))); step = (total + n - 1) // n
    parts = [(i * step, min(total - 1, (i + 1) * step - 1), final + f".part{i}") for i in range(n)]
    with cf.ThreadPoolExecutor(16) as ex: list(ex.map(lambda p: chunk(url, *p), parts))
    with open(final + ".part", "wb") as out:
        for _, _, p in parts: out.write(open(p, "rb").read()); os.remove(p)
    assert os.path.getsize(final + ".part") == total
    os.replace(final + ".part", final); print("done", name, f"{total/1e9:.2f} GB", flush=True)
print("PGET_DONE")
