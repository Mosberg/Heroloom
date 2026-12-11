---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "likeness-check",
  "label": "Likeness check (vision)",
  "hint": "A vision model scores the newest render 0–10 against the sprite and the sheet and lists what is off (Manga Studio's likeness check). Needs a vision model, e.g. Qwen3.5.",
  "order": 70,
  "output": "json",
  "apply": "none",
  "temperature": 0.1,
  "maxTokens": 800,
  "images": ["render", "sprite"],
  "schema": {
    "type": "object",
    "properties": {
      "score": { "type": "integer", "minimum": 0, "maximum": 10 },
      "matches": { "type": "array", "items": { "type": "string" } },
      "mismatches": { "type": "array", "items": { "type": "string" } },
      "fix": { "type": "string" }
    },
    "required": ["score", "matches", "mismatches", "fix"],
    "additionalProperties": false
  }
}
---
Image 1 is a newly generated illustration of a character. Image 2 is the character's 2D pixel-art sprite (the reference design). The character sheet below lists the design in words.

Judge how well the character in image 1 matches the design: species, body type, skin, hair style and colour, eye colour, each garment and its colour, weapons, accessories, distinguishing marks. Ignore the art style, pose, camera, lighting and background: a painting of a pixel sprite is fine.

score: 0–10 (10 = the same character in every listed detail). matches: short phrases for what is right. mismatches: short phrases for what is wrong or missing. fix: one sentence of prompt changes that would fix the biggest mismatch ("" if none).

CHARACTER SHEET:
{{sheet}}
