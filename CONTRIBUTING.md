# Working on Yes Coach!

For anyone changing the app, human or AI. Read this before the first edit. The short version: edit `src/yes-coach.html`, rebuild, run the tests, open a pull request to `main`.

## What to edit and what not to

| Edit this | Never by hand |
|---|---|
| `src/yes-coach.html`: the whole app (markup, CSS, JavaScript) in one file | `index.html`: generated from it by `build.py`. Your edit is lost on the next build |
| `tools/i18n/extra.json`: new translations | `i18n/*.json`: generated from the files in `tools/i18n/` |
| `web.js`, `tickets.js`: sign-in, storage and the feedback tab | |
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

It builds, then runs the Node unit tests and the end-to-end suites in `tests/e2e/` (headless Chrome through Python Playwright, with Supabase faked in memory; Chrome is expected at `/usr/bin/google-chrome`), in parallel, but only the end-to-end suites a change can affect: `tests/run.py` compares with `origin/main` (it stops if the base does not exist; `--base REF` names another; a failed `git fetch` prints a warning and compares with the `origin/main` you already have), and `tests/affected-map.json` says which suites ran which lines of the app (`tests/e2e/cover.py` records that with Chrome's own code coverage). A changed line selects the suites that ran it (a line shorter than 12 characters, such as `return 0;`, is not recorded, so it is placed by the lines around it, else the broad set); new code is judged by the lines around it; start-up and data code runs a small broad set; a change to the page's markup, the test setup (`harness.py`, `build.py`, the runner) or a file the map does not know runs everything. `sh tests/run.sh --list` shows the selection and why, `--quick` fits the selection into about two minutes (the tests the change belongs to most first; it names what it left out), `--all` runs everything, `--map` rebuilds the map from scratch, every suite whole (do that after big refactors, on a quiet machine, at `-j5` or less; about 9 minutes; it is not a gate). A green run refreshes the map for the suites that ran, so commit `tests/affected-map.json` with your change. Splitting a suite over workers (`YC_SHARD`, set by the runner) is opt-in: only the suites named in `SPLIT_OK` in `tests/run.py`, each seen passing in every part of a full run, are split, and only when they take 40 seconds or more (parts of about 20 seconds, at most 3). `NEVER_SPLIT` names the suites that must not be: `e2e_fuzz` (its scenarios are time-boxed random runs, so parts would change what a seed replays) and the ones that crashed split (`gentle`, `tickets`, `tickets2`, `tickets3`, `progression`, `restalert`, `strava`) or fail whole (`onboard`). Add a suite to `SPLIT_OK` only after a full run with it split, and take it out when it fails split. A suite in `SPLIT_OK` that fails split and passes whole is also kept whole in the map (`noshard`; `--map` keeps that list). The split is a pure function of the durations in the map, and equal lengths run in name order. The browser is Playwright's light headless shell when it is installed (`YC_BROWSER=chrome` for full Chrome). A suite that fails among others gets one more go, whole and alone, at most three at a time. If it passes, the run says so, prints what the first attempt failed on, names every suite that `passed only on retry` and ends with `passed, but N only on retry` instead of `all passed`. The cause is not established (a slow machine, a clock edge and a real flaky check look the same), so look into it. `--strict` turns it into a failure (exit 1): use it for the final run before a pull request. A suite (browser or Node) passes only if it exits 0, prints a summary line in one of the formats the suites use (`passed N failed 0`, `N … checks passed`, `progression ok, N groups`, the `pass`/`fail` lines of `node:test`, unittest's `Ran N tests`), reports no failure and ran at least one check; no output, zero checks or a failure is red. A process that runs over 15 minutes counts as failed, and a failed Node test prints its own output. A change to `tests/run.py` runs everything, so `--all` stays complete. The runner's own unit tests are `tests/test_run.py` (run with the Node tests; `python3 tests/test_run.py` alone). The runner also works on Windows (no CPU line there). Run `--all` before a release or when the selection feels too thin. It must be green before a pull request. One check, `e2e_search` "with an Undo toast", fails now and then on its own. The suites that never call `session()` or `session_ok()` from `tests/e2e/harness.py` (`captcha`, `confirmlink`, `consent`, `landing`, `pages`) record no coverage, even if they import the harness, so `STATIC` in `tests/run.py` says which files select each; a new suite like that needs an entry there (`tests/test_run.py` fails without one). A suite that mixes `session()` with contexts of its own (`langonly` has a `STATIC` entry for that reason) records coverage only for the `session()` part.

If you touch `supabase/functions/mcp/`, `rest-push/` or `strava/`, their suites also run with `run.sh` (they are fast); on their own:

```bash
node --experimental-strip-types --no-warnings supabase/tests/mcp.test.mjs
node --experimental-strip-types --no-warnings supabase/tests/rest-push.test.mjs
node --experimental-strip-types --no-warnings supabase/tests/strava.test.mjs
```

Rules for tests:

- A change that breaks a test is a regression to fix, not a test to delete. Several tests guard the layout on purpose: the bottom bar fitting six labels in all six languages, neighbouring blocks never sharing a tint, nothing scrolling sideways on a phone.
- Tests find things by id and class (`#btn-start`, `#wz-go`, `#tab-feedback`, `.blk`). If you rename one, update the tests in the same change.
- New behaviour gets a test. `tests/e2e/harness.py` has the fake backend and `session(...)`, which also takes a fixed clock and a language.
- No test may reach the internet or a real account. The harness blocks outside requests, and the suites check that none were tried.

## Design

- **Colours come from tokens** at the top of the file (`--bg`, `--paper`, `--ink`, `--ink-soft`, `--line`, `--faint`, `--pop`, `--blk-a`, `--blk-b`, the `--c-*` body-part colours). Do not hard-code hex values in rules. Dark mode has its own values, written twice: in the `prefers-color-scheme` block and in `:root[data-theme="dark"]`. Change both.
- **Phone first.** The bottom bar is used below 64rem and a sidebar from there up. Check 360, 390 and 430 px wide, and at least one other language than English. German and French labels are the longest.
- **Touch targets** are at least 44 px. Controls keep the app's slanted look (`skewX(-14deg)`); text is written in sentence case and uppercased by CSS, so never type labels in capitals.
- **Blocks.** Each function or option on a page sits in a `.blk` panel. `toneBlocks()` alternates the two tints over the visible blocks. A new section is a new `.blk`.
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
