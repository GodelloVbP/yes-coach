# Rules for every implementation agent (read first)

You fix a set of audit findings in Yes Coach!. Read `CONTRIBUTING.md`, `DESIGN_RULES.md`, `tools/i18n/RULES.md` and `audit/00-OVERVIEW.md` first, then the report rows named in your task (`audit/0N-*.md`), which hold the evidence and file:line references. Line numbers in the reports are from commit 8bb4d01 and may have moved a little.

You work in your own git worktree on your own branch. Other agents change other parts of the same files at the same time, and their work is merged after yours. So:

- **Touch only what your task needs.** No reformatting, no renames outside your scope, no drive-by refactors. Small, local diffs merge cleanly.
- **Commit source files only.** Never commit `index.html`, `i18n/*.json` or `tests/affected-map.json`: build them to test, then `git checkout -- index.html i18n tests/affected-map.json` before each commit. They are regenerated once after the merge.
- **Translations:** every new or changed visible string needs nl, es, de, fr and it. Put them in `tools/i18n/extra/<your-topic>.json` (same shape as `tools/i18n/extra.json`: `{"English": {"nl": …, "es": …, "de": …, "fr": …, "it": …}}`), never in `extra.json` itself. `make_dicts.py` reads that folder. Follow the glossaries `tools/i18n/gloss_*.md`. One whole sentence with `{0}` placeholders, never glued pieces. Separate singular and plural strings.
- **No CHANGELOG lines** in `src/yes-coach.html`. Put the line you would add (English, user-facing, short) in your final report instead.
- **Build and test:** `python3 tools/i18n/make_dicts.py && python3 build.py`, then run the suites your change touches directly (`YC_PORT=<your port> python3 tests/e2e/e2e_<name>.py`), the Node tests (`node tests/*.test.mjs`), and for the connector `node --experimental-strip-types --no-warnings supabase/tests/mcp.test.mjs`. You may also run `sh tests/run.sh --quick` (it picks its own ports). Before your last commit, run every suite your change can affect; `sh tests/run.sh --list` shows them. A broken test is a regression to fix, not a test to delete or weaken. If behaviour changes on purpose, update the test in the same commit and say so in the report.
- **New behaviour gets a test.** Each fixed bug gets a check that fails without the fix.
- **Design:** colour tokens, 44 px targets, `.blk` blocks, sentence case, check 360 px and German. Less text, not more.
- **Commits:** one commit per finding or small group, message in plain English saying what changed for the person, ending with these two lines:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`
  `Claude-Session: https://claude.ai/code/session_01NonLHJasxxKgoCogS3bTjH`
- **Don't push** and don't open pull requests. Don't deploy anything, don't touch the live account: the `mcp__mcp_yes_coach__*` tools are off limits.
- If a finding turns out wrong or not worth it once you are in the code, skip it and say why. If a fix needs a decision from the owner, make the conservative choice and say so.
- Style of code: follow the file. Comments are short and say why.

Final report (your reply): your branch name and `git log --oneline` of your commits; per finding id: done / skipped (why) / changed approach; tests run and their result; owner-only steps (deploy, SQL); the CHANGELOG lines you propose; anything another topic must know (for example a function you added that they could use).
