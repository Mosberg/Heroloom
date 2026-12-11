---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "continuity-check",
  "label": "Continuity check",
  "hint": "Paste a script, backstory or chapter: an editor lists contradictions with the character sheet and within the text, with fixes (Manga Studio's continuity editor).",
  "order": 62,
  "output": "json",
  "apply": "none",
  "temperature": 0.2,
  "input": { "label": "Text to check", "placeholder": "Paste a script, outline or backstory…", "multiline": true },
  "system": "You are a meticulous continuity editor for comics and games. Reply with one JSON object only.",
  "schema": {
    "type": "object",
    "properties": {
      "issues": { "type": "array", "items": { "type": "object", "properties": { "severity": { "type": "string", "enum": ["high", "medium", "low"] }, "where": { "type": "string" }, "problem": { "type": "string" }, "fix": { "type": "string" } }, "required": ["severity", "where", "problem", "fix"], "additionalProperties": false } },
      "verdict": { "type": "string" }
    },
    "required": ["issues", "verdict"],
    "additionalProperties": false
  }
}
---
Read this text and list every inconsistency.

TEXT
{{input}}

Check it against the character sheet (name, species, look, gear, colours, role, personality, backstory) and against itself: names and spelling, lines that break the character's voice, who knows what and when, timeline and time of day, places and props, injuries, relationships, plot holes and repeated lines. Give a concrete fix for each. If there are no problems, return an empty issues list.

CHARACTER SHEET:
{{sheet}}
