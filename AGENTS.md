# Agent guide

Context Compaction Threshold: an empirical calculator that replays real agent sessions, fits a compaction cost and time model, and publishes a static site (landing page plus one bilingual chart page per model). Methods, fixed rules and per-model statistics are in `docs/methodology.md` (Chinese: `docs/methodology.zh-CN.md`); read it before changing the analysis. Python 3 standard library only, no third-party packages.

## Layout

- `config/models.json`: profiles (model facts) and harnesses (how logs are collected). `config/pages.json`: all page text.
- `src/`: `analysis.py`, `harness_*.py`, `model_profile.py`, `render.py` (one template), `generate.py` (entry point). `tests/`: unittest.
- `data/<harness>/<profile>/`: committed sources, `compactions.json` (sanitized samples) and `result.json` (the only input of the pages). Paths are derived from the pair, never configured.
- `artifacts/`: generated pages only. Git-ignored, never committed.
- `docs/methodology*.md`: rules and statistics. Keep the English and Chinese versions in step.

## Private data (`.tmp/`)

- `.tmp/` is git-ignored. Raw logs live only in `.tmp/sessions/<harness>/<profile>/`, with the analysis-data README and manifest. They hold full conversations: never commit, publish, upload or move them outside `.tmp/`, and never print their content, ids or paths in output or reports.
- Task scratch goes in `.tmp/<task>/` and is deleted when the task is done. Run `git check-ignore` on a path before writing anything private there.
- Committed and generated files hold aggregates only (numbers, fitted coefficients, curves, sanitized samples). Review generated files before publishing results produced on another machine. Before every commit, grep `data/`, `docs/` and the generated pages for session ids and uuids, home paths, `.jsonl` and `sessionId`. The only expected hits are the GitHub link and the generic `~/.claude/projects/**/*.jsonl` glob in the docs.

## Fixed analysis rules

- Threshold grid (explanation: `docs/methodology.md` "Threshold grid"): the step is 2000 tokens for every profile, a project rule and not a per-model choice, and a test checks that every grid point is a multiple of 2000. Never choose a value yourself. The grid minimum is the smallest multiple of 2K at or above the smallest trigger that can be set; the maximum is the largest multiple of 2K at or below the maximum effective trigger (maximum setting minus the measured buffer). DeepSeek Flash on Codex keeps its published 64K to 900K axis. `autoCompactWindow` is always shown as whole thousands (trigger + buffer rounded to the nearest 1K). Every profile's grid starts above its post-compaction context (the analysis refuses one that does not, and the page says so). The axis maximum is the largest effective trigger (largest settable window minus the measured buffer) from an authoritative source. If it cannot be verified, leave the profile's axis maximum unset and ask the user; never choose a value. A test checks the published results against the grid start rule.
- The upper chart's axis shows percent change of cost relative to the central curve at the largest threshold, spanning only the cost line and its band with at most five equal round steps, both ends on ticks and 0 inside, so differences between triggers stay visible (baseline formula: `docs/methodology.md` "Relative units"). Pages never show US dollars (no secondary line, price caption or dollar text, in either language); absolute cost per 1M billed tokens with the historical billing mix lives only in `result.json` and the docs. Counts are normalized the same way (per 1M billed tokens) and time is a share of model request time (below); a number that scales with the amount of history is never shown as a result, only as a description of the data (sessions, requests, hours).
- Prices and context windows come from official sources, never from memory. An unknown fact becomes a question, not a guess.
- Moving or refactoring must not change numbers: compare hashes of `result.json` and the rendered pages before and after.
- Do not run an analysis in a way that overwrites committed `data/` files unintentionally; send new results elsewhere with `--output-dir` (the run then writes its fresh `compactions.json` there and leaves the committed samples untouched), or fit from a saved calibration with `--compactions FILE`. A new analysis uses the private frozen sessions and their manifests, including the recorded analysis-session exclusion, together with `--snapshot-at`. Never commit raw sessions, private manifests or generated HTML.
- How a run rewrites `compactions.json` (rows hold numbers only; how compactions are found: `docs/methodology.md` "How compactions are found and calibrated"):
  - Codex: every run replaces the `log-auto` rows and keeps hand-timed rows (DeepSeek keeps its 9 samples, source `native` or `session-derived`, as measured).
  - Claude Code: every run rebuilds the rows from the transcripts (source `transcript-auto` or `transcript-manual`), fits from them in memory and writes the file only after the fit succeeds.
  - A profile that borrows another's samples (`borrow_calibration`, for example Sonnet 5.5 from Opus) uses the borrowed rows only at fit time and never copies them into its own file.

## Time share and model time

- Pages have two stacked charts with the same x axis and width: the upper one is cost only, the lower one is time (orange request-time share line and purple model-time line on one percent axis; axis range (`time_axis_max`), bands and the text layer's `legend_total` switch are in `docs/methodology.md` ("Request duration, model time and relative units")). The orange line is a share of model request time: an agent's compaction-request seconds divided by its own total request seconds (compaction requests included), pooled across sessions as sum over sum. Request duration fields, replay and bootstrap adjustment, and the DeepSeek slope (edit only the profile's `request_slope`): `docs/methodology.md`. Tool execution and user time are never included. There is no idle-gap or wall-clock concept; do not reintroduce one.
- Request duration per harness is defined in `docs/methodology.md` ("Timing from the logs"); keep both harnesses and both languages of that section in step with the code.
- Codex summary size `G` is the constant mean (harness setting `summary_grows_with_input` false); Claude Code uses `G = g0 + g1 * C`.

## Page text

Page text lives only in `config/pages.json`, in English and Simplified Chinese, in plain human tone. Chinese text has no English sentences mixed in. Do not hard-code text in `src/render.py` (the two language names on the switch are the only exception). To change copy or layout, edit `config/pages.json` and `src/render.py`, then regenerate; never edit generated HTML. On the landing page, cards stay compact: the harness at the top right and a muted, regular-weight cheapest-trigger line; card descriptions and Claude window-setting rows are omitted so both languages fit below 900px of content height at a 1920px viewport width. The page body says only what the reader needs to act; evidence and justification (sources, reasons, fit details) go in the collapsed details section or in `docs/methodology*.md`.

## Adding a profile or harness

- Profile: copy a profile in `config/models.json`; set model name prefixes, prices, window, threshold range, labels. For a harness whose logs lack compactions, add `data/<harness>/<profile>/compactions.json`; a profile with few own compactions can set `borrow_calibration`. Add its page text layer in `config/pages.json`, run the analysis, commit `data/<harness>/<profile>/`, and add the profile to the tests.
- Harness: add `src/harness_<name>.py` with a collector, register it in `src/harness.py`, add the harness in `config/models.json` and its page layer, and cover it in `tests/`.

## Validation

- `python3 -m unittest discover -s tests -p 'test_*.py'`.
- `python3 src/generate.py --render-only` in a clean copy without `.git`, `.tmp` and `artifacts/`; then `node --check` on each page script.
- The privacy grep above.

## Deploy and git

- Pushing `main` makes Cloudflare Pages run `python3 src/generate.py --render-only` and publish `artifacts/`. No Cloudflare tooling is needed for updates.
- Changing Pages settings needs the user's Pages-only API token in `~/.config/cloudflare/`; never print or copy it.
- A push to `main` publishes the site; commits are fine. If `git push` disconnects, retry with `git -c http.version=HTTP/1.1 push`.
