You are reviewing an audit plan for Yes Coach!, a free, ad-free workout tracker with food logging (static web app on GitHub Pages, data in Supabase, six languages, phone first). It also has an MCP connector that lets the person's own AI (Claude) read their plan and log, change the plan, log sets and log meals, and it writes prompts for an AI (plan wizard, "Fix my plan", a copy-and-paste step). One person builds it; there is no budget and no team.

Ten review agents audited it (two researched competing apps, one researched AI integration, the rest tested the app in a browser, measured speed and checked the connector and the prompts). Below is the merged overview with a ranked list and a suggested order of work, followed by the summary of each of the ten reports. You cannot see the code; judge the plan, not the code.

What I want from you:
1. The 5 biggest mistakes in the priorities: what is ranked too high, too low, or should be cut. Say why.
2. What is missing: risks, user flows or opportunities the audit did not look at.
3. Any finding or recommendation you think is wrong or doubtful, and why.
4. Your answer to each of the six "Decisions only you can make", with one line of reasoning each.
5. Your own top 10 for the next month, in order, for one developer.

Be direct and specific. Disagree where you have a reason. Do not repeat the plan back to me. No more than about 1,200 words.

=====================================================================
OVERVIEW
=====================================================================
# Yes Coach! audit, December 2026: overview

Ten agents, ten reports (`audit/01` to `audit/10`), about 45,000 words. This page is the merged, ranked version. Each item points to the report row with the evidence. Nothing in the app was changed.

| # | Report | How it was done |
|---|---|---|
| 01 | Workout apps (Strong, Hevy, Fitbod, Boostcamp, Alpha Progression, RP, Liftosaur…) | Web search only: app stores and vendor sites were unreachable from here, so many claims about other apps are marked unverified |
| 02 | Nutrition apps (MyFitnessPal, Cronometer, MacroFactor, Lose It!, Yazio, AI loggers) | Same limit as 01 |
| 03 | AI integration and MCP | MCP spec read from its GitHub repo; Anthropic docs; vendor MCP docs mostly unreachable |
| 04 | Train and the workout | In the browser, 6 weeks of seeded history |
| 05 | First run, Plan, Exercises, progression | In the browser, new account and seeded plans |
| 06 | Food and Progress | In the browser, 160+ food searches, 0 to 2 years of history |
| 07 | Settings, sign-in, translations, accessibility, layout | In the browser, six languages, axe-core, 320 px to desktop |
| 08 | Performance | Measured: Slow 4G and 4x CPU throttle, accounts up to 20,000 documents, the connector run locally |
| 09 | The connector (Claude → app) | Read-only live tools on the owner's account; writes against the local fake |
| 10 | The text the app writes for an AI (app → Claude) | Every prompt rendered with real data; 14 crafted bad answers pasted back |

## What I checked myself, and three corrections

