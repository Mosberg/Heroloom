# Recipe: add an appearance trait

**Goal:** an appearance detail that has no sprite layer (freckles, scars, tattoos, glowing eyes, an aura, a
weathered condition). It appears as a select in Character → Extra traits.

1. Scaffold it with `npm run new -- traits <id> --label "<Label>"`, or add an entry to an existing pack in `content/traits/`.
2. Choose a `section`. It decides the sentence that wraps the prose:
   - `face`: "He has **a pale scar slashing across one cheek**."
   - `body`: "She has **bold tribal tattoos winding down the arms**."
   - `aura`: "They are surrounded by **drifting motes of arcane light**."
   - `style`: a complete sentence, e.g. "Their gear is dusty and travel-worn." A leading "Their" or "They are" is
     adjusted to the character's pronouns.
3. Each option needs `label` (UI), `prose` (the fragment) and `tags` (SD tags). `neg` is optional.
   Options are alternatives, so the user picks one per trait. Make a second trait to allow combinations.
4. Keep it visual and non-sexual. Phrase the prose so it works for any body type.
5. Run `npm run validate && npm test`. The smoke test checks that every option's prose lands in the description
   and every tag lands in the prompt.
