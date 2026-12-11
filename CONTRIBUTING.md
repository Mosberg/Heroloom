# Contributing to Heroloom

Thanks for helping! Heroloom is by [Mosberg](https://github.com/Mosberg). Contributions are welcome under the
project's MIT license.

## Most contributions are data

New art styles, backgrounds, traits, themes, example characters, prompt families, LLM tasks and ComfyUI
workflows are **files**, not code:

```
npm run new -- list                                 what you can add
npm run new -- styles art-nouveau --label "Art nouveau" --author "Your Name (https://github.com/you)"
npm run validate && npm test                        must pass
```

The step-by-step recipes in [prompts/agents/](prompts/agents/) work for humans and AI agents alike.
See [content/README.md](content/README.md) and [workflows/README.md](workflows/README.md).

## Code changes

- Read [AGENTS.md](AGENTS.md) first: it covers the architecture map, rules and commands.
- Use vanilla ES modules with no new dependencies. Keep the app working from static files served by `serve.mjs`.
- Run `npm test`, `npm run validate` and, for UI changes, `npm run test:ui` (the server must be running).
- Logic lives twice: in `app/*.js` and in the Python studio (`heroloom/`). Port your change with
  [prompts/agents/port-to-python.md](prompts/agents/port-to-python.md) and run `npm run test:py`
  (`pip install -r requirements.txt` first). It compares both generators on hundreds of characters.
- Don't touch `assets/` unless you are adding sprite art. Keep its per-item credits and licenses intact.

## Pull requests

Keep each PR focused, describe what changed and how you tested it, and include a screenshot for UI changes.
Brand images come from `brand/make_brand.py` (`npm run brand`): change the script, not the PNGs.
Credit yourself in the `author` field of any content or workflow files you add.