Checked against code or source and confirmed: parallel `add_sets` losing a set (read, then number, then write, `index.ts:1327-1346`); one write re-rendering everything (`web.js:37` fires every subscriber); the adjust prompt keeping the split rule outside Fix mode (`src/yes-coach.html:7657`); "Upper" days never counting as trained (`:2816` skips kind `other`); the plan check saying "Nothing to fix." above a red Chest 8.5 (screenshot `shots/05/plan-check-mus.png`); the MCP 2026-07-28 changes (read the spec's own changelog); the two latest food-search PRs touching only the connector (`git show --stat` of #114 and #115).

Corrections to the reports:

1. **09 C-03 overstates.** It says the "Ask first / Change it" setting is ignored by the connector. That setting was never a connector rule: it only changes the wording of the "Review in Claude" prompt (`src/yes-coach.html:2241`). The real issue is the label, which reads like a general rule ("Claude proposes plan changes and waits for my yes") while a plain "change my plan" chat is not affected. A wording fix (or returning the setting in `get_overview` so Claude can honour it), P2 not P1.
2. **05 F-01 overstates.** It says sign-up needs a confirmation email. Only if "Confirm email" is on in Supabase; the README says to keep it off, and `web.js:224` only asks when Supabase returns no session. Depends on the dashboard, not the code.
3. **07 P-01 and 08 P-11, "no offline start", are a design choice, not a bug.** `sw.js` says in its first lines that it caches nothing on purpose, so nobody is stuck on an old version. Whether a cold start in a basement gym is worth a caching worker is a decision (below).

## The pattern behind many findings: the same logic in two or three places

Several of the worst findings are the same problem. The app, the connector and the prompts each carry their own copy of a rule, and they have drifted:

| Rule | App | Connector | Prompts | Effect |
|---|---|---|---|---|
| Food search | Word match on food names (`paintHits`) | Partial matches with `not_matched`, size ladders, `size_varies` (#114, #115) | n/a | "a large cookie" works through Claude and returns nothing in the app (06 F-02) |
| Next weight ("up") | `progression.js`: big-jump rule asks for extra reps; hard effort holds | `last + step`, no big-jump or effort rule | Review prompt promises "the weight you would expect" | Claude puts 8 kg dumbbells to 10 kg; the app would have held (10 E-02) |
| Last load | Working sets | `last_load` = heaviest set on a ramp | n/a | Lat pulldown 59 instead of 55; "up" gives 61 (09 C-18) |
| Plan rules | `plancheck.js` | Copy of `plancheck.js` (synced, tested) | Written again in prose | The prompt rules can drift; the check itself cannot |
| Weight steps | Learned from the log | Learned from the log | Fixed 2.5 / 5 / 2 kg list | "5 kg for barbell leg lifts" exists only in one prompt (10 A-08) |

`plancheck.js` already shows the fix: one file, copied into the function by a sync script, with a test that the copy matches. Do the same for food search (a `foodsearch.js`) and for the next-weight rule (`progression.js` into the function). That closes four rows of this table and stops new drift.

## Fix first: things that are wrong (P1, small effort)

These lose or corrupt data, or show something false. Most are S.

| # | What | Where | Report |
|---|---|---|---|
| 1 | Two `add_sets` calls at once for one exercise: one set is lost, both say "added" | `index.ts:1327-1346` | 09 C-01 |
| 2 | A retried `add_sets` or `log_meals` logs everything twice | `index.ts:1282`, `1457` | 09 C-02 |
| 3 | "dips 3x10 at 20" is logged as Assisted dips (20 kg of assistance); "deadlift" as Romanian deadlift, without asking | `findExercise` `index.ts:1054-1067` | 09 C-05 |
| 4 | `set_schedule` rewrites About-you days per week, drops `per_week`, overwrites the app's undo on a second call, and writes the whole root document from a stale read | `index.ts:1237-1264` | 09 C-10 |
| 5 | `save_training_day` clamps sets to 8, cuts 14 exercises to 12 and defaults missing reps to 10, silently | `index.ts:1168-1232` | 09 C-11 |
| 6 | UTC vs local dates: `get_overview.today` is UTC, `add_sets` accepts tomorrow, a session can be created as finished | `index.ts:1084`, `1316` | 09 C-12 |
| 7 | Half reps (7.5, 9.5 are in the real log) refused by `add_sets` | `index.ts:1352` | 09 C-13 |
| 8 | Adjust prompt tells the AI to rebuild the split ("three full-body days") for a person who asked about one lift | `:7657` | 10 A-01 |
| 9 | Pasted plan: unknown exercises dropped, Dutch weekdays replaced by defaults, "135 lb" saved as a target, all silently | `cleanPlan` `:7811-7821` | 10 B-02, B-03 |
| 10 | Paste-back parser takes first `{` to last `}` and gives the same wrong advice for every failure | `:8319` | 10 B-01 |
| 11 | Signed out while using the app (expired session, password changed): sets stay "Kept on this phone" for ever, no "sign in again" | `web.js:276-283` | 07 S-01 |
| 12 | Delete account: a fast double-tap deletes | `web.js:249-259` | 07 S-04 |
| 13 | Warm-up ticks start the full working rest and count in the header (1/17) | Train | 04 T-01 |
| 14 | "Upper", "Full body" and other non push/pull/legs days always show "New / not trained yet" | `:2816` | 04 T-02 |
| 15 | Plan check: "Nothing to fix." above red Chest 8.5 (10-16) | `planCheckCard` `:9589` | 05 F-11 |
| 16 | Food search: nothing shown while 1 MB of tables loads; if the load fails, every search looks like "no match" until reload | `loadFoodDb` `:6389` | 06 F-01 |
| 17 | Absurd default portions logged in one tap: turkey 3375 g, water 14 ml, crisps 1 g | Food result rows | 06 F-03 |
| 18 | Fix my plan sends 11 warnings with the 1 error | `fixRequest` `:7825` | 10 A-03 |
| 19 | "1 sets logged." (open since the last audit, G6) | `:2665`, `:8873` | 07 C-02 |
| 20 | `connect.html`, `consent.html`, `connector.sql` and README promise "the database says no, whatever the app tries", but a connected token may overwrite the root document or a whole session | `connector.sql:11-17` | 09 C-07, C-08, C-22 |

Item 20: the wording fix is S. A database trigger that enforces it is L.

## Speed (measured, 08)

On a mid-range phone profile (4x CPU, Slow 4G). Behaviour stays the same, so the tests should only move where they read things that become lazy.

| # | What | Now | After (measured on a patched copy unless noted) | Effort |
|---|---|---|---|---|
| P-01 | One write fires all 9 subscribers: 9 full Train renders and 1,162 deep clones per ticked set | 370 to 410 ms per tick (2 years of data) | 114 to 120 ms | S |
| P-02 | Progress recomputes the whole merged log twice per exercise | 2.57 s (30 exercises, 2 years) | 0.71 s | S |
| P-03 | Settings rebuilds the full AI export text on every open and every refresh | 2.1 s | about 0 (build on Copy) | S |
| P-04 | 13 scripts load one after another; the data request starts at 2.9 s | Train usable 4.9 s | 3.3 s with preload; more with one bundle and d3 deferred | M |
| P-05 | Non-English pages stay blank until a 90 KB dictionary arrives (no-cache) | first paint 3.2 s (nl) vs 0.74 s (en) | about 0.75 s, estimate | M |
| P-06 | The whole account is downloaded at start and on every return to the app | 1.76 MB and a 325 ms task per return (2 years) | a few KB with `updated_at` delta sync, estimate | L |
| P-07 | Food tables load on the second typed letter; indexing is a 0.5 s task | 2.28 s to first result | prefetch on tab open; precompute words at build | M |
| P-10 | No version in script, JSON and dictionary URLs: old and new files can mix for 10 minutes after a release | | `?v=<build>` in `build.py` | S |

Connector (08 §5, 09 C-09, C-14): the tool list plus instructions cost about 7.5k tokens in every chat; `get_sessions` with `detail:true, limit:60` returns about 35k tokens; `get_exercise_history` reads 378 KB to return 0.5k tokens. Cap detail results, read only what is returned, and cut the repeated text in the descriptions (weight step is explained five times).

Tests (08 §6): 35 to 43% of the slow suites is fixed `wait_for_timeout`; the fake backend ignores `offset`/`limit`, so an account of 1,000+ documents hangs it (and no test covers paging).

## The connector and its instructions (03, 09)

The tool design is already better than most production servers: titles and all four hints on every tool, errors that say what to do and "Nothing was saved", names resolved with a refusal when ambiguous, database policies as the boundary, nutrients read from the tables instead of typed by the AI. What to change:

1. **Missing answers Claude needs** (09 C-06, C-04): `next_day` in `get_overview` (Claude now has to work out the rotation, and gets it wrong easily); an `edit_training_day` for one exercise (today "swap squats for leg press" means resending two whole days, and any field not echoed back is lost); a `previous` version from `save_training_day` and `set_schedule` so "undo that" works for the plan as it does for sets and meals.
2. **Instructions** (03 A-01, 09 C-09): about 1,000 tokens, mostly food edge cases that are already in `search_foods` and its result notes. Rewrite to a short page: what the tools are for, which one first, how they relate, the undo paths, measured vs estimated. Strava's instructions in this session are a fair model of length.
3. **The CONTRIBUTING rule on descriptions** (03 A-03, 09 C-23): "no directives" matches Anthropic's guidance, keep it. "No other tool names" is stricter than any source found and keeps Claude from being told the undo path. Allow tool names as facts ("remove_sets takes these ids"). `get_overview` already starts with "Start here.", which breaks the rule anyway.
4. **Protocol** (03 A-04, verified): the server lists up to `2025-06-18`. Revision `2025-11-25` is additive (S). Revision `2026-07-28` removes `initialize`, requires `server/discover`, a `resultType` on every result and `ttlMs`/`cacheScope` on lists. Claude negotiates an older version today (the connector works in this session), so this is about being ready, not a break. M.
5. **`structuredContent`** next to the text result (03 A-05), S. MCP prompts that reuse the app's own AI text as one-tap starters in Claude (03 A-06), M.
6. **Sign-in text** (09 C-08): the consent page leaves out the food log and saved foods from what can be read, and is English only.

## The text the app writes for an AI (10)

Beyond rows 8 to 10 and 18 above:

- **A person with the connector still gets copy and paste** (E-01, P1). With Claude connected, the adjust and Fix screens show only "Copy the request / Use this answer" with a 21 kB request. They should lead with "Ask Claude" (a short connector request, like `reviewPrompt`) and keep copy and paste second.
- **Size** (A-05): the plan request is about 6,000 tokens, 70% of it the full 304-exercise library, and it is sent again in full for the fix round. Send only the exercises that fit the person's equipment, or let the AI name exercises and match them in the app (`libMatch` exists).
- **The example answer** teaches the wrong thing (A-02): it shows a barbell bench at target "60" in a prompt that says never guess loads, and for home users that exercise is not in their list. Use placeholders.
- **The paste step** never says what to do between "Copy" and "Use this answer" (C-01). Three lines fix it; 10 R2 has them.
- 10 §4 has full rewrites of the plan request, the paste-step text and the review prompt.

## Screens (04, 05, 06, 07)

Worth doing, by screen. P2 unless marked.

- **Train:** unticking a set leaves the rest timer running (T-09); the done and finish screens give no duration, volume or exercise list, and celebrate 1 of 15 sets as "done" (T-05); up to 9 controls under every exercise, with "Use last time" and "Fill from last" meaning different things (T-06); the Today card and the day sheet repeat each other with two Start buttons (T-08); the red "back to back" warning never clears (T-03, P1); no +/- weight stepper, so a changed weight is 2 taps and typing (04 counts).
- **First run and Plan:** the plan preview is about 260 words with "Start training" below the fold and two choices before the plan is visible (05 F-03, P1); the Replace picker says "Add" on every row, lists all 304 exercises, does not name what is replaced and clears the target (F-27); import builds a 3-day gym plan from defaults without saying so (F-07); the wizard's "+8 more" is not a control (F-08); "I will build my own" leaves Plan with no empty state (F-06).
- **Food:** wrong variant first (cucumber cooked, potato → sweet potato, oat milk → goat milk; F-04); portion names Dutch in every language ("stuks", "opscheplepel"; F-05); the own-food form says "optional" and then refuses an empty field (F-06); no recent foods on an empty search box, and "Same as yesterday" only on an empty day (02 R-04).
- **Progress:** opens on 1 month, hiding long histories (P-03); empty states draw three blocks (P-01, old G5); body-part tabs wrap to a second row (P-02, old R8).
- **Translations** (07): spoken text (aria) is mostly English in the other five languages (I-01, P1); glued sentences break grammar ("Calendrier de le dernier mois", "1 Sätze in 1 Trainings"; I-03); "Account", "Sign out" and the Feedback title are English everywhere (I-04, I-05, P1); decimals show a point in nl, de, fr, es, it (I-07); `privacy.html` and `connect.html` are English only (S-09).
- **Accessibility** (07): good basics, two contrast failures in 25 axe runs. Fix `aria-pressed` on radios, labels that do not start with the visible text, and the 200% text-zoom break of the workout screen and bottom bar (A-01 to A-03).
- **Still open from the earlier design audit** (07 consistency table): G1 three looks for one choice, G3 rare actions as loud as common ones (↑ ↓ ✕), G5 empty screens, G7 "Shoulder: go light" on 89 rows, V3 six names for the Feedback page.

## How it compares with other apps (01, 02)

Ahead:
- **Free.** Hevy caps free users at 4 routines and about 3 months of stats; Strong at 3 routines; Alpha Progression charges for its progression suggestions; Boostcamp users complain about the rest timer and plates behind Pro. Yes Coach! gives all of these away. Nothing on the landing page says so (01 §9).
- **Progression with a reason line**, weight steps learned from the log, assisted and pin machines handled. Ahead of the paid versions (01 §5).
- **Rotation that survives missed days** (01 §2).
- **Food from official tables via the AI**, raw vs cooked, RIVM household portions, calories hideable while macros count (02).
- **The connector itself.** Only one other free tracker was found with anything like it, and that claim is unverified (01).

Gaps worth closing, by value for effort:

| Gap | Why | Effort |
|---|---|---|
| Recent and frequent foods on an empty search, "copy to today" per entry | The fastest path in MyFitnessPal and Lose It! (02 R-04) | S |
| Repeat a past workout from history | Common in Strong and Hevy; the ad hoc day code exists (01) | S |
| -15 s on the rest timer, a +/- weight stepper | Small, used every set (01, 04) | S |
| Sets per muscle per week in Progress, from logged sets | The plan check already counts it; Hevy sells it as Pro (01) | S-M |
| A "free here, paid elsewhere" line on the landing page | The strongest selling point is invisible (01) | S |
| Body-weight log and chart | Every competitor has it; protein per kg already uses a weight (01, 06 P-07) | M |
| Apple and Google sign-in | Email and password only today. Apple sign-in needs a paid Apple developer account | M |
| Named program templates in the wizard | Boostcamp, Liftosaur, RP. A curated 6 to 10, not a catalogue (01) | L |
| Packaged foods (Open Food Facts) or a visible "ask my AI to read this label" path | Generic tables only; no Dutch supermarket products (02 R-03) | S for the path, L for a database |

Not worth copying, from 01 and 02, and I agree: paywalls on basics, Fitbod-style generated sessions, social feeds on by default, soreness prompts after every workout, meal slots, photo logging as the headline, a user-submitted food database, adding exercise calories back to the allowance.

Where I disagree with a report: 02 ranks weekly adaptive calorie targets (MacroFactor) highly. It is a large feature that pulls the app toward calorie tracking, while the app has gone out of its way to let people switch calories off. I would leave it out unless you want the app to become a diet app.

## Decisions only you can make

1. **Open the gated features?** `config.js` `planCheckOnly` limits the plan check, Fix my plan, the easier week, the effort tap and the calendar link to one account, since at least mid-November. Everyone else has none of it. The check needs item 15 fixed before it opens.
2. **Offline start.** Keep "the service worker caches nothing" (nobody is ever stuck on an old version), or cache the app shell under a build key so the app opens in a gym with no signal.
3. **kg only, or kg and lb?** If the audience is the Netherlands and Europe, say "kg only" somewhere; if not, a unit setting is L.
4. **The CONTRIBUTING rule on tool names in descriptions:** relax as proposed above, or keep and move all workflow into the instructions.
5. **When to support MCP `2026-07-28`.** Not urgent while Claude negotiates an older version.
6. **Body weight, Apple/Google sign-in, program templates:** in scope or not.

## Suggested order, as pull requests

Each is one topic, as CONTRIBUTING asks.

1. **Connector correctness** (rows 1 to 7, 20 wording; C-18 `last_load`; C-15 error classes). Owner deploys the function; no SQL. S-M.
2. **Speed, quick ones** (P-01, P-02, P-03, P-10, food prefetch and loading state F-01). Needs `--all`, since `web.js` changes run everything. S-M.
3. **Train fixes** (T-01, T-02, T-03, T-09, G6 plural, T-05 summary). S-M.
4. **Plan answers and prompts** (A-01, A-02, A-03, B-01 to B-05, E-01 "Ask Claude" first, paste-step text). M.
5. **One food search** (`foodsearch.js` shared by app and connector with a sync test; then default portions, variant ranking, translated portion words). M-L.
6. **One next-weight rule** (`progression.js` into the connector; the review prompt follows it). M.
7. **Connector tools** (`next_day`, `edit_training_day`, `previous`, shorter instructions, the CONTRIBUTING rule, `structuredContent`). M.
8. **Translations and accessibility** (I-01, I-03, I-04, I-05, I-07, A-01 to A-03, S-01 sign-in-again, S-04 delete confirm). M.
9. **Load path** (preload or bundle, defer d3, dictionary without blank page). M.
10. **Old audit leftovers** (G1, G3, G5, G7, V3) and the plan preview (F-03). M.
11. **Gaps** from the comparison table, smallest first.

Owner-only steps along the way: deploy `mcp` after 1, 5, 6 and 7; run `connector.sql` again if a trigger is added for item 20.

=====================================================================
THE TEN REPORT SUMMARIES
=====================================================================

----- 01-research-workout-apps.md: 01 Research: how workout apps handle strength flows, compared with Yes Coach! -----

1. **Free is the selling point, and it is a real one.** Hevy caps free users at 4 routines, 7 custom exercises and about 3 months of stats; Strong caps at 3 routines; Boostcamp puts auto-progression, rest timer and plate calculator behind Pro (users complain about exactly this); Alpha Progression charges $12.99/mo for progression suggestions. Yes Coach! gives suggested weights, plate calculator, rest alerts, supersets, warm-ups, RIR, e1RM and CSV export free. Say so on the start page, with the competitor limits as the contrast. (S)
2. **Progression is the strongest part and it is explained.** The "why the weight moved" line (`progression.js:7-23`) matches what Alpha Progression and Boostcamp Pro sell, and most trackers (Strong, Hevy free) do not do at all. Keep it and show it more.
3. **Biggest gap: first run needs an email-and-password account before anything is logged** (`web.js:132`), with no Apple/Google sign-in and no try-first mode. Hevy offers Apple, Google and email on its first screen. Cost: people leave before the first set. (M)
4. **No body weight log.** Only `profile().weight_kg` exists (used for protein per kg, `src/yes-coach.html:6012`). Hevy, Alpha Progression (free tier body measurements) and most competitors chart body weight. It is the most obvious missing "Progress" item for a tool that already does food and calories. (M)
5. **No ready-made program library.** Boostcamp (free library), Liftosaur (61 programs free), RP (45+ templates), Hevy (preset routines) let a person pick a known program. Yes Coach! builds a plan from 3 questions or from the person's own AI. That is fast but gives people with a program in mind (5/3/1, PPL, GZCLP) no way to just start it. (L)
6. **Rest timer is good but not lock-screen aware.** Wake lock, vibrate, beep, +15 s, skip and a push alert exist. Missing against Hevy: the rest timer on the lock screen (Live Activity) and per-timer minus. The web app cannot do Live Activities; the push alert is the realistic equivalent. (S for minus, L for anything native)
7. **Per-muscle volume is only in the plan check, not in Progress.** Hevy gates "set count per muscle group" behind Pro; Yes Coach! already computes weekly hard sets per muscle for the plan (`src/yes-coach.html:9570-9620`) but Progress shows total volume and training days only. Showing the same number for what was actually logged is cheap and a differentiator. (S to M)
8. **The AI connector is unique in this field**, except Liftosaur, whose Premium reportedly includes an API and an MCP server (SensAI review, unverified). Nobody else lets the person's own AI log sets and change the plan on a free account. Lead with it for the audience that already uses Claude.
9. **Tracking RPE/RIR is optional and off by default**, which matches Alpha Progression's stance (progression works without RIR). Good. But RIR does not feed the suggestion except "close to failure", so the value of entering it is unclear to the user. (S)
10. **No Apple Watch / wrist logging, no Apple Health write.** Apple's own Workout app does not log sets and reps (it only added wrist logging inside paid Fitness+ Gym Strength, per 9to5Mac, beta). Strong and Hevy have watch apps with mixed reviews. As a web app, Yes Coach! should not chase this. Strava post-workout posting already exists.

---

----- 02-research-nutrition-apps.md: 02. Research: how food-logging apps work, compared with the Food tab of Yes Coach! -----

1. **The AI-via-connector bet is good, and Yes Coach! has a design edge nobody else has: the AI picks foods and amounts, the app reads the nutrients from a fixed table.** The NIH photo-app study (apps underestimated calories by about a third) and the ChatGPT-vs-dietitian studies show the error is in portion size and in the AI inventing numbers, not in food recognition. Yes Coach! avoids the second problem by design and marks guessed amounts as `est`. What is missing is the first problem: the app does not show the person how sure the log is, and the AI cannot tell a rough "a bowl of pasta" from a weighed 180 g. See R-01, R-02.
2. **The biggest gap is Dutch and EU packaged food.** NEVO and USDA SR Legacy are generic foods. SR Legacy has US brands from before 2018. There is no Albert Heijn, Jumbo, Lidl product. The AI can save a product with `save_custom_food` from a label or web page, but only when a person has an AI app connected, and each is a manual per-100 g entry. Every competitor that is strong in the EU (Yazio, FatSecret, MFP, Cronometer via Nutritionix) has barcode scanning. A person who eats packaged food without an AI app connected cannot log accurately. See R-03.
3. **No confidence, source or "check this" display for the person in the app.** MacroFactor shows each AI food in an editable plate before saving (vendor description). Yes Coach! stores `est` and shows `~` before the amount, which is good, but a connector-logged meal appears as already saved with no "AI guessed this" review step. See R-02.
4. **Copy yesterday exists but is narrower than it looks.** It appears only when the chosen day is empty (`fd-yday` is hidden once any entry exists, line 6229) and copies the whole day. MFP, Lose It!, Yazio and Cronometer all copy at meal or item level, and keep recent and frequent lists visible under the search box. Yes Coach! has no recents list at all in the UI; "recents" exist only as search ranking after the person types. See R-04.
5. **No meal slots and no per-meal grouping.** Free entries are fast and less fixated, and the connector's one-entry-per-meal with `items` is neat. But saved-meal reuse ("my usual breakfast") works, and the day list has no breakfast/lunch/dinner structure, so "what did I eat for lunch" and per-meal copy are not possible. This is a deliberate trade: on par with MacroFactor's free-form plate, behind everyone for people who want slots. See R-05.
6. **Targets are a one-time Mifflin-St Jeor estimate, not an adaptive one.** MacroFactor and Carbon update targets weekly from logged intake and weight trend. Yes Coach! already has both inputs (food log, body weight in About you, if the person keeps it up to date) but never closes the loop. This is the single biggest piece of coaching value missing from the Food tab. See R-08.
7. **The link between training and food is thin, but already ahead of MacroFactor's own claim.** `suggestIntake` uses training days per week and goal to set protein at 1.6 to 2.0 g/kg. MacroFactor says its workout app and nutrition app do not adjust each other automatically (help centre, via search summary). Yes Coach! can go further cheaply: show the training-day total on the Food day, put the day's plan in the connector's `get_food_day`, and offer a training-day kcal bump. See R-12, R-13.
8. **Calorie hiding is a real strength.** "Show calories in Food", the protein-only meter, the AI told "Calories are hidden", the `note` that stops the AI mentioning kcal. Cronometer allows hiding calories in the diary (search summary), MacroFactor appears to have no such setting (staff reply on Reddit, date unclear), MFP and Lose It! none that I could find. Keep it. Eating-disorder research gives a reason (R-14).
9. **Micronutrients are missing, and this is the usual reason lifters pick Cronometer.** NEVO has the data; the app builds only fibre and sugar. Not needed for a workout tracker's core, but fibre/iron/vitamin D/sodium are the ones people ask about. See R-10.
10. **Raw versus cooked handling is better than most.** Search results carry a `state` (raw/cooked) and the instructions tell the AI that the amount is the weight in that state. MFP and others are famous for raw/cooked confusion in user entries (source below is anecdotal). Yes Coach! is ahead here.

---

----- 03-research-ai-integration.md: 03 Research: AI integration standards vs the Yes Coach! connector -----

1. The tool design is already above the usual standard: every tool has a title and read/write/destructive annotations (index.ts:1038-1041, 1765), errors name the fix and say "Nothing was saved", writes take a name or id and refuse on ambiguity, and the database enforces the bounds (connector.sql), not the model.
2. The instructions (index.ts:25-48) are mostly food-domain detail and say nothing about role, order of use, or measured versus estimated. Strava's much shorter instructions do role and provenance; the MCP team's advice is "relationships between tools, operating patterns, limits". Rewrite shorter, with a workflow line. (A-01, A-02)
3. CONTRIBUTING's "no directives" half is right and matches Anthropic's review criteria. The "no other tool names" half is stricter than any standard I found, and it pushes all workflow knowledge into the instructions block, which clients may not inject the same way. Relax it for plain statements of fact. (A-03)
4. The server speaks only up to protocol `2025-06-18` (index.ts:17). Revision 2025-11-25 is additive. Revision 2026-07-28 removes `initialize` and `ping` and requires `server/discover`; the connector answers -32601 to a client that speaks only that. Unverified whether Claude uses it yet. (A-04)
5. No `structuredContent` or `outputSchema`: results are one JSON string in a text block (index.ts:50, 1769). The spec says to send both. (A-05)
6. No MCP prompts. The app already writes AI text (plan wizard, "Fix my plan"); the same text could be MCP prompts that show as one-tap starters in Claude. (A-06)
7. Sign-in: Supabase OAuth with dynamic client registration works today, but the 2026-07-28 spec deprecates DCR for Client ID Metadata Documents and Claude says to prefer CIMD at volume. Check whether Supabase offers CIMD. The consent page already shows the redirect host and warns for unknown hosts, as the spec requires. (A-08, A-09)
8. `connect.html:58` promises "Claude asks you before it changes anything". That is client behaviour driven by the hints and the user's settings, not something the server controls. Reword. (A-10)
9. `get_overview` description starts "Start here." (index.ts:1074): a directive that passes the test regex but breaks the app's own rule. Move it to the instructions. (A-03)
10. 21 tools and about 6.5k tokens of schema is acceptable. Merging the food-library tools would break the read/write split that review requires, so leave the split. (A-07)

----- 04-train-flow.md: 04 Train tab and workout journey -----

Counts (phone, plan loaded, history present):
- Start today's workout: **1 tap** from Train (Start Pull day), from a cold open too (the app opens on Train). On a rest day, "Start Upper day" is also 1 tap. A custom blank workout is 4 taps (Change today's workout, Custom workout, Start blank workout, then Add exercise and Add per exercise).
- Log one set, values as suggested: **1 tap** (the tick). Change the weight: tap field (it clears and shows the old value as placeholder), type, tick = 2 taps plus typing. No +/- stepper exists.
- Finish: **2 taps** (Finish, Yes finish) then 1 more (Done) to leave the finish screen. Finishing with 14 of 15 sets undone shows "Pull day done".
- Warm-ups: 1 tap to add (+ Warm-up), 1 per warm-up set.

Most important findings, in order:
1. T-01 (P1) Warm-up ticks start the full working rest timer and are counted in the progress numbers (1/17, chip 1/5).
2. T-02 (P1) The "Upper day" kind ("other") shows "New / not trained yet" in Change today's workout forever, and is sorted as the most rested.
3. T-03 (P1) The red "back to back" warning stays up for days already trained and on the rest day, and it is the only thing between the week strip and the calendar.
4. T-04 (P2) Second tab does not follow the first (stale counts and ticks, no refresh on focus).
5. T-05 (P2) Done card and finish screen say "1 sets" and "1 Working sets" and give no summary of the workout (duration, volume, exercises).
6. T-06 (P2) Under every exercise there are up to 9 controls and two note entries with near-identical labels.
7. T-07 (P2) French shows "last mar 24 nov": composed string is not translated. German rest bar label is clipped at 360 px.
8. T-08 (P2) Today card and the day sheet below it repeat each other (two Start buttons, same name).
9. T-09 (P2) Unticking a set leaves the rest timer running.
10. T-10 (P3) Finishing an empty custom workout leaves it "In progress" with a second Pull day card under it, and no word about why.

----- 05-plan-onboarding-exercises.md: Audit 05: first run, Plan tab, Exercises, progression -----

1. **P1 First run is short but the account wall is not.** After sign-up, a person needs 3 option taps + "Start training" + "Start workout" (5 taps) to reach a workout. Before that: landing, 2 fields, a human check, and a confirmation-email round trip (`web.js:224`) with no way to try anything first.
2. **P1 The plan preview is the first real drop-off point.** About 260 words and 1,100 px; "Start training" sits at y about 1,140 on a 900 px viewport. Three day cards of 5 exercises each, no sticky action, and the main decision (accept or change) is under a fold.
3. **P1 Plan check, Fix my plan, easier week and effort tap are invisible to all but one account** (config gate). Anything said about them below applies only once the gate opens.
4. **P1 Plan check contradicts its own muscle list.** "Nothing to fix." sits above a list with Chest 8.5 (range 10-16) and Triceps 5 (6-10) in red. The card is also the last thing on a 2,500 px page.
5. **P2 Wizard "+8 more" is plain text, not a control** (`:8359`). The Plan card has a working "+11 more"; the wizard version is a dead end.
6. **P2 German/French leaks in generated text:** "next Fr 4 Dez", "4 × 8 to 15", "per leg" stay English in German; "Keine Vorschläge basierend auf dein Plan" is ungrammatical.
7. **P2 The Replace picker says "Add"** on every row (`:4969`, editor `onSwap` has no `verb`), lists all 304 exercises, and does not name what is being replaced.
8. **P2 Exercises tab: "Shoulder: go light" is still on most rows** (DA G7 / section 12 not fixed), search does not hide the "For you" block above it, and the filter tabs wrap to two rows (three in German).
9. **P2 Import path skips the questions** and builds a plan from defaults (3 days, gym) without saying so.
10. **P2 Progression is shown only inside the open workout card.** Plan editor "Target (kg)" is empty while the workout shows "@ 62.5 kg"; two meanings of "target".

----- 06-food-progress.md: 06 Food and Progress audit -----

1. **Food search shows nothing while the tables load, and nothing useful if they fail (F-01).** No spinner for ~960 KB of JSON. If the fetch fails, the result is cached forever and every search looks like "no match", with no retry until reload.
2. **Search is word-and-food-name only (F-02).** "pindakaas op brood", "a large cookie", "half a bag of crisps", "griekse yoghurt met honing", "boterham met kaas", "2 eggs", "200g kipfilet" return nothing or nonsense. A typo ("bananna", "kipfillet", "jogurt") returns nothing. The portion and size logic exists in the connector, but the in-app search does not use it.
3. **Default portions can be absurd (F-03).** Turkey 3375 g / 4759 kcal, hummus 240 g / 569 kcal, "Bakmix voor appeltaart: 1 apple", water "1 ice cube 14 ml", crisps "1 piece 1 g".
4. **Top result is often the wrong form of the food (F-04).** Cucumber gives "gekookt", tomato gives "gestoofd", potato gives sweet potato, "brown rice cooked" gives pork sausage links, "oat milk" gives goat milk.
5. **Own food form says "optional" but demands all three macros (F-06).**
6. **Progress empty state still draws Your lifts and Volume blocks (P-01),** and body-part tabs wrap to a stranded second row at 390 and 360 px (P-02). Both are open from the earlier audit (G5, R8).
7. **Language leaks (F-08, P-04):** food names stay Dutch/English in de/fr; the error "Gib protein pro 100 g ein"; weekday initials "M T W T F S S" in German; "Deine Lifts".
8. **Day view is calm and quick (Keep).** A food is 3 taps after typing; remove and edit are one tap.

----- 07-settings-i18n-a11y.md: 07: Settings, sign-in, translations, accessibility, layout, consistency -----

1. **Screen-reader and voice text is mostly English in the five other languages (I-01, I-02).** Day names in the week and month grids ("Mo 30 Nov, workout done"), the Plan day chips ("Train on Mon"), every lift row in Progress ("Bench press, new personal record. Neuester bester Satz 82.5 kg × 5, estimated one-rep max…") and the charts are half English. Visible text is translated; the spoken text is not.
2. **Strings glued from pieces break grammar (I-03).** German "dem letzten Monat anzeigen", French "Calendrier de le dernier mois", "1 Sätze in 1 Trainings". The pieces are translated one by one, as RULES.md warns.
3. **Account section is untranslated (I-04).** "Account" and "Sign out" are English in all five languages, next to a translated "Mein Konto löschen". The Feedback page title "Send us something" is English everywhere too. These are the two most visible leaks.
4. **Session expiry while signed in is silent (S-01).** After a rejected token the sets stay "Kept on this phone" and retry every 20 s. The person is never told to sign in again, and `web.js` ignores SIGNED_OUT. Work is kept, but never reaches the server.
5. **A hung sign-in request locks the form (S-02).** "One moment…" and a disabled button, forever, with no timeout.
6. **Vocabulary decisions V1, V2, V4 are mostly done; V3 (one name for Feedback) is not (C-01).** Six names are live. G6 (`1 sets logged.`) is still a bug. G1, G2, G3, G5, G7 are still open.
7. **No unit setting at all (U-01).** Loads are kg only; there is no lb option. Import converts lb, but a US user must think in kg for ever. Decimals also always show a point (`82.5`) in nl/de/fr/es/it.
8. **Text zoom 200% breaks the workout screen and the bottom bar (A-03).** Set targets stack one token per line, "Next exercise" is clipped, the six tab labels run together, and the page scrolls sideways.
9. **Accessibility basics are good (see Keep):** zero real colour-contrast failures in light and dark except two, visible focus everywhere, 44 px targets nearly everywhere. The ARIA errors are few and fixable (A-01, A-02).
10. **The app cannot start offline (P-01).** The service worker caches nothing. For a gym app, a cold start in a basement is a blank page.

----- 08-performance.md: 08 Performance audit -----

1. **P1 Every data change re-renders the Train page nine times and deep-clones the whole account.** `web.js:37` `notify()` fires all 9 snapshot subscribers on any write; each clones its whole collection (`web.js:33`, `src/yes-coach.html:10514`) and calls `refresh()` (`:10530`). One ticked set = 9 `renderTrain` calls and 1,162 JSON clones; boot = 27 refreshes, 19 `renderTrain`, 3,482 clones for 1,160 docs. Logging a set blocks the main thread 370 to 410 ms (2 years, 4x CPU). Notifying only the changed path cut it to 114 to 120 ms (measured on a patched copy).
2. **P1 Progress and Settings do the same O(exercises x sessions x sets) work again for every exercise.** `bestSeries` (`:5265`) rebuilds a merged-by-date copy of the whole log for each call, and `progressRows` calls it twice per exercise (`:5324`, `:5331`). Progress with 2 years: 765 to 924 ms (8 exercises), **2.57 s with 30 exercises**. Settings runs the same code through the export text (`paintExport` `:7349`), on every open and on every refresh while Settings is open: 507 to 679 ms, **2.1 s with 30 exercises**. Memoising the merge: Progress 2.57 s to 0.71 s, Settings 2.10 s to 0.18 s.
3. **P1 First load is a serial waterfall of 13 scripts.** Slow 4G + 4x CPU: first paint 0.74 s, Train usable 4.9 s, LCP 4.98 s. Scripts start one after another (about 170 ms each, one round trip per file) from 0.9 s to 4.2 s, and the data request only starts at 2.9 s. `<link rel=preload>` for the same files: Train usable 3.3 s, LCP 3.2 s (-1.6 s), but first paint moves from 0.74 to 1.34 s.
4. **P1 Non-English users see a blank page until the dictionary arrives.** `i18n.js:248` sets `html{visibility:hidden}` until `i18n/<lang>.json` (276 to 302 KB raw, 90 to 99 KB gzip, fetched with `cache:'no-cache'`) is downloaded and applied. Dutch on Slow 4G: first paint 3.19 s vs 0.74 s in English. Five of six languages.
5. **P1 The whole account is downloaded at start and again every time the app comes to the front.** `resync()` (`web.js:51`) pages 1,000 rows at a time, serially, and `visibilitychange` (`web.js:98`) and `online` call it again. 2 years: 1.76 MB raw per foreground, a 325 ms main-thread task at 4x (3 years: 374 ms; 20k docs: 20 serial requests, 591 ms task). Realtime already pushes changes; the foreground sync should ask only for rows newer than the last one seen.
6. **P2 First food search costs 1.16 MB (278 KB gzip) and 0.5 s of main thread.** `loadFoodDb` (`:6389`) starts on the second typed letter, not when the Food tab opens. Slow 4G + 4x CPU: 2.28 s from last keystroke to first result; then 0.44 s. 485 to 527 ms long task is the item build (`wordsOf`/`foldW`/`shortName` over 9,611 items). Precompute at build time.
7. **P2 The connector's cost is mostly reads it throws away.** `get_exercise_history` reads 200 full sessions (378 KB) to return 519 tokens; `list_exercises` and `get_plan` read 60 sessions (150 to 160 KB) for the weight step; `get_sessions` with `detail:true, limit:60` returns about 35,000 tokens; `tools/list` is about 6,800 tokens on every conversation. First food call in each function copy fetches 1.16 MB from the site and indexes it (about 170 ms CPU locally, plus the fetch).
8. **P2 No cache busting.** All scripts and food tables are served `max-age=600` (GitHub Pages default, unverified) at fixed names, so for up to 10 minutes after a release a person can run new `index.html` with old `web.js` or old food tables. `sw.js` does not cache or intercept anything, so it cannot strand anyone on an old version, but it also means no offline start.
9. **P3 The test harness hangs on an account of 1,000 or more docs** (ignores `offset`/`limit`, so `resync()` never sees a short page), and about 35 to 43 percent of wall time in the sleep-heavy suites is fixed waits (P-17, P-18).

----- 09-connector.md: 09 Connector audit (MCP server, consent, connect page) -----

1. **C-01 (P1) Parallel `add_sets` silently loses sets.** Two calls at once for the same exercise both pick key `squat_1`. One overwrites the other and both report success. Measured: sent 5@100 and 6@100, stored only `6@100`. Claude does issue parallel calls, and a JSON-RPC batch runs in parallel by design.
2. **C-02 (P1) Retries double-log.** `add_sets` and `log_meals` have no duplicate guard. Measured: the same `add_sets` twice gave 4 sets (2 expected); the same `log_meals` twice added 2 entries. A timeout and retry is the normal way this happens.
3. **C-03 (P1) The "Ask first / Change it" setting is invisible to the connector.** The app saves `settings.claude_plan` (`src/yes-coach.html:2284`). `index.ts` never reads it (0 matches), so someone who chose "Ask first" still has every plan write applied without a word to Claude in the data.
4. **C-04 (P1) Changing one exercise in a day means resending the whole day.** "Swap squats for leg press" is `get_plan` plus a full `save_training_day` per affected day. In the real plan squat sits in 2 days with 5 to 9 exercises each, about 1.5k tokens out per day. Everything not echoed back is lost (notes null, superset dropped).
5. **C-05 (P1) Exercise-name matching logs under the wrong exercise without asking.** On the real exercise list `deadlift` is logged as Romanian deadlift. `dips` is logged as Assisted dips, so a load of 20 becomes 20 kg of assistance. `squats`, `pull ups`, `RDL` and `bench` are refused, costing a round trip.
6. **C-06 (P1) No "what is next today" answer, and no undo for plan writes.** Claude has to work out the rotation itself, and `save_training_day` returns no previous version, so "undo that" works for sets and meals but not for the plan.
7. **C-07 (P2) The database does not enforce what the consent and connect pages promise.** `connector.sql` allows a connected token to overwrite the root `yc` document and any `yc/sessions/*` document wholesale. "Delete your plan: can not" and "whatever the app tries" hold only because the function behaves.
8. **C-08 (P2) The consent page does not list the food log among what can be read,** and says nothing about overwriting a whole day's exercise list.
9. **C-09 (P2) The tool list plus instructions cost about 7.5k tokens in every chat.** Roughly 1.5k to 2k of it is repeated or edge-case text.
10. **C-10 (P2) `set_schedule` rewrites the About-you `days_per_week`, overwrites `schedule_before` on every call (a second fix call destroys the person's original), and rewrites the whole root document from a stale read.**

----- 10-app-to-ai-prompts.md: Audit 10: the text the app writes for an AI, and the way back -----

1. **The adjust prompt contradicts itself** (P1, A-01): "keep what works, keep their schedule" and then a rule "Split for 3 days: three full-body days". A person with Upper/Lower/Upper B who asks "my bench stalled" is told to rebuild the split.
2. **Plan answers lose things silently** (P1, B-02, B-03): unknown exercise names are dropped, Dutch weekdays ("ma", "wo") are replaced by a default pattern, "135 lb" is saved as a target. The preview shows none of this.
3. **The way back is fragile** (P1, B-01): first `{` to last `}` only. A reply with a second JSON block, braces in the prose, a trailing comma or smart quotes fails with "Paste the whole answer, from the first { to the last }", which is the wrong advice for those causes.
4. **A person with the connector still gets copy and paste** (P1, E-01): with Claude connected, the "Ask your AI" step shows only "1. Copy the request / 2. Use this answer". Nothing says the connector can do it directly; the same 21 kB request is built with exercise lists and a JSON answer shape that the connector does not need.
5. **Fix my plan sends all findings, not the errors** (P2, A-03): 1 error and 11 warnings in one request, for a plan that must still fit 60 minutes. PLAN_MAKER.md says Fix is for errors and a missing must-have.
6. **The review prompt and the app disagree on "up"** (P2, E-02): the prompt says up is always one step and that this "gives the weight you would expect"; the app holds the weight and asks for extra reps first on a big jump (8 to 10 kg dumbbells), and holds when effort was hard. The connector has no big-jump rule.
7. **Prompt size**: the plan request is 21 to 22 kB (about 4,000 words, about 6,000 tokens), 70% of it a 304-line exercise list, and it is resent in full for the fix round (22.4 kB). The export grows without a cap (A-05).
8. **Example in the answer shape is a loaded example** (P2, A-02): it shows l04 Barbell bench press with target "60" in a prompt that says never guess loads; for home and bodyweight users l04 is not in their list.
9. **Error messages in the automatic path are one sentence** (P2, B-05): a parse failure, a null answer and an empty plan all say "Could not read the plan. Try again."
10. Good: the data and rules are in labelled sections, the answer shape is stated, the app runs its own check and sends back findings, the clipboard-blocked fallback works (screenshot `audit/shots/10/clipboard-blocked.png`).
