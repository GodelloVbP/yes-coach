# Working on Yes Coach!

For anyone changing the app, human or AI. Read this before the first edit. The short version: edit `src/yes-coach.html`, rebuild, run the tests, open a pull request to `main`.

## What to edit and what not to

| Edit this | Never by hand |
|---|---|
| `src/yes-coach.html`: the whole app (markup, CSS, JavaScript) in one file | `index.html`: generated from it by `build.py`. Your edit is lost on the next build |
| `tools/i18n/extra.json`: new translations | `i18n/*.json`: generated from the files in `tools/i18n/` |
| `web.js`, `tickets.js`: sign-in, storage and the feedback tab | |
| `privacy.html`, `connect.html`, `consent.html` and their `pages.css` | the `Content-Security-Policy` line in those three: `build.py` writes it |
| `supabase/functions/mcp/index.ts`: the AI connector | |

`src/yes-coach.html` also runs unchanged as a claude.ai artifact, where `window.YC_WEB` is not set and there is no Supabase. Code that only makes sense on the website belongs behind a `window.YC_WEB` check or in `web.js`.

After every change to the source:

```bash
python3 tools/i18n/make_dicts.py
```

```bash
python3 build.py
```

Commit the regenerated `index.html` and `i18n/*.json` with your change. When a merge conflicts in a generated file, do not resolve it by hand: resolve the source files, then regenerate.

## Tests

```bash
sh tests/run.sh
```

