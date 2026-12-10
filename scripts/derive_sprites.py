# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
# Derives missing LPC animation sheets: head-attached items (hair, hats, glasses, masks, beards, ears, horns…),
# back-attached ones (tails, wings) and held weapons.
#
# LPC heads are not redrawn per animation: each frame shows the same head drawing at an offset. So an accessory
# that sits on the head can be rebuilt for an animation it lacks by finding, for every target frame, a frame of
# one of its existing animations where the head looks the same, and moving that frame by the head's offset.
#   exact   the head drawing is pixel-identical up to translation
#   approx  the closest head silhouette (IoU >= APPROX_IOU), not used for "hurt", where heads tilt as they fall
# Tails and wings ride on the upper body, which moves with the head, so they use the head anchor too. Held
# weapons follow the whole body instead: for every target frame the closest body silhouette among the weapon's
# existing animations (IoU >= BODY_IOU) gives the pose and offset. With no pose that close (a bow, which only has
# shoot and hurt, while walking) the item is carried as in the first frame of the same direction, bobbing with the body.
# A sheet is written only if every frame with a visible anchor could be placed; otherwise it stays missing.
#
# Output goes to generated/spritesheets/<same path as assets/spritesheets> with generated/manifest.json.
# assets/ is never modified; the preview falls back to generated/ for files assets/ does not have.
# Derived frames are rearranged copies of the original art: they keep the original item's authors and licences.
#
# Quality gate: --validate rebuilds every sheet that DOES exist from the item's other animations and records the
# mean IoU against the real art per slot × animation in generated/quality.json. Deriving only fills combinations
# that scored >= MIN_IOU there (or, for animations no sheet could be checked on, whose slot mean did).
#
#   python scripts/derive_sprites.py --validate   measure (≈8 min), writes generated/quality.json
#   python scripts/derive_sprites.py              derive the missing sheets that pass (needs Pillow + numpy)
#   … --slots tail,wings                          limit either step to some slots (validation merges into the file)
import json, os, sys, hashlib, collections
import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(__file__), "..")
SHEETS = os.path.join(ROOT, "assets", "spritesheets")
OUT = os.path.join(ROOT, "generated", "spritesheets")
F = 64
APPROX_IOU = 0.85
BODY_IOU = 0.70
MIN_IOU = 0.90
QUALITY = os.path.join(ROOT, "generated", "quality.json")
NO_APPROX = {"hurt"}
HEAD_SLOTS = {
    "hair", "hairextl", "hairextr", "ponytail", "hairtie", "hairtie_rune", "beard", "mustache", "eyebrows", "nose",
    "ears", "ears_inner", "furry_ears", "furry_ears_skin", "horns", "facial_eyes", "facial_mask", "facial_left",
    "facial_right", "facial_left_trim", "facial_right_trim", "hat", "hat_trim", "hat_accessory", "hat_overlay",
    "hat_buckle", "visor", "bandana", "bandana_overlay", "headcover", "headcover_rune", "earring_left", "earring_right",
    "wound_eye_left", "wound_eye_right",
}
BACK_SLOTS = {"tail", "wings"}  # head anchor: the upper body moves with the head
BODY_SLOTS = {"weapon"}         # body anchor
# combinations no existing sheet can validate, accepted after a visual check of the output (see derived previews)
REVIEWED = {("weapon", "walk"), ("tail", "climb"), ("tail", "combat_idle"), ("wings", "climb")}
PREF = ["walk", "idle", "combat_idle", "slash", "thrust", "spellcast", "shoot", "run", "jump", "sit", "emote",
        "halfslash", "backslash", "hurt", "climb"]

cat = json.load(open(os.path.join(ROOT, "data", "catalog.json"), encoding="utf-8"))
ITEMS = cat["items"] if isinstance(cat["items"], list) else list(cat["items"].values())
FOLDER = {k: v.get("folder", k) for k, v in cat["animations"].items()}
FOLDERS = sorted(set(FOLDER.values()))


def head_dir(bt):
    return "head/heads/human/child/" if bt == "child" else "head/heads/human/male/"


def anchor_dir(slot, bt):
    return f"body/bodies/{bt}/" if slot in BODY_SLOTS else head_dir(bt)


_img = {}
def load(p):
    if p not in _img:
        _img[p] = Image.open(p).convert("RGBA") if os.path.exists(p) else None
    return _img[p]


def cell(im, r, c):
    return im.crop((c * F, r * F, c * F + F, r * F + F))


