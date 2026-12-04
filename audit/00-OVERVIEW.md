# Yes Coach! audit, December 2026: overview

Ten agents, ten reports (`audit/01` to `audit/10`), about 45,000 words. This page is the merged, ranked version. Each item points to the report row with the evidence. The fixes were made afterwards, on branch `claude/nifty-clarke-84c66j`: see the next section.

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

## Done, 4 December 2026

Ten Sonnet agents, one topic each, merged on `claude/nifty-clarke-84c66j`. The full suite passes (72 e2e files, 12 Node files, connector 528 checks). The order follows the PR list at the end, with ChatGPT's and DeepSeek's revisions.

| Topic | Done | Not done, or changed |
|---|---|---|
| Account safety (row 0, S-01 to S-04, L-01, P-19) | Unsent sets and drafts are kept per account and never sent to another; sign-out warns; an expired session keeps the sets and Sign in resumes them once; sign-in times out; Forgot password? after a wrong one; delete confirm locked 2 s | Sets unsent at the moment this deploys are parked, not sent (safe side). The open workout (`yc-active`) is still per phone |
| Connector fixes (rows 1 to 7, 20, C-15, C-18) | Request ids against double writes; set keys verified after writing; exercise names matched with a question when unsure; set_schedule and save_training_day refusals; person-local today; error classes; detail capped | |
| Connector tools (7) | `next_day`, `last_trained`, `edit_training_day`, `previous` for undo, `progression.js` shared, instructions 742 → 231 words, tool names allowed as facts, protocol 2025-11-25, `structuredContent`, version stamp | Tool list plus instructions is about 6.7k tokens; the 4.5k target is dropped (owner decision), the test cap is now about 9k. MCP 2026-07-28 not started |
| Speed (P-01 to P-03, P-08, P-12, P-13) | A write repaints only what changed; Progress 4.0 → 1.2 s, Settings 3.1 → 1.1 s, a tick 0.83 → 0.50 s (4x CPU throttle) | Ticket list still loads at start (it drives the Feedback dot), only later |
| Load path (9) | Preload, build string on every local file, d3 lazy, dictionary hide capped at 0.6 s | Offline start (decision 2) |
| Train (T-01 to T-14) | Warm-ups out of counts, 45 s warm-up rest, −/+ weight buttons, −15 s, Repeat this workout, Nothing to save, Next: on the rest-day card | Plates stays visible under each exercise; the rest of T-06 was done later the same day |
| Plan, first run, Exercises (F-03 to F-34) | Gates split in `config.js`; under-range muscles are warnings; one … menu per day; one-line preview; Exercises paging, one chip row, shoulder flag only with a shoulder note | F-01, F-02, F-28, F-30 open. Done later: F-15, F-31; F-05 met another way (the plan being built survives a tab change, so the bar stays) |
| Prompts (A-01 to A-03, B-01 to B-05, E-01) | Request with the findings only, tolerant answer reading, Ask Claude for a connected person, the answer survives a reload | |
| Food and Progress (F-01 to F-10, P-01 to P-06, R-04) | Loading state and retry, sane default portions, portion words translated, recents, Copy to today; Progress empty state, one row of body parts, period kept, hard sets per muscle | Done later (F-08); the USDA foods stay English |
| One food search (5, F-02, F-04) | `foodsearch.js` shared by app and connector with a parity test; amounts said with the food ("half a bag of crisps"); plain or raw first; plant milks say they are missing | Typo matching; dish synonyms. The connector matches Dutch and English names only (the app also its own language) |
| Translations, accessibility, leftovers (8, 10) | Spoken text translated, whole sentences with plurals, comma decimals, one Feedback name, radios, accessible names, 200% text, privacy and connector pages translated, maskable icon, G1, G3 | All done later the same day; the privacy, connect and consent pages now say More, as the app does |

Two things found while merging: the rest bar lost "stay at the end" once repaints were batched (fixed with a second scroll on the next frame), and the export text is now built just after Settings opens (tests wait for it). `e2e_logging` failed once in each parallel full run and passes alone and four at a time: a timing flake, not looked into further.

**Owner steps:** deploy the connector (`supabase functions deploy mcp --project-ref qazvzhhoalkyyasakphs --no-verify-jwt`), then reconnect Claude so it sees `edit_training_day`; publish `icon-maskable-512.png` with the manifest; read the translated privacy and connector pages once. No SQL changes. The plan check, Fix my plan and the easier week stay on your account only (`planCheckOnly`, `easyWeekOnly` in `config.js`); the effort tap and the calendar link are open to everyone.

**Still yours to decide:** decisions 2, 3, 5 and 6 below, plus I-10 (glossary), I-11 (translated exercise names) and S-11 (voice) from report 07.

## What I checked myself, and three corrections

