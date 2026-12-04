# 07: Settings, sign-in, translations, accessibility, layout, consistency

Scope: cross-cutting. Built `index.html` of 2026-11-26 (HEAD 8bb4d01), run in the e2e harness (Chrome, Supabase faked), port 9070. Scripts: `audit/work/07/*.py`. Screenshots: `audit/shots/07/`. axe-core 4.x was fetched with npm into `audit/work/07/node_modules` and loaded from a local file; raw results are in `audit/work/07/axe.json`. Seed data was small (3 lifts, 6 workouts, one food), so counts of violations are a floor.

## 1. Summary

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

## 2. Findings

Severity: P0 loses data, P1 hurts a common flow, P2 friction, P3 polish. Effort S/M/L.

### Settings, account, backup, integrations

| id | sev | where | what and evidence | recommendation | eff |
|---|---|---|---|---|---|
| S-01 | P1 | `web.js:276-283` (`onAuthStateChange` handles only PASSWORD_RECOVERY and a session), `src/yes-coach.html:1863-1881` (`paintSave`) | I made every Supabase call return 401 `JWT expired`, ticked a set. Result: savebar "1 set not saved. Kept on this phone." and nothing else; `#auth` stays hidden (`audit/shots/07/expiry_390.png`). It retries every 20 s for ever. The same applies when the person signs out in another tab or changes the password. The sets are safe locally, but the text suggests "no signal", not "sign in again". Guess: a refresh token that fails (revoked, 60-day idle) behaves the same. | Handle `SIGNED_OUT` and refresh failure: show "You were signed out. Sign in to save N sets" with a Sign in button that opens the form without clearing the queue. | M |
| S-02 | P2 | `web.js:196-214` (`#au-form` submit) | A sign-in request that never answers (route held open 25 s): message stays "One moment…", button stays disabled (`audit/work/07/s5b.py`). Offline, wrong password, rate limit, duplicate email and blocked captcha all give clear messages (checked). Only the hang has no way out. | Add a 15 to 20 s timeout that re-enables the button and says "Taking long. Check your connection and try again." | S |
| S-03 | P3 | `web.js:210` | A server error (HTTP 500) shows the raw server text ("boom"). Other errors are mapped to plain sentences. | Map unknown errors to "That did not work. Try again in a moment." | S |
| S-04 | P2 | `web.js:249-259` (`#acct-del`) | Delete account is two taps on the same button within 6 s. Tested: the first tap changes the label to "Tap again to delete everything" and writes a warning under the buttons; a second tap, even instant (double-tap), deletes. No typed word, no delay, and the warning sits below the fold on a small phone. The text tells the person to make a Full backup first but offers no link to it. Sign out sits right above it with the same size. | Make the second step a real confirm (the app already has `confirmBox`) with a link to Full backup, and a 2 s lock before the second tap works. | S |
| S-05 | P3 | `web.js:244` | Account note: "Signed in as … Your data is the same on all your devices." Earlier audit row 11 asked to drop the second sentence; still there. "Privacy" link inside Account and again under Help, also still there (earlier row 11). | As in DESIGN_AUDIT section 11. | S |
| S-06 | P2 | `src/yes-coach.html:10260`, `10271` (push note) | Rest-alert note reads "Notifications are blocked for Yes Coach!. Allow them in your phone settings…" Double punctuation ("!.") and "phone" is wrong on a desktop, where the row also shows. | "Notifications are blocked for this app. Allow them in your device settings, then switch this on." | S |
| S-07 | P3 | Settings > Barbell, `#set-bar` | The plate-bar select is 3 px wider than a 360 px screen (right edge 363); it is the only element that makes Settings scroll sideways (`audit/work/07/s3.py`). | `max-width: 100%` / `min-width: 0` on `.set-bar select`. | S |
| S-08 | P3 | Settings > About you, Connected AI apps | Age, weight and height inputs are 40 px high; "Privacy" and "Step by step" links 27 px; the reps input in the workout is 23 px wide (44 high) and the workout date chip 61x32. All below 44 px (DESIGN rule). | Raise to `min-height: 44px`; add padding to the inline links. | S |
| S-09 | P2 | `privacy.html`, `connect.html` | Both pages are English only in all languages (`s8.py`: with `yc-lang=de` the text stays English; they do not load `i18n.js`). `consent.html` is translated. The privacy page is the one a legal reader needs in their own language. | Load `i18n.js` and add the two pages to the dictionaries, or state at the top that the page is English only. | M |
| S-10 | P2 | `privacy.html` | Says "Feedback & Requests tab", "Settings, Delete my account" and "Settings, Strava"; the app calls these More, "Feedback and requests" (tab "Request"). It does not mention the calendar link (the app stores a secret feed URL and your plan text server-side, `calendar.sql`), which exists in code behind a flag. Guess: the flag is off for most users now, so it must be added before the flag opens. | Fix the names (see C-01) and add the calendar feed before it opens to everyone. | S |
| S-11 | P3 | Home, privacy contact | Voice: Home says "They come straight to me", Feedback says "Built by one person… You hear back", the question card is signed "Yes Coach!", the popup says "Yes Coach! built your feature request". Three voices (I, we, the app). | Pick one; "Built by one person" suggests "I" or the app name consistently. | S |
| S-12 | ok | Backup and restore | Full backup downloads (`yes-coach-<date>.json`, includes plan, sessions, food, meals, my foods). Restoring a wrong file ("not a Yes Coach! backup") and a non-JSON file both give a clear message. Restoring the same backup says "Nothing to restore. This backup is already here." No finding. | none | |
| S-13 | P3 | Settings, units | Loads are kg only; there is no unit setting (README and CONTRIBUTING do not mention pounds). Import converts lb. See U-01. | see U-01 | |

