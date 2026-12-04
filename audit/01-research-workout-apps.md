# 01 Research: how workout apps handle strength flows, compared with Yes Coach!

Date: 2026-12-04. Method: web search (standard mode) plus reading `src/yes-coach.html`, `progression.js`, `web.js` and the in-app CHANGELOG (`src/yes-coach.html:2008-2090`). I did not run the app: everything said about Yes Coach! comes from code and the changelog, so "ahead / on par / behind" judgments on feel (speed, taps) are reasoned, not measured.

Limits on the evidence you should know first:
- `WebFetch` could not reach any outside host (apps.apple.com, help.hevyapp.com, boostcamp.app all failed DNS). Everything about other apps comes from search-result summaries. Pricing figures differ by region and date across sources, so treat every price as indicative.
- The web search returned no actual Reddit thread text. Reddit sentiment below comes from blog and aggregator pages that summarise Reddit (several are run by competing apps: Setgraph, Dr. Muscle, Boostcamp, Strive, Hevy). I mark these "secondhand". I found nothing on StrengthLevel and could not verify r/weightroom or r/fitness threads directly.
- Features I could not confirm are marked "unverified". I did not fill gaps from memory.

Source key (short names used below):
- Hevy help (Pro list): https://help.hevyapp.com/hc/en-us/articles/35119778922263-Hevy-Pro-Subscription-How-to-get-Pro-and-What-Does-It-Include
- Hevy Live Activity: https://help.hevyapp.com/hc/en-us/articles/35649846517399-How-to-Use-Hevy-s-Live-Activity-on-iOS-and-Android
- Hevy features guide: https://help.hevyapp.com/hc/en-us/articles/33106320824727-Everything-You-Need-to-Know-About-the-Hevy-App-2025-Features-Guide
- Hevy review (RepReturn): https://repreturn.com/hevy-app-review/
- Hevy onboarding frames (ScreensDesign): https://screensdesign.com/apps/hevy-workout-tracker-gym-log/
- Strong App Store: https://apps.apple.com/app/id464254577
- Strong review (Dr. Muscle, competitor): https://dr-muscle.com/strong-app-review-alternative/
- Alpha Progression site: https://alphaprogression.com/en ; blog: https://alphaprogression.com/en/blog/best-progressive-overload-apps ; vs Hevy: https://alphaprogression.com/en/blog/alpha-progression-vs-hevy
- Boostcamp free page: https://www.boostcamp.app/is-boostcamp-free ; Pro: https://www.boostcamp.app/pro ; reviews: https://justuseapp.com/en/app/1529354455/boostcamp-gym-workout-planner/reviews
- Fitbod help: https://help.fitbod.me/hc/en-us/articles/30721771750039-Getting-Started-with-Fitbod-A-New-User-s-Guide ; Trustpilot: https://www.trustpilot.com/review/fitbod.me ; Garage Gym Reviews: https://www.garagegymreviews.com/fitbod-review
- JEFIT (Garage Gym Reviews): https://www.garagegymreviews.com/equipment/jefit ; Dr. Muscle: https://dr-muscle.com/jefit-review-alternative/
- RP Hypertrophy: https://rpstrength.com/hypertrophy-app ; App Store: https://apps.apple.com/us/app/rp-hypertrophy/id1555614554 ; critique (Dr. Muscle, competitor): https://dr-muscle.com/rp-hypertrophy-app-critique/
- Liftosaur: https://github.com/astashov/liftosaur ; App Store: https://apps.apple.com/us/app/liftosaur/id1661880849 ; pricing review (SensAI, competitor): https://www.sensai.fit/blog/liftosaur-review
- Apple: https://9to5mac.com/2026/11/03/apple-announces-fitness-gym-strength-program-with-personalized-workout-plans/ ; https://www.cultofmac.com/news/reps-and-sets-strength-training-app
- Caliber: https://apps.apple.com/app/id1482405410 ; Gymshark: https://support.gymshark.com/en-US/article/the-gymshark-training-app
- Reddit summaries (secondhand): https://gummysearch.com/tools/best-products/workout-app/ ; https://setgraph.app/ai-blog/best-workout-tracker-app-reddit

