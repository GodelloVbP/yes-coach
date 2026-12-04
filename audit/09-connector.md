# 09 Connector audit (MCP server, consent, connect page)

Scope: `supabase/functions/mcp/index.ts` (1,800 lines, 154 KB), `supabase/tests/mcp.test.mjs`, `connector.sql`, `consent.html`, `connect.html`, README and CONTRIBUTING connector sections.

How I checked: I called the nine read-only live tools on the owner's account and read the real results. I ran the existing suite (`415 checks passed`). I wrote my own driver, `audit/work/09/run.mjs` (a copy of the test's mock Supabase, plus the owner's real exercise names), and fired the write tools at the handler. Output is in `audit/work/09/out.txt`. No write tool was called on the live account.

## 1. Summary (most important first)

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

## 2. Findings

Token estimates use about 3.6 characters per token. The real-result sizes are estimated from the live outputs.

### Safety and correctness

**C-01 | P1 | `index.ts:1327-1346` | Parallel `add_sets` lose sets**
- The function reads the session, computes the next key `exId_n` from that read, then merges. Two overlapping calls compute the same `n`, so the second merge overwrites the first key.
- Evidence (`out.txt`): parallel `[5@100]` and `[6@100]` on one exercise returned `set_ids: ['squat_1']` and `['squat_1']`; the stored session held one set, `["6@100"]`. Both calls answered "added: 1".
- Different exercises in parallel are fine (`squat_1`, `leg-press_1`). A phone app adding a set to the same exercise at the same moment can clash the same way.
- Fix: make the key unique without a read, for example `exId_<n>_<base36 time + 3 random chars>` the way `log_meals` makes entry ids. Or compute `n` inside `yc_update`. A cheap guard: after the patch, check the returned doc for your own sets and retry on a missing key.
- Effort: S.

**C-02 | P1 | `index.ts:1282`, `1457` | No duplicate guard on retry**
- The annotations say `idempotentHint: false`, which is honest, but there is no help for the retry case.
- Evidence: identical `add_sets` ×2 gave 4 stored sets; identical `log_meals` ×2 took a day from 3 to 5 entries.
- Fix, add_sets: refuse, or return "already logged", when the same exercise has identical reps/load/kind/rir sets added via the connector in the last 2 to 3 minutes. Name them in the message and say "send again with `force`" or "remove them first".
- Fix, log_meals: do the same check with identical food ids and grams within 3 minutes.
- A client-supplied `request_id` stored on the set or entry also works.
- Effort: M.

**C-03 | P1 | `index.ts` (no mention); `src/yes-coach.html:2238, 2279-2285` | The "Ask first" preference is ignored**
- The app lets the person pick "Claude proposes plan changes and waits for my yes" (the default) or "Claude changes my plan itself".
- The connector has no access to it. `get_overview` does not return it and the write tools do not check it. The only gate is the Claude client's own tool confirmation, which the person may have switched to always-allow.
- Fix: return `claude_plan` in `get_overview` and `get_plan`. Add one INSTRUCTIONS sentence: "claude_plan propose: describe plan changes and wait for a yes before saving". Optionally have `save_training_day` and `set_schedule` carry a `confirmed: true` field that the person's words set, and refuse without it in propose mode.
- Effort: S for the field, M for enforcement.

**C-07 | P2 | `connector.sql:11-17`, `consent.html:61-67`, `connect.html` "What it can not do", README:76 | DB bounds are path-level only**
- The insert and update policies allow `path = 'yc'` and `yc/sessions/%`, with no limit on content. A connected token can replace the root document with `{}` (profile, settings, schedule, `tz`) or replace a past session's `sets` with `{}`. That is a delete in effect.
- `connector.sql` line 6 says "Whatever the app tries, the database says no". `connect.html` says "The database refuses these for connected apps, whatever the app tries". README line 76 says `connector.sql` "is what makes 'can not' true". All three overclaim.
- The risk is low while only this function holds the token, but the pages promise a database guarantee.
- Fix, now: reword to "this connector does not offer…, and the database blocks deleting rows". Fix, later: a `before update` trigger that, for OAuth clients, rejects a patch that removes top-level keys of `yc` or shrinks the `sets` object of an existing session. Or move writes to `security definer` RPCs per tool.
- Effort: S for the wording, L for the trigger.

