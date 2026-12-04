# 08 Performance audit

Everything below was measured unless it says "estimate" or "not measured". Scripts and raw output: `audit/work/08/` (run with `YC_PORT=9080 ./run.sh <script>`; `lib.py` expects a throwaway self-signed certificate `c.pem`/`k.pem` in that folder for the host `qazvzhhoalkyyasakphs.supabase.co`, made with `openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=qazvzhhoalkyyasakphs.supabase.co -addext subjectAltName=DNS:qazvzhhoalkyyasakphs.supabase.co`; I deleted the key afterwards, so regenerate it to re-run).

## How I measured

- Real headless Chrome (Playwright), CDP `Network.emulateNetworkConditions` Slow 4G (1.6 Mbit/s down, 750 kbit/s up, 150 ms latency) and `Emulation.setCPUThrottlingRate` 4. Interaction timings use 4x CPU and no network throttle, to isolate main-thread cost.
- The site is served by my own gzip server with `Cache-Control: max-age=600` and ETag, like GitHub Pages. Supabase is the harness `Backend` behind a real local HTTPS server (host-mapped), not Playwright `route()`. Reason: Playwright routing turns the HTTP cache off, so repeat visits cannot be measured with it. The stand-in gzips responses and pages `/rest/v1/docs` by `offset`/`limit` (the harness ignores both, see P-19).
- Seeded accounts (`gen.py`): "small" 8 exercises, 4 plan days; "2 years" = 1,160 docs (about 380 sessions of 6 exercises x 4 sets, 730 food days of 6 entries, 1.76 MB raw JSON); "3 years" = 1,733 docs, 2.64 MB; "30 exercises" variant; "20k" = 19,933 docs (3 years plus 18,000 small notes). My synthetic JSON gzips about 24:1, real data will gzip far less (I assume 6 to 8:1, unverified), so I quote raw sizes and treat network time from raw/8.
- Phone numbers are 4x CPU on this machine. A mid-range phone is in that range; a recent desktop is about 4x faster than the "ms" shown.

## 1. Summary (most important first)

1. **P1 Every data change re-renders the Train page nine times and deep-clones the whole account.** `web.js:37` `notify()` fires all 9 snapshot subscribers on any write; each clones its whole collection (`web.js:33`, `src/yes-coach.html:10514`) and calls `refresh()` (`:10530`). One ticked set = 9 `renderTrain` calls and 1,162 JSON clones; boot = 27 refreshes, 19 `renderTrain`, 3,482 clones for 1,160 docs. Logging a set blocks the main thread 370 to 410 ms (2 years, 4x CPU). Notifying only the changed path cut it to 114 to 120 ms (measured on a patched copy).
2. **P1 Progress and Settings do the same O(exercises x sessions x sets) work again for every exercise.** `bestSeries` (`:5265`) rebuilds a merged-by-date copy of the whole log for each call, and `progressRows` calls it twice per exercise (`:5324`, `:5331`). Progress with 2 years: 765 to 924 ms (8 exercises), **2.57 s with 30 exercises**. Settings runs the same code through the export text (`paintExport` `:7349`), on every open and on every refresh while Settings is open: 507 to 679 ms, **2.1 s with 30 exercises**. Memoising the merge: Progress 2.57 s to 0.71 s, Settings 2.10 s to 0.18 s.
3. **P1 First load is a serial waterfall of 13 scripts.** Slow 4G + 4x CPU: first paint 0.74 s, Train usable 4.9 s, LCP 4.98 s. Scripts start one after another (about 170 ms each, one round trip per file) from 0.9 s to 4.2 s, and the data request only starts at 2.9 s. `<link rel=preload>` for the same files: Train usable 3.3 s, LCP 3.2 s (-1.6 s), but first paint moves from 0.74 to 1.34 s.
4. **P1 Non-English users see a blank page until the dictionary arrives.** `i18n.js:248` sets `html{visibility:hidden}` until `i18n/<lang>.json` (276 to 302 KB raw, 90 to 99 KB gzip, fetched with `cache:'no-cache'`) is downloaded and applied. Dutch on Slow 4G: first paint 3.19 s vs 0.74 s in English. Five of six languages.
5. **P1 The whole account is downloaded at start and again every time the app comes to the front.** `resync()` (`web.js:51`) pages 1,000 rows at a time, serially, and `visibilitychange` (`web.js:98`) and `online` call it again. 2 years: 1.76 MB raw per foreground, a 325 ms main-thread task at 4x (3 years: 374 ms; 20k docs: 20 serial requests, 591 ms task). Realtime already pushes changes; the foreground sync should ask only for rows newer than the last one seen.
6. **P2 First food search costs 1.16 MB (278 KB gzip) and 0.5 s of main thread.** `loadFoodDb` (`:6389`) starts on the second typed letter, not when the Food tab opens. Slow 4G + 4x CPU: 2.28 s from last keystroke to first result; then 0.44 s. 485 to 527 ms long task is the item build (`wordsOf`/`foldW`/`shortName` over 9,611 items). Precompute at build time.
7. **P2 The connector's cost is mostly reads it throws away.** `get_exercise_history` reads 200 full sessions (378 KB) to return 519 tokens; `list_exercises` and `get_plan` read 60 sessions (150 to 160 KB) for the weight step; `get_sessions` with `detail:true, limit:60` returns about 35,000 tokens; `tools/list` is about 6,800 tokens on every conversation. First food call in each function copy fetches 1.16 MB from the site and indexes it (about 170 ms CPU locally, plus the fetch).
8. **P2 No cache busting.** All scripts and food tables are served `max-age=600` (GitHub Pages default, unverified) at fixed names, so for up to 10 minutes after a release a person can run new `index.html` with old `web.js` or old food tables. `sw.js` does not cache or intercept anything, so it cannot strand anyone on an old version, but it also means no offline start.
9. **P3 The test harness hangs on an account of 1,000 or more docs** (ignores `offset`/`limit`, so `resync()` never sees a short page), and about 35 to 43 percent of wall time in the sleep-heavy suites is fixed waits (P-17, P-18).

