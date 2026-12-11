// Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
// Single source of truth for every kind of drop-in content under content/<kind>/.
// Used by: build-catalog (validate + compile → data/content.json), new.mjs (scaffold), the JSON Schemas in
// schema/content/ (editor autocompletion) and the docs. To add a NEW kind: add it here, then read it in
// app/vocab.js → applyContent().

const str = (description, extra = {}) => ({ type: "string", description, ...extra });
const num = (description, extra = {}) => ({ type: "number", description, ...extra });
const int = (description, extra = {}) => ({ type: "integer", description, ...extra });
const bool = (description) => ({ type: "boolean", description });
const regex = (description) => ({ type: "string", format: "regex", description: `${description} (JavaScript regular expression source, matched case-insensitively)` });
const obj = (properties, required = [], extra = {}) => ({ type: "object", properties, required, additionalProperties: false, ...extra });
const strMap = (description) => ({ type: "object", additionalProperties: { type: "string" }, description });
const order = int("Sort position (lower first). Optional.");
const disabled = bool("true removes an entry with this id that an earlier file defined.");

const tagged = (what, withNeg = false, withProse = true) => obj({
  label: str(`Name shown in the UI for this ${what}.`),
  tags: str("Comma-separated Stable Diffusion tags added to the positive prompt (may be \"\")."),
  ...(withProse ? { prose: str("Phrase used in the written description, e.g. \"lit by warm torchlight\" (may be \"\").") } : {}),
  ...(withNeg ? { neg: str("Comma-separated tags added to the negative prompt when this is selected.") } : {}),
  order, disabled,
}, ["label", "tags"]);

const withProps = (o, props) => ({ ...o, properties: { ...o.properties, ...props } });

