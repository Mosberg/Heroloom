# Recipe: add a randomizer theme or an example character

## Theme (`content/themes/<id>.json`)
A theme biases the 🎲 randomizer: for each listed slot it prefers items whose **name** matches the regex.
1. Look up slot ids and item names in `data/catalog.json` (`items[].type_name`, `items[].name`), or in the
   Appearance tab.
2. Write `{ "id": "<id>", "label": "<Name>", "slots": { "<slot>": "<regex>" }, "order": 200 }`. Regexes are
   case-insensitive, and `"."` means any item (it just makes the slot likely to be filled).
3. Run `npm test`. The random characters for every theme must describe cleanly. In the app, pick the theme in the
   header and press 🎲 a few times.

## Example character (`content/character-presets/<id>.json`)
1. Build the character in the app, then Export → JSON. Take `state` and keep only what matters: `bodyType`,
   `identity`, `slots`, `colors`, `traits` and `scene`.
2. `slots` and `colors` are layered over the default character, so list only the changes. A slot value is
   `{ "id": "<catalog item id>", "variant": "", "weight": 1 }`. Colour keys look like `cloth.ulpc.navy`
   (`material.version.name`; see `data/catalog.json → palettes`).
3. Run `npm test`. It verifies that every item id exists and sits in the right slot, and that every colour key exists.