## 2. Load (section 1 of the task)

### File sizes (bytes; gzip -9 and brotli -11 measured with node zlib)

| file | raw | gzip | brotli | when |
|---|---:|---:|---:|---|
| `index.html` (586 KB inline app script, 114 KB CSS, 36 KB markup) | 820,606 | 220,840 | 179,358 | first, parse-blocking |
| `vendor/supabase.js` | 217,907 | 55,498 | 47,261 | first paint path |
| `vendor/d3.min.js` | 279,706 | 93,276 | 77,652 | first paint path, used only by charts |
| `tickets.js` / `plancheck.js` / `starter.js` / `progression.js` / `share.js` / `web.js` / `push.js` / `strava.js` / `plates.js` / `captcha.js` / `config.js` | 38,237 / 21,049 / 15,634 / 14,672 / 10,965 / 15,197 / 4,749 / 2,830 / 3,881 / 2,470 / 1,673 | about 70 KB together | n/a | first paint path (all synchronous `<script src>`) |
| `i18n.js` | 15,668 | 5,837 | n/a | head, blocking |
| `i18n/nl,de,es,fr,it.json` | 276,025 to 302,014 | 90,280 to 98,623 | nl 71,792 | before reveal, non-English only |
| `fonts/*.woff2` | 14 to 24 KB each, 5 files loaded | about 113 KB | woff2 | after first paint (`font-display: swap`) |
| `foods-nevo.json` (2,328 foods) | 266,509 | 84,324 | 66,431 | first food search |
| `foods-usda.json` (7,283 foods) | 695,233 | 171,542 | 125,315 | first food search |
| `portions-nevo.json` | 201,386 | 22,251 | 18,737 | first food search |
| `exercise-library.json` | 51,237 | 5,969 | n/a | connector only |

Transferred on a cold English load: about 440 KB (HTML 222 KB, d3 93 KB, supabase.js 56 KB, 5 fonts 113 KB, small scripts about 55 KB). Brotli would take `index.html` from 221 to 179 KB and foods-usda from 172 to 125 KB; GitHub Pages serves gzip (I did not verify whether it offers brotli).

### Timeline, Slow 4G + 4x CPU, small account, English (`load2_small.json`)

| milestone | cold | repeat within 10 min (HTTP cache) |
|---|---:|---:|
| first paint | 736 ms | 300 ms |
| `index.html` fully received | 1.64 s | 0 (cache) |
| DCL | 4.85 s | 0.84 s |
| Train week row usable (`#wk-rows .wk-blk`) | 4.89 s | 1.24 s |
| LCP | 4.98 s | 1.34 s |
| long tasks | 198, 113, 94, 89 ms (all after 4.2 s) | 197, 85, 79 ms |

Waterfall (ms start to end): `supabase.js` 918 to 1608, `captcha.js` 1624 to 1781, `plates.js` 1785 to 1951, `progression.js` 1956 to 2137, `plancheck.js` 2141 to 2331, `starter.js` 2335 to 2516, `share.js` 2521 to 2695, `web.js` 2698 to 2874, **docs request 2916 to 3175**, `tickets.js`, `push.js`, `strava.js`, `d3.min.js` 3580 to 4175, then the app script runs, root `yc_update` at 4.6 s, `is_admin` at 4.85 s, tickets at 5.05 s. Total main-thread task time for the load is 1.45 s (script 0.31, V8 compile 0.14, layout 0.12).

Cause: `build.py` writes 13 classic `<script src>` tags in `<body>` (index.html lines 1657 to 1669), and Chrome's preload scanner did not fetch them ahead (each starts when the previous finishes). Data fetch is behind all of them. Two accounts of the same load: 2 years of data adds only 0.3 s (`load2_big.json`: Train usable 5.2 s), because the wait is the waterfall, not the data.

### Repeat visit, service worker, stuck on an old version?

- `sw.js` caches nothing (only the push text, in `yc-push-text`), handles `install` with `skipWaiting` and `activate` with `clients.claim`. It is only registered when someone turns rest alerts on (`push.js:14`). So for most people there is no service worker at all.
- Consequences: no offline start; "update" is just the HTTP cache. A person cannot be stuck on an old service worker (it takes over at once), but can run mixed files for up to 10 minutes after a deploy: all JS and JSON are unversioned names (`build.py:17-18` versions only the icons with `?v=3`). i18n dictionaries are `no-cache`, so a dictionary can be newer than a cached `i18n.js` or app script. The risk is a missing translation, a missing field or a mismatched food table shape, not a stuck page. I did not reproduce a break.
- Repeat visit after the 10 minutes expire: not measured. My server's 304 path did not engage in the test (`load2_small_ma0.json` re-downloaded everything, same 4.7 s as cold). With real 304s it is still about 20 conditional round trips and the same serial script chain.