export const KINDS = {
  // ------------------------------------------------------------------ scene & style
  styles: { group: "Scene & style", doc: "Art styles (Scene & Style → Art style). `group` sorts them into the select's sections, `modifiers` adds style-modifier selects, and `image` is the preview (by default content/styles/previews/<id>.webp, made by `npm run previews`).",
    entry: withProps(tagged("art style", true), {
      group: str("Section of the Art style select, e.g. \"Photo\", \"Painting\", \"Anime\". Styles without one are listed first."),
      modifiers: { type: "array", uniqueItems: true, items: { type: "string", pattern: "^[a-z0-9]+(-[a-z0-9]+)*$" }, description: "Ids of content/style-modifiers selects shown with this style (shot, colour, effect, genre…), in display order." },
      image: str("Preview image: a path from the repo root or an https URL. Left out, the build uses content/styles/previews/<id>.webp when that file exists."),
    }),
    example: { label: "Ukiyo-e woodblock", tags: "ukiyo-e, woodblock print, flat colors, bold outlines", prose: "rendered as an ukiyo-e woodblock print", neg: "3d render, photo, gradient shading" } },
  "style-modifiers": { group: "Scene & style", doc: "Extra selects a style can offer under Art style (shot, colour grading, effect, genre…). A style opts in by listing the id in its `modifiers`. The chosen option's tags follow the style tags.",
    entry: obj({
      label: str("Select label, e.g. \"Shot\"."),
      options: { type: "object", description: "option id → { label, tags }", additionalProperties: obj({ label: str("Option label."), tags: str("SD tags added after the style tags.") }, ["label", "tags"]) },
      order, disabled,
    }, ["label", "options"]),
    example: { label: "Era", options: { victorian: { label: "Victorian", tags: "victorian era" }, roaring20s: { label: "1920s", tags: "1920s" } } } },
  framings: { group: "Scene & style", doc: "Shot framings (full body, portrait, turnaround…).", entry: tagged("framing"),
    example: { label: "Knees up", tags: "knees up", prose: "framed from the knees up" } },
  backgrounds: { group: "Scene & style", doc: "Backgrounds / settings.", entry: tagged("background"),
    example: { label: "Sky islands", tags: "floating islands, waterfalls, clouds, blue sky", prose: "on a floating island high above the clouds" } },
  lighting: { group: "Scene & style", doc: "Lighting setups.", entry: tagged("lighting"),
    example: { label: "Stained-glass glow", tags: "stained glass light, colorful light beams", prose: "colored light pouring through stained glass" } },
  "color-moods": { group: "Scene & style", doc: "Colour-mood tags.", entry: tagged("colour mood", false, false),
    example: { label: "Sepia", tags: "sepia tone, vintage" } },
  cameras: { group: "Scene & style", doc: "Camera angles.", entry: tagged("camera angle", false, false),
    example: { label: "Over the shoulder", tags: "over the shoulder shot" } },
  poses: { group: "Scene & style", doc: "Description/tags per sprite animation id (walk, slash, …). Ids must be animation ids from data/catalog.json → animations.",
    entry: obj({ prose: str("Description phrase, e.g. \"running at full stride\"."), tags: str("SD tags."), order, disabled }, ["prose", "tags"]),
    example: { prose: "running at full stride", tags: "running, dynamic pose" } },
  directions: { group: "Scene & style", doc: "Facing directions (ids: up, down, left, right).",
    entry: obj({ prose: str("Description phrase."), tags: str("SD tags."), order, disabled }, ["prose", "tags"]), example: { prose: "facing the viewer", tags: "front view" } },

  // ------------------------------------------------------------------ prompts
  models: { group: "Prompts", doc: "Prompt families / checkpoint conventions (Prompt → Model family).",
    entry: obj({
      label: str("Name in the UI."), quality: str("Quality tags prepended to the positive prompt."), negQuality: str("Quality tags for the negative prompt."),
      size: { type: "array", items: { type: "integer" }, minItems: 2, maxItems: 2, description: "Default [width, height]." },
      cfg: num("Default CFG / guidance."), steps: int("Default steps."), sampler: str("Default A1111 sampler label (Euler a, DPM++ 2M Karras, …)."),
      natural: bool("true = the model reads natural language (positive prompt is written as prose)."),
      comfySampler: { type: "array", items: { type: "string" }, minItems: 2, maxItems: 2, description: "Optional ComfyUI [sampler_name, scheduler] default." },
      order, disabled,
    }, ["label", "quality", "negQuality", "size", "cfg", "steps", "sampler", "natural"]),
    example: { label: "My SDXL finetune", quality: "masterpiece, best quality", negQuality: "worst quality, low quality", size: [832, 1216], cfg: 6, steps: 28, sampler: "DPM++ 2M Karras", natural: false } },
  "negative-presets": { group: "Prompts", doc: "Toggleable negative-prompt groups (Prompt → Negative prompt).",
    entry: obj({ label: str("Checkbox label."), tags: str("Comma-separated negative tags. The special id \"style\" pulls the selected art style's neg tags."), order, disabled }, ["label", "tags"]),
    example: { label: "No text", tags: "text, letters, caption, speech bubble" } },
  embeddings: { group: "Prompts", doc: "Negative textual-inversion embeddings offered as checkboxes. The id is the embedding name.",
    entry: obj({ label: str("Optional display label."), order, disabled }), example: { label: "EasyNegativeV2" } },
  sizes: { group: "Prompts", doc: "Size presets, grouped (Prompt / ComfyUI → Size).",
    entry: obj({ group: str("Group heading."), sizes: { type: "array", items: { type: "array", items: { type: "integer" }, minItems: 2, maxItems: 2 }, description: "[[width, height], …]" }, order, disabled }, ["group", "sizes"]),
    example: { group: "Phone wallpapers", sizes: [[1080, 2340], [1170, 2532]] } },

  // ------------------------------------------------------------------ appearance & character
  slots: { group: "Appearance", doc: "Vocabulary per equipment slot (sprite type_name). Ids must be type_names from data/catalog.json → slots.",
    entry: obj({
      label: str("Slot label in the UI."), group: str("Group id (see content/groups)."), noun: str("Noun appended when an item name lacks one (\"Cat\" + \"tail\")."),
      prob: num("Randomizer base probability 0–1.", { minimum: 0, maximum: 1 }), nounWords: { type: "array", items: { type: "string" }, description: "Words that count as already containing the noun." },
      parent: str("Parent slot id for sub-parts (trims, visors…)."), order, disabled,
    }, ["label", "group"]),
    example: { label: "Tail", group: "body", noun: "tail", prob: 0.06 } },
  groups: { group: "Appearance", doc: "Appearance tab sections.", entry: obj({ label: str("Section title."), icon: str("Emoji."), order, disabled }, ["label"]), example: { label: "Magic", icon: "✨", order: 140 } },
  "item-phrases": { group: "Appearance", doc: "Readable phrase per sprite item. Key: item name (\"Iverness cloak\") or \"slot:Name\" for one slot. Value: phrase without colour/article. \"\" hides the item from descriptions.",
    map: true, entry: { type: "string" }, example: { "Iverness cloak": "Inverness cape coat", "shoes:Armour": "plate armour sabatons" } },
  "hair-phrases": { group: "Appearance", doc: "Description phrase per cleaned hairstyle name (lower-case).", map: true, entry: { type: "string" }, example: { mop: "shaggy mop-top" } },
  "hair-tags": { group: "Appearance", doc: "Rules turning hairstyle names into SD tags.", entry: obj({ match: regex("Matched against the hairstyle name."), tags: str("Tag added when it matches."), order, disabled }, ["match", "tags"]), example: { match: "mohawk|hawk", tags: "mohawk", order: 100 } },
  species: { group: "Appearance", doc: "Species detection from the selected head item name (first match by order wins).",
    entry: obj({ match: regex("Matched against the head item name."), species: str("Description noun."), tag: str("SD tags."), anthro: bool("Anthropomorphic animal head (adds muzzle sentence, allows fur)."), order, disabled }, ["match", "species", "tag"]),
    example: { match: "dragon", species: "dragonborn", tag: "dragonborn, dragon head, scales", anthro: true, order: 150 } },
  expressions: { group: "Appearance", doc: "Expression phrases; id = lower-case expression item name (\"happy\", \"closed eyes\").",
    entry: obj({ prose: str("e.g. \"a warm, happy smile\"."), tags: str("SD tags."), order, disabled }, ["prose", "tags"]), example: { prose: "a sly, knowing smirk", tags: "smirk" } },
  "color-words": { group: "Appearance", doc: "Readable names for palette colour keys (\"bluegray\" → \"blue-gray\").", map: true, entry: { type: "string" }, example: { bluegray: "blue-gray" } },
  "skin-words": { group: "Appearance", doc: "Skin descriptions per body palette name (\"light\" → \"fair\").", map: true, entry: { type: "string" }, example: { light: "fair" } },
  "skin-tags": { group: "Appearance", doc: "SD tag per body palette name.", map: true, entry: { type: "string" }, example: { light: "pale skin" } },
  "named-colors": { group: "Appearance", doc: "Named colours used to describe raw hex palettes.", map: true, entry: { type: "string", pattern: "^#[0-9a-fA-F]{6}$" }, example: { teal: "#008080" } },
  traits: { group: "Appearance", doc: "Extra appearance traits that are not sprite layers (freckles, scars, tattoos, aura…). Shown in Character → Extra traits.",
    entry: obj({
      label: str("Select label."), section: str("Where it reads in the description: face, body, aura or style."),
      options: { type: "object", description: "option id → { label, prose, tags }", additionalProperties: obj({ label: str("Option label."), prose: str("Description fragment, e.g. \"a dusting of freckles\"."), tags: str("SD tags."), neg: str("Optional negative tags.") }, ["label", "prose", "tags"]) },
      order, disabled,
    }, ["label", "section", "options"]),
    example: { label: "Tattoos", section: "body", options: { tribal: { label: "Tribal arm tattoos", prose: "bold tribal tattoos winding down the arms", tags: "tribal tattoo, arm tattoo" } } } },
  roles: { group: "Appearance", doc: "Role / class suggestions (Character → Role).", entry: obj({ label: str("Role text."), order, disabled }, ["label"]), example: { label: "airship captain" } },
  themes: { group: "Appearance", doc: "Randomizer themes: per slot, a regex the randomizer prefers.",
    entry: obj({ label: str("Theme name."), slots: { type: "object", additionalProperties: { type: "string", format: "regex" }, description: "slot type_name → regex on item names (\".\" = any item, i.e. just make the slot likely)." }, order, disabled }, ["label", "slots"]),
    example: { label: "Necromancer", slots: { clothes: "robe", weapon: "scythe|staff|wand", hat: "hood", cape: "tattered", necklace: "." } } },
  "character-presets": { group: "Appearance", doc: "Example characters in ★ Presets. `state` is a partial character state (see schema/character.schema.json → state).",
    entry: obj({ name: str("Preset name."), description: str("Short description."), state: { type: "object", description: "Partial state merged over the default character." }, order, disabled }, ["name", "state"]),
    example: { name: "Village healer", description: "Kind herbalist", state: { bodyType: "female", identity: { role: "village healer" } } } },

  // ------------------------------------------------------------------ integrations
  "comfy-presets": { group: "Integrations", doc: "ComfyUI generation presets (ComfyUI → Presets).",
    entry: obj({
      name: str("Button title."), desc: str("Button subtitle."),
      match: { type: "object", description: "Auto-pick installed files: ckpt / unet / clip / vae → regex.", additionalProperties: { type: "string", format: "regex" } },
      loras: { type: "array", items: obj({ match: regex("LoRA filename"), model: num("Model strength."), clip: num("CLIP strength.") }, ["match"]) },
      file: str("Optional workflows/… file to load as custom workflow."),
      comfy: { type: "object", description: "Partial ComfyUI settings (see app/integrations.js COMFY_DEFAULTS)." },
      prompt: { type: "object", description: "Partial Prompt-tab settings: model, steps, cfg, sampler, width, height, seed." },
      order, disabled,
    }, ["name", "desc"]),
    example: { name: "Z-Image square", desc: "1024² Z-Image Turbo", match: { unet: "z.?image" }, comfy: { loader: "zimage", workflow: "builtin" }, prompt: { model: "zimage", width: 1024, height: 1024, steps: 8, cfg: 1 } } },
  "llm-tasks": { group: "Integrations", markdown: true, doc: "LM Studio tasks: Markdown files with a JSON front-matter block. Every file becomes a button in the LM Studio tab. `_system.md` is the default system prompt.",
    entry: obj({
      id: str("Unique id (defaults to the file name)."), label: str("Button title."), hint: str("Button subtitle."),
      output: { type: "string", enum: ["text", "json"], description: "text = stream prose; json = structured output with `schema`." },
      schema: { type: ["object", "string"], description: "JSON Schema for structured output, or \"$design\" for the catalog-enum design schema." },
      join: { type: "array", items: { type: "string" }, description: "json → text: join these fields as paragraphs." },
      apply: { type: "string", enum: ["none", "description", "prompts", "persona", "design", "identity", "script"], description: "What to do with the result. script = a comic page script ({ title, panels: [{ shot, angle, desc, expression, action, location, bubbles, sfx }] }): each panel can be rendered in ComfyUI, voiced with Voicebox and laid out on a comic page." },
      input: obj({ label: str("Input label."), placeholder: str("Placeholder."), multiline: bool("true = a multi-line text box (for pasting a script or long notes).") }, [], { description: "Show a text input; its value is {{input}} in the template." }),
      images: { type: "array", items: { type: "string", enum: ["render", "sprite", "ref"] }, description: "Images sent with the request (needs a vision model): render = newest image in Renders, sprite = the current sprite preview, ref = the ComfyUI reference image (%REF_IMAGE%). The task is skipped with a hint when an image is missing." },
      speak: { type: "array", items: { type: "string" }, description: "Result fields that get a 🔊 button (Voicebox). A field may hold a string or a list of strings." },
      then: obj({ task: str("Id of the follow-up task."), field: str("Result field whose text becomes the follow-up task's input."), label: str("Button label.") }, ["task", "field"], { description: "Offer a button that runs another task with one field of this result as its input." }),
      system: str("Optional system prompt for this task only."),
      temperature: num("Optional temperature override."), maxTokens: int("Optional max_tokens override."),
      author: str("Who wrote the task."), order, disabled,
    }, ["label", "output"]),
    example: null },
};

