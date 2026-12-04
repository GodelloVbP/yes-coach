# Shared brief for every audit agent (read first)

## The app
Yes Coach! is a free, ad-free workout tracker with food logging. A static site on GitHub Pages; accounts and data in Supabase.
Phone first: bottom bar below 64rem, sidebar above. Six languages (en, nl, es, de, fr, it). Tabs: Train, Plan, Progress, Food, Exercises, Settings, Feedback.
It also has an AI side. (1) An MCP connector (`supabase/functions/mcp/index.ts`) that lets the person's own AI app (Claude) read their plan, log and notes, change their plan, log sets and log meals. (2) Text the app writes for an AI: the plan wizard, "Fix my plan" and adjust requests, and a copy-and-paste step. (3) The same source file runs as a claude.ai artifact, where `window.claude.use(...)` gives it a built-in AI and storage.

## Read these before you judge anything
- `README.md`, `CONTRIBUTING.md`: architecture, build, tests, design and connector rules.
- `DESIGN_RULES.md` (R1 to R11), `DESIGN_AUDIT.md`, `TEXT_AUDIT.md`: an earlier design and text audit. Check what was fixed since, and don't re-report the same finding unless it is still there. If it is still there, say so and cite the earlier row.
- `PLAN_MAKER.md`: the plan check and progression design.
- `src/yes-coach.html` is the whole app (about 10,800 lines: markup, CSS, JS). `index.html` is built from it. Never edit either.

## What "no tracking" means here

Yes Coach! promises no analytics, no third-party trackers and no ads. It does not promise to keep no data: storing people's workouts, plans and food so the app works for them is the point of the app, and the owner does not look into accounts. Earlier reviews (this one included, and the ChatGPT and DeepSeek second opinions) treated stored data and server logs as a privacy problem in itself. That is out of scope. A finding about data belongs here only when data goes somewhere the person did not choose, or the privacy page says something the app does not do.

## Hard rules
- **Read-only on the repository.** Don't edit, create or delete any tracked file. Don't run `build.py`, `tests/run.sh` or `make_dicts.py`, and don't commit. Write only inside `audit/` (your report, plus your own scripts and screenshots under `audit/shots/<your-number>/` and `audit/work/<your-number>/`).
- **Running the app:** the e2e harness (`tests/e2e/harness.py`) serves the built `index.html` with Supabase faked in memory, in headless Chrome through Python Playwright (installed). Use it in your own scripts: `sys.path.insert(0, '/home/user/yes-coach/tests/e2e'); from harness import *`. Look at `tests/e2e/e2e_train.py` for seeding (`Backend()`, `be.docs.append(...)`), `serve()` and `session(pw, be, uid, scenario, width=..., lang=..., clock=...)`. **Set the environment variable `YC_PORT` to your own port** (given in your task) so parallel agents don't collide. You can run any single existing `tests/e2e/e2e_*.py` file the same way, with `YC_PORT` set. The harness blocks the internet; that is wanted.
- Screenshots: deviceScaleFactor 1, phone width 390 unless you test another width. Save them under `audit/shots/<your-number>/` and look at them (the Read tool shows images). Judge what is on screen, not only the code.
- Don't use the `mcp__mcp_yes_coach__*` write tools (add_sets, remove_sets, log_meals, save_*, set_schedule, answer_note, create_exercise, remove_*). They act on the owner's real account. Only the agent told it may use the read-only ones may use them.
- Web research: use WebSearch ("standard" mode first) and the web-fetch agent type if you have it. Cite the URL for every claim about another app. If you can't verify a claim, mark it unverified. Don't invent features of other apps.

## The report
Write it to `audit/<your-number>-<topic>.md`. Structure:
1. **Summary**: the 5 to 10 things that matter most, one line each, most important first.
2. **Findings**: one row or entry each, with: id (e.g. T-07), severity (**P0** broken or loses data, **P1** hurts a common flow, **P2** friction or inconsistency, **P3** polish), where (`file:line`, screen, selector, screenshot path), what is wrong, the evidence (what you saw or measured), a concrete recommendation, and a rough effort (S/M/L).
3. **Keep**: what works well and must not be lost in a redesign.
4. **Not checked**: what you could not test and why.

Style: plain, direct English. No filler, no hype, no "seamless", "robust", "delve", "leverage", "elevate", "comprehensive". Disagree with the existing design where you have reason to; say what the reason is. A finding without evidence is a guess; label guesses as such. Quality over count: 25 solid findings beat 80 thin ones.

When you finish, reply with the report path and your summary section only.