**C-10 | P2 | `index.ts:1237-1264` | `set_schedule` side effects**
- (a) Measured: calling it with 2 weekdays and no `sessions_per_week` changed `profile.days_per_week` from the person's value to 2. For the owner (5 a week over 7 weekdays) a call without `sessions_per_week` drops `per_week` and sets About-you to 7.
- (b) `schedule_before` is overwritten on every call. Two calls in a row, which is what Claude does when fixing a mistake, make the app's undo return to the intermediate schedule. Measured: after the second call `schedule_before.mode` was the first call's `rotation`.
- (c) `db.put('yc', {...root, ...})` writes back the whole root document from a read made earlier. If the app saves `settings` (tz, `claude_plan`, intro flags) in between, that write is lost. Use `db.patch('yc', {schedule, schedule_before, profile: {days_per_week}})` like the other writes.
- (d) Weekdays are accepted by `slice(0,3)`, so "Thursday" works, but an unknown value such as "Thr" is silently dropped.
- Fix: keep `per_week` from the old schedule when the argument is missing, only set `schedule_before` when the current schedule differs from the last saved one, use `patch`, and fail on unknown weekdays.
- Effort: S.

**C-11 | P2 | `index.ts:1168-1232` | `save_training_day` clamps and truncates silently, and overwrites with `put`**
- Measured: `sets: 12` was saved as 8 (clamp `int(…,1,8,3)`). 14 exercises were saved as 12; the schema's `maxItems: 12` is not enforced by Claude, and the function slices without saying so. A missing `reps` was saved as `'10'`. `rest_s` is clamped to 0 to 600.
- The result echoes `day`, so a careful model could notice, but nothing says "clamped".
- The write is a whole-document `put` from an earlier read, so an app edit in between is lost.
- Fix: fail on more than 12 exercises, and fail on sets above 8 or say what was changed in a `notes` field. Require `reps` (it is already `required` in the schema). Use `ensure` plus a version check.
- Effort: S.

**C-12 | P2 | `index.ts:1316-1318`, `1457` | Date handling is UTC in places and local in others**
- `get_overview` returns `today: today()` (UTC, line 1084). Every result's last line is the person's local date. Between 00:00 and 02:00 Paris time they disagree. Drop the field; the trailing line says it.
- `add_sets` allows a date up to UTC today + 1 day. Measured: today 2026-12-04, a set for 2026-12-05 was accepted, although the description says "today or earlier". Use `localToday(root)`.
- `finished_at` is set when `date < today()` (UTC). For a person west of UTC, in the evening, "today" can already be earlier than the UTC date, so today's session is created as finished. That is the wrong state for a workout that is still going.
- `log_meals` and `get_food_day` have no bound at all on the date (2026-12-25 is accepted).
- Fix: one `personToday(root)` used everywhere.
- Effort: S.

**C-13 | P2 | `index.ts:1352-1356`, tool `add_sets` | Half-reps refused**
- The real log holds `7.5@20.3`, `9.5@4.5`, `5.5@20.3`. The app records half reps. `add_sets` accepts only whole numbers (measured: `reps: 8.5` gives "reps has to be a whole number"). "I did 8 and a half" cannot be logged.
- Fix: allow steps of 0.5, as the log already does.
- Effort: S.

**C-14 | P3 | `index.ts:1355` | No size cap on results**
- `get_sessions` with `limit: 60, detail: true` returns every set object. I estimate about 190 KB, around 50k tokens, from the real session shape (about 20 sets of about 140 characters). `list_exercises` and `get_notes` are unbounded in the same way.
- The 200 KB limit applies to requests only. Nothing caps the response.
- Fix: cap `detail:true` at 15 sessions, or truncate with a "more: ask for an earlier date" line.
- Effort: S.

**C-15 | P3 | `index.ts:62-66` | Every database failure says the same thing**
- Any non-2xx becomes "The database said no (N). Try again, or sign in to the connector again." A 403 policy refusal (the person has not re-run `connector.sql`) reads like a sign-in problem. A 5xx reads like a permission problem. The README tells the owner to run `connector.sql` again "until then food writes are refused", and Claude cannot tell the difference.
- Fix: 401 gives "sign in again"; 403 gives "the app's database settings do not allow this change; tell the app owner"; 5xx gives "try again in a minute".
- Effort: S.

