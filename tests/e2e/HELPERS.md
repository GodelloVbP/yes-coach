# Shared test helpers (tests/e2e/harness.py)

A test file starts with `from harness import *`. The helpers below come with it. Names are plain; each has a one-line docstring in harness.py.
All of them only wrap what the files used to spell out, so a converted test must keep its checks (same names, same count) and the same seeded data.

## Running a file

| Helper | What it does | Example |
|---|---|---|
| `browse()` | Static server plus Playwright for the file; replaces `server = serve()`, `try:`, `with sync_playwright() as pw:` and `finally: server.terminate()` | `with browse() as pw:` (then the body one level in; `done()` stays last) |
| `session_ok(pw, be, scenario, label='', uid=ALICE, **kw)` | `session(...)` plus the check `'no page errors (label)'` (just `'no page errors'` without a label); kw goes to `session` | `session_ok(pw, be, s1, 'offline', width=390, lang='nl')` |
| `no_outside_requests()` | The check `'no outside requests'` on `EXTERNAL` | `no_outside_requests()` |

## Dates

| Helper | What it does | Example |
|---|---|---|
| `TODAY` | Today as `'YYYY-MM-DD'` (a string) | `seed_session(be, TODAY, sets)` |
| `WEEKDAY` | Today's weekday as `'Mon'`..`'Sun'` | `weekday=WEEKDAY` |
| `days_ago(n)` | The date n days back as a string (negative: ahead) | `BACK = days_ago(5)` |
| `weekday_in(n=0)` | Weekday name n days from today | `weekday_in(2)` |

A file that needs another "today" (a fixed clock) keeps its own `TODAY = ...` after the import; pass dates to the helpers explicitly then (`item(..., target_at=TODAY)`), because their defaults use the real today.

## Seeding the fake backend

| Helper | What it does | Example |
|---|---|---|
| `seed_doc(be, path, data)` | Append any doc, return its data | `seed_doc(be, 'yc/body/' + TODAY, {'kg': 80})` |
| `seed_root(be, **more)` | Root doc `yc` with `app`, `schema: 1`, `intro_seen`; kwargs are extra top-level fields | `seed_root(be, settings={'show_calories': True})` |
| `seed_exercise(be, id, name, group='Chest', unit='kg', **more)` | Strength exercise with `better: higher`; kwargs add or override | `seed_exercise(be, 'row', 'Row', 'Back', plates=True)` |
| `item(ex, order=1, sets=3, reps='8', target_at=TODAY, rest_s=90, **more)` | One exercise line of a template | `item('bench', 2, 2, '8 to 12', rest_s=60, group='g1')` |
| `seed_template(be, id, name, items, order=1, kind='Push', focus='Chest', weekday=None, **more)` | Training day doc; `weekday` is left out unless given | `seed_template(be, 'push', 'Push day', [item('bench')], weekday=WEEKDAY)` |
| `seed_push_day(be, sets=(3, 2, 2))` | Bench press, Row, Curl and a Push day with them for today | `seed_push_day(be)` |
| `work_set(ex, n, reps=8, load=60, **more)` | One finished set (`done`, `at: n`); kwargs add or override. A bodyweight set without a `load` key is not covered: keep it raw | `work_set('bench', 2, 8, 62.5, order=1)` |
| `seed_session(be, date, sets, template='push', **more)` | Session doc; `sets` maps `'bench_1'` to `work_set(...)` | `seed_session(be, BACK, {'bench_%d' % n: work_set('bench', n) for n in (1, 2, 3)}, split='Push')` |
| `seed_food(be, date, entries)` | Food day doc | `seed_food(be, TODAY, {'a': {'name': 'Apple', 'kcal': 62, 'at': 1}})` |

## Reading what the app stored

| Helper | What it does | Example |
|---|---|---|
| `doc(be, path)` | Data of the stored doc at that path, or `None` | `(doc(be, 'yc/exercises/row') or {}).get('my_note')` |
| `root_data(be)` | Data of the root doc `yc` (`{}` if none); it is the live dict, so `root_data(be)['schedule'] = ...` edits the backend | `root_data(be).get('settings')` |
| `docs_under(be, prefix)` | Stored docs (path and data) under a prefix | `len(docs_under(be, 'yc/sessions/'))` |
| `stored_set(be, key, date=TODAY)` | One stored set of that day's session, or `{}` | `until(lambda: stored_set(be, 'bench_1').get('done'))` |
| `food_entries(be, date=TODAY)` | The day's food entries as a list, deleted ones left out | `[e['name'] for e in food_entries(be)]` |

## Driving the page

- `open_fold(page, sel)`: open the Settings section that holds `sel` if it is folded shut. `open_fold(page, '#strava-row')`