// workflows/*.meta.json sidecars
export const WORKFLOW_META = obj({
  name: str("Display name."), description: str("What it does."),
  family: str("Prompt family id (content/models) applied when loaded, e.g. zimage, illustrious."),
  mode: { type: "string", enum: ["txt2img", "img2img"], description: "img2img workflows get the sprite preview uploaded as %INIT_IMAGE%." },
  output: { type: "string", enum: ["image", "video", "audio"], description: "What the workflow saves (default image). Videos and audio play in the Renders gallery." },
  tags: { type: "array", items: { type: "string" } },
  recommended: obj({ width: int("Width."), height: int("Height."), steps: int("Steps."), cfg: num("CFG."), denoise: num("Denoise for img2img.") }),
  requires: { type: "object", description: "Model files the workflow needs, per folder (checkpoints, diffusion_models, text_encoders, vae, loras, upscale_models, latent_upscale_models, …).", additionalProperties: { type: "array", items: { type: "string" } } },
  overrideSampling: bool("true = Prompt-tab steps/CFG/sampler override the workflow's own."),
  images: { type: "object", description: "Labels/hints for reference-image placeholders the workflow uses (POSE_IMAGE, REF_IMAGE, END_IMAGE).", additionalProperties: obj({ label: str("Label in the ComfyUI tab."), hint: str("Help text.") }) },
  author: str("Who made the workflow (name or URL)."),
  order,
}, ["name", "description"]);

