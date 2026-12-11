# Recipe: add sprite items (assets)

Sprite items come from `assets/spritesheet_definitions/**.json` and `assets/spritesheets/**.png` (the LPC
Universal format). This is the only kind of change that touches `assets/`. Only do it when the user supplies
or asks for new art.

1. Add the definition JSON next to similar items: `type_name`, `layer_N` (`zPos` plus per-body-type paths),
   `variants` or `recolors`, `animations` and `credits`. Copy a sibling file as the template.
2. Put the PNGs at `assets/spritesheets/<path><animation>/<variant>.png` (or `<path><animation>.png` for recolor items).
3. Run `npm run build`, which regenerates `data/catalog.json`. Check the Assets tab for warnings and orphan folders.
4. If the name reads badly in prose, add a phrase to `content/item-phrases/` (`"slot:Name": "phrase"`). If it is a
   hairstyle, add a `hair-tags` rule and/or a `hair-phrases` entry. If it is a new head, add a `species` entry.
5. Run `npm test`. It describes every item in every body type it supports.
6. If the item lacks animations its siblings have, `npm run sprites` may derive them into `generated/` (head-attached
   items only; see the README). The Python studio rebuilds its data on start when `assets/` is newer.
