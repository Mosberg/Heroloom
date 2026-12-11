---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "voice",
  "label": "Voice lines",
  "hint": "Greeting, battle cry, idle quip and farewell for a game NPC (JSON).",
  "order": 40,
  "output": "json",
  "schema": {
    "type": "object",
    "properties": { "greeting": { "type": "string" }, "battle_cry": { "type": "string" }, "idle": { "type": "string" }, "farewell": { "type": "string" }, "voice_direction": { "type": "string" } },
    "required": ["greeting", "battle_cry", "idle", "farewell", "voice_direction"],
    "additionalProperties": false
  },
  "apply": "none",
  "speak": ["greeting", "battle_cry", "idle", "farewell"]
}
---
Write four short in-character voice lines (max 15 words each) for this RPG character, plus a one-sentence voice direction for a voice actor (accent, pitch, pace, attitude). Base the voice on their role, personality and look.

CHARACTER SHEET:
{{sheet}}