### Non-English (`load2_small_nl.json`)

First paint 3,192 ms (English 736), LCP 5.2 s, `nl.json` (91 KB gzip) shares the link with `supabase.js` (955 to 1959 ms). Repeat visit (cached) first paint 1,364 ms because `nl.json` is always revalidated (`cache:'no-cache'`, `i18n.js:255`). After load, the translator observes every DOM change (`i18n.js:238`): German Progress long task 259 to 313 ms vs English 130 to 239 ms on the same data, German food tab 158 vs 126 ms (about 1.3 to 1.9x on render-heavy views).

## 3. Runtime (section 2)

All at 4x CPU, no network throttle, 390 px wide. "Long task" is the longest `longtask` entry after the action. Raw rows: `rt_big.out`, `rt_small.out`, `rt_small_de`. Profiles (CDP sampler, self/inclusive ms): `prof.py`. Source lines are `src/yes-coach.html` (index.html minus 62).

| interaction | small (30 days) | 2 years (8 ex) | 2 years (30 ex) | where |
|---|---:|---:|---:|---|
| Open Progress | 130 to 239 | 765 to 924 | **2,565** | `progressRows` `:5317` -> `bestSeries` `:5265` twice per exercise |
| Open Settings | 87 | 507 to 679 | **2,100** | `paintExport` `:7349` -> `buildExportText` `:7170` -> `progressRows` |
| Tick a set | 137 to 176 | 370 to 410 | n/a | 9x `refresh` (`web.js:29,37`, `:10530`), layout thrash `setWidth` `:4035` |
| First food search | 527 | 485 | n/a | `loadFoodDb` `:6389` |
| Return to the app (resync) | n/a | 325 | 320 | `web.js:51,98` |
| Start the day | 269 | 243 to 270 | n/a | `buildSession` `:3365`, `renderItems` `:3530` |
| Open Food tab | 126 | 114 to 123 | n/a | `paintFoodTrend` `:7064`, `chartSvg` |
| Open Plan tab | 78 | 57 to 69 | n/a | `renderEditor` `:10048` (25 ms incl. plan check) |
| Type in a field | 20 to 40 (input event) | same | | fine |

### Top 5 slowest interactions