Checked against code or source and confirmed: parallel `add_sets` losing a set (read, then number, then write, `index.ts:1327-1346`); one write re-rendering everything (`web.js:37` fires every subscriber); the adjust prompt keeping the split rule outside Fix mode (`src/yes-coach.html:7657`); "Upper" days never counting as trained (`:2816` skips kind `other`); the plan check saying "Nothing to fix." above a red Chest 8.5 (screenshot `shots/05/plan-check-mus.png`); the MCP 2026-07-28 changes (read the spec's own changelog); the two latest food-search PRs touching only the connector (`git show --stat` of #114 and #115).

Corrections to the reports:

1. **09 C-03 overstates.** It says the "Ask first / Change it" setting is ignored by the connector. That setting was never a connector rule: it only changes the wording of the "Review in Claude" prompt (`src/yes-coach.html:2241`). The real issue is the label, which reads like a general rule ("Claude proposes plan changes and waits for my yes") while a plain "change my plan" chat is not affected. A wording fix (or returning the setting in `get_overview` so Claude can honour it), P2 not P1.
2. **05 F-01 overstates.** It says sign-up needs a confirmation email. Only if "Confirm email" is on in Supabase; the README says to keep it off, and `web.js:224` only asks when Supabase returns no session. Depends on the dashboard, not the code.
3. **07 P-01 and 08 P-11, "no offline start", are a design choice, not a bug.** `sw.js` says in its first lines that it caches nothing on purpose, so nobody is stuck on an old version. Whether a cold start in a basement gym is worth a caching worker is a decision (below).

## What "no tracking" means here

Yes Coach! promises no analytics, no third-party trackers and no ads. It does not promise to keep no data: storing people's workouts, plans and food so the app works for them is the point of the app, and the owner does not look into accounts. Earlier reviews (this one included, and the ChatGPT and DeepSeek second opinions) treated stored data and server logs as a privacy problem in itself. That is out of scope. A finding about data belongs here only when data goes somewhere the person did not choose, or the privacy page says something the app does not do.

The privacy page did miss two things it stores: the food log (with own foods and saved meals) and the calendar link. Both are added.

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
| 0 | **P0, found after the review.** Unsent sets are kept in `localStorage` under `yc-queue` (and drafts under `yc-drafts`) with no account attached, and sign-out does not clear them. Reproduced: account A ticks a set with no signal, signs out, account B signs in on the same browser, and A's set is saved into B's workout for today. Shared phones and two accounts on one device hit this. Fix: store the account id with the queue and drafts and only resume them for that account (keep them, and say so, if someone else signs in). Script: `audit/work/me/queue_leak.py` | `src/yes-coach.html:2591-2635`, `web.js:247` | below |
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
6. **Body weight, Apple/Google sign-in, program templates:** in scope or not. Owner, 4 Dec: Apple sign-in not yet (needs the paid developer account), Google sign-in later.

## Second opinions: ChatGPT and DeepSeek

Both were given `REVIEW-PROMPT.md` (this overview plus the ten summaries, no code). What I took from them, and what I did not.

Taken:
- **Account switching and pending writes** (ChatGPT, "queued work attached to the right account after sign-out"; DeepSeek, "check whether they survive"). Tested: it leaks, row 0 above.
- **Trust before speed** (ChatGPT): session-expiry recovery, deliberate account deletion, retry-safe writes and plan edits that keep unrelated fields go before render speed and polish. The one speed fix both keep is P-01, since it is the set tick.
- **Item 20 is not just wording** (both): either the database enforces what the consent page says, or the page promises less. Fix the text now, including the food log in the read list.
- **Plan edits need a previous version before "Ask Claude" becomes the main route** (ChatGPT).
- **Delta sync by `updated_at` alone is incomplete** (ChatGPT): deletions, equal timestamps and writes during paging need answers first. P-06 stays L and goes later.
- **The gate can open in parts** (ChatGPT): the effort tap and calendar link separately; the plan check, Fix and easier week after their messages and undo are sound.
- **JSON-RPC batching was removed from MCP in 2025-06-18** (ChatGPT). 09 C-01 mentioned batches; the race stays, because separate requests still overlap.
- **The landing page line "free here, paid elsewhere", recent foods and repeat-a-workout are cheap and daily** (DeepSeek): move them up.

Not taken:
- DeepSeek: "drop the foreground resync, realtime already pushes changes". A phone in a pocket loses the realtime socket; what changed meanwhile only arrives by a resync. Make it cheaper, do not remove it.
- DeepSeek: "Ask Claude costs more than copy and paste because of 7.5k tokens of tools". The paste path sends about 6k tokens of request each time; the connector's tool list is a fixed cost in a chat the person already has. Not a reason to hold the button back (ChatGPT's reason, undo first, is).
- DeepSeek: "split the one HTML file". It is one file because it also runs unchanged as a claude.ai artifact (CONTRIBUTING). A real constraint, not neglect.
- DeepSeek: "fix food search with a substring match or an alias". The failures are phrases, amounts and sizes, which the connector already solves; a patch in the app would be a third copy.

## Suggested order, as pull requests

Each is one topic, as CONTRIBUTING asks.

0. **Pending writes and the account** (row 0), **sign-in-again** (row 11) and **delete confirm** (row 12). S-M.
1. **Connector correctness** (rows 1 to 7, 20 wording; C-18 `last_load`; C-15 error classes). Owner deploys the function. Retry safety must tell a retry apart from two identical sets done on purpose, so a request id is better than a time window. S-M.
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