---

## 1. Summary (most important first)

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

## 2. Flow-by-flow comparison

### 2.1 First run and onboarding

| App | What happens | Source |
|---|---|---|
| Hevy | First screen offers sign-up with Apple, Google or email; then screens on units, graphs and social features; ends with a Get Started button. Whether the account can be skipped is unverified. A review says you can log a first set in under 90 seconds. | Hevy onboarding frames; Hevy review (RepReturn) |
| Strong | Free version stores unlimited workouts; I did not find the sign-up rules (unverified). | Strong App Store |
| Fitbod | Questions on experience (beginner/intermediate/advanced), goals (stronger, muscle, lean) and equipment, plus basic metrics; first workout is generated for you. A paid trial follows. | Fitbod help; Garage Gym Reviews |
| Alpha Progression | Generates a plan from questions; plan generation is Pro. Number of screens unverified. | Alpha Progression site |
| Boostcamp | Pick a program from the library; library is free. Screen count unverified. | Boostcamp free page |
| Liftosaur | Free, PWA available (open in browser, add to home screen). Account need unverified. | Liftosaur GitHub |
| JEFIT | Free tier is ad-supported with upgrade prompts, the most common criticism; interface called dense. | Garage Gym Reviews (JEFIT) |
| Apple Workout | No account beyond the phone; but no sets/reps. | Cult of Mac |

Yes Coach! today: three questions, one per screen (how often, where, how long trained), then a plan (changelog 8 Nov 2026 "A quicker start"; wizard in `openWizard`, `src/yes-coach.html:2652`). Setup resumes if left half way. Import from Strong/Hevy/FitNotes/Fitbod is on the first screen. Food asks about calories the first time Food opens, not during setup. An account is required: email plus password, with a captcha (`web.js:132`, `captcha.js`). No social sign-in, no guest mode.

Verdict: **on par for questions asked (3 is fewer than Fitbod), behind on the account wall.** Reason: no Apple/Google sign-in and no "try one workout first". Recommendation (M): add Sign in with Apple/Google via Supabase OAuth providers (config plus a button); separately (L) consider an anonymous Supabase session that is upgraded to an account at the first Finish. **Import on the first screen is ahead**: nobody else advertises a four-app import at that point.

### 2.2 Starting a workout

| App | From a plan | Empty/custom | Repeat last | Finding "today" |
|---|---|---|---|---|
| Hevy | Pick a routine | Start empty workout | Unverified (not found in results) | Manual; no scheduled "today" in free tier that I could confirm |
| Strong | Pick a template (3 free) | Empty workout | Unverified | Manual |
| Fitbod | The app generates today's workout | Custom workout (unverified detail) | n/a | The app decides |
| Boostcamp | Program calendar shows the day | Unverified | Unverified | Program position |
| Liftosaur | Program tracks the next day | Unverified | Unverified | Program position |

Sources: Hevy features guide (as summarised in search), Strong App Store, Fitbod help, Boostcamp free page. Where the table says unverified I did not find a source.

Yes Coach! today: the Train tab has a Today card with "Start <name>" for the next workout in the schedule (`nextTemplate`, `src/yes-coach.html:1973`). Two schedule modes: fixed weekdays or a rolling order that follows what was last trained, including swaps (changelog 8, 11, 25 Nov). Today's workout can be swapped for another, or a Custom workout started blank (changelog 7 Nov). An unfinished workout shows "Continue". A missed day is skipped or moved, the person's choice. The week and the month are visible below.

