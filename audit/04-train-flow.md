# 04 Train tab and workout journey

Method: built `index.html` in headless Chrome through the e2e harness (port 9040), Supabase faked. Seed: 4 templates (Push Mon, Pull Tue, Legs Thu, Upper Sat, 4 to 5 exercises each), 6 weeks of finished sessions with rising loads. Clock set to Tue 1 Dec 2026 (training day) and Fri 4 Dec (rest day). Scripts: `audit/work/04/*.py`. Screenshots: `audit/shots/04/`. Width 390 unless noted.

## 1. Summary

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

## 2. Findings

**T-01 P1 Warm-ups behave like working sets**
- Where: warm-up rows, `.set` kind menu "Warm-up", rest bar `#restbar`, `#sb-count`; shot `wu2.png`.
- Evidence: Barbell row, + Warm-up adds 2 rows (40 kg x 5, 52.5 kg x 2). Ticking the first one raised the header to 1/17 (was 0/15) and the chip to 1/5, and started "2:00 REST" (the exercise's working rest, 120 s). The changelog (line 2072) says warm-ups do not count as working sets. The finish screen does count working sets only, so the header and the finish screen disagree.
- Fix: exclude warm-ups from the header count, chip count and the denominator; use a short rest (30 to 45 s) or none after a warm-up.
- Effort: S.

**T-02 P1 "Other" days are never "trained" in the swap list**
- Where: `src/yes-coach.html:2819-2831` (`lastKind` skips `k === 'other'`); shot `cu_1.png`.
- Evidence: Upper day has 3 finished sessions in the seed (last Sat 28 Nov) yet shows `NEW` and "Chest · not trained yet" and sorts first. Upper, Full body, Arms days are common plan names.
- Fix: for `other`, use the template's own last session date.
- Effort: S.

**T-03 P1 Spacing warning is stale and red**
- Where: under the week strip, `.wk-warn`-style red text with a dismiss X; shots `fri_train.png`, `tue_train_full.png`.
- Evidence: On Friday and Tuesday: "Chest/shoulder and back on Mon 30 Nov and Tue 1 Dec, back to back. Leave a rest day between." Both days are in the past or done. It stays on a done day too. It is the plan's design (Push Mon, Pull Tue) so the person cannot clear it by training, only by dismissing.
- Also: it reads as an error (red) for a plan the person chose. Restrict to future days, make it neutral, and tell where to change it.
- Effort: S.

**T-04 P2 Two tabs do not sync**
- Evidence (`a9.py`): tab 2 ticked pull_3. Tab 1, brought to front and waited 3 s, still showed 2/15 and the tick off. Writes are patches so nothing was lost: tab 1 then logged row_1 and both sets stayed in storage. No data loss seen, but the screen lies. Not seen: what happens if tab 1 then ticks pull_3 (would likely toggle, untested).
- Fix: re-read the day on `visibilitychange`, or a banner "Changed on another device". Matters more for phone plus laptop than for tabs.
- Effort: M.

**T-05 P2 Plural bug and no workout summary on the finish and done screens**
- Where: finish screen `.fin` (shot `f_screen.png`), done card (`d_done` text).
- Evidence: "1 Working sets"; Today card "1 sets logged." The finish screen shows sets count and PRs only, plus the share picture. No duration (started_at and finished_at are saved), no volume, no list of what was done. The share picture lists only PR exercises. A lifter coming from Strong or Hevy expects duration, volume and sets per exercise at the end (from my knowledge of those apps, not researched).
- Also: finishing with 1 of 15 sets gives "PULL DAY DONE" and the same celebration. Consider "1 of 15 sets" in the title block.
- Also: "Show weights" checkbox is jammed against the divider; the share picture and Save/Copy buttons push Done to the fold on a 390x844 screen (Done is visible, Strava button not shown because not connected; the Strava post was not tested, see section 4).
- Effort: S for plural, M for summary.

**T-06 P2 Too many controls per exercise, two notes**
- Where: `buildItem` ~3955-4025; shots `m_all_full.png`, `w_row.png`.
- Evidence: per kg exercise: up/down arrows, X, "+ Note for X", Fill from last, How to do it, + Set, + Warm-up, minus, pencil, Switch to minutes, Reverse grip, Plates, and in the target box Step and Use last time. "Use last time" and "Fill from last" sound alike but do different things (the first turns the suggestion off, the second fills rows). Two note entries: "+ Note for X" (kept every workout) and the pencil (this workout only); the icon buttons "−" and the pencil have no text. "Switch to minutes" and "Reverse grip" on a barbell row are rarely wanted in mid-set and change data for every workout.
- Fix: one "More" per exercise for Switch to minutes, Reverse grip, Plates, notes; keep + Set, + Warm-up. Rename Use last time to "Show last time's weights" or similar.
- Effort: M.

**T-07 P2 Languages**
- French (360 px): the Train card says "Dos · 5 exercices · last mar 24 nov" ("last" not translated; built at line 2699 as one joined string, so the dictionary cannot match it). Same for `first time`.
- German (360 px): rest bar label "Pause · Barbell row" clipped to "PA..." next to +15 S and Überspringen (`lab` overflows, `de_work.png`); the PR block text wraps to 4 lines under the "Neuer persönlicher Rekord" title. French work screen: `sb-day` clipped.
- No horizontal page overflow at 360.
- Effort: S.

**T-08 P2 Today card and day sheet repeat each other**
- Where: `tue_train.png`. Both show "Pull day", the exercise count, and a Start button (START PULL DAY, then START WORKOUT) with Move to and Remove below. On a phone the second one fills the whole first screen below the strip. On a done day the sheet says "Today's finished workout is in the card at the top" which is a good fix; do the same for an undone today (sheet only shows move/remove).
- Effort: S.

**T-09 P2 Unticking does not stop the rest timer**
- Evidence (`a7.py`): tick (rest 2:00 starts), untick: rest bar still shown, header back to 0/15.
- Fix: cancel the rest if the unticked set started it.
- Effort: S.

**T-10 P3 Empty custom workout and the Today card**
- Evidence (`b7.py`): blank workout, Finish, Yes finish: no message, back on Train with "In progress: Custom workout. Nothing is ticked yet." and the Pull day card below it, plus a "Custom workout" and a "Pull day" in the day sheet. Nothing was saved as finished. The person cannot tell whether the workout was thrown away.
- Fix: for 0 ticked sets say "Nothing to save" and offer Delete or Keep going.
- Effort: S.

**T-11 P3 Exercise picker**
- Where: Add exercise (`cu_pick.png`). Every row says "From your log." (16 rows, same words), the shoulder-flags disclaimer sits above the list always, rows alphabetical, not by recent use. Search field is the first thing, good. In a blank workout, the Add button label in the list is ADD: it needs one more tap per exercise (no multi-select).
- Effort: S.

**T-12 P3 Long names**
- 20 exercises, name "Single-arm incline dumbbell Bulgarian split squat with pause variant 0" at 360 px: the exercise title takes 6 lines, the set rows start under the fold (`l_work.png`). Day name of 60 characters wraps to 3 lines on the Today card and 3 on the Start button (ok, not broken). Chip strip of 20 chips scrolls sideways; there is no jump list except "All exercises". Handled without breakage, but cap the title at 2 lines (ellipsis, full name in the "How to do it" panel).
- Effort: S.

**T-13 P3 Day after / rest day**
- Rest day card says "REST DAY" with "START UPPER DAY" as a second-level button; it does not say why Upper (next planned, Sat) or give the date. After a finished workout the card says "PULL DAY, 1 sets logged" with 4 buttons; it does not say what is next. Suggest one line "Next: Legs day, Thu".
- Effort: S.

**T-14 P3 Finish with a connection down**
- Evidence (`b1.py`): offline, a set shows "1 set not saved. No connection. Kept on this phone, retrying when signal is back." with a Retry button. Finishing offline showed the finish screen normally; after the network returned both the set and `finished_at` were stored. Good. The finish screen does not say it is not saved yet.
- Effort: S.

## 3. Keep

- One tap per set when the suggestion is right; the suggested weight comes with a one-line reason ("+1.25 kg: all 3 sets reached 8 last time").
- Pre-filled values shown muted; tapping one empties it and keeps the old value as placeholder, so typing replaces it.
- "Last" column on every set; target and last time panel on top of the exercise.
- Remove exercise asks first, says the plan stays the same, and offers Replace right there (`x_remove.png`).
- Finish asks first and says how many sets are undone (`f_ask.png`).
- Reload mid-workout: the workout reopened on the same exercise with the tick, PR block and counts intact. Offline logging: kept on the phone and retried, no loss.
- PR block text: says what was beaten, by how much, and when.
- Sticky bottom bar (Next exercise, Finish), rest bar with +15 s and Skip.
- Two tabs: patch-style writes, so a second tab did not overwrite the first's sets.
- Long names and 20 exercises do not break the layout; no horizontal overflow at 360 in en, de, fr.

## 4. Not checked

- Strava post from the finish screen, share picture save/copy output, and the PR animation (checked by existing e2e only; I did not inspect pixels).
- Supersets, RIR column, plates calculator, Replace and Swap in a running workout, and the focus toggle "One at a time" behaviour on resize.
- Rest-timer alert (push) and what the rest bar does after Next exercise.
- Week sheet Move, Remove and Add-a-day: only the starting state was captured here; e2e_train.py covers them.
- Missed-day opening (the day after a skipped training day): the Train card for a skipped Mon showed nothing special on Tue (Mon had a ✓ in my seed), so I could not see that state.
- 5 to 20 sets per exercise and drop-set behaviour; German/French at 360 for the finish screen.
- Whether the harness `#home` hash changes the opening tab: without a hash the app opened on Train.
