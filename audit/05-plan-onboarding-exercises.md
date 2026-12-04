# Audit 05: first run, Plan tab, Exercises, progression

Method: built `index.html` in headless Chrome via the e2e harness (port 9050), Supabase faked, 390 px (also 360 px German), scripts in `audit/work/05/`, screenshots in `audit/shots/05/`. A new account is a `Backend()` with no docs. Compared with `DESIGN_AUDIT.md` (DA) and `TEXT_AUDIT.md`.

**Setup warning:** `config.js` has `planCheckOnly: ['stijesiebelink@gmail.com']`. For every other account the Plan check card, "Fix my plan", the easier-week offer and the "How did the last set feel?" tap do not exist (`planCheckOn()`, `src/yes-coach.html:9572`, 3243, 4629). I overrode the config in my own browser context (`lib.py`, `INIT`) to judge them. Suggested weights themselves (`progOn`) are not gated.

## 1. Summary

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

## 2. Findings

### First run

**F-01 (P1, M): Account and email confirmation before any value.** `web.js:158-165, 224-229`; `shots/05/land-390.png`, `signup-390.png`. A signed-out visitor sees only the landing (160 words, 2229 px tall) with "Create an account" / "Sign in". Sign-up needs email, password (8+), a human check (`YC_CAPTCHA`), and when no session is returned: "We sent a confirmation link to … Open it, then sign in here." (sign in a second time). I could not test the real email step; the code path is clear. Recommendation: let the person run the 3 questions and see their plan before asking for the account (keep the plan in local storage and save on sign-up), or at least sign them in automatically after the confirmation link. Cannot be sure about drop-off numbers: no analytics in the repo, so this is a judgment.

**F-02 (P2, S): Landing pictures are still old.** DA section 2 row "Three screenshots": `land-390.png` still shows the wallpaper background and the old "Push day / Over…" cards. Same finding, not fixed.

**F-03 (P1, M): Preview screen is long and the action is below the fold.** `first-preview-full.png`. Content: summary line, Workout length (3 chips), First workout (2 chips), three lines "First workout / Training days / Missed workouts…", 3 day cards with 4-5 exercises each, an AI fold, "Start training". About 262 words (excluding the 7 words of the tab bar). Per DESIGN_RULES R4/R7: "Missed workouts move to your next training day." appears for every plan and says nothing a new person would act on; "Training days: Fri, Sun, Tue." is 3 labels where a week strip would show it (R2). A first-time person does not need to choose Workout length or Today/Tomorrow before seeing the plan. Recommendation: show the days as one-line cards (name + focus + "5 exercises", tap to expand), put "Start training" in a sticky bar, move Workout length behind "Change". Effort M.

**F-04 (P2, S): Screen budget of the questions is fine.** Q1 51 words, Q2 about 45, Q3 about 59 (including the title and the skip link, excluding the tab bar). Each option tap advances, so 3 taps. Keep. Small cuts: Q1 note "Days a week" (DA section 15 asked to drop "Days a week."; still there, and it duplicates the title "How often do you want to train?"). The "Next" button after the option tap is a second way to do the same; it only matters for the default (3), but it is not labelled as "Keep 3".

**F-05 (P3, S): Onboarding sits inside the Train tab.** `nav.py`: header reads "TRAIN" and the bottom bar is live. Tapping Plan or Food mid-wizard opens those tabs (empty); coming back restarts at Q1 with no progress dot state. Harmless but the "Welcome to Yes Coach!" title is a page below a tab titled Train. Recommendation: hide the bar during the 3 questions.

**F-06 (P2, S): "I will build my own" leaves an empty Plan with no empty state.** `shots/05/skip-plan.png`. Train has "No training days yet / Build my plan / Create a training day", but Plan shows the full schedule controls (7 weekday chips, miss-a-day tabs) and 7 "Rest" rows. Recommendation: same empty block as Train; hide schedule controls until a day exists (R7).

**F-07 (P2, S): Import path skips the questions.** `imp-4`: Strong CSV then "Import and build my plan" produces "Full body, 3 days a week" without the person having answered days, place or experience. The preview then says "Starting weights are a little below your recent best", which is good, but the plan shape came from defaults. Recommendation: ask Q1 (days) after the import, or say "3 days a week, gym" on the import screen.