### Translations (360 px, six languages)

Method: every main screen at 360 px in en, nl, es, de, fr, it (`audit/shots/07/m_*.png`, `s1.py`, `s4.py`); visible text, aria-labels, placeholders and titles compared against English (`texts.json`). No page overflow except S-07. Tab labels fit at 360. At 320 px fr "Entraînement" (58 of 51 px) and "Alimentation", it "Allenamento" and de "Fortschritt" touch or run into the neighbour (P3, I-09). Plan, Train and Food chips fit in German at 360 (checked).

| id | sev | where | what and evidence | recommendation | eff |
|---|---|---|---|---|---|
| I-01 | P1 | `src/yes-coach.html:8973`, `9025` (week/month day aria: `name + ' done'`, `' planned'`, `' in progress'`), `9667` (`'Train on '` / `'Stop training on '`), `5394` (lift row), `5239` (chart), `5083`/`7058` (`'Show ' + word`) | Spoken names stay English. Examples in de: "Fr 4 Dez, heute, Push day planned"; "Train on Mon"; "Calories per day: 4 Dez 89 kcal"; "Arbeitssätze pro Woche: 2 Nov, 0 Sätze in 0 Trainings; … 30 Nov (so far)". Lift row: "Bench press, new personal record. Neuester bester Satz 82.5 kg × 5, estimated one-rep max 96.3 kg, best 82.5 kg × 5, trend better +2.1% over 4 workouts. Anzeigen-Diagramm". The same literal fragments appear in all five languages (`texts.json`). A German screen-reader user hears English mixed with German on the most used rows. | Move these aria sentences into whole translatable sentences with `{0}` placeholders instead of concatenation, and add them to the dictionaries. | M |
| I-02 | P2 | same | The visible card for the same date says "Pause", but the spoken one says "workout done"/"rest" in English (Train: "Di 1 Dez, Pause" is translated, "workout done" is not). Inconsistent inside one string. | As I-01. | S |
| I-03 | P2 | `5083`, `7058`, `5239` | Glued fragments break grammar. de period buttons: "dem letzten Monat anzeigen", "den letzten 3 Monaten anzeigen", "deinem gesamten Verlauf anzeigen" (verb after a dative with no head); "Kalender für dem letzten Monat" (wrong case). fr: "Calendrier de le dernier mois" (should be "du"). en is "Show the past month", so the piece "the past month" was translated as a standalone phrase. Plural: "1 Sätze in 1 Trainings", "0 Sätze in 0 Trainings". | Whole sentences per period (5 strings), or pass the period label and let each language put it. Add singular entries. RULES.md already requires separate singular and plural strings. | M |
| I-04 | P1 | Settings, `web.js:241-244` | "Account" (heading) and "Sign out" are English in nl, es, de, fr, it (`texts.json`: `T:Account`, `T:Sign out`). The section is created by `web.js`, not the main file, so the dictionary pass does not reach it. The note "Signed in as…" and "Delete my account" are translated, so one block mixes both. | Route the `web.js` strings through the same `t()` as `push.js` does. | S |
| I-05 | P1 | Feedback tab, `tickets.js:461` | Section title "Send us something" is English in all five languages; page title and tiles are translated. It is the first heading on the page. | Add to the dictionaries (it is a fixed string; the miss may be the capitalised CSS). | S |
| I-06 | P2 | About you, `src/yes-coach.html` age/weight/height inputs | Placeholders "years", "kg", "cm" are English in all languages (`texts.json`: `A(placeholder):years`). Food search placeholder "kwark, banaan, rice…" is Dutch/English everywhere and is cut to "kwark, b" at 360 px in all six languages (screenshots `m_food_*.png`). | Translate the unit placeholders; shorten the search example so it fits ("Search a food"). | S |
| I-07 | P2 | Food list `src/yes-coach.html:6346`, `6150`, `6563` | Macro line "P 1.1 g · C 23 g · F 0.3 g" uses P/C/F in every language while the header says Eiweiß/Kohlenhydrate/Fett, Protéines/Glucides/Lipides. Decimal point everywhere ("0.3 g", "82.5 kg", "96.3") in nl/de/fr/es/it, where the comma is standard. Input accepts a comma (`parseNum`), so what you type and what you see differ. | Localise the letter (E/K/F, P/G/L, P/C/G) and use `toLocaleString(lang)` for display. | M |
| I-08 | P3 | Plan, day picker `5648` | Day pickers show "Push day (Fri)" with the English weekday abbreviation in nl/es/de/fr/it (the day names are the person's, the weekday is the app's). Exercises list "Push day (Fri)". | Run the weekday through the same short-day translator as the week bar. | S |
| I-09 | P3 | 320 px | fr, it, de bottom-bar labels overflow their tab by 3 to 7 px at 320 px (`s17.py`). Fine at 360. | `letter-spacing` or font-size step under 340 px. | S |
| I-10 | P3 | Train, de | "Heutiges Workout ändern" next to "Training starten" and "Trainingstag": German mixes Workout and Training; nl uses "training" for both; es "entrenamiento". Follows V1. | Decide per language in the glossaries. | S |
| I-11 | P3 | Exercises, by design | Exercise names are English by default; "Translate exercise names" is a checkbox in Languages (hidden until a non-English language is picked). It is stated, so not a bug; just note that with it off a Dutch user sees "Romanian deadlift" next to translated muscle names. | Consider on-by-default for the library names when the language is not English. | S |