Verdict: **ahead.** Reason: the app picks today's workout from a rolling order that survives missed days, which most loggers leave to the person; the rolling-order logic is closer to Boostcamp/Liftosaur program tracking than to Hevy. One gap, **missing: "repeat a past workout"** (start from any finished workout, not a plan day). I found no such control in the code. Recommendation (S): "Do this again" on a history row creating an ad hoc day from that workout; the ad hoc day machinery (`adhoc` templates) already exists.

### 2.3 Logging a set

| Feature | Strong | Hevy | Alpha Progression | Boostcamp | Liftosaur |
|---|---|---|---|---|---|
| Rest timer built in | Yes, auto countdown | Yes, 15 s steps | Yes (free) | Pro per user complaint | Notifications Premium |
| Plate calculator | Pro | Unverified | Unverified | Pro per user complaint | Premium |
| Warm-up calculator | Yes (free/Pro unverified) | Pro | Unverified | Unverified | Unverified |
| Supersets | Yes, "grouped exercises" | Yes | Unverified | Unverified | Unverified |
| RPE | Yes (picker) | Yes | RIR optional | Unverified | Unverified |
| Notes | Pro (per App Store text) | Yes | Unverified | Unverified | Unverified |
| Set types | Unverified | Warm-up, drop, failure | Unverified | Unverified | Unverified |
| Prefill from last time | Unverified | Unverified | Yes (suggestion) | Pro (auto progression) | Program logic |

Sources: Strong App Store; Hevy help (Pro list) and Hevy features guide as summarised; Alpha Progression site and blog; Boostcamp reviews (justuseapp); SensAI Liftosaur review. Prefill and set-type cells marked unverified are cells I could not confirm.

Yes Coach! today (code reading):
- Columns Set, Last, Reps, kg, optional RIR (`.set.rir`, setting `set-rir`). Each set shows last time's numbers; the first set is pre-filled with the suggested weight. Tap target is a tick per set (`.set-tick`). I did not measure taps per set. Reasoned count: 1 tap per set when the suggestion is accepted, 2 to 4 when changing weight or reps.
- Set types: work, warm-up, drop, test (not counted) (`src/yes-coach.html:4210`). Warm-ups auto-ramp from 40 kg (empty bar, ~50%, 70%, 85%), removable (changelog 5 and 10 Nov).
- Plate calculator on barbell exercises, with your bar and plates configured, and the two nearest makeable weights if the weight cannot be made (changelog 5 Nov).
- Superset: tick in the plan editor; ticking a set jumps to the partner and the rest timer starts after the round (changelog 5 Nov).
- Swap exercise mid-workout: red X, Replace, for today only, with Undo (changelog 27 Nov).
- Notes at three levels: exercise (stays), this workout, whole workout, each labelled (changelog 19 Nov).
- How to do it: library description and muscles per exercise.
- Units: kg, pin (machine stack), bodyweight reps, assisted, timed, per-side; own weight step per exercise. Pin and assisted are things I could not find in competitor summaries, so I do not claim "ahead", but they cover real gym cases.

Verdict: **ahead on breadth for a free app, on par on core.** Reason: plate calculator, warm-up ramp, supersets, set types, RIR, notes, swap and machine/assist units are all free, where Strong, Hevy and Boostcamp gate several of them. **Behind on:** no copy of a set to the next ("same as above") that I could confirm, no wrist logging, no keyboard-less number stepper. Recommendation (S): confirm in the e2e whether +/- steppers for weight exist; if not, add one-tap "+step" and "-step" buttons next to the weight (the step is already known per exercise).

### 2.4 Rest timer

| App | Behaviour | Source |
|---|---|---|
| Hevy | Starts when a set is completed; shown on the Live Activity widget, sets can be completed from the lock screen; +/-15 s or skip; notifies at zero | Hevy Live Activity |
| Strong | Auto countdown; Apple Watch app with mixed reviews on sync | Strong App Store; reviews summarised in search |
| Liftosaur | Rest-timer notifications are Premium | SensAI review (competitor) |
| Boostcamp | Rest timer reported behind Pro by a user | justuseapp reviews |