**F-08 (P2, S): Wizard "+N more" is not tappable.** `src/yes-coach.html:8359`, `shots/05/man-preview-full.png`: "+8 more" is a `li.note`. The same card on Plan (`:9610`) toggles. Recommendation: reuse the Plan card's button.

**F-09 (P2, M): Manual (copy and paste) path gives no instructions.** `man-1.png`. Screen: "Works with Claude, ChatGPT or any other AI chat." / "1. Copy the request" / "21 kB, ready to paste." (said before anything is copied; it says "Copied." afterwards) / empty textarea / "2. Use this answer". The request is 3,883 words. Missing: what to do in between ("open your AI app, paste, copy its whole answer, come back"), and any warning that a long request can be cut off by free chat plans (unverified; I did not research limits). Error states are good ("No plan found in this answer…", "…from the first { to the last }"). Recommendation: one line between the steps; change "ready to paste" to "21 kB" until copied.

**F-10 (P2, S): "Fix my plan" jumps to the Train tab and shows a prefilled textarea of 15 lines in a 3-row box.** `fix-wizen390.png`. Header reads "ADJUST MY PLAN" under the "TRAIN" bar title; the person sees "Fix what the app's check found in this plan, and keep the rest: - No hinge…" cut after 2 lines. The wizard copy says "Claude sees your plan…" while the web path (no Claude built in) then asks to copy and paste into any AI. Taps from the Plan card to a working request: Fix my plan, Ask my AI, Copy the request (3), then leave the app. Recommendation: show the findings as a read-only list above the box, make the box the person's own note; say "your AI", not "Claude", on the web.

### Plan tab

**F-11 (P1, S): Plan check says "Nothing to fix." while the list below flags Chest and Triceps.** `plan-check-mus.png`, `plan-skip.png`. Card text from `planCheckCard` (`:9589`): the muscle list colours a row red when below its range (`:9621`) but the findings list ignores it. Recommendation: either make under-range muscles findings (level "warn", one line "Chest 8.5 sets, range 10-16") or do not colour them. Same plan on the Exercises tab says "No triceps in your plan" while the check counts 5 triceps sets: two different rules for the same muscle (see F-22).

**F-12 (P2, S): Plan check is the last block of a 2,500 px page.** At 390 px with 4 days, 4 day cards precede it. It is also not reachable from the top. Recommendation: a one-line status under the title ("Plan check: nothing to fix" or "2 things to fix") that scrolls to it.

**F-13 (P2, S): Muscle range wraps.** `plan-check-mus.png`: "Hamstrings 10.5 10-/16". Range column needs no-wrap or a wider column.

**F-14 (P2, M): Day card controls.** `plan-1-full.png`. Per card: Edit day, ↑, ↓, ✕ plus "Change to…" select. DA section 5 asked to move ↑↓ and ✕ into Edit day; still there. ✕ is now two-step ("Remove?") which helps, but it does not say what it removes ("Remove?" only). In German at 360 px the ✕ wraps alone onto a second row (`de-check-360.png`). "Change to…" and "Repeat a day…" (DA: put behind Advanced) are still always visible. Recommendation: one "…" menu per card with Move earlier / later / Remove from week / Change to.

**F-15 (P2, S): One toggle changes the whole page.** `plan-skip.png`. "If you miss a day: Skip it | Move to next day" is still an underlined text pair (DA G1/R1, not fixed). Choosing Skip it also renames the first group "Days you can train" to "You train on", removes "Workouts a week", and turns numbered cards into weekday rows with "Rest" rows. Label by result is better than before ("Move to next day" replaced "Move it up"), but the person is switching between two models without being told. A new account after the wizard is in "Move to next day"; a person who skipped the wizard (F-06) starts in "Skip it".

**F-16 (P2, S): "Workouts a week" 1-7 still wraps 4 + 3.** `plan-1-full.png` (DA section 5 R8, not fixed). Also with 4 days chosen the "Workouts a week" picker repeats the number of picked days. Offer 2-6 or hide it when every chosen day is a workout.

**F-17 (P3, S): Page title is still "Your week"; the top button is still coral "Ask your AI"** (DA section 5 rows 1-2, not fixed). The coral accent is for the main action; on Plan the main action is editing, not asking an AI.

