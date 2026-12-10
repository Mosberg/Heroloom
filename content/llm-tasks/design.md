---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "design",
  "label": "Design from concept",
  "hint": "Structured output constrained to the real catalog: the result is equipped directly.",
  "order": 1,
  "output": "json",
  "schema": "$design",
  "apply": "design",
  "input": { "label": "Concept", "placeholder": "e.g. a grizzled dwarf pirate captain with a cutlass" }
}
---
Design a 2D fantasy RPG sprite character for this concept: "{{input}}".

{{catalog}}

Rules:
- Copy item and colour names exactly from the lists.
- Match the concept by meaning, not spelling: a "longbow" is a bow (Normal bow, Great bow, Recurve bow), never a spear; a "cutlass" is a Saber or Scimitar.
- Species missing from the head list are built from a Human head plus their features: elf/elven → Elven ears, demon → horns, catfolk → Side Cat Ears.
- "core" fills every core slot. "head" picks species/face (e.g. Human Male, Human Female Elderly, Orc male, Skeleton); "expression" the face.
- "extras" lists ONLY optional pieces the concept implies: usually 3–8 (headwear, outerwear, belt, weapon…). Never add wings, tails, horns, masks, prostheses or shields unless the concept mentions or clearly implies them.
- Colours should form a coherent palette that suits the concept.
- bodyType is one of: male, female, muscular, pregnant, teen, child.
- Keep name, role and personality short.