### Sign-in and sign-up

Tested in `s5.py`, 360 px, six languages, a faked Supabase and a stubbed Turnstile. Results: wrong password "Email or password is wrong."; rate limit and duplicate email have plain messages; offline "No connection. Try again when you are online."; Turnstile blocked "The human check could not run. Turn off content blockers for this site and try again."; empty or malformed email and short password are caught before the request. The form has labels, `autocomplete` (current-password, new-password), a show-password toggle with `aria-pressed`, and the message is `aria-live`. The sign-in screens translate cleanly (`m_auth.png`, `m_authup.png`). Open items: S-01, S-02, S-03.

| id | sev | what | rec | eff |
|---|---|---|---|---|
| L-01 | P3 | Wrong-password message does not offer the reset link (Forgot password? is two rows below, below the fold on 320 px). | After a wrong password, scroll to or highlight "Forgot password?". | S |
| L-02 | P3 | Signed out: the language picker (`.yl`) on Home intercepted a click on Sign in in my run when its list was open (Playwright "yl-b intercepts pointer events"). Guess: only when the list is open, and a real person closes it first. Unverified. | Check the open list is dismissed on tap-outside. | S |

### Accessibility

Method: axe-core on Train, Plan, Progress, Food, Feedback, Settings (all sections open), Exercises, workout, rest bar, edit day, lift detail, food search, Home, sign-in, privacy, consent, connect, in light and dark at 360/390 px. Keyboard run at 1280 px (`s11.py`).

