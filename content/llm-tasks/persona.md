---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "persona",
  "label": "Invent persona",
  "hint": "Suggests a name, role, personality, distinguishing mark and short backstory that fit the look.",
  "order": 30,
  "output": "json",
  "schema": {
    "type": "object",
    "properties": { "name": { "type": "string" }, "role": { "type": "string" }, "personality": { "type": "string" }, "marks": { "type": "string" }, "backstory": { "type": "string" } },
    "required": ["name", "role", "personality", "marks", "backstory"],
    "additionalProperties": false
  },
  "apply": "persona"
}
---
Invent a fitting persona for this character, grounded in their appearance and gear. Return JSON with: name (a fantasy-appropriate name), role (2–4 words), personality (a short phrase of 3–6 traits), marks (one visible distinguishing mark consistent with the sheet, or "" if none fits), backstory (2–4 sentences).{{#if name}} Keep the name "{{name}}".{{/if}}

CHARACTER SHEET:
{{sheet}}