| Helper | What it does | Example |
|---|---|---|
| `start_workout(page, ex='bench', button='#btn-start', settle=300, ready=None)` | goto the app, tap the start button, wait for the first load field (or `ready`, attached), then sleep `settle` ms (0: none) | `start_workout(page, button='text=Start Push day')` |
| `tick(page, key)` | Tap the tick of a set | `tick(page, 'bench_1')` |
| `log_set(page, key, load, reps)` | Fill load and reps, then tick | `log_set(page, 'bench_1', 60, 8)` |
| `open_tab(page, tab)` | Click a tab; `feedback` and `exercises` go through Settings | `open_tab(page, 'feedback')` |

## Converting a file (what worked in phase 1)

- Order: `browse()` and `session_ok` first (mechanical), then seeds, then local `doc`/`stored`/`root`/`tick`/`log` definitions.
- A local `def tick(page, key): page.locator(...).click()` must be deleted, not rewritten to call `tick` (it would call itself). A local `tick` that also fills the fields becomes `log_set`.
- Local `stored(be, key)` is `stored_set(be, key)`; a local `doc` that returns `{}` for a missing doc keeps `or {}` at the call (the harness `doc` returns `None`).
- A pull-up style set with no `load` key stays a raw dict (`work_set` always writes `load`).
- Drop imports the file no longer uses (`subprocess`, `time`, `datetime`, `sync_playwright`, `from harness import EXTERNAL`); the star import brings the rest.
- A fixed `wait_for_timeout` followed by a check of what the backend stored is a flake waiting to happen: turn it into `until(...)` (done in e2e_notes).
- Before and after, run the file alone and compare its `passed N failed 0` line; compare the `check('...')` names with `git show HEAD:<file>` too.
- `e2e_restscroll` used to `exec` the top of `e2e_restbar`; both are independent now.

## Phase 1 converted

trainfix, lbs, progression, warmup, quickfood, pr, notes, effort, finish, trust, logging, pranim, supersets, focus, keepstate, swapslot, caption, merge, sections, finishask, plus restbar and restscroll.

## Not converted yet

Helpers each file should use (found by pattern, so look at the file; "browse()" and "session_ok" are listed where the file has the old scaffold, the others where the old code appears). Files marked "not on the harness" run their own browser or backend and should stay as they are.

