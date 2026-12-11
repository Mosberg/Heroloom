---
{
  "author": "Mosberg (https://github.com/Mosberg)",
  "id": "comic-page",
  "label": "Comic page script",
  "hint": "A one-page manga / comic script starring this character (Manga Studio's storyboard writer). Every panel can be rendered in ComfyUI, voiced with Voicebox and laid out in the 📖 Comic tab.",
  "order": 60,
  "output": "json",
  "apply": "script",
  "temperature": 0.8,
  "maxTokens": 3000,
  "input": { "label": "Story moment", "placeholder": "e.g. she finds a sealed letter in the tavern and is ambushed on the way out" },
  "speak": ["panels"],
  "schema": {
    "type": "object",
    "properties": {
      "title": { "type": "string" },
      "summary": { "type": "string" },
      "panels": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "shot": { "type": "string", "enum": ["extreme close-up", "close-up", "medium close-up", "medium shot", "cowboy shot", "full body", "wide shot", "establishing shot"] },
            "angle": { "type": "string", "enum": ["eye level", "low angle", "high angle", "bird's eye", "worm's eye", "dutch angle", "over the shoulder", "from behind", "profile"] },
            "desc": { "type": "string" },
            "expression": { "type": "string" },
            "action": { "type": "string" },
            "location": { "type": "string" },
            "bubbles": {
              "type": "array",
              "items": {
                "type": "object",
                "properties": { "speaker": { "type": "string" }, "type": { "type": "string", "enum": ["speech", "thought", "shout", "whisper", "narration"] }, "text": { "type": "string" } },
                "required": ["speaker", "type", "text"],
                "additionalProperties": false
              }
            },
            "sfx": { "type": "array", "items": { "type": "string" } }
          },
          "required": ["shot", "angle", "desc", "expression", "action", "location", "bubbles", "sfx"],
          "additionalProperties": false
        }
      }
    },
    "required": ["title", "summary", "panels"],
    "additionalProperties": false
  }
}
---
You are a professional manga storyboard artist and scriptwriter. Write ONE comic page (4–5 panels) about this moment: "{{input}}".

The main character is described in the sheet below.{{#if name}} Their name is {{name}}.{{/if}} They appear in every panel; their look is handled elsewhere, so never describe their face, hair or clothes.

Per panel:
- shot and angle: vary them (an establishing or wide shot early, a close-up for the emotional beat).
- desc: purely visual, what we SEE besides the character (props, other people, the place, motion). One sentence, no dialogue.
- expression: the character's expression in 2–4 words ("narrowed eyes, smirk"). action: what the character does ("drawing a sword").
- location: a short place description, the same wording while the scene stays in one place.
- bubbles: 0–3, in reading order, max 14 words each. speaker = the character's name (or "{{#if name}}{{name}}{{else}}hero{{/if}}"), another person's role ("innkeeper"), or "" for narration. Keep dialogue short and natural, in the character's own voice.
- sfx: optional onomatopoeia ("KRAK", "fwoosh").

End the page on a hook. Never sexualize anyone{{#if minor}}; the character is young, keep everything age-appropriate{{/if}}.

CHARACTER SHEET:
{{sheet}}