| id | sev | where | what and evidence | recommendation | eff |
|---|---|---|---|---|---|
| A-01 | P2 | `radioTabs` `src/yes-coach.html:1628-1640`, `#fd-name` search | `role="radio"` with `aria-pressed` (not allowed on radio; axe critical, 4 places: Plan miss-a-day, Food chart metric, Appearance, lift detail chart metric). `#fd-name` has `aria-expanded` on an `input type=search` (not allowed). axe `aria-allowed-attr`. | Drop `aria-pressed` on radios (keep `aria-checked`); on the search use `role="combobox"`. | S |
| A-02 | P2 | `#tab-feedback`, Plan "Edit day", Progress lift rows, workout exercise chips | axe `label-content-name-mismatch` (serious): visible "Request" but the name is "Feedback and requests"; visible "Edit day" but the name "Edit Push day"; lift rows and exercise chips name start with something else than the visible text. A voice-control user saying "tap Request" fails. | Start the accessible name with the visible text ("Request, feedback and requests"; "Edit day, Push day"). | S |
| A-03 | P2 | Whole app at text 200% (`document.documentElement.style.fontSize = '200%'`, `s13.py`, `m_zoom.png`) | Train page scrolls sideways (scrollWidth 424 at 360); workout 392. The target box stacks "3 / × / 8 / @ / 82.5 / kg" one token per line; "Next exercise" is cut off; "…" menu clipped; the six tab labels run together ("PLANPROGRESSFOOD", 2 labels clipped), the bar stays 57 px high. Settings and the More list hold up. This is a proxy for browser text zoom and Android font scale; iOS Dynamic Type does not scale web pages this way. | Test with `font-size` scaling in the e2e; allow the target box and the bottom bar to wrap or lose the icon label. | M |
| A-04 | P3 | Home `.hm-shots` carousel | axe `scrollable-region-focusable`: a keyboard user cannot scroll the screenshot strip. Home hero third line (orange #ff8a65 on white, 24 pt) is 2.31:1; large text needs 3:1 (axe `color-contrast`, only in light). | `tabindex=0` on the strip; use the dark blue or the darker orange for the hero line. | S |
| A-05 | P3 | Progress, light mode: `.p-ch.up` | Progress badge "▲ +2.1%": green #1f7a50 on its 14% tint (#d5e3e3) is 4.02:1; below 4.5 for that size. Only contrast failure found in the main screens. | Darken `--good` slightly in light mode. | S |
| A-06 | P3 | Lift detail chart | axe `nested-interactive`: the chart svg has focusable children. | `role="group"` or remove from tab order. | S |
| A-07 | P3 | `#tabs-nav`, all pages | axe `region` (content outside landmarks) and `page-has-heading-one`: the app views have no `h1`; only the logo is an h1 on Home/sign-in. No skip link (`s11.py`). `role=tablist/tab` on the main nav: all seven tabs have `tabindex=0` and arrow keys do not move between them (pattern not implemented). | Use `<nav>` with `aria-current="page"` instead of tablist, or implement roving tabindex; give each view an h1 (the toolbar title). | M |
| A-08 | P3 | Touch targets | See S-08. In the workout: ↑ ↓ ✕ are 40x44, the reps field 23x44, the date chip 32 high. In the rest, nearly everything is 44. | as S-08 | S |

Checked and fine: contrast of `--ink-soft` on both block tints in dark mode is 7.2:1, the control border `--ctl` is 4.1:1; focus ring is always visible (2 to 3 px solid on every button tested; custom select styles use a shadow); `prefers-reduced-motion` has a global rule that turns off transitions and animations (`src/yes-coach.html:1173`); theme is applied before paint (`index.html:9`); toast and savebar are `role=status`.

### Layout and the installed app

Overflow check at 320, 360, 390, 430, 768, 1024, 1280 and landscape 844x390 on the six main views (`s12.py`): no horizontal overflow at any width (the only hit is the harmless `press-ripple` span). Sidebar from 64 rem works (240 px, full height). Bottom bar below 64 rem including 768 px (content stretches to about 710 px on a tablet, no max width on cards; only buttons span the card).

| id | sev | where | what | recommendation | eff |
|---|---|---|---|---|---|
| Y-01 | P2 | Landscape phone, workout (`land_workout.png`) | Appbar 55, exercise bar, rest bar 64 and the Next/Finish bar 53 leave about 130 px of the 390 px height for set rows. One row is visible. | Hide the exercise chip row and compact the rest bar in landscape (`max-height: 480px`). | M |
| Y-02 | P3 | Train, 768 px | Bottom bar with 710 px wide cards, 6 labels spread over 750 px. Sidebar only from 1024. Works, but the nav sits far from the thumb on a tablet. | Optional: sidebar from 48 rem. | S |
| P-01 | P2 | `sw.js` | "It caches nothing and answers no requests": offline cold start is a browser error page. Writes are kept locally while online-less (savebar), but you cannot open the app in a basement gym. Guess: Chrome may still offer install (fetch handler not needed any more), unverified. | Cache the shell (`index.html`, fonts, scripts, `vendor/`) with a version key; keep push as is. | L |
| P-02 | P3 | `manifest.webmanifest`, `index.html` | Icons 180/192/512; the maskable icon is the same file as "any" (artwork inside the 80% safe zone, one corner of the right bar just outside). Single `theme-color` #26358f, while the dark theme background is #10142b (the browser bar stays bright blue in dark mode); no `apple-mobile-web-app-status-bar-style`. Safe-area insets are used for the bar, rest bar and sidebars (checked in CSS; not testable without a notch device). | Add a dark `theme-color` with `media`; separate maskable icon with padding. | S |
| P-03 | P3 | `sw.js:23` | Notification fallback "Rest is over / Time for the next set." is English; the app posts the translated text to the worker first, so only a push before the first post shows English. | Fine; note only. | |

### Consistency across the whole app (V1 to V4, G1 to G7)

State against `TEXT_AUDIT.md` (V) and `DESIGN_AUDIT.md` (G) as of this build:

| item | state | evidence |
|---|---|---|
| V1 workout / session / training day | **Mostly done.** | "Workout log", "Workouts", "Workout length", "Start workout", "Change today's workout". Left: Plan "A session takes 16 to 26 minutes" (`src/yes-coach.html:9601`); "+ New training day", "Training days" (Progress, "4 training days in the past month") and "Training days per week" (About you) where the second ones mean weekday and could stay. "Your order" in What's new and one UI string (`2753`). |
| V2 five names for the AI | **Done in the UI.** | "Ask your AI", "Ask my AI", "Adjust my plan"; no "your coach" left in the UI. Remaining: "Coach Claude" in one changelog entry (`2081`), and Strava/aria strings are fine. The prompt for the AI still says "as my coach" (intended, it is text for the AI). |
| V3 one name for Feedback | **Not done (C-01).** | Tab "Request", aria "Feedback and requests", page title "Feedback and requests", More row "Feedback & Requests", section "Send us something", tile "Feedback", "Your messages", summary "Sent 3 requests", popup "Your request:", privacy page "Feedback & Requests tab". Six names. `ticket` appears only in code now (Home button fixed). |
| V4 internal model words | **Mostly done.** | "Move to next day" replaces "Move it up"; "rolling/rotation/order" are gone from the Plan screen. Plan page title is still "Your week" while the tab is "Plan" (also G4). "Your order" remains in one message and the changelog. |
| G1 three looks for one choice | **Open.** | Appearance (Auto / Light / Dark) and the Plan "If you miss a day" are still underlined tabs (`m_plan`, `setslice_en_0.png`); Progress/Food periods are a boxed bar; Claude and your plan is a boxed bar. |
| G2 notes under controls | **Partly open.** | Backup note is still 33 words; Export, Connected apps, Languages (24 words), About you (21) are unchanged in length. The calendar, Plan sentence and sessions-per-week notes were removed. |
| G3 rare actions as loud as common | **Open.** | ↑ ↓ ✕ still sit on each exercise card (`m_zoom.png`, `workout_*_390.png`). |
| G4 inconsistent names | See V3. | Plan "Your week", "Request". |
| G5 empty screens draw all blocks | **Open.** | New account: Progress shows "Nothing logged yet…", then "Nothing logged here yet.", "No working sets in the past month.", then Workout log (`progress_empty_390.png`). Plan with no plan shows seven "Rest" rows. Train says "No training days yet / Build my plan / Create a training day" and also draws the week and month. |
| G6 "1 sets logged." | **Still there.** | `src/yes-coach.html:2665` and `8873`: `setsDone(s) + ' sets logged.'`. Reproduced: "1 sets logged." on the Train done card. |
| G7 "Shoulder: go light" on most rows | **Open.** | 89 occurrences in the exercise list with no shoulder issue in the profile (`const SHOULDER`, line 1765, seen in `s18.py`). |

| id | sev | where | what | recommendation | eff |
|---|---|---|---|---|---|
| C-01 | P2 | See table V3 | Six names for one page. The tab label ("Request") also fails voice control (A-02). | Choose "Feedback" for tab, page title, More row, home button and privacy text; keep "Request" for what you send. | S |
| C-02 | P2 | G6, `2665`, `8873` | "1 sets logged." plus its translations. | Use the plural helper that exists (`plural(n, 'day')` is used at `5239`) and add singular strings. | S |
| C-03 | P3 | G1/G2/G3/G5/G7 | Still open, see table. | as in DESIGN_AUDIT.md | M each |
| U-01 | P2 | whole app | No kg/lb setting. `UNIT_LABEL` is kg, pin, assist, bw, min. Prompts for the AI say "write every load in kg". US/UK users need conversions in their head, and plates are listed in kg only (25/20/15/10/5/2.5/1.25). Guess: it is a conscious decision for the Dutch-first audience; the audit cannot see the decision. | If the app is aimed beyond Europe, add a unit setting (display plus plate set); otherwise state "kg only" in Languages or onboarding. | L |

## 3. Keep

- Sign-in form: clear error messages for every failure mode tested; labels, autocomplete, show password, `aria-live` message, six languages without clipping.
- Contrast: only two real failures (A-04, A-05) across 25 axe runs, in both colour schemes; dark mode tokens are well chosen (ink-soft 7.2:1).
- Focus ring on every control; `prefers-reduced-motion` rule; theme set before first paint; toasts and savebar announced.
- 44 px targets almost everywhere; chip rows and bottom bar fit in German at 360 px; no horizontal page overflow at any tested width.
- Full backup and restore with plain messages and a preview; a wrong file is refused clearly.
- The workout does not lose sets when the network or token fails (S-01 is about the message, not the data).
- Account and settings are folded; Delete is separated from Sign out by colour; feedback form validation and the 5-per-day limit message are clear.
- Translation quality of visible text in nl/es/de/fr/it is good: no placeholder breakage found, "Fortschritt", "Alimentation" and similar fit the bar.

## 4. Not checked

- Real iOS/Android: safe-area insets, home-indicator spacing, Dynamic Type, installed-PWA window chrome, push permission prompts and notification delivery (the harness has no push service; only the note text was read).
- Screen-reader output with a real reader (VoiceOver, TalkBack). Statements about "what is spoken" come from the aria-label text, not from listening.
- Strava OAuth round trip, calendar link flows (both behind per-account flags, not in `s2`'s default state; only their Settings rows were opened, Strava connected state), Turnstile real widget.
- The owner (admin) ticket view was rendered (`fb_owner_390.png`, two cards) but not exercised beyond that; `e2e_tickets*.py` cover it.
- Real session refresh against Supabase (the harness fakes auth); S-01 was reproduced with forced 401s only.
- Delete account end to end (the harness has no `delete_me`); only the two-tap UI.
- Settings in 320 px in all six languages beyond the nav check; Plan wizard and onboarding in other languages (other agents).
- WCAG checks axe cannot do: text over images/gradients, link purpose, reading order, 400% reflow.