- a11yfix (164 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, seed_session + work_set, start_workout, TODAY / days_ago / WEEKDAY / weekday_in
- adjust (79 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, doc / root_data / docs_under, TODAY / days_ago / WEEKDAY / weekday_in
- blocks (42 lines): browse(), session_ok, no_outside_requests
- bodyweight (147 lines): browse(), session_ok, no_outside_requests, seed_root, doc / root_data / docs_under, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- buttons (74 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, start_workout, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- calfeed (137 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, TODAY / days_ago / WEEKDAY / weekday_in
- captcha: not on the harness (own browser or backend); leave as it is
- claude (125 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, doc / root_data / docs_under, start_workout, TODAY / days_ago / WEEKDAY / weekday_in
- cleanup (106 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, start_workout, TODAY / days_ago / WEEKDAY / weekday_in
- confirmlink: not on the harness (own browser or backend); leave as it is
- conn (56 lines): browse(), session_ok, seed_root
- consent: not on the harness (own browser or backend); leave as it is
- custom (355 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, seed_session + work_set, doc / root_data / docs_under, start_workout, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- daysweek (75 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, doc / root_data / docs_under, TODAY / days_ago / WEEKDAY / weekday_in
- focusscroll (71 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, start_workout, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- food (200 lines): browse(), session_ok, no_outside_requests, seed_root, seed_food, doc / root_data / docs_under, food_entries, TODAY / days_ago / WEEKDAY / weekday_in
- foodnames (91 lines): browse(), session_ok, seed_root, doc / root_data / docs_under, food_entries, TODAY / days_ago / WEEKDAY / weekday_in
- fuzz (456 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, seed_food, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- gentle (97 lines): browse(), session_ok, no_outside_requests, seed_root, seed_food, food_entries, TODAY / days_ago / WEEKDAY / weekday_in
- i18nfix (162 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, seed_session + work_set, doc / root_data / docs_under, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- landing: not on the harness (own browser or backend); leave as it is
- langexercises (111 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, TODAY / days_ago / WEEKDAY / weekday_in
- langonly: not on the harness (own browser or backend); leave as it is
- load (50 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, seed_session + work_set, TODAY / days_ago / WEEKDAY / weekday_in
- meals (99 lines): browse(), session_ok, no_outside_requests, seed_root, seed_food, doc / root_data / docs_under, TODAY / days_ago / WEEKDAY / weekday_in
- nav (31 lines): browse(), session_ok, no_outside_requests
- notelabels (64 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, start_workout, TODAY / days_ago / WEEKDAY / weekday_in
- offline (122 lines): session_ok, seed_root, seed_exercise, item + seed_template, doc / root_data / docs_under, food_entries, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- onboard (295 lines): browse(), no_outside_requests, seed_root, item + seed_template, doc / root_data / docs_under, TODAY / days_ago / WEEKDAY / weekday_in
- pages (45 lines): browse()
- picker (42 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, TODAY / days_ago / WEEKDAY / weekday_in
- pinvolume (43 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, start_workout, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- plancheck (89 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, TODAY / days_ago / WEEKDAY / weekday_in
- plantab (207 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, doc / root_data / docs_under, TODAY / days_ago / WEEKDAY / weekday_in
- plates (71 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, doc / root_data / docs_under, TODAY / days_ago / WEEKDAY / weekday_in
- press (58 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, start_workout, TODAY / days_ago / WEEKDAY / weekday_in
- progress (45 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, seed_session + work_set, TODAY / days_ago / WEEKDAY / weekday_in
- progressfix (88 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, seed_session + work_set, TODAY / days_ago / WEEKDAY / weekday_in
- prompts (155 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, food_entries, TODAY / days_ago / WEEKDAY / weekday_in
- replace (88 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, doc / root_data / docs_under, TODAY / days_ago / WEEKDAY / weekday_in
- restalert (133 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, start_workout, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- restspace (88 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, start_workout, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- review (82 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, start_workout, TODAY / days_ago / WEEKDAY / weekday_in
- rolling (109 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, TODAY / days_ago / WEEKDAY / weekday_in
- savedmeals (144 lines): browse(), session_ok, no_outside_requests, seed_root, seed_food, doc / root_data / docs_under, food_entries, TODAY / days_ago / WEEKDAY / weekday_in
- search (174 lines): browse(), session_ok, no_outside_requests, seed_root, doc / root_data / docs_under, food_entries, TODAY / days_ago / WEEKDAY / weekday_in
- setfit (38 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, TODAY / days_ago / WEEKDAY / weekday_in
- share (56 lines): browse(), session_ok, seed_root
- strava (162 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, doc / root_data / docs_under, start_workout, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in
- textboxes (42 lines): browse(), session_ok, no_outside_requests, seed_root
- ticketfilter (70 lines): browse(), session_ok
- tickets (268 lines): browse(), session_ok, open_tab
- tickets2 (212 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, open_tab, TODAY / days_ago / WEEKDAY / weekday_in
- tickets3 (272 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, doc / root_data / docs_under, open_tab, TODAY / days_ago / WEEKDAY / weekday_in
- todaydone (69 lines): browse(), session_ok, seed_root, seed_exercise, item + seed_template, seed_session + work_set, TODAY / days_ago / WEEKDAY / weekday_in
- train (78 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, TODAY / days_ago / WEEKDAY / weekday_in
- tryfirst (181 lines): browse(), seed_root, seed_exercise, item + seed_template, doc / root_data / docs_under
- units (70 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, seed_session + work_set, seed_food, TODAY / days_ago / WEEKDAY / weekday_in
- videos (104 lines): browse(), session_ok, no_outside_requests, seed_root, seed_exercise, item + seed_template, tick / log_set, TODAY / days_ago / WEEKDAY / weekday_in

## The week and the plan, in both looks

The new look (what the tests run on) has the week on Plan, and a page of its own for every part of Plan. The old look (`YC_LOOK=old`) has the week on Train and all of Plan on one page. `LOOK2` says which one a run is about. These helpers do the same thing in both:

- `on_week(page)`: go to the page with the week. `on_month(page)`: from there to the month. `day_bar(page, date)`: the bar of a date. `day_open(page, date)`: open it, gives back what is inside.
- `day_replace(page, date, name)`, `day_add(page, date, name)`, `day_move(page, date, to)`, `day_remove(page, date)`: change one day, with the menu.
- `week_names(page)`: `{date: the names planned on it}` of the week on screen.
- `swap_today(page, name)`: another workout for today, on Train.
- `plan_page(page, which=None)`: Plan, or its page `'days'`, `'workouts'` or `'check'`. `plan_workout(page, name)`: a workout with its exercises. `per_week(page, n)`: pick n workouts a week there.

Other pages that differ between the looks:

- `prog_tab(page, 'lifts' | 'body' | 'days')`: a part of Progress. `LIFT`: where the details of a lift are once it is tapped.
- `food_page(page, 'day' | 'add' | 'mine' | 'targets' | 'trend')`: Food or one of its pages. `find_food(page, q)`: search a food. `day_ate(page, 'Protein')`: what the day says you ate.
