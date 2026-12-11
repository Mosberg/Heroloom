---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "panel-lettering",
  "label": "Panel lettering",
  "hint": "Speech bubbles, thoughts, narration and sound effects for one panel, in the character's voice. 🔊 speaks each bubble with its delivery (whisper, shout…).",
  "order": 63,
  "output": "json",
  "apply": "none",
  "input": { "label": "Panel", "placeholder": "e.g. close-up: she spots the thief slipping out of the window" },
  "speak": ["bubbles"],
  "schema": {
    "type": "object",
    "properties": {
      "bubbles": { "type": "array", "items": { "type": "object", "properties": { "speaker": { "type": "string" }, "type": { "type": "string", "enum": ["speech", "thought", "shout", "whisper", "narration"] }, "text": { "type": "string" } }, "required": ["speaker", "type", "text"], "additionalProperties": false } },
      "sfx": { "type": "array", "items": { "type": "string" } }
    },
    "required": ["bubbles", "sfx"],
    "additionalProperties": false
  }
}
---
Write the lettering for ONE comic panel: "{{input}}".

0–4 bubbles in reading order, max 14 words each; type is speech, thought, shout, whisper or narration. speaker = the character's name{{#if name}} ({{name}}){{/if}}, another person's role, or "" for narration. Stay in the character's voice, match what the panel shows, and keep it short. sfx: optional onomatopoeia.

CHARACTER SHEET:
{{sheet}}