**C-16 | P3 | `index.ts:1782` | Fallback discovery URL form (unverified)**
- The metadata route matches `endsWith('/.well-known/oauth-protected-resource')`. RFC 9728 puts the well-known segment before the path (`/.well-known/oauth-protected-resource/functions/v1/mcp`). The `WWW-Authenticate` header gives the explicit URL, which clients try first, so this likely never matters. I could not test a live OAuth flow (no network). Mark unverified.
- Effort: S.

**C-17 | P3 | `index.ts:1327` | 60-second token cache**
- A token is trusted for 60 s after Disconnect, though the database calls would still fail. The person is told "loses access straight away". Not material.

### Descriptions, instructions, size

**C-09 | P2 | tool list and INSTRUCTIONS | About 7.5k tokens per chat**
- Measured from `tools/list` (`audit/work/09/list.mjs`): 21 tools, 23,603 characters, about 6.5k tokens. INSTRUCTIONS add 3,972 characters, about 1.1k tokens.
- Biggest: `save_training_day` 2,680 characters, `log_meals` 2,545, `add_sets` 2,358, `search_foods` 2,096, `save_custom_food` 2,079.
- Said more than once:
  - Weight step and its three sources appear in INSTRUCTIONS, `list_exercises`, `get_plan`, `create_exercise`, `save_training_day` (progress and target_kg), and as `weight_step_from` on every exercise in every result (about 25 characters × 50 exercises in `list_exercises`).
  - The "no food has every word / not_matched / close not exact" rule is in INSTRUCTIONS (about 700 characters), in the `search_foods` description, and again in the `note` the search itself returns.
  - Raw versus cooked and drinks in ml: INSTRUCTIONS plus `search_foods` plus `state` on each result.
  - The plan check is described in INSTRUCTIONS (590 characters) and in `get_plan`.
  - "Calories off" is in INSTRUCTIONS plus a note in each result.
  - `size_varies` is in INSTRUCTIONS plus the result text.
  - Today's date: INSTRUCTIONS has it and every result ends with it (about 20 tokens a call). Keep the per-result line, because a long chat crosses midnight. Drop it from INSTRUCTIONS, which goes stale.
- Missing facts the model needs:
  - How rotation picks the next day. There is no `next_day` in `get_overview` (C-06).
  - That `get_plan` returns `superset` and `warmup` and that `save_training_day` needs them echoed back, or they are lost.
  - What `last_load` is (see C-18).
  - That names match whole words only (see C-05).
  - What `remove_sets` and `add_sets` do to ordering.
  - That `save_training_day` replaces the old list, including fields Claude did not send.
- The INSTRUCTIONS claim "A whole workout can be logged at once under the exercise names the person says, without reading the exercise list" is too strong; see C-05.
- Fix: cut INSTRUCTIONS to about 450 tokens (keep the food edge-case rules only in the search result `note`, where they trigger) and cut the descriptions of `log_meals`, `save_custom_food` and `search_foods` by about 40%. Target about 4.5k for the whole list.
- Effort: M.

**C-05 | P1 | `index.ts:1054-1067` | `findExercise` guesses in some cases and fails in others**
- Result on the owner's real exercise list (`out.txt`):

| said | result |
|---|---|
| `deadlift` | LOGGED as `romanian-deadlift` (one exercise has the word, so it wins) |
| `dips` | LOGGED as `assisted-dips`; load 20 is then stored as 20 kg assistance |
| `bicep curl` | LOGGED as `bicep-curl-leverage` |
| `chest press` | LOGGED as `machine-chest-press` |
| `bench`, `bench press` | refused: Free weight bench press or Incline dumbbell bench press |
| `squats` | refused; closest list starts with Bulgarian split squat |
| `pull ups`, `pullups` | refused; closest list starts with Assisted pull-up, Face pull |
| `curls`, `rows`, `lat pull down`, `lunge`, `running` | refused, with the closest ids |
| `RDL`, `calves`, `overhead press` | refused |