**F-18 (P2, S): Edit day.** `edit-1.png`, `edit-ex.png`. (a) The day name appears twice (bar title and input) and "‹ Your week" back plus "In your week / Take out of your week" (DA section 6, not fixed). (b) Each open exercise has a drag handle `≡` and ↑ ↓ and ✕ (icon only): three ways to reorder or remove. (c) "Target (kg)" is empty with no hint what it does or that the app suggests it (F-32). (d) "More: rest, measure, warm-up, note" opens 7 fields; "Measured as (every day with Barbell bench press)" is a heavy label (the note about all days is useful but long). (e) Type label "Type (sets its color; your AI uses it)" (DA asked for "Type"). Good: fields saved as you type, inline sets/reps/target.

**F-19 (P2, S): Easier week is offered on Train, not Plan.** `easy-train.png`. Card "Time for an easier week?" has no explanation of "Not now" (does it come back tomorrow?) and no way to start one from Plan. The text is 40 words; "the next weights are worked out from the weeks before" is jargon. Offer works as a card and is not forced (good). Recommendation: one line + a "Start" button; show the rule on a second tap.

**F-20 (P3, S): Orphan ids leak into findings.** When a template references an id that has no exercise doc, the check prints "ex:l42 is not an exercise in the list." (seen with my first bad seed; not reachable through the UI normally, but possible after deleting a custom exercise). Show the day name and "an exercise that was deleted".

**F-21 (P2, S): Undo.** Toggling Skip it shows a toast "Missed days are skipped." with only ✕, no Undo. Wizard saves offer Undo (`showToast('Plan saved…', before ? undo)`), and Plan keeps "Previous week … Switch back" (`:9795`). Removing a day from the week has a confirm but no undo. Recommendation: Undo on schedule toggle.

### Exercises

**F-22 (P2, M): "For you" block takes the top of the page even while searching.** `lib-1.png`. With "bench" typed, "For you" (two cards, each with a day select and "Add to workout") still sits above the results; results start about 700 px down. "Add to workout" adds to a training day, not to a workout (naming; DA G4). DA section 12 said eight controls for four suggestions: now two cards, still two controls each. Recommendation: hide "For you" while a search or filter is active.

**F-23 (P2, S): "Shoulder: go light" on rows, still.** `lib-1-full.png`: shown on 27 of 34 chest rows (DA G7, not fixed). It repeats on every Replace row too. Show only when About you has a shoulder note.

**F-24 (P2, S): Search placeholder is cut ("Search by name, muscle or equipn") at 390 and in German at 360 ("Suche nach Name, Muskel oder").** Shorten to "Search exercises".

**F-25 (P2, S): Category tabs wrap.** 8 underlined tabs, 2 rows at 390, 3 rows with "Cardio und mehr" alone in German 360 (`de-lib-360.png`). DA section 12 not fixed; same-job-different-look (R1) with the chips elsewhere. A horizontal chip scroller (as the Replace picker already uses) fits.

**F-26 (P2, M): The whole library renders as one 22,000 px list** (304 rows, scrollHeight 22351 at 390). In the Replace picker the DOM text is 10,000 words. No sticky search. Recommendation: collapse groups to their header unless filtered, or render in pages.

**F-27 (P2, S): Replace picker.** `replace-1.png`. Every row's button reads "Add" (editor `onSwap` lacks the `verb` the workout version sets at `:3904`); the title/context does not say "Replace Barbell bench press with…"; the list starts at "All", not at the same muscle (Chest here), so the 5 closest alternatives are not first; the picker is indented 56 px, leaving a narrow column. Replacing also silently clears Target (`it.target = ''`). Recommendation: heading, verb "Use", same-muscle default filter, keep or confirm the target.

**F-28 (P3, S): Exercise detail is an inline expansion in the list**, with description, "Main … · Also …", "Start with 3 × 10", a day select and "Add to workout". Fine on phone; it does not show the person's own history or a link to Progress for that lift, and no equipment/technique picture (not verified that any exist). Keep as is for the cost.

**F-29 (P2, S): Create exercise.** `create-1.png`. Four fields: Name, Body part (preselected Chest, no placeholder, so a forgotten choice is saved as Chest), "How you measure it" (Weight in kg), "Weight step (optional)". Placeholders ("Cable Y-raise", "2.5") look like values. Empty save: "Give it a name." appears below the buttons (OK). No equipment, no "also works" muscles, so a custom exercise cannot feed the plan check's volume per muscle beyond one group (unverified; I did not test how a custom exercise counts).