class Anchor:
    """per-frame drawings of one anchor sheet set (a head, or a whole body)"""
    def __init__(self, hd, thr, carry=False):
        self.thr, self.carry = thr, carry
        self.sig, self.mask, self.by_hash, self.shape = {}, {}, collections.defaultdict(list), {}
        for fo in FOLDERS:
            im = load(os.path.join(SHEETS, hd + fo + ".png"))
            if im is None:
                continue
            self.shape[fo] = (im.height // F, im.width // F)
            A = np.asarray(im)[..., 3] > 0
            for r in range(im.height // F):
                for c in range(im.width // F):
                    m = A[r * F:r * F + F, c * F:c * F + F]
                    if not m.any():
                        continue
                    cm = cell(im, r, c)
                    bb = cm.getbbox()
                    h = hashlib.md5(cm.crop(bb).tobytes()).digest()
                    self.sig[(fo, r, c)] = (h, (bb[0], bb[1]))
                    self.mask[(fo, r, c)] = m
                    self.by_hash[h].append((fo, r, c, (bb[0], bb[1])))
        self.cache = {}

    def source(self, target, r, c, have):
        """(folder, row, col, dx, dy, kind) to copy for target cell, or None"""
        key = (target, r, c, have)
        if key in self.cache:
            return self.cache[key]
        res = None
        h, o = self.sig[(target, r, c)]
        exact = [x for x in self.by_hash[h] if x[0] != target and x[0] in have]
        if exact:
            fo, sr, sc, so = min(exact, key=lambda x: PREF.index(x[0]) if x[0] in PREF else 99)
            res = (fo, sr, sc, o[0] - so[0], o[1] - so[1], "exact")
        elif self.carry and self.shape[target][0] == 4:
            res = self.carried(target, r, c, have)
        elif target not in NO_APPROX:
            T = self.mask[(target, r, c)]
            ty, tx = np.argwhere(T).min(0)
            best = None
            for (fo, sr, sc), M in self.mask.items():
                if fo == target or fo not in have:
                    continue
                my, mx = np.argwhere(M).min(0)
                for ddx in (-1, 0, 1):
                    for ddy in (-1, 0, 1):
                        dx, dy = int(tx - mx + ddx), int(ty - my + ddy)
                        S = np.roll(np.roll(M, dy, 0), dx, 1)
                        iou = (S & T).sum() / (S | T).sum()
                        if not best or iou > best[0]:
                            best = (iou, fo, sr, sc, dx, dy)
            if best and best[0] >= self.thr:
                res = (*best[1:], "approx")
        self.cache[key] = res
        return res

    def carried(self, target, r, c, have):
        """held items: carried as in the first frame of the same direction, bobbing with the body (a matched
        pose from another animation would flicker between poses frame to frame)"""
        ty = np.argwhere(self.mask[(target, r, c)]).min(0)[0]
        for fo in sorted(have, key=lambda x: PREF.index(x) if x in PREF else 99):
            if self.shape.get(fo, (0,))[0] == 4 and (fo, r, 0) in self.mask:
                my = np.argwhere(self.mask[(fo, r, 0)]).min(0)[0]
                return (fo, r, 0, 0, int(ty - my), "carry")
        return None


_anchors = {}
def anchor(hd):
    if hd not in _anchors:
        body = hd.startswith("body/")
        _anchors[hd] = Anchor(hd, BODY_IOU if body else APPROX_IOU, carry=body)
    return _anchors[hd]


def derive(files, adir, target):
    """files: {folder: path} that exist; adir: anchor sheet dir. Returns (Image, info) or (None, reason)."""
    A = anchor(adir)
    if target not in A.shape:
        return None, "no head sheet"
    rows, cols = A.shape[target]
    have = frozenset(files)
    out = Image.new("RGBA", (cols * F, rows * F), (0, 0, 0, 0))
    used, kinds = set(), collections.Counter()
    for (fo_, r, c) in [k for k in A.sig if k[0] == target]:
        src = A.source(target, r, c, have)
        if not src:
            return None, f"no anchor for frame {r},{c}"
        fo, sr, sc, dx, dy, kind = src
        im = load(files[fo])
        if im is None or (sr + 1) * F > im.height or (sc + 1) * F > im.width:
            return None, f"{fo} sheet too small"
        piece = Image.new("RGBA", (F, F), (0, 0, 0, 0))
        piece.paste(cell(im, sr, sc), (dx, dy))
        out.paste(piece, (c * F, r * F))
        used.add(fo); kinds[kind] += 1
    if not out.getbbox():
        return None, "empty (not visible in this animation)"
    return out, {"from": sorted(used), **kinds}


def units():
    """(item, bt, rel_dir, variant, needed folders)"""
    for it in ITEMS:
        if it["type_name"] not in HEAD_SLOTS | BACK_SLOTS | BODY_SLOTS:
            continue
        multi = bool(it["variants"]) and not it["recolors"]
        need = {FOLDER[a] for a in it["animations"] if a in FOLDER}
        for L in it["layers"]:
            if L.get("custom_animation") or L.get("is_mask"):
                continue
            for bt, raw in (L.get("paths") or {}).items():
                if not raw or "$" in raw:
                    continue
                for v in ([x.replace(" ", "_") for x in it["variants"]] if multi else [""]):
                    yield it, bt, raw, v, need


def rel(raw, fo, v):
    return f"{raw}{fo}/{v}.png" if v else f"{raw}{fo}.png"


def passes(quality, slot, fo):
    if (slot, fo) in REVIEWED:
        return True
    q = quality.get(slot)
    if not q:
        return False
    return q["anims"][fo] >= MIN_IOU if fo in q["anims"] else q["mean"] >= MIN_IOU


def main():
    validate = "--validate" in sys.argv
    if not validate and not os.path.exists(QUALITY):
        sys.exit("generated/quality.json is missing: run with --validate first")
    quality = {} if validate else json.load(open(QUALITY, encoding="utf-8"))["slots"]
    gated = collections.Counter()
    manifest, skipped, seen = {}, collections.Counter(), set()
    stats = collections.defaultdict(lambda: [0, 0])
    only = set(sys.argv[sys.argv.index("--slots") + 1].split(",")) if "--slots" in sys.argv else None
    for it, bt, raw, v, need in units():
        if only and it["type_name"] not in only:
            continue
        adir = anchor_dir(it["type_name"], bt)
        if (raw, v, adir) in seen:
            continue
        seen.add((raw, v, adir))
        files = {fo: os.path.join(SHEETS, rel(raw, fo, v)) for fo in FOLDERS if os.path.exists(os.path.join(SHEETS, rel(raw, fo, v)))}
        if not files:
            continue
        targets = sorted(files) if validate else sorted(need - set(files))
        for fo in targets:
            if validate:
                gen, info = derive({k: p for k, p in files.items() if k != fo}, adir, fo)
                s = stats[(it["type_name"], fo)]
                if gen is None:
                    continue
                real = load(files[fo])
                a, b = np.asarray(real), np.asarray(gen)
                if a.shape != b.shape:
                    continue
                oa, ob = a[..., 3] > 0, b[..., 3] > 0
                s[0] += 1
                s[1] += (oa & ob).sum() / max(1, (oa | ob).sum())
                continue
            if not os.path.exists(os.path.join(SHEETS, "body", "bodies", bt, fo + ".png")):
                skipped["body type has no such animation"] += 1  # nothing would ever draw it
                continue
            if not passes(quality, it["type_name"], fo):
                gated[it["type_name"]] += 1
                continue
            gen, info = derive(files, adir, fo)
            if gen is None:
                skipped[info.split(" for")[0]] += 1
                continue
            path = rel(raw, fo, v)
            os.makedirs(os.path.dirname(os.path.join(OUT, path)), exist_ok=True)
            gen.save(os.path.join(OUT, path), optimize=True)
            manifest[path] = {"item": it["id"], **info}
    if validate:
        out = json.load(open(QUALITY, encoding="utf-8"))["slots"] if only and os.path.exists(QUALITY) else {}
        for slot in only or ():
            out.pop(slot, None)
        for (slot, fo), (n, iou) in sorted(stats.items()):
            if n:
                q = out.setdefault(slot, {"sheets": 0, "sum": 0.0, "anims": {}})
                q["anims"][fo] = round(iou / n, 3); q["sheets"] += n; q["sum"] += iou
        for q in out.values():
            if "sum" in q:
                q["mean"] = round(q.pop("sum") / q["sheets"], 3)
        os.makedirs(os.path.dirname(QUALITY), exist_ok=True)
        with open(QUALITY, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"$comment": "Mean IoU of sheets rebuilt by scripts/derive_sprites.py against the real art, per slot and animation.", "minIoU": MIN_IOU, "slots": out}, fh, indent=1, sort_keys=True)
        for slot, q in sorted(out.items(), key=lambda x: x[1]["mean"]):
            print(f"{slot:18} sheets {q['sheets']:5}  mean IoU {q['mean']:.3f}  below {MIN_IOU}: {' '.join(f'{a}:{v:.2f}' for a, v in q['anims'].items() if v < MIN_IOU)}")
        return
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    mpath = os.path.join(ROOT, "generated", "manifest.json")
    if only and os.path.exists(mpath):
        old = json.load(open(mpath, encoding="utf-8"))["sheets"]
        manifest = {**{k: v for k, v in old.items() if k not in manifest}, **manifest}
    with open(mpath, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"$comment": "Written by scripts/derive_sprites.py. Sheets derived from the same item's other animations (see that script); credits and licences are the original item's.",
                   "count": len(manifest), "sheets": dict(sorted(manifest.items()))}, fh, indent=1)
    print(f"derived {len(manifest)} sheets -> generated/spritesheets/")
    print("not derivable:", dict(skipped))
    print("held back by the quality gate:", dict(gated))


if __name__ == "__main__":
    main()
