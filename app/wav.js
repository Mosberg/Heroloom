// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// WAV helpers (no Web Audio needed, so they run in Node tests too): parse PCM 8/16/24/32-bit and float32,
// mix to mono, resample, and join clips with a pause into one 16-bit WAV. Ported from Manga Studio's ms/audio.py,
// which joins a page's voiced bubbles into one track.

/** ArrayBuffer | Uint8Array → { rate, channels, samples: Float32Array (interleaved, -1…1) } */
export function parseWav(buf) {
  const u8 = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
  const tag = (o) => String.fromCharCode(u8[o], u8[o + 1], u8[o + 2], u8[o + 3]);
  if (tag(0) !== "RIFF" || tag(8) !== "WAVE") throw new Error("not a WAV file");
  let pos = 12, fmt = null, data = null;
  while (pos + 8 <= u8.length) {
    const id = tag(pos); let size = dv.getUint32(pos + 4, true);
    if (id === "data" && (size === 0xffffffff || pos + 8 + size > u8.length)) size = u8.length - pos - 8; // streamed WAVs
    if (id === "fmt ") {
      let format = dv.getUint16(pos + 8, true);
      if (format === 0xfffe && size >= 26) format = dv.getUint16(pos + 32, true); // WAVE_FORMAT_EXTENSIBLE → sub-format
      fmt = { format, channels: dv.getUint16(pos + 10, true), rate: dv.getUint32(pos + 12, true), bits: dv.getUint16(pos + 22, true) };
    } else if (id === "data") { data = { off: pos + 8, size }; break; }
    pos += 8 + size + (size & 1);
  }
  if (!fmt || !data) throw new Error("incomplete WAV");
  const { format, channels, rate, bits } = fmt, B = bits / 8, n = Math.floor(data.size / B);
  const s = new Float32Array(n);
  for (let i = 0, o = data.off; i < n; i++, o += B) {
    if (format === 3 && bits === 32) s[i] = dv.getFloat32(o, true);
    else if (format === 1 && bits === 16) s[i] = dv.getInt16(o, true) / 32768;
    else if (format === 1 && bits === 8) s[i] = (u8[o] - 128) / 128;
    else if (format === 1 && bits === 24) s[i] = ((u8[o] | (u8[o + 1] << 8) | (u8[o + 2] << 16)) << 8 >> 8) / 8388608;
    else if (format === 1 && bits === 32) s[i] = dv.getInt32(o, true) / 2147483648;
    else throw new Error(`unsupported WAV format ${format}/${bits}-bit`);
  }
  return { rate, channels, samples: s };
}

export function toMono({ channels, samples }) {
  if (channels === 1) return samples;
  const out = new Float32Array(Math.floor(samples.length / channels));
  for (let i = 0; i < out.length; i++) { let v = 0; for (let c = 0; c < channels; c++) v += samples[i * channels + c]; out[i] = v / channels; }
  return out;
}

/** linear resampling (speech only, so no filter is needed) */
export function resample(s, from, to) {
  if (from === to || !s.length) return s;
  const out = new Float32Array(Math.floor((s.length * to) / from)), k = from / to;
  for (let i = 0; i < out.length; i++) { const x = i * k, j = Math.floor(x), f = x - j; out[i] = s[j] * (1 - f) + (s[Math.min(j + 1, s.length - 1)] * f); }
  return out;
}

/** mono Float32Array → 16-bit PCM WAV bytes */
export function encodeWav(samples, rate) {
  const buf = new ArrayBuffer(44 + samples.length * 2), dv = new DataView(buf);
  const w = (o, t) => { for (let i = 0; i < 4; i++) dv.setUint8(o + i, t.charCodeAt(i)); };
  w(0, "RIFF"); dv.setUint32(4, 36 + samples.length * 2, true); w(8, "WAVE");
  w(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
  dv.setUint32(24, rate, true); dv.setUint32(28, rate * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
  w(36, "data"); dv.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) dv.setInt16(44 + i * 2, Math.max(-1, Math.min(1, samples[i])) * 32767, true);
  return new Uint8Array(buf);
}

/**
 * Join WAV clips into one mono 16-bit WAV at the first clip's rate, with `gapMs` of silence between clips and a short
 * fade at each edge so no click is heard. clips: ArrayBuffer | Uint8Array.
 */
export function joinWavs(clips, { gapMs = 450, fadeMs = 8 } = {}) {
  const parsed = clips.map(parseWav);
  if (!parsed.length) throw new Error("no clips to join");
  const rate = parsed[0].rate, gap = Math.round((rate * gapMs) / 1000), fade = Math.round((rate * fadeMs) / 1000);
  const monos = parsed.map((p) => resample(toMono(p), p.rate, rate));
  const out = new Float32Array(monos.reduce((a, m) => a + m.length, 0) + gap * (monos.length - 1));
  let o = 0;
  monos.forEach((m, i) => {
    for (let j = 0; j < m.length; j++) {
      const edge = Math.min(j, m.length - 1 - j);
      out[o + j] = edge < fade ? (m[j] * edge) / fade : m[j];
    }
    o += m.length + (i < monos.length - 1 ? gap : 0);
  });
  return { wav: encodeWav(out, rate), seconds: out.length / rate, rate };
}
