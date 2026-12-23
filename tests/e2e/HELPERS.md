# Shared test helpers (tests/e2e/harness.py)

A test file starts with `from harness import *`. The helpers below come with it. Names are plain; each has a one-line docstring in harness.py.
All of them only wrap what the files used to spell out, so a converted test must keep its checks (same names, same count) and the same seeded data.

## Running a file

| Helper | What it does | Example |
|---|---|---|
| `browse()` | Static server plus Playwright for the file; replaces `server = serve()`, `try:`, `with sync_playwright() as pw:` and `finally: server.terminate()` | `with browse() as pw:` (then the body one level in; `done()` stays last) |
| `session_ok(pw, be, scenario, label='', uid=ALICE, **kw)` | `session(...)` plus the check `'no page errors (label)'` (just `'no page errors'` without a label); kw goes to `session` | `session_ok(pw, be, s1, 'offline', width=390, lang='nl')` |
| `visitor(pw, scenario, label='', at='', auth=None, **kw)` | Someone who is not signed in, with the app's own security policy on; runs `scenario(page, log)` | `visitor(pw, dutch, 'Dutch', at='/consent.html', lang='nl')` |
| `init=LATE` | For `session`: what the app writes is answered `window.__late` ms later. For a tap that comes before the answer | `page.evaluate('window.__late = 700')` |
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
| `on_train(page, sel='#btn-start')` | The app just opened, on Train, with `sel` on screen. Costs nothing the first time: `session` opens there | `on_train(page, '#btn-anyway')` |
| `start_any(page, name)` | Start a workout today, also on a rest day (which weekday the tests run on decides that) | `start_any(page, 'Push day')` |
| `next_exercise(page)` | While logging: the next exercise, with the bar at the bottom | `next_exercise(page)` |
| `close_exercise(page, name)` | In Exercises: close the one that is open | `close_exercise(page, 'Row')` |
| `show_all(page, on=True)` | While logging: all exercises on one page, or one at a time again | `show_all(page)` |
| `last_of(page, key)` | What the row of a set says about last time (`''`: nothing) | `last_of(page, 'bench_1')` |
| `pick_slab(page, name)` | Choose a workout in the sheet that is open | `pick_slab(page, 'Legs')` |
| `open_more(page)` | More, with its rows on screen | `open_more(page)` |
| `bar_weight(page, to=None)` | The bar that is chosen under Logging, or choose another | `bar_weight(page, '15')` |
| `wz_next(page, suggested=(1, 0, 1))` | Answer the setup question on screen with what the app suggests | `wz_next(page)` |
| `came_from(page, name)` | The import step of the setup: which app the history comes from | `came_from(page, 'Hevy')` |
| `reload_home(page)` | Reload and start on Home (a plain reload stays on the page) | `reload_home(page)` |
| `skip_tour(page)` | Put the tutorial of a new account away | `skip_tour(page)` |
| `settled(page)` | Wait until everything is saved; before a reload | `settled(page)` |
| `wait_js(page, expr, secs=8)` | Wait until an expression is true in the page | `wait_js(page, 'scrollY > 0')` |
| `vis(page, sel)` | Is it visible now? | `vis(page, '#rest-skip')` |
| `open_tab(page, tab)` | Click a tab; `feedback` and `exercises` go through Settings | `open_tab(page, 'feedback')` |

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
