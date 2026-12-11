---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "describe-reference",
  "label": "Describe a reference image (vision)",
  "hint": "A vision model reads the ComfyUI reference image (%REF_IMAGE%: an upload or a render) as a precise identity sheet; ✦ then designs the matching sprite character from it.",
  "order": 71,
  "output": "json",
  "apply": "none",
  "temperature": 0.2,
  "maxTokens": 1200,
  "images": ["ref"],
  "then": { "task": "design", "field": "concept", "label": "✦ Design this character from the sprites" },
  "schema": {
    "type": "object",
    "properties": {
      "age": { "type": "string" }, "gender": { "type": "string" }, "height": { "type": "string" }, "build": { "type": "string" },
      "face": { "type": "string" }, "eyes": { "type": "string" }, "hair": { "type": "string" }, "skin": { "type": "string" },
      "marks": { "type": "string" }, "outfit": { "type": "string" }, "extra": { "type": "string" },
      "concept": { "type": "string" }
    },
    "required": ["age", "gender", "height", "build", "face", "eyes", "hair", "skin", "marks", "outfit", "extra", "concept"],
    "additionalProperties": false
  }
}
---
Describe the main character in the attached image as a precise, reusable identity sheet for an artist. Be concrete about colours, shapes and proportions. marks = distinguishing features (scars, moles, glasses, piercings, tattoos). extra = anything else that must stay identical (accessories, weapon, posture). outfit = every garment, top to bottom, with colours.

concept = one sentence that summarizes the whole character for a 2D fantasy RPG sprite designer: species, body type, hair and eye colour, each garment with its colour, weapon and accessories ("a tall red-haired elf woman in a green hooded cloak and leather armour, with a longbow").

Describe only what you see. If the person looks younger than 18, say so in age and keep every description neutral.
