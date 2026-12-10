---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "sdprompt",
  "label": "Write SD prompt",
  "hint": "Has the model craft positive & negative prompts for the selected checkpoint family.",
  "order": 20,
  "output": "json",
  "schema": { "type": "object", "properties": { "positive": { "type": "string" }, "negative": { "type": "string" } }, "required": ["positive", "negative"], "additionalProperties": false },
  "apply": "prompts"
}
---
Write a Stable Diffusion prompt pair for this character, targeting {{model}}.
{{#if natural}}The positive prompt must be natural-language sentences (no tag soup, no weights).{{else}}The positive prompt must be comma-separated booru-style tags ordered: quality, style, subject count/gender, species, face/eyes/hair, outfit head-to-toe, gear, pose, framing, background, lighting. {{weightInstruction}}{{/if}}
Keep every colour and item from the sheet. The negative prompt lists artefacts and unwanted elements as comma-separated tags.{{#if minor}} The character is a minor: the negative MUST include nsfw, nudity, suggestive.{{/if}}
Return JSON {"positive": "...", "negative": "..."}.

Reference prompts generated from the sheet (improve on them):
POSITIVE: {{positive}}
NEGATIVE: {{negative}}

CHARACTER SHEET:
{{sheet}}