Yes Coach! today: a bar fixed to the bottom while a set rests, with the time, +15 s and Skip; the label takes you back to the exercise (`#restbar`, `src/yes-coach.html:1600`). Per-exercise rest seconds, shorter for isolation and machines (`rest_s`: 90 default, 75 stack, plans set 90 to 240 for compounds, 45 to 120 for isolation: `:7803`). Screen wake lock while a workout is open (`:8635`), vibrate and a beep (`:8552`, `:8578`), and an optional push notification when rest ends with the app in the background (changelog 9 Nov; needs the server-side `rest-push` function). The timer starts after the last exercise of a superset round.

Verdict: **on par, behind on the lock screen.** Reason: Hevy shows the timer on the lock screen and lets people tick sets there; a web page cannot. A push alert at the end of rest is the achievable equivalent and it exists. Recommendations: (S) add a -15 s control next to +15 s; (S) when the alert setting is off or unsupported, say once on the first rest why the phone may not buzz; (L) no native Live Activity unless the app is wrapped.

### 2.5 Progression

| App | How the next weight is suggested | Deloads | Explained? | Source |
|---|---|---|---|---|
| Alpha Progression | Double progression from previous sets; suggests more reps when the weight jump would be too big; RIR optional | Mesocycles with set and RIR targets; deload can be planned; manual elements | Vendor blog, not shown per exercise as far as I can tell (unverified) | Alpha blog; vs Hevy |
| Boostcamp | Auto Progression (linear, double, missed-rep adjustments), Pro | Unverified | Unverified | Boostcamp free/Pro pages |
| RP Hypertrophy | Weekly weight and reps given; volume and load adjust to pump, soreness and workload feedback; deload at end of meso (one reviewer) | Scheduled | Method, not per-set reasons (unverified) | RP site; App Store; reviewer |
| Fitbod | Algorithm builds each session from history and recovery; recurring complaints of repeated exercises | n/a | Opaque | Trustpilot; Garage Gym Reviews |
| Hevy | Trainer (Feb 2026) can auto-progress weights; progressive overload recommendations are Pro | Unverified | Unverified | Hevy review search results; Hevy help (Pro list) |
| Liftosaur | Program logic written in Liftoscript; user-editable | In program script | Code is the explanation | Liftosaur GitHub |
| Strong | None; reviewers say it makes no suggestions | None | n/a | Dr. Muscle review (competitor) |

Yes Coach! today (`progression.js`): reps first, then weight. Every weighted exercise gets a rep range. The weight goes up one step when every set reached the top of the range ("+2.5: all 3 sets reached 10 last time"). Same weight when sets were close to failure or short of reps; "Stuck" and a "Down to X" deload after three short sessions at the same weight; back after a break keeps the weight; long absence lowers it; fewer sets done holds; a big jump (8 to 10 kg dumbbells is +25%) asks for more reps first. Bodyweight: one more rep, add weight at target reps, an assisted version hint under 5 reps twice. The step is learned from the log (smallest gap between weights used for two sets or more) or set per exercise. A line under the exercise says why. Suggestions can be turned off.

Verdict: **ahead.** Reason: it is free, explains every move in one line, learns the weight step from the person's own gym, and handles pin, assisted and bodyweight, where the closest equivalents (Alpha Progression, Boostcamp Pro) are paid. **Behind** in two places: (a) no planned deload week or mesocycle block (RP, Alpha); only a reactive deload on three stuck sessions; (b) RIR is not an input to the weight (only "close to failure" holds the weight; I read `at_limit` but did not trace how it is derived, so this is a reading, not a test). Recommendations: (M) a "planned deload every N weeks" option that lowers sets or load by a stated percent and says so in the same reason line; (S) in the RIR setting's note, say what the app does with the number.

### 2.6 Plans and programs

