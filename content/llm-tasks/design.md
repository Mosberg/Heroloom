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
- Start with "features": list every visual feature the concept asks for, one short entry each (species, body traits, each garment, headwear, weapon, shield, wings, eye or hair colour, "no shirt"…). Then satisfy EVERY entry with the fields below; a feature that is not in the design is a failure.
- Copy item and colour names exactly from the lists.
- Match the concept by meaning, not spelling: a "longbow" is a bow (Normal bow, Great bow, Recurve bow), never a spear; a "cutlass" is a Saber or Scimitar; a wizard's "pointed hat" is a Wizard Hat, not a helm.
- "core" fills every core slot. "head" picks species/face: use the species' own head when the list has it (Vampire, Orc, Skeleton, Lizard, Wolf, Minotaur, Troll, Goblin…). Species missing from the list are a Human head plus their features: elf/elven → Elven ears, demon → horns, catfolk → Side Cat Ears.
- clothes "None" only for "shirtless" / "bare-chested" concepts (then no armour, jacket or vest either), or when a dress covers the torso.
- A dress, gown or robe goes in the "dress" extra (Sash dress, Slit dress, Kimono) on a female body, not as a skirt.
- "extras" lists the optional pieces the features need, plus a few that suit the concept: usually 3–8 (headwear, outerwear, belt, weapon, eyepatch, wings, shield…). Never add wings, tails, horns, masks, prostheses or shields unless the concept mentions or clearly implies them.
- Colours: use the colours the concept names (eyes go in "eyes"); otherwise pick a coherent palette that suits it.
- bodyType is one of: male, female, muscular, pregnant, teen, child. A woman, noblewoman, queen… is female.
- Keep name, role and personality short.
