# Recipe: keep the Python studio in step with a JS change

**Goal:** a logic change in `app/*.js` lands in `heroloom/*.py` too, so both studios produce identical output.
Content and workflow files need nothing: both studios read them.

1. Find the twin module. Most JS modules have one Python module with the same functions in snake_case:

   | JS | Python |
   | --- | --- |
   | `app/vocab.js` | `heroloom/vocab.py` |
   | `app/model.js` | `heroloom/model.py` |
   | `app/generator.js` | `heroloom/generator.py` |
   | `app/story.js` | `heroloom/story.py` |
   | `app/llm-tasks.js`, `app/llm-design.js` | `heroloom/llm_tasks.py`, `heroloom/llm_design.py` |
   | `app/integrations.js` | `heroloom/integrations.py` |
   | `app/preview.js` | `heroloom/sprite.py` (Pillow) |
   | `app/comic.js` (drawing) | `heroloom/comic.py` |
   | `app/wav.js`, `app/zip.js` | `heroloom/wav.py`, `zipfile` |
   | `scripts/build-catalog.mjs`, `build-content.mjs` | `heroloom/build.py` |
   | `app/app.js`, `app/integrations-ui.js` (behaviour) | `heroloom/studio.py`; the UI is `heroloom/web.py` |

2. Port the change line by line. Use `heroloom/jsutil.py` where JS semantics differ:
   `js_re` (ASCII `\b` / `\w`, like JS regexes), `js_round` (`Math.round`), `to_fixed` (`toFixed`), `js_str`
   (`String()`), and `icu_key` / `natural_key` (`localeCompare` sort order). Keep object key order as JS would:
   integer-like keys first (`build.js_object`). Avoid backslashes inside f-string expressions (Python 3.11).
3. If the change adds an output or a task field, extend `scripts/parity-dump.mjs` and `tests/parity.py` so it is
   compared.
4. Run `npm run test:py`. "parity: all N characters match" is the pass line, and any mismatch prints the first
   differing field. `tests/web_test.py` then checks the Python studio's pages and actions; add a check there for new
   UI behaviour (in `heroloom/web.py`).
5. Run `npm test` (and `npm run test:ui` for UI changes) to confirm the JS side still passes.