| App | Building | Library | Schedule | Editing mid-program |
|---|---|---|---|---|
| Boostcamp | Pick or build | 130+ coach programs free; 14,000+ programs per its page | Program calendar | Unverified |
| Liftosaur | Edit scripts or simple editor | 61 programs free | Program days | Unlimited editing (open scripts) |
| RP Hypertrophy | Meso Builder or 45+ templates | Templates | Week-by-week | Swap exercises on the fly per App Store text |
| Hevy | Routines (4 free), folders | Preset routines | None in routine | Edit anytime |
| Strong | Templates (3 free) | None | None | Edit anytime |
| Fitbod | Generated | n/a | Per session | Swap exercises in a workout |
| Alpha Progression | Manual free; generated is Pro | Unverified | Calendar | Yes |
| Caliber | 60+ structured plans on Plus | Paid | Unverified | Unverified |

Sources: Boostcamp pages; SensAI and GitHub for Liftosaur; RP site and App Store; Hevy help; Strong App Store; Alpha Progression site; Caliber App Store.

Yes Coach! today: plan wizard builds full body (2 or 3 days), upper/lower, or push/pull/legs for the days chosen, fitting each day to the workout length; the plan view shows the week on one screen; editing a day is a short list (tap an exercise for sets, reps, weight; drag to reorder; replace). Weekly schedule: fixed weekdays or rolling order (changelog 2, 7, 11, 25 Nov). A plan check flags a muscle trained once a week, a missing squat or hinge, more pressing than pulling (`plancheck.js`, `PLAN_MAKER.md`). The person's own AI can build or adjust the plan (copy-paste or connector). A new plan starts today, not next Monday. Unlimited days and exercises: no cap.

