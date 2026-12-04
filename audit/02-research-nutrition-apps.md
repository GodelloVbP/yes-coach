# 02. Research: how food-logging apps work, compared with the Food tab of Yes Coach!

Date: 2026-12-04. Scope: MyFitnessPal (MFP), Cronometer, MacroFactor, Lose It!, Yazio, FatSecret, Carbon, and AI-first loggers (Cal AI, SnapCalorie, Welling, MFP Meal Scan, MacroFactor AI).

How I worked, and the limits:
- Yes Coach! side: read from code only (`src/yes-coach.html` Food section about lines 5935-7210, `supabase/functions/mcp/index.ts` food tools about lines 1396-1710, `foods-nevo.json`, `foods-usda.json`, README Connector and Food data). I did not run the app. Tap counts and seconds below are my estimates from reading the flow, not measurements.
- Other apps: web search only. The session blocks fetching vendor sites (macrofactor.com, cronometer.com, help.macrofactorapp.com, healio.com did not resolve), so I worked from search-result summaries. Where a claim comes only from a competitor's blog (Nutrola writes a lot of these) or a vendor's own marketing, I say so. Nothing here is from using the apps. Exact tap counts for other apps are not verified by me; the only source for a measured number is MacroFactor's own claim.
- Facts about the Yes Coach! database: NEVO has 2,328 foods, USDA SR Legacy 7,283, RIVM portions 2,093 rows (counted from the JSON files). Nutrients per food in the app: kcal, protein, carbs, fat, plus fibre and sugar used for tags. No sodium, no vitamins or minerals.

---

## 1. Summary (what matters most, most important first)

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

## 2. Research by area, and verdicts

Legend: **Ahead / On par / Behind / Missing**. Size: S (hours), M (days), L (weeks).

### 2.1 Speed of logging a common meal