// ------------------------------------------------------------------ mini JSON-schema validator (subset used above)
export function validate(schema, value, path = "$", errors = []) {
  if (!schema) return errors;
  const types = Array.isArray(schema.type) ? schema.type : schema.type ? [schema.type] : null;
  const typeOf = (v) => (Array.isArray(v) ? "array" : v === null ? "null" : Number.isInteger(v) ? "integer" : typeof v);
  if (types) {
    const t = typeOf(value);
    if (!types.some((x) => x === t || (x === "number" && t === "integer"))) { errors.push(`${path}: expected ${types.join("|")}, got ${t}`); return errors; }
  }
  if (schema.enum && !schema.enum.includes(value)) errors.push(`${path}: must be one of ${schema.enum.join(", ")}`);
  if (typeof value === "string") {
    if (schema.pattern && !new RegExp(schema.pattern).test(value)) errors.push(`${path}: does not match ${schema.pattern}`);
    if (schema.format === "regex") { try { new RegExp(value, "i"); } catch (e) { errors.push(`${path}: invalid regex (${e.message})`); } }
  }
  if (typeof value === "number") {
    if (schema.minimum !== undefined && value < schema.minimum) errors.push(`${path}: below ${schema.minimum}`);
    if (schema.maximum !== undefined && value > schema.maximum) errors.push(`${path}: above ${schema.maximum}`);
  }
  if (Array.isArray(value)) {
    if (schema.minItems !== undefined && value.length < schema.minItems) errors.push(`${path}: needs ≥ ${schema.minItems} items`);
    if (schema.maxItems !== undefined && value.length > schema.maxItems) errors.push(`${path}: allows ≤ ${schema.maxItems} items`);
    if (schema.items) value.forEach((v, i) => validate(schema.items, v, `${path}[${i}]`, errors));
  }
  if (value && typeof value === "object" && !Array.isArray(value)) {
    for (const r of schema.required || []) if (!(r in value)) errors.push(`${path}: missing "${r}"`);
    for (const [k, v] of Object.entries(value)) {
      if (k === "$schema" || k === "$comment") continue;
      if (schema.properties?.[k]) validate(schema.properties[k], v, `${path}.${k}`, errors);
      else if (schema.additionalProperties === false) errors.push(`${path}: unknown property "${k}"`);
      else if (typeof schema.additionalProperties === "object") validate(schema.additionalProperties, v, `${path}.${k}`, errors);
    }
  }
  return errors;
}

/** JSON Schema for a whole content file of a kind (pack or single entry) */
export function fileSchema(kind) {
  const K = KINDS[kind];
  const entries = { type: "object", additionalProperties: K.entry, description: K.map ? "key → value" : "id → entry" };
  return {
    $schema: "https://json-schema.org/draft/2020-12/schema",
    $id: `content/${kind}.schema.json`,
    title: `content/${kind}`,
    description: `${K.doc} A file holds either { "entries": { id: entry } } or a single entry with an "id".`,
    oneOf: [
      { type: "object", properties: { $schema: { type: "string" }, $comment: { type: "string" }, author: { type: "string", description: "Who made this file (name / URL)." }, entries }, required: ["entries"], additionalProperties: false },
      ...(K.map ? [] : [{ ...K.entry, properties: { ...K.entry.properties, id: { type: "string" }, $schema: { type: "string" }, $comment: { type: "string" }, author: { type: "string", description: "Who made this file (name / URL)." } }, required: ["id", ...(K.entry.required || [])] }]),
    ],
  };
}
