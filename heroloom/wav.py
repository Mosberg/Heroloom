# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""WAV helpers: parse PCM 8/16/24/32-bit and float32, mix to mono, resample, and join clips with a pause into one
16-bit WAV. Python port of app/wav.js (itself from Manga Studio's ms/audio.py)."""
from __future__ import annotations

import struct

from .jsutil import js_round


def parse_wav(buf: bytes) -> dict:
    """→ {rate, channels, samples: list[float] (interleaved, -1…1)}"""
    if buf[0:4] != b"RIFF" or buf[8:12] != b"WAVE":
        raise ValueError("not a WAV file")
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(buf):
        cid = buf[pos:pos + 4]
        size = struct.unpack_from("<I", buf, pos + 4)[0]
        if cid == b"data" and (size == 0xFFFFFFFF or pos + 8 + size > len(buf)):
            size = len(buf) - pos - 8  # streamed WAVs
        if cid == b"fmt ":
            fmt_tag = struct.unpack_from("<H", buf, pos + 8)[0]
            if fmt_tag == 0xFFFE and size >= 26:
                fmt_tag = struct.unpack_from("<H", buf, pos + 32)[0]  # WAVE_FORMAT_EXTENSIBLE → sub-format
            fmt = {"format": fmt_tag, "channels": struct.unpack_from("<H", buf, pos + 10)[0], "rate": struct.unpack_from("<I", buf, pos + 12)[0],
                   "bits": struct.unpack_from("<H", buf, pos + 22)[0]}
        elif cid == b"data":
            data = (pos + 8, size)
            break
        pos += 8 + size + (size & 1)
    if not fmt or not data:
        raise ValueError("incomplete WAV")
    f, bits = fmt["format"], fmt["bits"]
    B = bits // 8
    off, size = data
    n = size // B
    raw = buf[off: off + n * B]
    if f == 3 and bits == 32:
        s = list(struct.unpack(f"<{n}f", raw))
    elif f == 1 and bits == 16:
        s = [v / 32768 for v in struct.unpack(f"<{n}h", raw)]
    elif f == 1 and bits == 8:
        s = [(v - 128) / 128 for v in raw]
    elif f == 1 and bits == 24:
        s = [int.from_bytes(raw[i * 3:i * 3 + 3], "little", signed=True) / 8388608 for i in range(n)]
    elif f == 1 and bits == 32:
        s = [v / 2147483648 for v in struct.unpack(f"<{n}i", raw)]
    else:
        raise ValueError(f"unsupported WAV format {f}/{bits}-bit")
    return {"rate": fmt["rate"], "channels": fmt["channels"], "samples": s}


def to_mono(p: dict) -> list:
    c, s = p["channels"], p["samples"]
    if c == 1:
        return s
    return [sum(s[i * c:(i + 1) * c]) / c for i in range(len(s) // c)]


def resample(s: list, from_: int, to: int) -> list:
    """linear resampling (speech only, so no filter is needed)"""
    if from_ == to or not s:
        return s
    k, last = from_ / to, len(s) - 1
    out = []
    for i in range(len(s) * to // from_):
        x = i * k
        j = int(x)
        f = x - j
        out.append(s[j] * (1 - f) + s[min(j + 1, last)] * f)
    return out


def encode_wav(samples: list, rate: int) -> bytes:
    """mono floats → 16-bit PCM WAV bytes"""
    n = len(samples)
    head = b"RIFF" + struct.pack("<I", 36 + n * 2) + b"WAVE" + b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", n * 2)
    return head + struct.pack(f"<{n}h", *(int(max(-1.0, min(1.0, v)) * 32767) for v in samples))


def join_wavs(clips: list, gap_ms: int = 450, fade_ms: int = 8) -> dict:
    """Join WAV clips into one mono 16-bit WAV at the first clip's rate, with gap_ms of silence between clips and a short
    fade at each edge so no click is heard. → {wav, seconds, rate}"""
    parsed = [parse_wav(c) for c in clips]
    if not parsed:
        raise ValueError("no clips to join")
    rate = parsed[0]["rate"]
    gap, fade = js_round(rate * gap_ms / 1000), js_round(rate * fade_ms / 1000)
    monos = [resample(to_mono(p), p["rate"], rate) for p in parsed]
    out: list = []
    for i, m in enumerate(monos):
        L = len(m)
        out.extend((m[j] * min(j, L - 1 - j) / fade) if min(j, L - 1 - j) < fade else m[j] for j in range(L))
        if i < len(monos) - 1:
            out.extend([0.0] * gap)
    return {"wav": encode_wav(out, rate), "seconds": len(out) / rate, "rate": rate}