Verdict: **ahead on plan quality checks and AI-assisted editing; missing on a program library.** Reason: nobody in my sources checks the plan against volume ranges for free; but a person wanting a named program has nowhere to find it. Recommendation (L): a short, curated set of 6 to 10 well-known, public-domain-style templates (full body 3x, upper/lower 4x, PPL 6x, a 5x5-style novice) as starting points in the wizard, reusing the plan check; skip copying licensed programs (Boostcamp's are coach-owned). Cheaper (S): in the wizard, name the split it picked ("PPL"), so it feels like a known thing.

### 2.7 Finish and history

| App | Summary | PRs | Sharing | History |
|---|---|---|---|---|
| Hevy | Workout summary; social feed, public by default (a reviewer notes privacy needs changing) | Unverified detail | Social feed | Calendar; free history limited to 3 months | 
| Strong | Workout history; PRs unverified | Unverified | Unverified | Unverified |
| Boostcamp | Unverified | Unverified | Unverified | Unverified |
| Fitbod | Unverified | Unverified | Unverified | Unverified |
| Apple | Duration, calories, heart rate only | None for sets | Fitness sharing | Activity rings |

Sources: Hevy review search results and Hevy help (Pro list). I could not verify summary/PR specifics for most apps; the cells say so.

Yes Coach! today: Finish asks first ("Are you sure?" with how many sets are not done). The finish screen shows time, working sets, volume and records; a record gets its own block with what it beat, by how much and the previous best date, plus a line on how big the step is (changelog 18 Nov). Share as an image, with or without weights or note, up to 14 exercises (changelog 20 Nov); nothing leaves the phone until shared. Send to Claude for review. Strava post with sets in the description. Train tab: week as seven blocks and a month grid; Progress has a workout log table (`#sess-table`). Free history is unlimited.

Verdict: **ahead on finish and PRs, on par on history.** Reason: unlimited free history against Hevy's 3-month stats cap, and PR context (what you beat, by how much). Gap (S): the history table lists date, day, sets, exercises, note; no tap-through to the full workout from the table that I could confirm (not tested). Verify in a run before acting.

### 2.8 Progress

| App | Charts | 1RM | Muscle volume | Body weight |
|---|---|---|---|---|
| Hevy | Graph history 3 months on free; unlimited Pro | Unverified | Set count per muscle group is Pro | Measurements (unverified detail) |
| Strong | Advanced Statistics (1RM, total weight) are Pro | Pro | Unverified | Unverified |
| Alpha Progression | Charts are Pro | Unverified | Unverified | Body measurements free |
| Boostcamp | Free alternatives with graphs are noted by users; Pro unverified | Unverified | Unverified | Unverified |
| Liftosaur | Graphs and muscle views are Premium | Unverified | Premium | Unverified |
| Caliber | Strength Balance, Strength Score (free) | Unverified | Unverified | Unverified |

Sources: Hevy help (Pro list); Strong App Store; Alpha Progression site; SensAI Liftosaur review; Caliber App Store. StrengthLevel not covered by my searches.

Yes Coach! today: periods 1, 3, 6, 12 months; body-part tabs; tiles for sessions, working sets, lifts tracked; per-lift list with PR tag and e1RM (Epley, reps capped at 15, kg only); per-lift chart of best set per workout, switchable to estimated strength; training days chart; weekly volume chart; workout log. Pin sets count in volume; warm-ups and test sets are excluded. All free, no history cap. Missing: **body weight over time**, **sets per muscle per week for what was logged**, strength standards (StrengthLevel-style) and Caliber-style balance score.

Verdict: **on par on lift charts and e1RM, ahead on price, missing body weight and muscle volume.** Recommendations: (M) body weight log: one number entry in Settings or Progress, a line chart, and the latest value feeding protein per kg (`:6012`); (S to M) reuse the plan-check muscle weighting (1 for primary, 0.5 for helping) on logged sets for a "hard sets per muscle, last 4 weeks vs your range" bar; (M) Strength Balance-style push/pull and upper/lower ratio from logged volume (the plan check already tests pressing vs pulling).

### 2.9 Monetisation and paywalls

| App | Free | Paid | Price (indicative) | Source |
|---|---|---|---|---|
| Hevy | Logging, supersets, RPE, rest timer; 4 routines, 7 custom exercises, ~3 months stats | Unlimited routines/exercises/history, warm-up calculator, set count per muscle, Trainer, progression recommendations | $2.99 to $4.99/mo; $23.99/yr; $74.99 lifetime (varies) | Hevy help (Pro list); Adapty via search |
| Strong | Unlimited workouts, 3 routines | Unlimited routines, plate calculator, notes, advanced stats | $4.99/mo, $29.99/yr; or $3.99 and $79.99 forever (varies) | Strong App Store |
| Fitbod | Free trial only (free tier unverified) | Everything | $12.99 to $15.99/mo; $79.99 to $95.99/yr | Garage Gym Reviews; Sourceforge |
| Alpha Progression | Logging, manual plans, rest timer, body measurements, CSV export, no ads | Generated plans, progression suggestions, charts, gym profiles | $12.99/mo, $79.99/yr; 14-day trial | Alpha Progression site |
| Boostcamp | Library and tracker | Auto Progression, customization, rest timer/plate calculator (per user) | From $4.99/mo (various) | Boostcamp pages; reviews |
| JEFIT | Logging, database, community routines, with ads | Elite: no ads, charts, insights | $6.99 to $12.99/mo | Garage Gym Reviews |
| RP Hypertrophy | None | Everything | $34.99/mo, $299.99/yr | RP App Store |
| Liftosaur | 61 programs, scripts, logging, history, import/export | Plates, graphs, muscle views, rest notifications, watch, API and MCP | $4.99/mo, $39.99/yr, $99.99 lifetime (unverified, competitor review) | SensAI review |
| Caliber | Unlimited workouts, 600+ exercises, Strength Balance | Plus: 60+ structured plans | ~$12/mo | Caliber App Store |
| Gymshark Training | Fully free, no ads; reported as no longer updated | n/a | free | Gymshark support |
| Apple Fitness+ Gym Strength | n/a | Paid | subscription | 9to5Mac |

Yes Coach!: free, no ads, no tiers. Selling-point statements that the data supports:
- "Plate calculator, rest alerts, progression and charts are free": each is paid at Strong (plates), Boostcamp (users say rest timer and plates), Liftosaur Premium (plates, graphs, rest notifications) and Alpha Progression (progression, charts).
- "No routine limit": Hevy 4, Strong 3.
- "Your history is yours": unlimited history and CSV export (Hevy caps stats at about 3 months; Alpha Progression's free tier also offers CSV export).
- "Bring your history over": import from Strong, Hevy, FitNotes, Fitbod.
- "No ads": JEFIT's free tier has ads and upgrade prompts.

Praised free things users name (secondhand): Hevy's free tier ("genuinely usable"), FitNotes (minimal, free, private), Strong's logging speed (gummysearch, Setgraph summaries).

Verdict: **ahead as a pitch, with a risk.** Reason: no one in the set offers progression, plates and charts free. Risk (unverified guess): a free service with accounts and an AI connector needs to say how it stays alive; the privacy page and a visible "how this is paid for" line reduce suspicion. Recommendation (S): one comparison block on the start page ("what is free here that is paid elsewhere"), worded without naming prices that will go stale; (S) a Pro-style donation or "keep it free" link only if the owner wants it.

### 2.10 Complaints and praise

What users complain about most, by app (all secondhand unless noted):
- **Paywalls on basics.** Boostcamp reviewers: rest timer and plate calculator moved behind Pro (justuseapp, Boostcamp reviews). Strong: 3-routine limit is a repeated complaint (Dr. Muscle review; Setgraph). Hevy: free caps are the main complaint (RepReturn, Hevy search summary).
- **Billing and support.** Fitbod: charged after cancelling, hard to refund, support slow (Trustpilot; Sikayetvar).
- **Algorithm quality.** Fitbod: repeated exercises, long cardio (Trustpilot). RP Hypertrophy: seen as too complicated and expensive (Dr. Muscle critique, competitor).
- **Bugs and stale design.** Boostcamp: bugs each session, a 3-dots screen going white, a workout not registering as done (justuseapp). Strong: "outdated design", "bugs", unhappiness with slow development (Dr. Muscle; unitq scorecard).
- **Ads.** JEFIT: ads and upgrade prompts, dense interface (Garage Gym Reviews).
- **No coaching.** Strong: no suggestions (Dr. Muscle, competitor).
- **Privacy.** Hevy: accounts public by default (search summary of reviews).

What users praise: Strong's logging speed; Hevy free and simple, with preset routines and social; FitNotes minimal and private; Boostcamp library free and "one of the best" paper-log replacements (long-term reviewer); Fitbod breaking plateaus for some; Alpha Progression for automated weight increases (Setgraph-type Reddit summaries).

Verdict: **Yes Coach! avoids the top four complaints (paywall, billing, ads, no coaching) by design.** It is exposed on: bugs (a young single-file app with many UI states; see the other audit agents), the account wall, and no native app. Recommendation (S): keep a visible changelog (already exists) and a feedback tab (already exists); both are praise-worthy in a small app.

---

## 3. Top 15 things worth borrowing (ranked)

1. **Sign in with Apple and Google** (Hevy shows both on its first screen). Removes typing a password on a phone at the gym door. (M)
2. **Body weight log and chart** (Hevy; Alpha Progression free tier body measurements). (M)
3. **Sets per muscle per week on logged work** in Progress (Hevy Pro). Reuse plan-check weights. (S to M)
4. **A small set of named program templates** in the wizard (Boostcamp/Liftosaur/RP model). (L)
5. **Repeat a past workout** from history as a one-off day (Hevy/Strong pattern, unverified in those apps; common elsewhere). (S)
6. **-15 s on the rest timer**, alongside +15 s (Hevy). (S)
7. **Planned deload** with reason line (RP, Alpha). (M)
8. **A line on what RIR does** in the app, and let a stated RIR of 0 to 1 hold the weight explicitly (Alpha Progression treats RIR as optional but useful). (S)
9. **Free-versus-paid comparison on the start page** (Boostcamp, Alpha and Hevy all publish comparison pages against rivals; do it honestly and without prices). (S)
10. **Strength Balance / push-pull ratio from logged volume** (Caliber, free there). (M)
11. **Strength standards for the big lifts** (StrengthLevel-style; not verified, my searches found nothing on it). Only if bodyweight and sex are available; skip otherwise. (M, unverified)
12. **Try one workout before an account** (anonymous session upgraded on Finish). (L)
13. **Per-exercise "set again as last" button** that copies the previous set's weight and reps into the next row (common in Strong-style apps; unverified in the sources I found). (S)
14. **A watch-free lock-screen path:** a "lock screen" help line about adding the web app to the home screen and enabling alerts, shown at the first rest (Hevy's Live Activity needs permissions and says so). (S)
15. **Workout notes as a first-class history field**: Strong recently added formatted notes and Hevy supports notes; Yes Coach! has three levels already, so what is missing is search/filter of notes in history. (S)

## 4. Things Yes Coach! should not copy

- **Paywalling the basics (rest timer, plates, charts, routine count).** Reviewers punish this (Boostcamp, Strong, Hevy complaints above). Free is the differentiator.
- **A generate-everything algorithm that chooses exercises per session (Fitbod).** The complaints are repeated exercises and opacity (Trustpilot). Keep the plan the person's and the progression explained.
- **A social feed with public default (Hevy).** A reviewer calls public-by-default a downside; the app's privacy stance (nothing leaves the phone until shared) is a selling point.
- **A scripting language (Liftosaur's Liftoscript).** Powerful, but the audience is people who want to log, not program; the user's own AI already covers the custom case.
- **Mesocycle and soreness/pump feedback prompts after every workout (RP Hypertrophy).** Critics call it too complicated for people just past beginner (Dr. Muscle critique, competitor, so discount it); a short opt-in deload is enough.
- **Ads and upgrade prompts (JEFIT).** The most common JEFIT complaint.
- **Native watch apps.** Strong's watch sync gets mixed reviews; a web app cannot ship one and should not promise it. Strava and CSV export are the better bridge.
- **Heavy gamification and 14,000-program catalogues (Boostcamp's count).** Quantity of programs is not what a three-question setup needs; a handful of good ones is.
- **A quarter-year "history cap".** Hevy's 3-month stats limit is the opposite of the selling point.

## 5. Keep (what already works, from the comparison)

- The "why the weight moved" line and the learned step per exercise (`progression.js`).
- Reps-first progression with ranges, and the big-jump guard.
- Rolling workout order that survives a missed day.
- Import from four apps on the first screen.
- PR block with "what you beat, by how much".
- Free plate calculator, warm-up ramp, supersets, set types, RIR toggle.
- Machine pin, assisted and per-side units.
- Plan check against volume ranges.
- Free AI connector.

## 6. Not checked

- I did not run the app. Taps per set, rest-bar behaviour, and the history table drill-down are reasoned from code only.
- I could not open any competitor page (fetch blocked), so details on set prefill, repeat workout, PR display, summaries and sharing at Strong, Fitbod, Boostcamp, JEFIT, Liftosaur, RP and Alpha Progression are mostly "unverified".
- StrengthLevel, Ladder: no usable search results.
- No Reddit thread was retrieved (r/naturalbodybuilding, r/weightroom, r/fitness); only secondhand summaries.
- App store star ratings were quoted only where a source gave them (Fitbod about 4.8 App Store per a 2024 blog; not verified).
- Prices change by country and date; use only as orders of magnitude.
