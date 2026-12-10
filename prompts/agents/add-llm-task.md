# Recipe: add an LM Studio task (prompt)

**Goal:** a new button in the LM Studio tab that sends a templated prompt plus the character sheet to the local
LLM and shows or applies the result.

1. Scaffold it with `npm run new -- llm-tasks <id> --label "<Label>"`. This creates `content/llm-tasks/<id>.md`.
2. Front matter (JSON between `---` lines):
   - `output: "text"` for free prose (streams), or `"json"` with a `schema` (JSON Schema, `additionalProperties: false`,
     every property listed in `required`). Small local models follow schemas well.
   - `apply`: `none` (just show), `description`, `prompts` (schema with `positive` and `negative`), `persona` /
     `identity` (`name`, `role`, `personality`, `marks`, `backstory`), or `design` (`"schema": "$design"`).
   - `input: { "label": "…", "placeholder": "…" }` adds a text box whose value is `{{input}}`.
   - Optional: `temperature`, `maxTokens`, `system` (otherwise `_system.md`), and `order`.
3. Body: the instruction. Always include the character sheet (`{{sheet}}`) and say exactly what to return.
   The available variables are listed in `content/README.md`. Use `{{#if minor}}…{{/if}}` for age-appropriate wording.
4. Run `npm test`. It renders every template and fails on unrendered `{{…}}` or a json task without a schema.
5. Try it live: with LM Studio running, open the LM Studio tab and click the button. Set Reasoning to `none` for
   Qwen 3.x models.
