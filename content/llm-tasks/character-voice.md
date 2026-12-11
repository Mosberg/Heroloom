---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "character-voice",
  "label": "Character voice",
  "hint": "How they talk: speech pattern, how they address people, catchphrases, quirks and sample lines (Manga Studio's voice sheet). 🔊 speaks each line.",
  "order": 41,
  "output": "json",
  "apply": "none",
  "speak": ["catchphrases", "sample_lines"],
  "schema": {
    "type": "object",
    "properties": {
      "speech": { "type": "string" },
      "address": { "type": "string" },
      "catchphrases": { "type": "array", "items": { "type": "string" } },
      "quirks": { "type": "string" },
      "sample_lines": { "type": "array", "items": { "type": "string" } },
      "voice_direction": { "type": "string" }
    },
    "required": ["speech", "address", "catchphrases", "quirks", "sample_lines", "voice_direction"],
    "additionalProperties": false
  }
}
---
Write a voice sheet for this character so a writer can keep their dialogue consistent across a whole story:
- speech: vocabulary, sentence length, formality, accent or dialect (one or two sentences).
- address: how they address strangers, friends, superiors and enemies.
- catchphrases: 2–3 short phrases they repeat.
- quirks: verbal habits (pauses, swearing, humming, third person, archaic words…).
- sample_lines: 4 short in-character lines in different moods (calm, angry, scared, joking), max 15 words each.
- voice_direction: one sentence for a voice actor or a voice designer (age, pitch, pace, timbre, attitude).
Ground everything in their role, personality and look.

CHARACTER SHEET:
{{sheet}}