- Silent wrong matches matter more than refusals. A person who has never done "dips" with weight, and says "dips 3x10 at 20", gets the assisted version.
- The refusals are safe ("Nothing was saved") but cost a round trip, and plurals are an easy fix.
- Fix:
  1. Singularize words on both sides before comparing (`singular()` already exists).
  2. Treat "pull up" and "pull-up" as the same by folding hyphens, so `pull ups` hits the exact "Pull-up".
  3. A single partial match whose exercise has a modifier the person did not say (assisted, romanian, incline, machine, dumbbell) comes back as a question, not a log. Return `Did you mean X? Use its id to confirm.`
  4. A small alias list (RDL, OHP, DB, BB).
- Effort: M.

**C-18 | P2 | `index.ts:506-535` | `last_load` is the heaviest set when sets differ**
- `last_load` is the load most sets used, with ties going to the heavier one. A ramp (every set different) therefore gives the top set.
- Real data: Lat pulldown on 2026-12-03 was `10@45, 10@47.3, 10@52, 5@59`. `get_plan` shows `last_load: 59`, while the plan target is 55. `progress: "up"` would save 59 + 2 = 61 and `hold` would save 59.
- The description says "the weight of the last session's working sets", which implies one weight.
- Fix: use the load of the last set whose reps reached the prescribed reps, or the median working load. Say which in the description.
- Effort: S.

**C-19 | P3 | `plancheck.js:280`, real `get_plan.check.findings` | Unactionable findings**
- Real lines: "info: A fixed number of reps: Assisted pull-up, Lat pulldown, Seated cable row and 14 more." and "info: Counted from the name or body part: Calf raise, Incline dumbbell bench press, Assisted dips and 2 more." Claude cannot act on "14 more". Both lines are noise (about 60 tokens) every time `get_plan` or `save_training_day` runs.
- Also "warn: Full shoulder rotation looks like a warm-up but counts as working sets." is useful, but `get_plan` does not show `warmup:true` on that exercise, so the finding and the data look consistent only if Claude knows the field. A one-line "fix: save the day with warmup:true for these" would make it actionable.
- Fix: drop the two info lines, or list all names when 8 or fewer. Add a fix hint to the warm-up finding.
- Effort: S.

### Results (real account)

Estimated sizes from the live outputs:

| tool | size | note |
|---|---|---|
| `get_overview` | about 1.6 KB, 450 tokens | fine |
| `get_plan` | about 12 KB, 3.3k tokens | includes a 1.1 KB check |
| `list_exercises` | about 5.6 KB, 1.6k tokens | 51 exercises |
| `get_sessions` (default 10) | about 5 KB, 1.5k tokens | compact |
| `get_notes` (20) | about 4.3 KB, 1.3k tokens | mostly old self-notes |
| `get_my_foods` | about 4 KB, 1.1k tokens | |
| `get_food_day` (empty) | tiny | |

**C-20 | P2 | the real results | Small noise that repeats**
- `get_overview.schedule.note` and `get_plan.schedule.note` are the same 300-character sentence. `get_overview` and `get_plan` both carry the schedule and the day list. Claude is told "Start here", then needs `get_plan` for nearly every real question. Merge: put `next_day` and `last_trained` per day in the overview, and let `get_plan` skip the schedule block.
- `get_sessions` repeats `label` and `day` (both "Upper A"), and `session_id` equals `date` in 9 of 10 rows. The last row (`2026-11-15`, `finished:false`, `exercises:[]`) is an empty stub left by a removed or never-started session. Skip sessions with no done sets.
- `get_my_foods` returns `"portions":{}` on 25 foods and `"meals":[]`. `lean()` keeps empty containers on purpose, but an empty `portions` object is noise.
- `list_exercises` repeats `weight_step_from:"usual"` for 25 of 51 rows, and includes the test row "Reviewer test lift" and the Dutch hack-squat note with embedded newlines (data, not code).
- Set lines carry no unit: `8@20.3` for Assisted pull-up is assistance, `10@45` for Lat pulldown is a pin. Claude must join `list_exercises` to know. Add the unit to the exercise line once, for example `"unit":"assist"`.
- `get_notes`: 51 notes are "waiting", the oldest from 2026-11-04. Most are the person's notes to themselves ("Note for self", "Was a running event!"). `notes_waiting: 51` in `get_overview` is therefore misleading, and `get_notes` returns the oldest-first window of only 100 notes.
- `get_exercise_history` scans the last 200 sessions only, so an exercise last done longer ago returns `sessions: []` with no hint.
- Fix: as above. Effort: S each.

