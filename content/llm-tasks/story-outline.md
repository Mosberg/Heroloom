---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "story-outline",
  "label": "Story outline",
  "hint": "Plans a short chapter around this character: logline, themes and one beat per page. ✍ on a beat writes that page as a comic script.",
  "order": 61,
  "output": "json",
  "apply": "none",
  "temperature": 0.8,
  "input": { "label": "Premise", "placeholder": "e.g. a 6-page chapter: she is hired to escort a cursed relic across the mountains" },
  "then": { "task": "comic-page", "field": "outline[].beat", "label": "✍ Write this page" },
  "schema": {
    "type": "object",
    "properties": {
      "title": { "type": "string" },
      "logline": { "type": "string" },
      "themes": { "type": "string" },
      "outline": { "type": "array", "items": { "type": "object", "properties": { "page": { "type": "integer" }, "beat": { "type": "string" } }, "required": ["page", "beat"], "additionalProperties": false } }
    },
    "required": ["title", "logline", "themes", "outline"],
    "additionalProperties": false
  }
}
---
Plan a short manga chapter starring this character. Premise: "{{input}}". Use the page count the premise asks for, otherwise 6 pages.

Give every page one beat: 1–2 sentences on what happens and what changes. Escalate the stakes, plant setups and pay them off, and end on a hook. Write each beat so it can stand alone as the brief for one comic page (name the place and who is there). Keep it consistent with the character's role, personality and backstory{{#if minor}}, and age-appropriate{{/if}}.

CHARACTER SHEET:
{{sheet}}
