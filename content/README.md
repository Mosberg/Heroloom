# content/

*Part of [Heroloom](https://github.com/Mosberg/heroloom), © 2026 [Mosberg](https://github.com/Mosberg), MIT.*

Everything the generator says, and every option in the UI that is not a sprite asset, is data in this folder.
Drop in a file, reload the page, and it's there. `serve.mjs` compiles `content/**` on every request. Without the
server, run `npm run build:content`. The Python studio reads the same files and recompiles them when it starts
(`python -m heroloom build` does it on demand).

- One folder per **kind**, listed below. The kinds are defined in `scripts/content-kinds.mjs`.
- A file holds either many entries, `{ "entries": { "<id>": { … } } }`, or **one** entry with an `"id"`:
  `{ "id": "ukiyo-e", "label": "…", … }`.
- Files load in this order: `core.json` first, then every other file alphabetically. A later entry with the
  same id **replaces** the earlier one, and `"disabled": true` **removes** it. To change a built-in option,
  override it from your own file, e.g. `content/styles/zz-my-overrides.json`, and leave `core.json` untouched.
- Every file may carry a top-level `"author"` (for `llm-tasks`, in the front matter), e.g.
  `"author": "Mosberg (https://github.com/Mosberg)"`. `npm run new` stamps it from `package.json`, or use `--author "Name"`.
- `"order"` (number) sorts entries in the UI. The built-ins use steps of 10.
- Add `"$schema": "../../schema/content/<kind>.schema.json"` to get autocompletion and validation in VS Code.
- Check everything with `npm run validate`. Invalid entries are skipped, never fatal, and the app shows a toast.
- Scaffold a file with `npm run new -- <kind> <id> [--label "Name"]`. `npm run new -- list` shows all kinds.

## Kinds

### Scene & style

| Kind | Entry fields | Used for |
| --- | --- | --- |
| `styles` | `label, tags, prose, neg, group, modifiers, image` | Scene → Art style. `prose` reads "The image is *rendered as …*". `neg` is added when the *Style conflicts* negative preset is on. `group` is the section in the select and gallery. `modifiers` lists `style-modifiers` ids to show with this style. `image` is the preview; leave it out and the build uses `content/styles/previews/<id>.webp` (made by `npm run previews`) |
| `style-modifiers` | `label, options: { id: { label, tags } }` | Extra selects under Art style (shot, colour grading, effect, genre…). The chosen option's tags follow the style tags, and lead the natural-language prompt |
| `framings` | `label, tags, prose` | Scene → Framing (`prose`: "framed from the thighs up") |
| `backgrounds` | `label, tags, prose` | Scene → Background. Start `prose` with in/on/against/inside/among/beneath/amid, otherwise "with a backdrop of …" is used |
| `lighting` | `label, tags, prose` | "lit by *prose*" |
| `color-moods`, `cameras` | `label, tags` | Scene → Colour mood / Camera |
| `poses` | `prose, tags` | id = a sprite animation id (`idle`, `walk`, `slash`, …; see `data/catalog.json → animations`) |
| `directions` | `prose, tags` | ids `up`, `down`, `left`, `right` |

### Prompts

| Kind | Entry fields | Used for |
| --- | --- | --- |
| `models` | `label, quality, negQuality, size, cfg, steps, sampler, natural, comfySampler?` | Prompt → Model family. `natural: true` makes the positive prompt prose instead of tags |
| `negative-presets` | `label, tags` | Negative-prompt checkboxes. The id `style` pulls the art style's `neg` |
| `embeddings` | `label?` | Textual-inversion checkboxes. The id is the embedding name |
| `sizes` | `group, sizes: [[w,h]…]` | Size dropdowns |

### Appearance & character

| Kind | Entry fields | Used for |
| --- | --- | --- |
| `traits` | `label, section, options: { id: { label, prose, tags, neg? } }` | Character → Extra traits (scars, freckles, tattoos, aura…). `section`: `face` ("He has *prose*"), `body` ("He has *prose*"), `aura` ("He is surrounded by *prose*"), `style` (a full sentence; a leading "Their"/"They are" is matched to the pronoun) |
| `roles` | `label` | Role suggestions |
| `themes` | `label, slots: { slot: "regex" }` | Randomizer themes. The regex is matched case-insensitively against item names, and `"."` = any item |
| `character-presets` | `name, description, state` | ★ Presets → Examples. `state.slots` / `state.colors` are layered over the default character. Slot ids are `data/catalog.json` item ids |
| `slots` | `label, group, noun?, prob?, nounWords?, parent?` | One per sprite `type_name`. `parent` makes it a sub-part (trims, visors) |
| `groups` | `label, icon` | Appearance-tab sections |
| `species` | `match, species, tag, anthro` | Head item name → species. The first match by `order` wins |
| `expressions` | `prose, tags` | id = lower-case expression item name |
| `hair-tags` | `match, tags` | Hairstyle name → SD tags |
| `item-phrases` | map `"Name"` or `"slot:Name"` → phrase | Readable phrase for awkward item names. `""` hides the item from prose |
| `hair-phrases` | map cleaned name → phrase | Hairstyle prose |
| `color-words`, `skin-words`, `skin-tags` | map palette name → words | Colour vocabulary |
| `named-colors` | map name → `#rrggbb` | Naming raw hex colours |

### Integrations

| Kind | Entry fields | Used for |
| --- | --- | --- |
| `comfy-presets` | `name, desc, match?, loras?, file?, comfy?, prompt?` | ComfyUI → Presets. `match` auto-picks installed files by regex (`ckpt`, `unet`, `clip`, `vae`), and `file` loads a `workflows/` file. Workflows that have a `.meta.json` get a preset automatically |
| `llm-tasks` | Markdown, see below | LM Studio buttons |

## LLM tasks (`content/llm-tasks/*.md`)

Each file is one button in the LM Studio tab. `_system.md` is the default system prompt. The front matter is
JSON between `---` lines, and the body is the prompt template.

```markdown
---
{
  "id": "tavern-rumour",
  "label": "Tavern rumour",
  "hint": "A 3-sentence rumour the locals tell about this character.",
  "order": 70,
  "output": "text",
  "apply": "none"
}
---
Write a three-sentence tavern rumour about this character, in the voice of a gossiping innkeeper.
{{#if minor}}Keep it wholesome: the character is a minor.{{/if}}

CHARACTER SHEET:
{{sheet}}
```

| Field | Meaning |
| --- | --- |
| `output` | `text` streams prose. `json` uses structured output with `schema` |
| `schema` | A JSON Schema object, or `"$design"` for the catalog-constrained design schema |
| `join` | For json: fields joined as paragraphs into text. With structured output off, the task falls back to prose |
| `apply` | `none` · `description` (becomes the AI description) · `prompts` (`{positive, negative}` become the AI prompts) · `persona` (shown with an *Apply* button) · `identity` (name/role/personality/marks/backstory applied at once) · `design` (equips catalog items; needs `"$design"`) · `script` (a comic page `{ title, summary, panels: [{ shot, angle, desc, expression, action, location, bubbles: [{ speaker, type, text }], sfx }] }`: each panel gets ▶ Render, each bubble 🔊, and the page goes to the 📖 Comic tab. `shot` / `angle` values are listed in `app/story.js` → `SHOTS` / `ANGLES`) |
| `input` | `{ "label", "placeholder", "multiline"? }` adds a text box (`multiline: true` = a text area for pasted scripts). Its value is `{{input}}` |
| `images` | Images sent with the request, for vision models: `render` (newest render), `sprite` (the sprite preview), `ref` (the ComfyUI reference image `%REF_IMAGE%`). The button tells the user when one is missing |
| `speak` | Result fields that get a 🔊 Voicebox button. A field can be a string, a list of strings, or a list of `{ speaker, type, text }` bubbles (whisper / shout / thought / narration add their own delivery) |
| `then` | `{ "task", "field", "label" }`: a button that runs another task with one result field as its input. `"outline[].beat"` puts a button on every item of a list |
| `system`, `temperature`, `maxTokens` | Per-task overrides |

**Template variables:** `{{sheet}}` (character sheet JSON), `{{description}}`, `{{summary}}`, `{{positive}}`,
`{{negative}}`, `{{model}}` (family label), `{{modelId}}`, `{{natural}}`, `{{weights}}`, `{{weightInstruction}}`,
`{{detail}}`, `{{detailLength}}`, `{{minor}}`, `{{age}}`, `{{name}}`, `{{role}}`, `{{style}}`, `{{input}}`,
`{{structured}}`, `{{catalog}}` (every designable item and colour, which is large), and dotted paths such as
`{{sheet.species}}`.
**Syntax:** `{{var}}`, `{{#if var}}…{{else}}…{{/if}}`, `{{#unless var}}…{{/unless}}` (nestable).