**F-30 (P2, M): Language of exercise names.** `de-prev-360`, `de-lib-360`. By design the names stay English (switch under Languages, `i18n.js` `EX_KEY`, off by default; test `e2e_langexercises.py`). The result in German: "Brust · Kurzhanteln · Schulter: leicht trainieren" under the title "Archer push-up", and the plan summary says "Für umgekehrtes Rudern brauchst du…" above "Inverted row". Defensible, but a switch buried in Languages is hard to find; one line under the language list on first choice of a non-English language ("Übungsnamen auf Deutsch anzeigen?") would fix it.

**F-31 (P2, S): Untranslated fragments.** German: Plan day header "1 · next Fr 4 Dez" (the dictionary has `· next {0} {1}` but the code concatenates `' · next '` at `:9723`, so the key never matches); reps strings "4 × 8 to 15", "3 × 8 to 12 per leg", "3 × max" in plan, wizard and workout; "Keine Vorschläge basierend auf dein Plan." (`:5737` concatenates "No suggestions based on " + basis; dative needed). Same pattern in the other four languages is likely (not checked beyond German).

### Progression

**F-32 (P2, M): The suggestion exists only in the open workout card.** `prog-up.png`. Card: "TARGET 3 × 8 @ 62.5 kg", "LAST TIME 3 × 8 @ 60 kg · 29 Nov", "WHY +2.5 kg: all 3 sets reached 8 last time", links "Step 2.5 kg" and "Use last time", the load prefilled in grey with "+2.5" above each set. This is good: explained in one line, prefilled, one tap back to last time (`Use the suggestion` toggles), typing overrides, ticked sets remember the suggestion. Gaps: (a) not on the Train day card or day sheet ("Push day · Chest · 2 exercises") where a person decides to start; (b) Plan editor shows "Target (kg)" empty while Train shows "@ 62.5"; the person cannot tell the field is optional or that it overrides the app (F-18c); (c) "Step 2.5 kg" is an underlined link that looks like a label; what it does (edit the step) is not stated (S); (d) short case reads "Same weight again: not every set reached 8" without what to do about the missing reps. Keep the rest.

**F-33 (P3, S): First workout has no weight at all.** `first-workout.png`: "LAST TIME none yet" and "CUE First time: pick a weight that leaves 2 or 3 reps in reserve." The cue is right. The word "reserve" is jargon for a new person ("reps in reserve (RIR)" is in Settings only). Say "so you could do 2 or 3 more reps". Note that "Target 3 × 8 to 10" is shown but the "Last" column shows "-" and the weight field has no hint like "start light".

**F-34 (P3, S): Effort tap.** `effort.png` (gated). "How did the last set feel? Easy / Right / Hard" + note "Hard keeps the weight next time. Easy or Right: it goes up." Clear. But it appears below an animated PR card with "PR" on all three sets of the same lift (the e1RM rule flags each of 3 sets at 62.5), which crowds the tap. One PR badge per exercise would do.

## 3. Keep

- 3 questions, one tap each, defaults preselected, plan on the 4th screen. Do not add questions.
- First-time cue in the workout and the fact that no weight is forced.
- Plan preview with Today/Tomorrow and the first workout line; the AI fold is closed by default (R7 followed).
- Plan check card structure: minutes line, up to 3 findings, "+N more", "Sets per muscle" fold, "Fix my plan" only for errors.
- Suggested weight in the workout card: prefilled, one-line reason, "Use last time" and back, "+2.5" diff on each set.
- Edit day: inline sets/reps/target, autosave, rare fields folded.
- Create-exercise error and "Nothing matches. Add it as your own exercise." empty state.
- Manual path error messages for a pasted non-plan answer.
- Two-step "Remove?" on day cards.
- All tested controls are at least 44 px high (nothing under 44 except `Close` 31 px in the Replace picker and the 32 px date button in the workout bar).

## 4. Not checked

- The real confirmation email, the human check (Turnstile is blocked in the harness) and the return from the email link.
- French, Spanish, Italian and Dutch screens (only English, German at 360; Dutch only through the e2e test names).
- Desktop width (not in my brief for this section).
- Another app's onboarding for comparison (no web research done, so no claims about other apps).
- Contrast measurements (R11); I judged by eye only.
- Whether a custom exercise counts toward plan-check volume.
- The rest of `progression.js` beyond the three cases I seeded (all reps reached, a short set, 8 stalled weeks).
- The wizard AI path inside claude.ai (the artifact build); on the web it always goes to the paste step.
- Dragging days or exercises (≡ handle).
