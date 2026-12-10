---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "describe",
  "label": "Enhance description",
  "hint": "Rewrites the generated description as rich, vivid prose that keeps every fact.",
  "order": 10,
  "output": "json",
  "schema": {
    "type": "object",
    "properties": { "overview": { "type": "string" }, "face_and_hair": { "type": "string" }, "outfit": { "type": "string" }, "gear_and_features": { "type": "string" }, "pose_and_setting": { "type": "string" } },
    "required": ["overview", "face_and_hair", "outfit", "gear_and_features", "pose_and_setting"],
    "additionalProperties": false
  },
  "join": ["overview", "face_and_hair", "outfit", "gear_and_features", "pose_and_setting"],
  "apply": "description"
}
---
Write a {{detailLength}} visual description of this character for an illustrator. Cover, in order: overall impression and silhouette; face, eyes and hair; outfit from head to toe with colours and materials; gear and carried items; pose, framing and setting. Plain prose only: no headings, lists or preamble.{{#if structured}} Put each part in its JSON field (gear_and_features may be "" when there is no gear).{{/if}}

CHARACTER SHEET:
{{sheet}}