**C-21 | P3 | errors | Mostly good; two gaps**
- Good: "No such set in this session: nope. Nothing was removed.", "Several exercises fit…Use the id of the right one. Nothing was saved.", "No session 2026-01-01. Call get_sessions for the session_id."
- `log_meals` "These foods need choosing" lists up to 3 portions per option but no kcal or protein, so Claude cannot choose between four breads without another search. Add `per_100.kcal` to each option.
- Unknown tool and malformed arguments (a string where an array is expected) fall to "Something went wrong. Try again." with no hint.
- Effort: S.

### Coverage: 35 things a person would ask

"Calls" are the tools needed. "Self-serve" says whether Claude can do it from the descriptions alone.

| # | Ask | Calls | Self-serve? / where it fails |
|---|---|---|---|
| 1 | "Log my workout: bench 3x8 at 80" | `add_sets` | `bench` refused on the real account (two benches); retry with the id. 3x8 must be written as 3 set objects (there is no `count`); fine at 3, wordy at 5x5 or 10x10. |
| 2 | "What should I lift today?" | `get_overview`, `get_plan`, maybe `get_sessions` | Claude computes the rotation (longest-ago day) from 5 recent sessions. Real data: Upper A on 12-03, Legs A 12-01, Upper B 11-30, Legs B 11-26, so the answer is Legs B. Easy to get wrong. No `next_day` field (C-06). |
| 3 | "I ate two slices of bread with peanut butter" | `search_foods` (2 queries), `log_meals` | Works. `bread` needs choosing (4 NEVO breads, and the owner has "bread" saved on two foods). `peanut butter` resolves to generic nevo:455 on a fresh account. About 3 calls. |
| 4 | "Swap squats for leg press" | `get_plan`, `save_training_day` ×2 (Legs A and Legs B) | Possible, wasteful and risky (C-04). |
| 5 | "How is my bench going" | `list_exercises`, `get_exercise_history` | Needs the id first. `get_exercise_history` takes only an id, no name, unlike `add_sets`. |
| 6 | "Move Thursday to Friday" | `get_plan`, `set_schedule` | Fixed mode: resend the full week map. Rotation mode (the owner's): weekdays are availability, so "Thursday" is not a slot. Claude must resend `weekdays`, `day_ids` and `sessions_per_week` or the plan changes (C-10). |
| 7 | "I hurt my shoulder, adjust my plan" | `get_plan`, `get_notes`, `list_exercises`, `save_training_day` ×2 to 4 | Possible; each day resent in full. No way to flag an exercise as avoid or to schedule a temporary change. |
| 8 | "Undo that" after sets | `remove_sets` with the returned `set_ids` | Works. After a meal: `remove_food_entry`, works. After a plan change: no previous version is returned (C-06). After `answer_note`, `create_exercise` or `set_schedule`: no Claude-side undo. |
| 9 | "Add Bulgarian split squats to Legs A" | `get_plan`, `save_training_day` | As 4. |
| 10 | "Delete my Back B day" | none | Cannot: no delete-day tool. The day stays in the plan (not in the week). |
| 11 | "Rename Upper A" | `get_plan`, `save_training_day` | Full resend for a rename. |
| 12 | "Did I PR on squat?" | `get_exercise_history` | Works (`squat` is guessable). |
| 13 | "Show last week's sessions" | `get_sessions` from/to | Works. |
| 14 | "Summarise my week of food" | `get_food_day` ×7 | Works but 7 calls; no range tool. |
| 15 | "Average protein this week?" | same | Same. |
| 16 | "Log my run, 5 km in 28 min" | `add_sets` (`run`, minutes, `distance_km`) | Works. `running` is refused (round trip). |
| 17 | "Pull-ups 8, 7, 6" | `add_sets` | `pull ups` refused, `pull-up` works. |
| 18 | "Log yesterday's dinner: bolognese 300 g" | `search_foods`, `log_meals` | Works; yesterday comes from the trailing date line. |
| 19 | "Add exercise: hack squat" | `create_exercise` | Works; cannot set a note or `per_side`. |
| 20 | "Set my protein goal to 150" | none | No tool: targets are read-only. |
| 21 | "Update my weight / goal" | none | No tool (only `set_schedule` touches `days_per_week`). |
| 22 | "Answer my notes" | `get_notes`, `answer_note` | Works; see the `notes_waiting` inflation (C-20). |
| 23 | "Was yesterday enough protein?" | `get_food_day` | Works. |
| 24 | "Log my usual breakfast" | `get_my_foods`, `log_meals` (saved) | Works; the owner has no saved meals. |
| 25 | "3 scrambled eggs" | `search_foods`, `log_meals` | `egg` needs choosing (4 options), another round trip. |
| 26 | "Remove the last thing I logged" | `get_food_day`, `remove_food_entry` | Works. |
| 27 | "Leg press to 120 kg" | `get_plan`, `save_training_day` | Full resend; the load snaps to the step, and the result says so. |
| 28 | "Friday is a rest day" | `set_schedule` | Fixed: resend all. Rotation: resend weekdays. |
| 29 | "Fix: it was 85, not 80" | `get_sessions` detail, `remove_sets`, `add_sets` | Two non-atomic calls; the new set moves to the end of the exercise's order. A failure between them loses the set. |
| 30 | "Copy yesterday's workout" | `get_sessions` detail, `add_sets` | Works. |
| 31 | "Delete today's session" | `remove_sets` per exercise | Leaves an empty stub session (like 2026-11-15). |
| 32 | "Add a note to today's session" | none | Notes are read-only except per-set `note`. |
| 33 | "Build me a new plan" | `list_exercises`, `create_exercise`, `save_training_day` ×n, `set_schedule` | Works; each day returns a plan check. |
| 34 | "1RM estimate" | `get_exercise_history` | Works. |
| 35 | "What did I do on Thursday?" | `get_sessions` from/to | Works. |

**C-04 | P1 | `index.ts:1168` | No single-exercise edit (rows 4, 7, 9, 11, 27)**
- Every plan edit needs the full day echoed back: id, sets, reps, target, rest, note, superset, warmup. For the owner's Upper A that is 9 exercises. A forgotten field is lost silently.
- Add `edit_training_day` with `add`, `remove`, `replace {from,to}` and `set {exercise_id, sets?, reps?, target_kg?, progress?}`. Keep `save_training_day` for new days.
- The result should return the previous version as the same shape, so "undo" is one call (C-06).
- Effort: M.

**C-06 | P1 | `get_overview`, `save_training_day` | No `next_day`, no previous version**
- Add to `get_overview` a `next_day: {id, name, why}` using the same rule as the app (the rotation picks the day trained longest ago, among the days of the week). Add `last_trained` per day.
- Return `previous: {…day as it was}` from `save_training_day`, and the previous schedule from `set_schedule`.
- Effort: S to M.

### Sign-in and setup

**C-08 | P2 | `consent.html:57-68` | What the page says versus what the connector does**
- Read list: "plan, exercises, logged sessions, progress and notes, and your About you details". It leaves out the food log and your saved foods (`get_food_day`, `get_my_foods`) and the time zone. Food is health data and needs to be listed.
- Change list: "change your training days and weekly schedule". A day's whole exercise list can be replaced, and `set_schedule` changes About-you days per week. Say "replace the exercises in a training day".
- "It can not: delete your plan…" is true of the function, not of the database (C-07).
- All-or-nothing: there are no scopes, so a person who wants "read only" cannot get it. Supabase OAuth scopes limit nothing, as `connector.sql` says. Offer two apps? Not possible with one function; at minimum state "this is full access to everything above".
- The page is English only while the app has six languages. A Dutch user lands on an English consent. (Same for `connect.html`.)
- Good: it shows the redirect host and warns when it is not claude.ai, claude.com or localhost, and the button changes to "Allow anyway". Keep that.
- `localhost` and `127.0.0.1` count as known. Anyone can register an app under any name. A local process or a tunnel makes the warning go away. Consider showing a stronger line for localhost ("this app runs on your own computer").
- Fix: add food and foods to the read list, name the whole-day replacement, add the time zone. Effort: S.

**C-22 | P2 | `connect.html` | Setup page issues**
- "What it can not do: Change or delete anything you logged in a session." contradicts the tools: `remove_sets` removes logged sets and `add_sets` writes into past sessions. The consent page says "add sets… and remove sets" correctly.
- The table row for Add sets says "for when something was not logged or was logged under the wrong exercise", but the tool now logs a whole workout.
- "Claude asks you before it changes anything." is not something the connector can promise (C-03); it depends on the Claude client settings. Reword to "Claude usually asks…".
- Path wording differs between pages: connect.html says Customize, then Connectors; README says Settings, then Connectors. Not verifiable here (UI names move); pick one and date it.
- "Free allows one custom connector" is unverified.
- No examples of what to say for the two main uses (logging a workout, logging food) or for the common fixes ("undo that"). Three example prompts would do more than the 21-row table.
- Sign-in on the consent page is email and password only, with a captcha. Anyone who signed up another way is stuck. Not checked; the app showed no other sign-in method in `src` (`grep signInWith` finds none, so likely password only).
- Effort: S.

**C-23 | P3 | README/CONTRIBUTING | Docs**
- README line 66-68 says the AI "can not edit a set or delete a session"; true, but see C-07.
- CONTRIBUTING line 71 says tests reject directives and other tool names in descriptions. That rule forces `add_sets` to say "Each set gets a set_id" with no pointer to `remove_sets`, and forces `remove_sets` to say "as listed with the logged sessions". It works, but the rule also keeps Claude from being told the undo path. Put the workflow ("to undo: remove_sets with these set_ids") in INSTRUCTIONS, which the test allows.
- The deployed function needs a manual redeploy (CONTRIBUTING:73); nothing in the function reports its version (`serverInfo.version` is the constant `0.1.0`). Add a build stamp so the owner can see which code is live.
- Effort: S.

## 3. Keep

- Refusing the whole call before writing anything when one name or number is wrong ("Nothing was saved"), with the closest ids in the message.
- `add_sets` returns `set_ids` and the session as it now stands; `remove_sets` returns what it removed with numbers so it can be added back. Undo of sets and meals is real.
- Food: the app reads nutrients from its own tables, so Claude supplies foods and amounts only. The `matched` list on `log_meals`, "yours" foods first, portions in grams, `estimated` flag, `size_varies`.
- Merge-based writes for food and sets (`yc_update`), so parallel meals and app writes do not drop entries (tested at `mcp.test.mjs:489-501`, `729`).
- The trailing date line in the person's time zone. It stops date guesses, and it is cheap.
- `weight_step` with its source, `progress: up|hold|down` resolved server-side, and the result saying what weight was saved.
- The week check (sets per muscle against a range, minutes per day), returned from `get_plan` and `save_training_day`.
- Compact JSON with empty fields dropped (`lean`), and the "reps@load" set line. `get_sessions` default 10 at about 1.5k tokens is good.
- `connector.sql`: restrictive policies, no deletes, no tickets, and `is_oauth_client()` separating app tokens from the person's own.
- Consent page: shows the redirect host and warns when it is not Claude. A decision of `Deny` is as prominent as `Allow`.
- The test file: 415 checks, covers parallel food writes, auth, and the tool-description rules.

## 4. Not checked

- The live OAuth flow (discovery, dynamic registration, consent redirect, token refresh, revocation timing): no internet in this environment and I must not act on the live account. C-16 and C-17 are from reading the code.
- The real database policies: I read `connector.sql` and `schema.sql`, but the mock in the test is not Postgres, so I could not confirm the 403 behaviour. C-07 is from reading the policy text.
- How the real Claude client presents tool confirmations and the "Customize / Connectors" menu, so the connect-page steps are unverified.
- Tool behaviour with a populated food log and saved meals: the live account had an empty day and no saved meals, so I ran food flows only against the local fake with the repository's NEVO tables. Real-account food result sizes are estimates.
- Token counts are character estimates (about 3.6 characters per token), not a tokenizer.
- Any write tool on the live account (never called, by rule). Write behaviour comes from reading the code and my driver `audit/work/09/run.mjs` (output `out.txt`; tool list sizes in `list.mjs` and `tools.json`).