1. **Progress open (2.6 s at 30 exercises, 2 years).** Profile: `bestSeries` inclusive 564 of 767 ms with 8 exercises. Each call (`:5265`) re-merges every session's sets into a `byDate` object (string keys `k + '@' + template`), then re-runs `workSets` per date. `progressRows` calls it for the filtered series (`:5324`) and again for `all` (`:5331`) to find a PR. Cost is E x 2 x (sessions x sets). Fix: build the date-merged list once per `S.sessions` object (the app replaces `S.sessions` on every snapshot, so identity works as a cache key) and keep a per-exercise result; derive `all` from the series already computed. Measured with a patched copy (`index_bs.html`): 2,565 to 706 ms. Remaining 700 ms is `drawList`/`drawVolume`; render the list in chunks or only the visible rows. Effort S. Tests: `e2e_progress`, `e2e_pr`, `e2e_pranim`, `e2e_rolling` must stay green; no expected change.
2. **Settings open (2.1 s at 30 exercises).** `paintExport()` builds the full AI export text, including `progressRows`, `logText` and every set (profile: `buildExportText` 536 of 552 ms). It is called when the view opens (`:2001`), and from `refresh()` on every snapshot while Settings is open (`:10540`), which with finding 1 is nine times per change. Fix: build the export lazily, only when the Copy/Download buttons are pressed (`:7381`, `:7382` already call `paintExport()` first) or when the text area is opened. Memoised `bestSeries` brings it to 179 ms; lazy build brings it to about 0. Effort S. Tests: `e2e_share`, `e2e_claude`, `e2e_langonly` that read `#ex-out` would need to open/press first.
3. **Logging a set (370 to 410 ms with 2 years, 4x; 137 to 176 ms with 30 days).** Per tick: 49 to 60 layouts and 90 to 130 style recalcs (a typed character costs 5 to 7 layouts). Causes: (a) nine subscriber callbacks, each `refresh()` -> `renderTrain` -> `paintSession` (counted with an instrumented copy: `notify 1, fire 9, refresh 9, renderTrain 9, clone 1,162` per tick, `cnt.py`); (b) `setWidth` (`:4035`) writes `style.width` then reads `clientWidth`/`scrollWidth` for each input of each row on every paint, a forced layout per input (profile: `get clientWidth` 139 ms self). Fix (a): `notify(path)` and fire only subscribers whose path was touched. Patched copy (`web_fix.js`, 12 lines): tick 400 to 480 ms down to 114 to 120 ms (script 400 to 450 down to 160 to 190), layouts 51 to 30. Fix (b): measure all inputs in one read pass then write, or skip when the value did not change. Effort S/M. Tests: every e2e test goes through `web.js`; run `--all`. `e2e_logging`, `e2e_keepstate`, `e2e_merge`, `e2e_rolling` first.
4. **First food search (0.5 s CPU plus 1.16 MB, 2.28 s on Slow 4G).** `loadFoodDb` runs on the second letter typed (`:6997`, debounce 120 ms), not when the Food tab opens. The build (`:6391` to `:6412`) runs `wordsOf` (NFD + regex split) 3 times per item and `shortName` (3 regexes x 2 names) over 9,611 items (profile: `foldW` 90, `wordsOf` 71, three regexes 103 ms). Fix: (a) start `loadFoodDb()` when the Food tab opens or the name field gets focus (hides the 2 s network wait behind the person's typing); (b) precompute `w`, `w2`, `wsyn`, `disp`, `flags`, `drink` in `make_dicts.py`/`build.py` and ship them in the JSON, so the browser only does `JSON.parse` (the connector would benefit too, P-14). Effort M. Tests: `e2e_search`, `e2e_quickfood`, `e2e_meals`, `e2e_custom`.
5. **Coming back to the app (325 ms long task and the whole account again).** `visibilitychange` -> `resync()` (`web.js:98`) downloads all rows, replaces the cache, and `notify()` re-renders everything. Fix: keep `max(updated_at)` and fetch `docs?updated_at=gt.<ts>` (the realtime channel already covers while the page is open); deletions are already written as `{gone:true}` for several collections, and delete events arrive by realtime; do the full resync only after being away for more than a few minutes or on `online`. Effort M. Tests: `e2e_keepstate`, `e2e_merge` (they rely on a full resync after a failed write; keep that on write errors).

Others worth fixing in passing: Train at boot runs `renderTrain` 19 times and `renderWeek`/`renderMonth`/`weekModel` 253 ms of 3.7 s at 4x (`:8778`, `:8943`, `:8997`); `syncTz` (`:10518`) writes the root doc on first load (a `yc_update` round trip at 4.6 s on Slow 4G).

### Plan check

`planCheckNow` (`:9579`) is cheap: the whole Plan tab renders in 57 to 78 ms at 4x, `renderEditor` 25 ms inclusive, with a 4-day plan. Not a problem. It re-runs on every `refresh()` while the Plan tab is open, so the 9x multiplication applies to it too.

## 4. Data (section 3)

Supabase requests, from the stand-in log:

| action | requests | payload |
|---|---|---|
| open app, small account | `docs` x1 (3.2 KB), `rpc/is_admin` (5 B, for every user, `tickets.js:635`), `tickets` limit 100, first time also `rpc/yc_update` (time zone, 117 B), plus a realtime websocket | each preceded by an OPTIONS preflight (preflights cached per URL; Supabase's `Access-Control-Max-Age` not verified) |
| open app, 2 years | `docs` x2 (1.36 MB + 0.40 MB raw) serial, +3 as above | 1.76 MB raw |
| open app, 20k docs | `docs` x20 serial (3.95 MB raw), +3 | 20 sequential requests and preflights; estimate 6 to 9 s of network on Slow 4G before anything shows, plus 4.2 s CPU measured at 4x |
| return to app | same as open (docs pages only) | 1.76 MB raw (2 years), 2.64 MB (3 years) |
| tick first set of the day | `GET docs?path=eq` + `POST docs` upsert (new day doc), 2 requests | 2 B + 0 |
| tick later sets, untick | 1 `rpc/yc_update` | 684 B |
| switch tab | 0 | 0 |
| food search | 0 (after the tables load) | tables 1.16 MB raw once |
| open Settings/Progress | 0 | 0 |

The whole account is loaded at start: yes, every row of the user into an in-memory `Map` (`web.js:51-61`), then each subscriber receives clones. Memory: 13 MB heap at 1,160 docs, 22 MB at 1,733 (page reading, rough). With 3 years of daily logs (1,733 docs, 2.64 MB): Train usable 2.18 s at 4x with no network delay (2 years 2.03 s), Progress long task 859 ms (8 ex), Settings 865 ms, foreground 374 ms. With 20k docs: Train usable 4.22 s at 4x with no network delay, foreground 591 ms, Settings 952 ms. The limit is more likely to be hit by notes/myfoods/meals than by daily logs: daily logs reach 20,000 docs only after about 27 years of one session and one food day per day. A person who imports years of history from another app as one doc per day still stays under about 3,000 docs.

Recommendation, in order of value: (1) delta sync by `updated_at` for foreground and boot with a local copy (IndexedDB) so a repeat open fetches only changes; (2) stop fetching sessions/food older than the Progress range until Progress asks for them, since Train only needs the last weeks; (3) request pages in parallel after the first (`Range` headers against a known count, or `Prefer: count=exact` on the first request). Effort L for (1) and (2), S for (3).

## 5. Connector (section 4), by reading and by running `mcp_bench.mjs`

Account: 40 exercises, 6 plan days of 6 exercises, 150 sessions of 6 exercises x 4 sets, 300 food days x 6 entries, 60 saved foods, 15 meals, 60 notes (632 docs, 0.69 MB). Tokens are characters / 3.5 (estimate, not a tokenizer). "DB" = requests to PostgREST, in parallel where the code uses `Promise.all`.

| call | DB requests | read from DB | returned | time (40 ms mock round trip) |
|---|---:|---:|---:|---:|
| `initialize` | `/auth/v1/user` once per token per 60 s + `docs?path=eq.yc` (day line, cached 60 s) | 0.3 KB | 1.2k tokens | 60 ms |
| `tools/list` | 0 | 0 | 23.7 KB = about **6.8k tokens** | 2 ms |
| `get_overview` | 5 | 34 KB | 0.3k | 59 ms |
| `get_plan` | 4, then `loadWeights` (sessions limit 60) and the library, in 3 stages | 159 KB + 51 KB site file | 1.8k | 144 ms |
| `list_exercises` | 3 (yc, exercises, 60 full sessions) | 154 KB | 1.1k | 98 ms |
| `get_sessions` (default 10, summary) | 3 | 35 KB | 2.0k | 47 ms |
| `get_sessions` `detail:true`, 10 | 3 | 35 KB | 5.8k | 49 ms |
| `get_sessions` `detail:true`, 60 | 3 | 159 KB | **35.0k** | 60 ms |
| `get_exercise_history` | 2 (exercises + 200 sessions) | **378 KB** | 0.5k | 95 ms |
| `get_notes` (default, 100 read) | 1 | 11 KB | 0.5k (2.8k with all) | 44 ms |
| `search_foods` first in a copy | 3 site files (1.16 MB) + yc + myfoods limit 2000 | 7.9 KB + 1.16 MB | 0.9k | 162 ms (170 ms CPU for fetch+parse+index, locally) |
| `search_foods` warm | 2 (yc + myfoods) | 7.9 KB | 0.9k | 67 ms; 16 to 45 ms CPU for the scan |
| `search_foods` 4 queries | 2 | 7.9 KB | 1.6k | 172 ms (CPU scan x4) |
| `get_food_day` | 2 | 1.2 KB | 0.2k | 45 ms |
| `get_my_foods` | 3 | 10.9 KB | 1.7k | 45 ms |
| `log_meals` (2 items) | 7 (5 reads, 2 writes) | 8.4 KB | 0.1k | 220 ms |
| `add_sets` (3 sets) | 6 (4 reads, ensure, patch x2) | 10.7 KB | 0.07k | 215 ms |

Findings:

- **Cold start** (reading, plus local run): module load 107 ms in Node; first food call fetches 3 files (1.16 MB, 278 KB gzip) from the site (`loadFoods`, `index.ts:613`), JSON-parses 1.16 MB, builds 9,611 items with folded word arrays: 171 ms locally; RSS grows 74 MB, heap 13 MB. This repeats for every new function copy (idle copies are dropped; the number is "per running copy" as the task says) and the library file (51 KB) for `get_plan`. On a cold Supabase isolate add the network fetch from GitHub Pages: estimate 150 to 400 ms (not measured, I cannot reach the internet). Edge Function limits (CPU time, memory) I could not verify from here; check them against 0.2 s CPU per cold start and 0.02 to 0.17 s per search call.
- `search_foods` scans all 9,611 items for every query with several regexes (`index.ts:631` onwards); 8 queries per call is about 150 to 300 ms of CPU. A first-letter or word-prefix index built once at load would make it about 1 ms per query.
- Reads that are thrown away: `get_exercise_history` hard-codes `limit: 200` sessions (`index.ts:1130`) for a result of at most 60 points, 378 KB here and more for people who log many exercises per day. `loadWeights` (`index.ts:537`, `STEP_SESSIONS = 60`) is run by `get_plan` and `list_exercises` just to compute step and last load. A 256 KB document limit means one session doc can be large.
- `search_foods` reads `yc` (root) and up to 2,000 saved foods on every call, but the day line caches `yc` for 60 s; share that cache.
- `get_sessions` with `detail:true` and `limit:60` gives about 35k tokens, which most clients will truncate or flag; cap detail at 10 sessions or at a token budget.
- `tools/list` is 6.8k tokens before any work. 25 tools with long descriptions; the multi-line tool descriptions and schemas can be shortened (a model reads it once per conversation, so the cost is the context, not the latency).
- Round trips: `add_sets`, `log_meals` do 5 reads before the first write in 2 stages. One extra `get` of the day doc and a separate `ensure` + `patch` could be one `rpc` (an upsert-merge function), saving 2 round trips (about 100 to 200 ms per call over real latency).
- Fixes. (a) Bundle the three food files with the function (or a build-time prebuilt index) instead of fetching them from the site: removes the cold network fetch and removes version skew between the function and the site's JSON; (b) `get_exercise_history`: ask for `limit: min(200, 3 x requested)`, or add an index doc per exercise on write; (c) `loadWeights`: store the step/last load per exercise in the exercise doc at write time (the app and `add_sets` already write the log), so these tools do not read 60 sessions; (d) cache `loadExercises`/`loadDays`/`root` for 30 to 60 s per user, invalidated by the function's own writes. Expected: `list_exercises` from 3 reads/154 KB to 1 read/5 KB, `get_plan` from 160 KB to 10 KB, `get_exercise_history` from 378 KB to about 120 KB or less. Tests: `supabase/tests/mcp.test.mjs` (5.9 s) asserts several of these outputs and the `yc/exercises` read paths; the tests that count requests or inspect `limit=` would need to change.

## 6. Test suite (section 5)

I did not run `tests/run.sh` (it rebuilds). I timed suites directly with `YC_PORT=9087 YC_PROFILE=1`:

| suite | wall | sessions | boot per session | fixed sleeps |
|---|---:|---:|---:|---:|
| `e2e_progress` | 2.4 s | 2 | 0.45 s | 0.0 s |
| `e2e_train` | 3.6 s | 2 | 0.5 s | 0.6 s |
| `e2e_logging` | 7.0 s | 3 | 0.5 s | 2.9 s (43 %) |
| `e2e_search` | 10.5 s | 4 | 0.45 s | 4.2 s (41 %) |
| `e2e_progression` | 17.6 s | 12 | 0.48 s | 3.4 s |
| `e2e_setfit` | 20.8 s | 12 | 0.45 s | 7.2 s (35 %) |
| `e2e_strava` | 23.4 s | 16 | 0.46 s | 7.2 s |
| `e2e_onboard` | 28.1 s | 14 | 0.43 s | 7.2 s |
| `e2e_custom` (slowest) | 43.5 s | 15 | 0.43 s | 16.3 s (38 %) |

Node tests: seven files 0.04 to 0.11 s each (`starter.test` 1.0 s), `supabase/tests/mcp.test.mjs` 5.9 s.

`tests/affected-map.json` records a total of 1,504 s over 63 suites (slowest: `e2e_custom` 102 s, `e2e_strava` 64 s, `e2e_onboard` 58 s, `e2e_setfit` 56 s, `e2e_progression` 55 s, three ticket suites 41 to 53 s), but those were measured with coverage on and under parallel load; the six I re-timed ran in 31 to 43 percent of the recorded time. So a serial `--all` is probably about 10 minutes (estimate: 1,504 x 0.4); with `-j 6` on this 4-core machine a few minutes, bounded by CPU, not by the longest suite. I did not run `--all` to confirm.

Where the time goes:

- **Boot per session** about 0.45 s x 265 `session(pw` call sites = about 120 s serial. Each session makes a new context and loads the 820 KB app, 13 scripts, and runs the Home -> Train click (`harness.py:222-246`). Options: a lighter test page that skips `captcha.js`, `tickets.js`, `strava.js` unless the test needs them (they are only for their own screens); or reuse one context and `page.goto` with a fresh `localStorage` for suites that do not need a clean browser.
- **Fixed waits**: 277 `wait_for_timeout` calls, 119 s nominal (300 ms x 86, 500 ms x 49, 400 ms x 39, 600 x 18, 900 x 14, 1,500 x 5; the largest uses are `e2e_custom` 17, `e2e_onboard` 8, `e2e_search` 5), plus `until()` and `settled()` poll in 100 ms steps (counted as "sleeps" by `YC_PROFILE`, so part of the 35 to 43 percent is waiting for the app's own 600 ms debounces such as the profile save). Replace fixed waits after clicks with `expect`-style waits on the thing that changes; where the wait is for a debounce (profile save 600 ms, `app` `meTimer`), expose a test hook to flush it. Expected: 20 to 30 percent off the sleep-heavy suites (about 40 to 60 s of CPU across the suite).
- **Browser start**: 0.2 to 0.8 s per file, fine (headless shell).
- **Parallelism**: `-j 6` default; this machine has 4 cores, so use `os.cpu_count()` (`run.py:244`). Shard long files (`e2e_custom`) further: it is already sharded; six files in `noshard` (`e2e_gentle`, `e2e_merge`, `e2e_onboard`, `e2e_review`, `e2e_tickets`, `e2e_tickets2`) cannot be split and `e2e_onboard` alone is 28 s.
- The affected-map already skips most of the suite on a normal change; `--all` only matters for releases or test-setup changes. A change in `web.js` or the inline boot code runs the smoke set or everything (`CORE` 0.7), so the highest-value performance fixes above (P-01, P-04) trigger `--all`.

## 7. Findings

Severity: P1 hurts a common flow; P2 friction; P3 polish. Effort S/M/L.

| id | sev | where | what, evidence | recommendation | effort / expected gain |
|---|---|---|---|---|---|
| P-01 | P1 | `web.js:36-37` (`notify`), `:29-35` (`fire`), `src/yes-coach.html:10514` (`toMap`), `:10530` (`refresh`), `:10767-10777` (9 subscriptions) | One write fires every subscriber; each clones its collection twice (`data()` then `toMap`) and calls `refresh()` which re-renders Train. Tick = 9 `renderTrain` + 1,162 clones; boot = 19 `renderTrain`, 3,482 clones. 370 to 410 ms long task per tick at 4x with 2 years. | `notify(path)`: collect changed paths, fire only subscribers whose doc or collection contains one. `refresh()` per frame, not per subscriber (`requestAnimationFrame` coalescing) so boot renders once. Patched copy: tick 400 to 480 ms to 114 to 120 ms, boot clones divided by about 3. | S / tick -70 percent, boot -250 ms at 4x. Tests: run `--all`; first `e2e_logging`, `e2e_keepstate`, `e2e_merge`. |
| P-02 | P1 | `:5265` `bestSeries`, `:5317` `progressRows`, `:5324`, `:5331` | `bestSeries` merges the entire log by date on every call; `progressRows` calls it twice per exercise. Progress at 2 years: 765 to 924 ms (8 exercises), 2.57 s (30 exercises). | Merge once per `S.sessions` object, cache per exercise, reuse the series for the PR check. Patched copy: 2,565 to 706 ms. | S / -72 percent. `e2e_progress`, `e2e_pr`, `e2e_pranim`, `e2e_rolling`. |
| P-03 | P1 | `:7349` `paintExport`, `:7170` `buildExportText`, `:2001`, `:10540` | The AI export text (all sets, notes, progress rows) is rebuilt every time Settings opens and on every refresh while it is open. 507 to 679 ms (8 ex), 2.1 s (30 ex) at 4x; with P-01 nine times per change. | Build on demand: Copy/Download/Preview already call `paintExport()` at `:7381-7382`; drop the calls at `:2001` and `:10540`, build when the box is opened. | S / Settings open about 0 ms. `e2e_claude`, `e2e_share`, `e2e_langonly` if they read `#ex-out` without pressing. |
| P-04 | P1 | `index.html:1657-1669` (from `build.py`) | 13 serial script fetches; Train usable 4.9 s, LCP 4.98 s on Slow 4G + 4x. Data request starts at 2.9 s. | Preload the scripts (measured: 3.3 s, LCP 3.2 s), or merge the 12 small scripts into one file (one request, one cache entry, 12 round trips fewer), `defer` what is not needed to first paint (`tickets.js`, `push.js`, `strava.js`, `share.js`, `starter.js`, `plancheck.js`). With bundling the first paint stays at 0.74 s because the HTML is not competing with 13 requests. | M / -1.6 s Train usable (preload); more with bundling and deferral. CSP hashes are computed in `build.py`; scripts are `'self'`, no change needed. `sw.test.mjs` unaffected. |
| P-05 | P1 | `i18n.js:246-259` | `html{visibility:hidden}` until the 91 to 99 KB dictionary arrives; no-cache each load. Dutch first paint 3.19 s vs 0.74 s; repeat 1.36 s. 5 of 6 languages. | Show the page at once and translate when ready (a flash of English is what the 2.5 s timeout already allows), or inline a small dictionary for the first screen into `index.html`, split the rest by view and cache it with a versioned name instead of `no-cache`. | M / first paint for non-English from 3.2 s to about 0.75 s. `e2e_langonly`, `e2e_langexercises`, `e2e_onboard` (language picker). |
| P-06 | P1 | `web.js:51-61`, `:90-99`, `:271-272` | Whole account downloaded serially at every start and every foreground/online event; 1.76 MB raw, 325 ms task (2 years); 20k docs: 20 serial requests. | Delta sync with `updated_at=gt.`, keep the last timestamp in `localStorage`/IndexedDB; full pass only after a long absence or error; fetch later pages in parallel once the first returns. | L / foreground from 1.76 MB and 325 ms to a few KB. `e2e_keepstate`, `e2e_merge`. |
| P-07 | P2 | `:6389-6412`, `:6414`, `:6997` | Food tables (1.16 MB, 278 KB gzip) are fetched on the second typed letter; 2.28 s to the first result on Slow 4G + 4x; build is 485 to 527 ms long task. | Prefetch on Food tab open / field focus; precompute folded words and display names in the JSON at build time; `<link rel=prefetch>` is also enough for the files. | M / first search about 0.5 s on a phone. |
| P-08 | P2 | `:4035` `setWidth`, `:4570` `paintRow` | Each paint writes `inp.style.width` then reads `clientWidth` and `scrollWidth` per input, a forced layout per input. 49 to 60 layouts per tick (typing: 5 to 7). `get clientWidth` self time 139 ms. | Size from character count only (`ch` units already do) and run the overflow test once per row after all writes, only when the value text changed. | S / about -100 ms per tick at 4x. |
| P-09 | P2 | `index.html:1669` (`vendor/d3.min.js`) | 93 KB gzip on the critical path; d3 is used only by charts (Progress, Food trend, export; src `:5100-5532`, `:7089-7206`). Its request takes 3.58 to 4.18 s of the waterfall. | Load on first need (`import()` or a script tag added when Progress/Food/Settings first open), or replace the 5 d3 functions used (`mean`, `sum`, scales) with local code. | M / -0.6 s Train usable on Slow 4G. |
| P-10 | P2 | `build.py:17-18`, all `<script src>`, `fonts/`, `foods-*.json` | No content hash in file names; `max-age=600` (GitHub Pages default, unverified) so old and new files can mix for 10 minutes; i18n is `no-cache`. | Append `?v=<build>` (or a hash) to every local script, CSS, JSON and dictionary URL in `build.py` (the build string already exists). Then the cache can be long (the host decides the header; the URL changes per release). | S / removes mixed-version window. |
| P-11 | P2 | `sw.js`, `push.js:14` | The worker only does push and is registered only after rest alerts are on; the app has no offline start and every visit after 10 minutes fetches 220 KB of HTML again. Not a stuck-old-version risk (it activates at once, caches nothing). | If a repeat-visit goal exists, cache the build's files in the worker keyed by the build string and update in the background; otherwise leave it and say so in README so nobody expects offline. | M (optional). |
| P-12 | P2 | `:10518` `syncTz` | Writes `settings.tz` to the root doc at first load; on Slow 4G this is a round trip at 4.6 s that blocks nothing but competes with `is_admin` and tickets. | Do it after the first paint is idle (`requestIdleCallback`), or only when the stored zone differs. | S. |
| P-13 | P2 | `tickets.js:635`, `tickets.js:237` | Every user, every load: `rpc/is_admin` and a tickets list (limit 100) before the person asked for either. | Run the admin check only for the allowed owner email (the app already knows `planCheckOnly` emails) and the tickets list only when Feedback or the pop-up needs it. | S / 2 requests (+2 preflights) fewer per start. |
| P-14 | P2 | `supabase/functions/mcp/index.ts:607-625` `loadFoods`, `:631-` `searchOne` | Per function copy: 3 fetches (1.16 MB) + parse + index (171 ms CPU locally); every search is a linear scan with regexes (16 to 45 ms; 4 queries 170 ms). | Bundle the tables (or a prebuilt index) with the function; build a word-prefix map once; ship folded words in the JSON (same fix as P-07). | M / cold start -fetch time, each search 16 to 45 ms down to about 1 ms. |
| P-15 | P2 | `index.ts:1130` (`get_exercise_history` limit 200), `:482` + `:537` (`loadWeights`, `STEP_SESSIONS = 60`) | Large reads for small answers: 378 KB for 0.5k tokens; 150 to 160 KB for `list_exercises`/`get_plan`. | Read `limit` proportional to the request; store step and last load on the exercise doc at write time; cache per-user reads 30 to 60 s. | M / -60 to -95 percent bytes read. |
| P-16 | P2 | `index.ts` `get_sessions` (`detail`), `tools/list` | `detail:true, limit:60` returns 35k tokens; `tools/list` costs 6.8k tokens each conversation. | Cap detail to 10 sessions or a token budget and say "more" in the result; trim tool descriptions. | S. `mcp.test.mjs` for the cap. |
| P-17 | P3 | `tests/e2e/*.py` (277 `wait_for_timeout`), `harness.py:177 until` | Fixed waits are 35 to 43 percent of wall time in `e2e_custom`, `e2e_search`, `e2e_logging`, `e2e_setfit`. | Wait on the condition; add a test-only flush for the 600 ms save debounces. | M / 20 to 30 percent of those suites. |
| P-18 | P3 | `harness.py:222-246`, `run.py:244` | 0.45 s boot per session x 265 sessions; `-j 6` on 4 cores. | Skip unrelated scripts in test pages or reuse contexts; default `-j` to `os.cpu_count()`; keep `e2e_onboard` (28 s, in `noshard`) from being the tail. | M. |
| P-19 | P3 | `harness.py` (`/rest/v1/docs` GET) | The fake ignores `offset`, `limit` and `order`, so an account of 1,000 or more docs never ends (`web.js:52-57` loops until a short page). I had to add paging to my own stand-in. | Honour `offset`/`limit`/`order` in `Backend.handle`; then add a 1,500-doc test so a paging regression is caught. | S. |

## 8. Keep

- Optimistic local state for sets: the tick shows pressed in 8 to 18 ms; the write happens after. Do not make the UI wait for Supabase.
- One `rpc/yc_update` per set after the first (684 B): small, atomic merge; no per-set read.
- Realtime plus cache: tab switches cost 0 requests; Food tab 114 to 129 ms, Plan 57 to 78 ms at 4x are fine.
- Fonts are self-hosted with `font-display: swap` and `unicode-range` (only 5 of 17 files load in a Latin locale); first paint is 0.74 s in English on Slow 4G.
- `sw.js` is tiny and cannot hold an old version; the CSP hashes are built per release.
- The connector caches the token check and the day line for 60 s, parallelises reads with `Promise.all`, caps `get_notes`, returns lean JSON (empty fields dropped), and fetches the food tables once per copy.
- Exercise library and food tables as plain JSON files: easy to cache and compress.

## 9. Not checked

- Repeat visit after `max-age` expires with real 304s (my server's conditional path did not engage), and GitHub Pages' actual headers (`max-age=600`, brotli or not): no internet here, so both unverified.
- Real Supabase latency, whether it sends `Access-Control-Max-Age` (preflight cache), and the Edge Function CPU/memory limits and cold-start time: cannot call or deploy. Connector numbers are local with a 40 ms mock round trip.
- Real payload compression for real accounts (my seeded data gzips about 24:1; real data will be larger on the wire).
- Real phones: all CPU numbers are Chrome's 4x throttle on this machine, not a device.
- A full `tests/run.sh --all` (it rebuilds); the 10-minute serial figure is an estimate from six re-timed suites and the recorded map.
- Food search with the Food DB repeated on repeat visits, iOS Safari memory with 20k docs, `web.js` behaviour on slow `visibilitychange` bursts (several quick foregrounds in a row would each start a full resync, not coalesced; reading only).
- Screenshots saved: `audit/shots/08/progress_big.png`, `progress_small.png`, `food_search_*.png`, `train0.png` (a rest day: with a seeded weekday the Train page showed "Rest day" and "Start Legs day"; I did not investigate why `weekday: DOW[today]` on the Push template did not mark today as planned, the e2e train test seeds the same way).