It builds, then runs the Node unit tests and the end-to-end suites in `tests/e2e/` (headless Chrome through Python Playwright, with Supabase faked in memory; Chrome is expected at `/usr/bin/google-chrome`), in parallel, but only the end-to-end suites a change can affect: `tests/run.py` compares with `origin/main`, and `tests/affected-map.json` says which suites ran which lines of the app (`tests/e2e/cover.py` records that with Chrome's own code coverage). A changed line selects the suites that ran it; new code is judged by the lines around it; start-up and data code runs a small broad set; a change to the page's markup, the test setup (`harness.py`, `build.py`, the runner) or a file the map does not know runs everything. `sh tests/run.sh --list` shows the selection and why, `--quick` fits the selection into about two minutes (the tests the change belongs to most first; it names what it left out), `--all` runs everything (about 4 minutes on 4 cores), `--map` rebuilds the map from scratch (do that after big refactors; a few minutes longer). Recording makes a suite half as slow again, so a run records only the suites that are new or changed since the map (`--record` for all it runs); commit `tests/affected-map.json` with your change. Files with independent scenarios are split over workers (`YC_SHARD`, set by the runner); a file whose scenarios hand state to each other says `WHOLE = True` at the top, or is noticed (it fails split and passes whole) and kept whole in the map. The browser is Playwright's light headless shell when it is installed (`YC_BROWSER=chrome` for full Chrome). A suite that fails among others gets one more go alone and is reported as a timing flake if it passes. Run `--all` before a release or when the selection feels too thin. It must be green before a pull request. One check, `e2e_search` "with an Undo toast", fails now and then on its own.

If you touch `supabase/functions/mcp/`, `rest-push/` or `strava/`, their suites also run with `run.sh` (they are fast); on their own:

```bash
node --experimental-strip-types --no-warnings supabase/tests/mcp.test.mjs
node --experimental-strip-types --no-warnings supabase/tests/rest-push.test.mjs
node --experimental-strip-types --no-warnings supabase/tests/strava.test.mjs
```

Rules for tests:

- A change that breaks a test is a regression to fix, not a test to delete. Several tests guard the layout on purpose: the bottom bar fitting its labels in all six languages (five; six in the old menus), neighbouring blocks never sharing a tint, nothing scrolling sideways on a phone.
- Tests find things by id and class (`#btn-start`, `#wz-go`, `#tab-feedback`, `.blk`). If you rename one, update the tests in the same change.
- New behaviour gets a test. `tests/e2e/harness.py` has the fake backend and `session(...)`, which also takes a fixed clock and a language, and `visitor(...)` for someone who is not signed in. Do not write a second setup next to them.
- **Keep a suite fast.** Starting the app is most of what a suite costs (0.7 processor seconds each time). `session` already opens the app on Train, so do not load the page again: `on_train(page)` waits for it, `config={...}` changes a setting of `config.js`, `init=` runs a script first and `at=` opens another address. Several widths of one screen are one start with `page.set_viewport_size`. Scenarios should not hand state to each other, so that the runner can split the file.
- **Animations are off** (the phone "asks for less movement"). A suite about movement sets `harness.MOTION = True`, one scenario takes `motion=True`, and `YC_MOTION=full` turns them on everywhere.
- **Two sets of menus.** `newMenu` in `config.js` picks the menus of 22 December 2026 or the ones from before (now `'try'`: old for everyone, new on a device that turned it on; see README), and such a device can switch back under More, Appearance, Menus. The tests run the new menus unless you say otherwise. The code asks `M2` (CSS: `.menu2`). As long as both exist, a change has to work in both: `YC_MENU=old sh tests/run.sh --all` runs everything in the old menus. In a test, reach a setting with `open_more`, `open_fold` and `open_tab`; they know both.
- **Two looks.** On top of the new menus, `newLook` picks the design of December 2026 (code: `L2`, CSS: `.look2`, one block at the end of the styles, page by page) or the one from before. `YC_LOOK=old sh tests/run.sh --all` runs the new menus with the old look. `tests/e2e/e2e_look.py` guards the new one: one orange button on Train, contrast, tap size, 200% text, and no movement when the phone asks for less; `e2e_redesign.py` walks through its pages.
- No test may reach the internet or a real account. The harness blocks outside requests, and the suites check that none were tried.

## Design

- **Colours come from tokens** at the top of the file (`--bg`, `--paper`, `--ink`, `--ink-soft`, `--line`, `--faint`, `--pop`, `--blk-a`, `--blk-b`, the `--c-*` body-part colours). Do not hard-code hex values in rules. Dark mode has its own values, written twice: in the `prefers-color-scheme` block and in `:root[data-theme="dark"]`. Change both.
- **Phone first.** The bottom bar is used below 64rem and a sidebar from there up. Check 360, 390 and 430 px wide, and at least one other language than English. German and French labels are the longest.
- **Touch targets** are at least 44 px. Controls keep the app's slanted look (`skewX(-14deg)`); text is written in sentence case and uppercased by CSS, so never type labels in capitals.
- **Parts of a page.** In the new design a part starts with its heading, without a box around it; see "The parts a page is made of" in DESIGN_RULES.md. In the old one each part sits in a `.blk` panel and `toneBlocks()` alternates the two tints. A new section is a new `.blk`: the new design takes the box away.
- **Less text.** Say a thing once, where it is used. The onboarding review found screens of 140 to 190 words too long; aim for a headline and one short line.
- **Nothing from outside.** The Content Security Policy only allows this site and Supabase. No CDN scripts, web fonts, remote images or analytics. `build.py` adds the hash for every inline script, so a new inline script needs nothing extra, but an external one will not load.

## Text and translations

The app is written in English and translated on screen by `i18n.js`, by exact string match.

- Every new or reworded string needs nl, es, de, fr and it entries in `tools/i18n/extra.json`, keyed by the English string. Dynamic text uses `{0}`, `{1}`. Follow `tools/i18n/RULES.md`.
- Changing an English sentence orphans its translation, so update the key and the five translations together.
- Strings that are assembled from pieces at run time translate badly. Prefer one complete sentence with placeholders.
- Without translations the string shows in English in the other languages. The build does not fail on this, so check.

## The connector (AI access)

- Tool descriptions are plain statements. The connector test rejects directives (always, never, must, should, call this). A tool name is allowed as a fact ("remove_sets takes these ids", "previous can be sent back to save_training_day"). Keep tools/list plus the server instructions small (the test caps them): every chat carries them, so say a thing once, in the place it belongs.
- Foods and plans written by an AI go through database policies in `connector.sql`. Changing which paths a connected app may write means changing that file too.
- Merging a pull request only updates the website (GitHub Pages). The connector is a separate Supabase Edge Function. After changing `supabase/functions/mcp/index.ts`, it has to be deployed by the owner:

```bash
supabase functions deploy mcp --project-ref qazvzhhoalkyyasakphs --no-verify-jwt
```

  The same goes for `supabase/functions/rest-push/index.ts` (`supabase functions deploy rest-push --project-ref qazvzhhoalkyyasakphs --no-verify-jwt`) and `supabase/functions/strava/index.ts` (the same with `strava`).

  Changed `connector.sql`, `schema.sql`, `tickets.sql`, `push.sql` or `strava.sql`? They need to be run again in the Supabase SQL editor. Say so at the top of the pull request.

## Pull requests

- Branch from `main`, one topic per pull request, squash-merge into `main`. Pages deploys from `main`.
- Add a line to the `CHANGELOG` in `src/yes-coach.html` (and its translations) for anything a user can see.
- Put anything only the owner can do (a deploy, SQL, a Supabase setting) at the top of the description.