What other apps do (sources in section 4):
- **MFP:** "Log" next to each meal opens a list of recent or frequent items under the search bar; swiping below a meal name brings forward the foods last logged under that meal; copying works at meal level, not whole days or single items ([MFP help](https://support.myfitnesspal.com/hc/en-us/articles/39985611667341), [MFP blog on copy and remember](https://blog.myfitnesspal.com/copy-and-remember-meals/)). Quick Add calories is free; macros in Quick Add are Premium. Meal Scan (photo) and Voice Log are Premium and English-only at launch ([Meal Scan](https://blog.myfitnesspal.com/meal-scan/), [Voice Log](https://androidguys.com/news/myfitnesspal-introduces-voice-log-feature-for-faster-easier-food-tracking/)). Voice Log cannot log Quick Add, weight, exercise or water.
- **MacroFactor:** claims the fastest logging of 20 apps by a "Food Logging Speed Index" that counts actions ([MacroFactor](https://macrofactor.com/ai-food-logging/) search summary; this is a vendor claim, unverified). Its model is a "plate": tap foods to add them, edit each, confirm once.
- **Cronometer:** one competitor review puts one food at 15 to 30 seconds ([Nutrola review](https://nutrola.app/en/blog/cronometer-review-2026), competitor, unverified); reviews call it slow ([amyfoodjournal](https://amyfoodjournal.com/blog/cronometer-review)). Gold adds diary groups and, per Cronometer's own site, photo and voice logging ([Cronometer features](https://cronometer.com/features/photo-voice-logging.html), search summary).
- **Lose It!, Yazio, FatSecret:** Lose It! offers Quick Add, previous meals, voice and Snap It photo logging ([Lose It! App Store](https://apps.apple.com/us/app/lose-it-calorie-counter/id297368629?uo=4), [TechCrunch on Snap It](https://techcrunch.com/2016/09/29/lose-it-launches-snap-it-to-let-users-count-calories-in-food-photos/)). FatSecret free has 4 meal types and Premium up to 10 ([FatSecret help](https://www.fatsecret.com/nl/fatsecret-app-hulp/aan-de-slag/kun-je-een-product-niet-vinden), search summary).

Yes Coach! today (code):
- Typed search: tap the box, type 3 to 5 letters, tap a hit, tap a portion chip or type grams, tap Add. About 3 taps and a few keystrokes per food, my estimate 10 to 20 seconds. A saved meal is one tap on Add (`logMeal`, line ~6141). Same-as-yesterday is one tap but only for an empty day.
- Via the connector: one spoken or typed sentence, one `log_meals` call for a whole day (up to 8 meals), with portions as "half a bag" resolved by the app. This is faster than any app's typed flow, if the person has the AI app open.

| Pattern | Best practice elsewhere | Yes Coach! | Verdict |
|---|---|---|---|
| P-01 Recent and frequent list under the search box, visible before typing | MFP, Lose It!, Yazio (MFP: [MFP help](https://support.myfitnesspal.com/hc/en-us/articles/39985611667341)) | Remembered foods only appear after typing a matching word (`paintHits`, line 6898). Nothing shows on an empty box. | **Behind.** Recommendation: show the person's top 6 foods by `n`/`last` when the search box is focused and empty. S. |
| P-02 Copy a meal or item from another day | MFP meal-level copy; Lose It! previous meals | Whole-day copy only, and only on an empty day (line 6229). | **Behind.** Recommendation: allow "copy this entry to today" on every row and let "Same as yesterday" stay visible when the day is not empty (adds, does not replace). S. |
| P-03 Saved meal in one tap | MFP, Lose It!, MacroFactor | One tap Add; saved from any multi-food entry ("What is in it", `saveMealUi`); AI can save and log by id. | **On par.** Meals are surfaced at the top of Food, good. |
| P-04 Whole day in one go by AI sentence | MFP Voice Log (premium, US/English), MacroFactor Describe, Welling chat | `log_meals`, up to 8 meals per call, portion words resolved by the app, six languages in the app and any language for the AI. | **Ahead.** Free, multilingual, uses a fixed table. |
| P-05 Meal slots vs free entries | MFP, Yazio, FatSecret use slots (4 free, 10 Premium on FatSecret); MacroFactor uses a free plate | Free entries with an `at` time, no slots. | **On par** with MacroFactor; **missing** for people who want slots. See R-05. |

### 2.2 Search quality

| Pattern | What others do | Yes Coach! | Verdict |
|---|---|---|---|
| P-06 Database source and trust | Cronometer: lab-analysed NCCDB and USDA, with NEVO and the Irish table named on its page, barcodes via Nutritionix (400,000+ labels), plus a curated community database ([Cronometer data sources](https://support.cronometer.com/hc/en-us/articles/360018239472-data-sources)). MacroFactor: "verified" research databases plus verified user entries ([MacroFactor](https://macrofactor.com/ai-food-logging/)). MFP: huge user-submitted plus curated; duplicates and inconsistent values are the best-documented complaint ([Nutrola summary of MFP complaints](https://nutrola.app/en/blog/why-is-myfitnesspal-so-bad-now), competitor). FatSecret says each food is manually checked ([FatSecret NL](https://www.fatsecret.com/nl/fatsecret-app-hulp/zoeken-en-database-dekking), search summary). | NEVO 2025/9.0 and USDA SR Legacy only; no user-submitted pool; no duplicates; source credited under each food (line ~6880). | **Ahead on trust, behind on coverage.** It is the cleanest source of all, but SR Legacy is a 2018 snapshot of US products. See R-03. |
| P-07 Branded and Dutch supermarket foods | One independent Dutch study (Maringer et al., 2019) of 100 Albert Heijn/Jumbo products found MFP identified the most products and gave 16 nutrients, versus 4 for Yazio and Virtuagym ([JMIR 2020](https://www.jmir.org/2020/10/e18237/XML) via search; I could not read the percentages). Yazio and FatSecret are marketed as strong in the EU; the Yazio claims come from competitor blogs only ([Nutrola on Yazio](https://nutrola.app/en/blog/yazio-review-2026), unverified). The Dutch government's LEDA covers 150,000+ Dutch products but is not an app ([Voedingscentrum](https://www.voedingscentrum.nl/professionals/productaanbod-en-levensmiddelendatabank/what-is-the-leda-branded-food-database-.aspx)). | None. A product is saved by hand or by the AI from a label (`save_custom_food`, with a `check` note when kcal and macros disagree). | **Missing.** See R-03 for the size. |
| P-08 Barcode scanning | MFP: premium-only since 2022 or 2023 (sources disagree). Yazio: sources conflict on free versus Pro. FatSecret: free scanner on its app page. Cronometer: Nutritionix. | None (deliberate). | **Missing**, with a workaround: R-03. |
| P-09 Raw vs cooked | Not documented in any source I found for the big apps. User-entered rows in MFP are known for mixing states (anecdotal). | Each result has `state`; NEVO has "rauw/gekookt" rows; instructions tell the AI the amount is in that state; the AI is told to ask when unclear. | **Ahead** (by design). Keep. |
| P-10 Language | Yazio and FatSecret localise; MFP Voice and Meal Scan are English-only at launch ([MFP](https://androidguys.com/news/myfitnesspal-introduces-voice-log-feature-for-faster-easier-food-tracking/)). | NEVO Dutch names plus English names and synonyms (`alt`, `syn`); search folds accents and plurals; compound-word Dutch ("brood" finds "tarwebrood"); app UI in six languages. USDA names are English only. | **Ahead for Dutch and English; behind for es/de/fr/it food names.** The AI bridges it ("Common foods can be searched by their English names too"). Typed search in the app in German, French, Italian or Spanish finds only English USDA names and Dutch NEVO. Recommendation: S to add 200 to 300 common-food synonyms per language later; low priority since the AI search handles it. |
| P-11 "Verified" marks and flags | Cronometer and MacroFactor tag verified entries. | NAME_FLAGS tags (Fortified, No added sugar), High protein and High fibre tags using EU claim thresholds (line ~6547). | **On par** (every row is from a lab table, so "verified" is implicit). |

### 2.3 Portions and units

| Pattern | Others | Yes Coach! | Verdict |
|---|---|---|---|
| P-12 Household measures | FatSecret/Lose It!/MFP: per-food serving lists, often from labels; user-created serving sizes. | 2,093 RIVM Portie-online rows for NEVO foods (a slice, a piece) with grams; rough Small/Medium/Large for USDA; learned personal portions per food ("a size they give once is kept"). | **Ahead.** Official Dutch household measures are rare in apps. |
| P-13 ml for drinks | Standard. | Drink detection by name regex and ml unit (`DRINK_RE`, line 609). | **On par.** The regex is a guess list; a misdetected drink would be shown in g. Not checked. |
| P-14 Estimated amounts | Photo apps give a single number; MacroFactor lets each food be edited ([MacroFactor](https://macrofactor.com/ai-food-logging/)). | `est` flag, `~` shown before the amount, tap to change in place, items recalculated from the table. `size_varies` text tells the AI that a cookie is 15 to 75 g and a short question settles it. | **Ahead on honesty, on par on editing.** See R-02 for what is still missing. |
| P-15 Recipe building (weigh ingredients, set servings, portion of the recipe) | Cronometer, MFP, Lose It!, MacroFactor all have recipe builders; Cronometer's has bug reports ([unanswered.io](https://unanswered.io/guide/cronometer-app-review-pros-cons-best-calorie-tracker)). | Saved meal = fixed items list at fixed grams; own food = per-100 g numbers; no "makes 4 portions, I ate 1". | **Missing.** See R-06. |

### 2.4 Saved meals, recipes and own foods

| Pattern | Others | Yes Coach! | Verdict |
|---|---|---|---|
| P-16 Custom food from a label | All apps, fields up to 80+ nutrients on Cronometer. | Name, unit, kcal, protein, carbs, fat per 100 g/ml. `check` note warns when kcal is far from the macros (per-serving mistake). | **On par for macros, behind for anything else** (no fibre, salt, sugar). Own foods cannot hold per-serving numbers: a per-serving label has to be converted by hand or by the AI. Recommendation: let the own-food form accept "per serving" with the serving grams, and convert. S. |
| P-17 Saved meals and editing | All. | Saved from a logged entry; one tap to log; portions inside a meal cannot be scaled (logMeal adds as saved). Whether a saved meal can be edited after saving is not obvious from the UI; I did not find an edit path. | **On par**, with the edit question open (not checked, see section 5). |
| P-18 Share or import recipes by URL | Cronometer Gold imports recipes ([Nutrola on Cronometer Gold](https://nutrola.app/en/blog/is-cronometer-gold-worth-it-2026), competitor, unverified). | Missing in the app, but the AI can do it today: read a recipe, search each ingredient, `log_meals` or `save_meal`. | **Missing in UI, workable through the connector.** Worth saying in the connector instructions. S. |

### 2.5 Targets and feedback

- **MacroFactor:** each week compares logged intake with the weight trend to compute real expenditure (TDEE), then resets calorie and macro targets for the next week; the developer says it works from what is logged, not from how closely last week's targets were met ([App Store listing](https://apps.apple.com/app/id1553503471), vendor description). It needs time to learn. It has no free tier ($11.99/month or $71.99/year per that listing).
- **Carbon:** weekly check-in: confirm tracking, enter weight, get new targets; skipped check-ins leave targets stale ([Carbon help](https://help.joincarbon.com/en/articles/6004812-how-to-check-in)). I found no calorie-hiding option.
- **Cronometer:** about 80 nutrients and per-nutrient targets; reviewers rank micronutrients as its strength ([Fortune](https://fortune.com/article/cronometer-review/), [Nutrola review](https://nutrola.app/en/blog/cronometer-review-2026) competitor). Calorie display can be hidden ([Cronometer blog](https://cronometer.com/blog/?p=42762), via search).
- **Eating-disorder evidence:** among 105 people with an eating disorder, about 75% used MFP and 73% of those felt it contributed to their illness ([Levinson et al. 2017, PubMed](https://pubmed.ncbi.nlm.nih.gov/28843591/)); calorie-tracker use is linked to more eating concern and restraint in students ([PubMed](https://pubmed.ncbi.nlm.nih.gov/28214452/)) and in men ([PubMed](https://pubmed.ncbi.nlm.nih.gov/30772765/)). A one-month randomised trial in low-risk young women found no harm ([PMC8485346](https://pmc.ncbi.nlm.nih.gov/articles/PMC8485346), as summarised in my search). All are association studies.

| Pattern | Yes Coach! | Verdict |
|---|---|---|
| P-19 Calorie and macro targets with a progress bar | Calories and protein bars; carbs and fat as plain numbers; "On target" within 10% of kcal, going over protein is not marked (TEXT: "Fairer targets", 6 Nov 2026). | **On par**, with a kinder rule than most. |
| P-20 Suggested starting target | Mifflin-St Jeor times 1.2 + 0.075 per training day + activity; lose -15%, muscle +8%; floor 110% of resting; protein 1.6 to 2.0 g/kg capped at 200 g; adults only; "How this is worked out" panel; "adjust by about 150 kcal after two or three weeks". | **On par with a calculator, behind MacroFactor and Carbon.** The sign-posted plain-English caveats are good. |
| P-21 Adaptive targets (weight trend vs intake) | None. The text tells the person to adjust by hand. | **Missing.** See R-08. |
| P-22 Micronutrients | None beyond fibre and sugar tags. | **Missing.** See R-10. |
| P-23 Hide calories | Setting, first-visit "Count calories too?", protein/carbs/fat still counted, AI told not to mention kcal, AI export says "The lifter does not track calories". | **Ahead.** Of the apps I checked, only Cronometer is documented to offer anything similar; MacroFactor's staff say there is no setting to hide macros on the dashboard (Reddit reply, date unclear: [r/MacroFactor mirror](https://axebps-redlib.hf.space/r/MacroFactor/comments/1ko9355/turn_off_macros_for_dashboard/msoeu60/?context=3)). |
| P-24 Trends | Range selector, chart per metric, averages. Not compared in depth. | **On par** (not checked in a browser). |

### 2.6 AI logging

What I found:
- **Photo apps, independent test:** NIH researchers photographed 102 meals made in a metabolic kitchen (weighed to 0.1 g) and ran MFP, Lose It!, Cal AI and Appediet. All four underestimated by 250 to 345 kcal per meal on average (about a third) and fat by about 30 g; carbs were the most consistent; accuracy was worse on keto and low-calorie meals. Presented at Nutrition 2026, not yet peer reviewed ([MedicineNet/HealthDay](https://www.medicinenet.com/how_accurate_are_photo_based_calorie_apps/news.htm), [News-Medical](https://www.news-medical.net/news/20260726/Photo-based-calorie-tracking-apps-fall-short-in-estimating-meal-nutrition.aspx)). The lead researcher's advice: adjust the portions.
- **Earlier numbers:** a 2023 systematic review found relative calorie errors of 0.1% to 38.3% depending on image and food ([as summarised in search](https://pmc.ncbi.nlm.nih.gov/articles/PMC10836267/)); a University of Sydney study found beef pho overestimated by 49% and bubble tea underestimated by up to 76% ([Sydney](https://sydney.edu.au/news-opinion/news/2024/08/29/ai-food-tracking-apps-need-improvement-to-address-cultural-diversity.html)).
- **SnapCalorie:** claims about 80 kcal error on a 500 kcal dish (Pro iPhone, depth sensor) and 130 on others, from its own data ([App Store](https://apps.apple.com/us/app/-/id1574239307)); independent confirmation not found.
- **Cal AI:** CEO claims 90% accuracy (unverified); review trackers list accuracy as its top complaint ([MyNetDiary scorecard](https://www.mynetdiary.com/diet-app-scorecard-october-2026.html), MyNetDiary is a competitor).
- **LLMs:** ChatGPT-4 was fair at identifying foods and ranking meals, worse on medium and large portions, and about as inconsistent as seven dietitians ([O'Hara et al., Nutrients 2025](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11858203/)). Another renal-diet study found a 36% calorie underestimate when the AI wrote the nutrient numbers itself (search summary; I could not open it). Packaged-meal label estimates were 70 to 90% accurate ([PMC12526241](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12526241/)). NutriBench has 11,857 text descriptions and shows GPT-4o best on carbs ([arXiv 2407.12843](https://arxiv.org/pdf/2407.12843v6)).
- **Confidence and correction:** MacroFactor says its AI does not rely on an LLM to generate food entries (it matches to its database) and gives an in-context editor for each food before logging ([MacroFactor](https://macrofactor.com/ai-food-logging/), vendor). MFP Meal Scan "offers a list of suggestions" when it does not identify a food ([MFP help](https://support.myfitnesspal.com/hc/en-us/articles/39985611667341)). Cronometer calls its photo output "an educated guess" ([Cronometer](https://cronometer.com/features/photo-voice-logging.html), via search). I found no app that shows a numeric confidence score.
- **Welling:** chat/photo/voice logging, Dutch site; claims accuracy "within 5% in most cases" (vendor marketing, not credible without a test); Dutch Trustpilot score 3/5 from 13 reviews ([Welling NL](https://www.welling.ai/nl), [Trustpilot](https://nl.trustpilot.com/review/welling.ai)). Company location unverified.

| Pattern | Yes Coach! | Verdict |
|---|---|---|
| P-25 Natural language logging with database match, not invented numbers | `log_meals` accepts food ids with grams or a portion; the app reads nutrients from the tables; the instructions say "the AI supplies foods and amounts, not nutrient numbers". | **Ahead of every AI-first app.** The error that remains is portion size, the same as in the NIH study. |
| P-26 Photo logging | None in the app. A person can send a photo to their AI app; the AI then searches and logs. | **Missing in the app, available through the connector.** NIH data says photo logging underestimates by a third, so not having it in the app is defensible. |
| P-27 Confidence and correction | `est` flag per item, `~` in the list, tap amount to change, size-varies prompts. No per-day "how sure" summary, no review step. | **On par** with MFP and Cronometer, **behind MacroFactor's** plate review. See R-02. |
| P-28 Corrections after the fact | `remove_food_entry`, `changeAmount` in UI; the AI cannot edit an entry, only remove and re-add. | **On par.** An "update_food_entry" tool would be tidier. S. |

### 2.7 Link between training and food

- MacroFactor: its workout app and nutrition app are separate and do not adjust each other automatically (help centre, via [search summary](https://help.macrofactorapp.com/en/articles/381-how-does-macrofactor-workouts-integrate-with-macrofactor-nutrition)); users can shift calories to chosen days within the weekly budget ([MacroFactor](https://macrofactor.com/)). Increased exercise does not raise expenditure estimates unless it changes intake and weight ([help](https://help.macrofactorapp.com/en/articles/256-i-ve-started-exercising-more-why-isn-t-my-expenditure-increasing)). A WHOOP forum thread asks for an integration.
- Others sync activity from watches and add "exercise calories" (MFP, Lose It!). I did not verify details; competitors' blogs say the effect is noisy.
- Yes Coach!: protein from body weight and goal; kcal from training days per week; the AI export includes the 4-week nutrition average and targets; `get_food_day` returns targets. No training-day vs rest-day target, no "you trained legs today" on the Food tab.

| Pattern | Verdict |
|---|---|
| P-29 Protein target from body weight and goal | **On par**, uses 1.6 to 2.0 g/kg: inside commonly used ranges (that range I know from the sports nutrition literature; I did not source it here). |
| P-30 Energy for training days | **Missing.** See R-12. |
| P-31 Same coach sees food and training | **Ahead.** One connector reads sets, plan and food. This is the unique selling point and no major app has it. See R-13. |

---

## 3. Findings and recommendations (Yes Coach! side)

IDs R-xx. Severity: P1 hurts a common flow, P2 friction, P3 polish. I label guesses.

**R-01 (P1, M) The AI bet has no feedback loop for amount accuracy.**
Where: `supabase/functions/mcp/index.ts` log_meals/search_foods; `src/yes-coach.html` `paintFoodList` (line ~6290).
Evidence: the studies above put the error in portions, not recognition. The app marks `est` on guessed amounts but the day total does not say how much of it is guessed, and the connector does not tell the AI how to word a "how big was it?" question except for `size_varies` foods.
Recommendation: (a) show "n of m entries estimated" under the day meter (the meter already has "Some entries have no calories yet"); (b) have `get_food_day` return an `estimated_share` so the AI can say "about a third of today is guesses"; (c) in the instructions, tell the AI to ask for a weight or a label for the three biggest items of the day when the share is high. S.

**R-02 (P2, M) Connector-logged meals are saved without a review step.**
Where: README Connector section; `paintFoodList`.
Evidence: MacroFactor shows a plate with each AI food editable before it is committed (vendor description, [MacroFactor](https://macrofactor.com/ai-food-logging/)). Here the meal is in the log the moment the AI calls `log_meals`, and the person sees it only when they open the app. The AI app chat is the review step, which works when the person reads the reply.
Recommendation: make the AI's reply the review: instruct it to echo each item with grams and mark estimates, and tell the person that tapping the amount in Food fixes it. Also add a "Logged by Claude" badge with a "check" state until the person opens the entry (small `via` field already exists, `delete c.via` in `copyYesterday`). S for the instruction, M for the badge.

**R-03 (P1, L) No packaged-food coverage for the Dutch market, and no barcode.**
Evidence: 9,611 foods total, all generic; Dutch supermarket food is the main source of the person's calories. In the only independent Dutch study I found, the app that identified most products was MFP (2019, [JMIR](https://www.jmir.org/2020/10/e18237/XML)).
Judgement of the bet: for people with Claude connected it is workable, because the AI can read a label photo or product page and call `save_custom_food`, and the app then remembers it. For people without a connector the Food tab is a table of generic foods plus hand entry, which is slower than any competitor for packaged food. Not building a barcode database is sensible: a scanner needs an upkeep team, and MFP and Yazio show the cost (duplicates, paywalls).
What is missing to make the bet work:
1. A "Scan or photo a label with my AI" button in Food that opens the AI app with a prompt (the app already has "Add with Claude", `fd-own-claude`, line 1462, but only inside Your own foods and only for people with a connector). Make it visible in search when a search returns nothing close. S.
2. Open Food Facts as a read-only lookup, from the AI or the app, with `source` recorded. It is crowd-sourced (Dutch products are well covered, to my knowledge; I did not verify coverage here), so keep the `check` note. L, and a decision about "no outside data".
3. A per-serving mode in `save_custom_food` (see P-16). S.

**R-04 (P2, S) Recents and "copy" are narrower than competitors'.** See P-01, P-02. Recommendation as in the table.

**R-05 (P3, M) No meal slots, no per-meal grouping.** Free entries suit the app's low-fixation stance and MacroFactor's model. People who think in meals miss them in the list and in "copy my lunch". Recommendation: group the Eaten list by a light time-of-day split (before 11, 11 to 16, after 16, from `at`) with a header, no slot picker. S. Not worth building FatSecret-style slots.

**R-06 (P2, M) No recipe with servings.** A saved meal is a fixed list. People who cook for the week need "makes 4, I ate 1". Recommendation: `save_meal` and the app's saved meal accept `servings`; logging asks "how many portions". The AI can compute the recipe today, so the connector change is small. M.

**R-07 (P2, M) Own foods hold only kcal and three macros per 100 g.** No fibre, sugar, salt. Cronometer holds about 80 nutrients (reviews, [Fortune](https://fortune.com/article/cronometer-review/)). Recommendation: add fibre and salt as optional fields now, so label photos are used fully and the fibre tag works for own foods. S.

**R-08 (P1, L) Targets never adapt.** MacroFactor and Carbon update weekly from intake and weight trend ([App Store](https://apps.apple.com/app/id1553503471), [Carbon](https://help.joincarbon.com/en/articles/6004812-how-to-check-in)). Here the formula is applied once and the text says "adjust by about 150 kcal after two or three weeks".
Recommendation: a weekly, optional, calm "check-in" card: if there are at least 14 of 21 days logged and 3 or more weigh-ins, compare the weight trend with the goal and propose a 100 to 150 kcal step (the same step the text already names). It must be optional, off with calories hidden (then adjust protein or nothing), and never shown below the resting floor. This also uses data the app already holds (weights in the log or About you). Do not copy MacroFactor's full TDEE estimate first: it needs clean logging and takes weeks to learn, and with a minimal log it would mislead. L.

**R-09 (P2, S) No water, no alcohol handling in UI.** MacroFactor 1.0.8 added a way to disable alcohol tracking ([release notes](https://macrofactor.com/version-1-0-8/)); not relevant unless alcohol is logged. Low priority. Skip unless users ask.

**R-10 (P2, M) No micronutrients.** NEVO has them; the app keeps only fibre and sugar. Lifters and Dutch users ask about iron, vitamin D, B12, salt. Recommendation: do not build a nutrient tracker. Add a weekly "what is low" line from three or four nutrients (fibre, iron, calcium, salt) only when the person turns it on, and only if the table carries them. Rebuild the JSON with these columns (`tools/build_foods.py`). M to L. The risk is fixation and false precision: a table value for a generic food does not say what is in a brand.

**R-11 (P3, S) Search language outside nl and en.** See P-10.

**R-12 (P2, M) No training-day versus rest-day energy.** Evidence in 2.7. The app knows the schedule (`set_schedule`) and today's plan. Recommendation: optional "training days +X kcal" (default 0, suggestion 100 to 200 for hard sessions, my guess, not sourced) in Daily targets, applied to the meter; the AI sees the day's target in `get_food_day`. Keep protein constant across days (flat protein is simpler and fits the evidence I know, which I did not source here). M.

**R-13 (P2, S) The connector does not hand the AI a joined view.** `get_overview` and `get_food_day` are separate. A coach question like "did I eat enough on leg day?" takes three calls. Recommendation: add `trained_today` (session names and set counts) and the day's `targets` to `get_food_day`, and the food average per training day vs rest day to `get_overview`. S.

**R-14 (P3, S) Keep and extend the calorie-off stance.** The evidence is associational (see 2.5) but cheap to respect. Recommendation: the text around Daily targets should never show a "deficit" word while calories are off; confirm that the AI export for a person with calories off omits kcal everywhere (it does in the "Nutrition, past 4 weeks" block, line ~7201; I did not check the other places the AI text is built). S.

---

## 4. What users praise and complain about (with sources)

Treat blog-sourced numbers with care: many pages are written by competitors (Nutrola, MyNetDiary, Welling) and I could not reach Reddit directly. I found no direct Reddit thread through the search tool, so Reddit claims below are "as reported by" third parties.

| App | Praised | Complained about |
|---|---|---|
| MFP | Biggest database, barcode, community, Dutch product recognition in the 2019 study ([JMIR](https://www.jmir.org/2020/10/e18237/XML)). | Barcode scanner behind paywall ([Nutrola, competitor](https://nutrola.app/en/blog/why-is-myfitnesspal-so-bad-now)); duplicate and inconsistent user entries; ads; an April 2026 update reportedly corrupted profiles (one source, unconfirmed, [mwm.ai](https://mwm.ai/articles/app-updates/myfitnesspal-calorie-counter-v26-15-0-causes-data-loss-and-entry-bugs-april-2026)). |
| Cronometer | Verified data, micronutrients ([Fortune](https://fortune.com/article/cronometer-review/)). | Slow, logging fatigue, Android instability, recipe bugs ([unanswered.io](https://unanswered.io/guide/cronometer-app-review-pros-cons-best-calorie-tracker)). |
| MacroFactor | Adaptive targets, speed of logging, verified database ([Stronger By Science](https://www.strongerbyscience.com/welcome-to-macrofactor/), [App Store](https://apps.apple.com/app/id1553503471)). | No free tier; algorithm needs weeks; no calories-off setting (staff reply, above). |
| Lose It! | Simple, photo logging ([Digital Trends via search](https://digitaltrends.com/?p=1050176)). | Premium for macros and targets; photo estimates in the NIH test were low. |
| Yazio | European products, clean design (competitor blogs only). | Paywall growth, conflicting statements on what is free ([Nutrola on Yazio](https://nutrola.app/en/blog/is-yazio-premium-worth-it-2026), competitor). |
| FatSecret | Free, free barcode, manual checking claim ([FatSecret](https://www.fatsecret.com/app)). | Ads (not sourced here); meal types limited on free. |
| Carbon | Weekly coaching, from a known coach (Layne Norton) ([FeastGood](https://feastgood.com/?p=22401)). | Paid only, rigid check-in, no free plan ([NutriScan](https://nutriscan.app/blog/posts/is-carbon-diet-coach-worth-it-2026-b08ffeab07)). |
| Cal AI | Speed. | Accuracy is the top complaint in October 2026 ([MyNetDiary scorecard](https://www.mynetdiary.com/diet-app-scorecard-october-2026.html)); subscription problems; low calorie targets. |
| Welling | Chat logging, Dutch site. | Dutch Trustpilot 3/5 on 13 reviews ([Trustpilot](https://nl.trustpilot.com/review/welling.ai)); accuracy claim is vendor marketing. |

Strong in the Netherlands and EU (with the quality of the evidence): Yazio (EU origin, vendor and competitor claims only), FatSecret (Dutch site, manual check claim), MFP (best independent Dutch product identification in 2019, but fewer nutrients per product), Welling (Dutch language), Cronometer (NEVO named as a source, but its products are mostly North American per a competitor, unverified). Yes Coach! is the only one that uses NEVO as its primary table.

---

## 5. Is "no barcode database, let the AI log it" a good bet?

For: the person's AI app already reads photos, labels and web pages; the app keeps what the AI saves and remembers the person's words and portions; nutrients come from a table, which avoids the 36% underestimate seen when an LLM wrote the numbers itself; no database to maintain; no paywall; no duplicates. Costs nothing per user.

Against: it works only for people who connect an AI app, and who pay for one that can read web pages and photos; the AI app may be slow on a phone at a shelf; the in-app Food tab for non-connected people is a generic-food table. Photo and label reading depend on the AI app's model, not on Yes Coach!.

What is missing to make it work (ranked): R-03 (visible "ask my AI" path for packaged food, per-serving own foods), R-01 and R-02 (show how guessed the day is, review step), R-13 (joined view), R-04 (recents). Also a test: an e2e that logs a Dutch supermarket day through the connector and checks the totals against labels; the connector suite exists but I did not check for this case.

---

## 6. Top 10 things worth borrowing (ranked)

1. **Weekly optional check-in that proposes a 100 to 150 kcal step from weight trend and logged days** (MacroFactor, Carbon). R-08. L.
2. **Recents/frequents visible on an empty search box, and copy a meal or one entry to today** (MFP, Lose It!). R-04. S.
3. **A "check this" review of what the AI logged**: plate-style review (MacroFactor) or at least a list in the AI's reply plus an "estimated share" on the day. R-01, R-02. S to M.
4. **Per-serving entry for own foods, and fibre and salt fields** (every label-based logger). R-03, R-07. S.
5. **Recipe with servings** (Cronometer, MFP, MacroFactor). R-06. M.
6. **Training-day energy option and a joined training+food view for the AI** (nobody does this well; MacroFactor does not). R-12, R-13. M and S.
7. **Light grouping of the day list by time** (not slots) (MFP/Yazio idea, without their friction). R-05. S.
8. **Barcode via the AI path**: an "ask my AI to read this label" button, saved forever as an own food (Yes Coach!'s own variation on Cronometer's Nutritionix scan). R-03. S.
9. **A short, opt-in "what is low this week" line for fibre, iron, calcium, salt** (Cronometer, reduced). R-10. M to L.
10. **Open Food Facts lookup for Dutch products** (to replace what Yazio and MFP use crowd data for). R-03. L; needs a decision on outside data.

## 7. Things not to copy

- **Meal-slot diaries with 4 or 10 slots, locked behind a tier** (FatSecret): more taps, more fixation.
- **Photo logging as a headline feature.** The NIH test shows about a third underestimate across four popular apps. If it is ever added, use it only to identify foods, then ask for amounts.
- **A user-submitted food database.** It is the source of the duplicate-entry complaint at MFP; Yes Coach!'s fixed table is a feature.
- **Exercise calories added back to the daily allowance** (MFP, Lose It! style). MacroFactor argues against it ([MacroFactor wearables](https://macrofactor.com/wearables/)); it rewards over-trained estimates and encourages eating to numbers.
- **Streaks, badges and red "over" bars.** Not found as sources here, but they are the standard way these apps raise fixation; the current "On target within 10%, protein never red" rule is better.
- **A numeric AI "confidence score".** I found no app that shows one, and it would look more precise than it is. Prefer the plain `~` and "estimated" wording already in use.
- **Paywalling basics (barcodes, macros in Quick Add).** MFP's most cited complaint.

## 8. Keep (must not be lost)

- Nutrients always come from the table, never typed by the AI. This is the app's strongest claim.
- `state` (raw/cooked) in results, drink amounts in ml, and the `size_varies` prompt.
- Official Dutch household measures (RIVM) and personal portion sizes that the app remembers.
- Calories hidden with protein still counted, with the AI told not to mention kcal.
- `est` marking and in-place amount editing.
- One-tap saved meals and the optimistic, undoable "Same as yesterday".
- The `check` note on own foods when kcal and macros disagree.
- Gentle target rules (no BMI, nothing under resting need, adults only, protein not marked as over).

## 9. Not checked

- I did not run the app, so tap counts, seconds, screen layout and the Trends tab are from code reading. Whether a saved meal can be edited after saving, and how drink detection behaves on edge cases, were not tested.
- I could not open vendor sites (MacroFactor, Cronometer) or Reddit through the tools in this session, so feature statements for those apps come from search-result summaries and App Store text. Anything marked "vendor" or "competitor" is promotional and unverified.
- The NIH photo study is a conference presentation (Nutrition 2026) known only through press coverage; I did not find the paper.
- Yazio's and FatSecret's Dutch database coverage has no independent current measurement that I found.
- MFP's barcode paywall date (2022 vs 2023) conflicts across sources.
- Whether protein 1.6 to 2.0 g/kg and training-day kcal bumps match current sports-nutrition guidance is from my own knowledge, not sourced here.
- I did not review the other places the AI text and the connector build nutrition output when calories are off, beyond the block at line ~7201.
