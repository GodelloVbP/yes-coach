# Audit 10: the text the app writes for an AI, and the way back

Method: I ran the built app (index.html, harness on port 9100) with a seeded account (3-day rotation, 12 weeks of log, shoulder note), copied every prompt it produced, and saved them in `audit/work/10/prompts/` (scripts: `audit/work/10/capture.py`, `artifact.py`, `nl.py`, `clip.py`). The artifact mode was emulated in the browser by routing index.html with `window.YC_WEB` replaced and a stub `window.claude.use('sample')`; I could not run it inside claude.ai. Tokens are estimated at 3.6 characters per token (no tokenizer available).
Guidance used: Anthropic, Prompting best practices, https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices (sections: be clear and direct, examples "relevant, diverse, structured", XML tags, "put long-form data at the top ... queries at the end can improve response quality by up to 30 percent", "tell Claude what to do instead of what not to do"). Quotes checked in the fetched page.

## 1. Summary

1. **The adjust prompt contradicts itself** (P1, A-01): "keep what works, keep their schedule" and then a rule "Split for 3 days: three full-body days". A person with Upper/Lower/Upper B who asks "my bench stalled" is told to rebuild the split.
2. **Plan answers lose things silently** (P1, B-02, B-03): unknown exercise names are dropped, Dutch weekdays ("ma", "wo") are replaced by a default pattern, "135 lb" is saved as a target. The preview shows none of this.
3. **The way back is fragile** (P1, B-01): first `{` to last `}` only. A reply with a second JSON block, braces in the prose, a trailing comma or smart quotes fails with "Paste the whole answer, from the first { to the last }", which is the wrong advice for those causes.
4. **A person with the connector still gets copy and paste** (P1, E-01): with Claude connected, the "Ask your AI" step shows only "1. Copy the request / 2. Use this answer". Nothing says the connector can do it directly; the same 21 kB request is built with exercise lists and a JSON answer shape that the connector does not need.
5. **Fix my plan sends all findings, not the errors** (P2, A-03): 1 error and 11 warnings in one request, for a plan that must still fit 60 minutes. PLAN_MAKER.md says Fix is for errors and a missing must-have.
6. **The review prompt and the app disagree on "up"** (P2, E-02): the prompt says up is always one step and that this "gives the weight you would expect"; the app holds the weight and asks for extra reps first on a big jump (8 to 10 kg dumbbells), and holds when effort was hard. The connector has no big-jump rule.
7. **Prompt size**: the plan request is 21 to 22 kB (about 4,000 words, about 6,000 tokens), 70% of it a 304-line exercise list, and it is resent in full for the fix round (22.4 kB). The export grows without a cap (A-05).
8. **Example in the answer shape is a loaded example** (P2, A-02): it shows l04 Barbell bench press with target "60" in a prompt that says never guess loads; for home and bodyweight users l04 is not in their list.
9. **Error messages in the automatic path are one sentence** (P2, B-05): a parse failure, a null answer and an empty plan all say "Could not read the plan. Try again."
10. Good: the data and rules are in labelled sections, the answer shape is stated, the app runs its own check and sends back findings, the clipboard-blocked fallback works (screenshot `audit/shots/10/clipboard-blocked.png`).

## 2. Inventory: every prompt the app can produce

| # | Prompt | Where | Words | Chars | ~Tokens | File in work/10/prompts |
|---|---|---|---|---|---|---|
| 1 | Plan wizard / adjust / Fix my plan (paste or `sample.json`) | `planPrompt` src/yes-coach.html:7625-7686 | 3,970 to 4,200 | 21.3k to 22.3k | 5.9k to 6.2k | adjust_manual_web, fix_my_plan_web, first_plan_change_web, adjust_artifact_call1 |
| 2 | Fix round (same + previous answer + findings) | :8128-8132 | 4,186 | 22.4k | 6.2k | adjust_artifact_fixround_call2 |
| 3 | Column mapping for an unknown export | `mapColumns` :7564 | 444 | 1.9k | 0.5k | map_columns_artifact |
| 4 | Send workout to Claude (connector) | `reviewPrompt` :2239 | 433 to 453 | 2.3k to 2.4k | 0.65k | review_propose_en, review_change_nl |
| 5 | Copy for AI (export, whole log) | `buildExportText` :7170 | 2,618 (web) / 2,920 (artifact) for 37 sessions | 13.0k / 14.9k | 3.6k / 4.1k | export_copy_for_ai_* |
| 6 | Copy workout | `dayText` :7248 | 340 | 1.9k | 0.5k | copy_workout_web |
| 7 | Import brief, no history | `importBrief` :7418 | 262 (web) / 557 (artifact) | 1.4k / 3.3k | 0.4k / 0.9k | import_none_* |
| 8 | Import brief with 10 Strong rows | same | 946 | 7.0k | 1.9k | import_strong_artifact_full |
| 9 | Add a food with Claude | :6725 | about 70 | about 450 | 0.1k | (read in source) |

Prompt 1 parts (adjust, measured): exercise list 15.3k chars (70%), rules 3.3k, current plan 0.8k, progress 0.7k, everything else under 1k. Prompts 1, 2 and 3 are also sent by `sample.json` in artifact mode, with `cache: false` (:7607), so the 15 kB list is paid for on every call.

## 3. Findings

### A. Prompt quality

**A-01 (P1, M) Adjust and fix modes tell the AI to rebuild the split.** `planPrompt` adds the "Split for N training days" rule whenever `!fixMode` (:7664), also in adjust mode. Evidence (adjust_manual_web.txt): first line "Keep what works ... keep their schedule unless they ask otherwise", then "Split for 3 training days a week: three full-body days (with years of training: upper, lower, full body)" for a plan that is Upper A, Lower, Upper B. Also "Keep the name of every day that stays" next to a rule that implies new days. Fix: in adjust mode, replace the split rule with "Keep the current split unless the request or a finding needs a change"; keep the frequency rule only.

**A-02 (P2, S) The answer example contradicts the rules and may not be in the person's list.** The shape ends with `{"ex": "l04", ... "target": "60" ...}` (:7684). For first plans the rules say "Without history: never guess loads ... use ''". Models copy example values. `PLACE_KIT` (:7612) drops barbell exercises for home and bodyweight, so l04 is outside the list given. Guidance: examples must be relevant and not teach unintended patterns. Fix: use placeholders (`"ex": "<id from the list>"`, `"target": ""`) or an example that is the first entry of the person's own filtered list.

**A-03 (P2, S) Fix my plan sends every finding.** `fixRequest(bad)` takes all non-info findings (:7825, :9633). The 12-line request in fix_my_plan_web.txt contains one error (no hinge) and 11 volume warnings (calves 0, hamstrings 0, ...), then says "change only what the list names" and keeps 60 minutes. PLAN_MAKER.md ("Fix my plan is offered only for errors or a missing must-have") and the card (`errs.length`) intend errors. Fix: send errors first and at most the 3 the card shows, say "do these; leave the others".

**A-04 (P2, S) `weekdays` is never defined.** The rules do not say what `weekdays` means. In adjust mode the schedule section says "weekdays in your answer are the days they can train" (4 days here), "Sessions a week: 3", and the example shows 3. Fix: one rule line: "weekdays: the days they can train, English three-letter codes (Mon to Sun), no translation".

**A-05 (P2, M) Size and growth.** Plan request is about 6k tokens, 70% is the full library even though the AI only needs ids for what it may use. The export has no cap: `logText` writes every session (:7324-7342). Measured 218 characters per session on my small seed; a real 6-exercise session is more, so a year at 4 a week is plausibly 100k+ characters (estimate, not measured). Fix: library as `id|name` lines only for groups the request touches, or ask the AI to name exercises and match by name in the app (`libMatch` exists); cap the export log at the last 12 weeks with weekly summaries before that.

**A-06 (P3, S) Data and instructions order.** The person's request ("What they want changed") sits before 3.3 kB of generic rules and the format. Guidance: long data first, query/instruction last. Here the data is first (good) but the one thing that varies per call is in the middle. Also sections are Markdown headings, not tags; with a pasted JSON plan and a 300-line list, tags (`<exercise_list>`, `<current_plan>`, `<request>`) separate data from instructions better. Fix: wrap data blocks, put request just before "Answer with JSON only".

**A-07 (P3, S) No rule for missing data or ambiguity in the paste prompt.** The web path is a chat: nothing says "do not ask questions; choose, and say what you assumed in the summary". Import brief (prompt 7) does the opposite on purpose (asks first, lists questions), which is right for a human chat but means two different behaviours the person is not told about. In the plan prompt the fallback exists for loads only.

**A-08 (P3, S) Rounding rules differ between first plan and adjust.** First plan: "2.5 kg for barbells and cables, 5 kg for barbell leg lifts, 2 kg for dumbbells" (:7676); adjust: no 5 kg; `progression.js` `defaultInc`: barbell 2 x smallest plate (2.5), cable 2.5, dumbbell 2, pin 1, assist 5. "5 kg for barbell leg lifts" exists nowhere else. Also "round to their weight step when they gave one" but the prompt never sends the person's steps (the connector does: weight_step and where it comes from). Fix: drop the 5 kg clause; in adjust mode add the weight_step per exercise to "Their progress".

**A-09 (P3, S) Stray punctuation in the export.** `### Upper A (, test)` when a day has no weekday (:7273). Plan day heading in the export shows an empty weekday.

**A-10 (P3, S) Language is asked for in some prompts only.** `reviewPrompt` and the plan prompt ask for the reply language (`Reply in Dutch.`); `Copy for AI`, `Copy workout` and the import brief do not (export_nl.txt is the English text). Fix: one line "Reply in <language>" in each.

**A-11 (P3, S) Fix round drops `mapping`.** The fix round echoes `{summary, days, weekdays}` only (:8131) but the shape still asks for `mapping`; if the AI omits it, an import's unmatched names become own exercises `imp-...`. Not reproduced; from the code.

**A-12 (P3, M) Export and day text tell a connected person nothing.** The export asks for "6. Questions you need answered" and also "End your review with Plan changes"; mixed ordering. See E-01.

### B. The way back (crafted answers, web paste step)

Each case was pasted into `#wz-answer` and "Use this answer" pressed (capture.py, s3).

| Case | Result | Judgement |
|---|---|---|
| JSON in a ```json fence with prose before and after | Preview | Good |
| Prose with `{here you go}` before the JSON, `{helps}` after | Error "could not read ... from the first { to the last }" | Wrong advice (B-01) |
| Truncated JSON | Same error | No hint that the reply was cut off |
| Trailing comma / smart quotes | Same error | No tolerance |
| Two JSON objects (plan plus an "alternative") | Same error | B-01 |
| Empty, plain text plan, AI asked a question | "No plan found in this answer. Ask your AI to give the plan in the shape the request asks for" | Good, but no ready sentence to send back |
| Only the `days` array | Same parse error | Could accept |
| Dutch keys (`samenvatting`, `dagen`) | Error | Acceptable; prompt says keep keys |
| Names instead of ids ("Barbell bench press") | Preview, matched by name | Good |
| Unknown id `zzz` next to a valid one | Preview, `zzz` gone, no notice | B-02 |
| Weekdays `["ma","wo","vr"]` | Preview with "Fri, Sun, Tue" | B-03 |
| `"target": "135 lb"` | Preview shows no target; code stores `'135 lb'` | B-03 |
| Dutch summary and day names | Accepted as written | Good |
| `"sets": "3x"`, `"target": 60` (number) | Coerced to 3 and "60" | Good |

**B-01 (P1, S) Extraction is first `{` to last `}`** (:8319). Fix: try, in order, a fenced block, then the first balanced `{...}` that parses and has `days`; skip further objects; strip trailing commas and curly quotes before parsing; accept a bare array as `days`. Error text by cause: "The answer looks cut off (no closing brace). Ask your AI: 'Continue, send the whole JSON again.'" and "There is more than one plan in the answer. Paste only the one you want."

**B-02 (P1, S) Dropped exercises are silent.** `cleanPlan` filters items without a valid id (:7811). The preview of `unknown_ids` shows 1 exercise of 2 and nothing else. In the automatic path the check may then say "No row" and the one fix round cannot know the AI wrote an unknown name. Fix: collect the dropped names and show "Not recognised and left out: zzz" in the preview and include them in the fix-round request.

**B-03 (P2, S) Silent replacement of schedule and loads.** `weekdays` entries not in `WEEKDAYS` vanish and `DAY_PATTERNS` takes over (:7821). `target` is cut to 20 characters without a number check (:7812); the preview hides a non-numeric one with a regex, `savePlan` saves it. Fix: map local weekday names (nl, es, de, fr, it) and full names; note "Training days taken from your answer / chosen by the app"; accept a numeric target only, and convert "lb" with the known factor or drop it with a notice.

**B-04 (P2, S) A partial plan in adjust mode is applied as the whole plan.** The stub returned one day instead of three; the preview said "Upper A moves to Not in your week; Lower ...; Upper B ..." and offered Apply (screenshot not saved; text in artifact.py output). The wording is accurate, but a 3-to-1 day cut from a model that was told to keep the days deserves a warning and "Ask again". Fix: when more than half of the current days disappear, show a line "The answer dropped N of your M days" and make "Ask again" the primary button.

**B-05 (P2, S) One message for every automatic failure.** `coachError` returns "Could not read the plan. Try again." for a thrown `SyntaxError`, a null answer, a string and `{days: []}` (artifact.py output); rate limit and no-grant have their own text. "Try again" resends the same 22 kB. Fix: say what happened ("Claude answered, but not with a plan"), keep the first answer for the fix round, and after two failures offer "Copy and paste instead".

**B-06 (P3, S) `sample.json` contract unknown.** What the real `claude.ai` `sample.json` does with a fence or prose is not visible from here; the app relies on it returning an object. Unverified.

### C. Copy-paste UX on a phone

Measured at 390 px (screenshots `audit/shots/10/manual-step.png`, `clipboard-blocked.png`, `first-plan-preview.png`).

- Steps from the plan screen to a changed plan on the web: Plan, Ask your AI, Adjust this plan, type request, Ask my AI, **1. Copy the request**, switch to the AI app, paste, wait, copy the answer, switch back, paste into the answer box, **2. Use this answer**, check the preview, Apply changes. About 14 taps and two app switches. For the first plan the default path is instant (local plan, `buildLocal`); the AI is a detour behind "Change it with your AI (optional)".
- **C-01 (P2, S)** The paste step does not tell the person what to do in between. It says "Works with Claude, ChatGPT or any other AI chat." and "21 kB, ready to paste." Missing: "Paste it in a new chat. When the answer is finished, copy all of it and come back here." and the warning that the answer is a block of code, not a plan to read. The placeholder says only "Paste the answer from your AI here."
- **C-02 (P2, M)** The request is 21 kB (about 6k tokens). It pastes fine into a modern chat (my assumption, not tested); but for the clipboard-blocked case the person must select all of a 21 kB textarea by hand on a phone. The screenshot shows the text selected and scrolled to the end; long-press "select all" works but is fiddly. Fix: add a "Download as file" (the import brief already has one, `#imp-dl`) and cut the size (A-05).
- **C-03 (P2, S)** AI follow-ups: the plan prompt does not forbid questions (A-07). If the AI asks "how many days?", the error says "No plan found ... Ask your AI to give the plan in the shape the request asks for". Offer a button "Copy: please answer now in the JSON shape" with that sentence ready.
- **C-04 (P3, S)** Draft survives a reload (`saveDraft` keeps `manual`), but the pasted answer does not; a long paste lost to an app switch has to be repeated.
- Clipboard permission: when `writeText` rejects, the text appears selected in a textarea with the message "Copying is blocked here. Select the text below and copy it." Works (tested by forcing a rejection). Good.
- `openInClaude` (`claude.ai/new?q=`) is used only for the review and food prompts: encoded length of the review prompt is 3.3k characters, fine. The plan request (21 kB) could not use it. For a connected person this is the route (E-01).

### D. Artifact mode (`window.claude.use`)

- `'sample'`: `askCoach` (:7603). Failure codes handled: `not_granted`, `rate_limited`, `bad_file`, `unavailable`, `prompt_too_large`, plus `sampling_disabled`, `not_declared`, `session_expired` mapped to "unavailable". Anything else is the generic message (B-05).
- `cache: false`, `modelTier: 'default'` for plans, `'quick'` for column mapping. The 15 kB library goes in every time; a cached prefix would not help since the whole prompt changes, but sending only what is needed would (A-05).
- **D-01 (P3, S)** With the 'sample' tier the call is automatic, so a 22 kB prompt costs the person's Claude usage; nothing in the busy step says so. Unverified how claude.ai bills sampling.
- `'db'`, `'user'`, `'downloads'`: only used for storage and download (:10759); the failure message "Your training data is not available here. Sign in to claude.ai first..." is clear.
- In artifact mode (`AI_CAN_WRITE`), the export and import briefs tell an AI to write documents directly: exact collection paths, `if_version`, and the item fields (`ITEM_FIELDS`, `EXERCISE_DOC`). These duplicate the schema in prose; the app's own `cleanPlan` rules (sets 1 to 8, reps text, rest 0 to 600, 10 items a day) are not applied to an AI that writes straight into the database. **D-02 (P2, M)**: either the artifact path should call a small validated write (the page's own function) or the brief must carry the same limits.
- The URL in "artifact <url>" is `APP_URL` from config; in my build it resolved to the website, not an artifact. Check in the real artifact what it prints (unverified).

### E. Consistency with the connector

| Topic | Prompt | Connector | Agree? |
|---|---|---|---|
| Units | kg total, kg/side, pin, kg assist (export) | loads in kg; weight_step per exercise (INSTRUCTIONS) | Yes, but the export spells four units, the connector description only "kg, machine pin, or assistance kg" |
| Next weight "up" | review: always +1 weight_step; "gives the weight you would expect" | `save_training_day progress` = last + step; no big-jump, no effort rule (grep "big" in index.ts: none) | **No**, E-02 |
| Weight step | plan prompt: 2.5 / 5 / 2 kg by equipment | progression `defaultInc`, steps from log | Mostly; 5 kg clause is extra (A-08) |
| Plan check | prompt rules written again in prose | `get_plan` and `save_training_day` return `plan_check` (plancheck.js copy) | Rules agree by design; the prompt text can drift (hard-coded 10 sets per session, bands from `bandsFor`) |
| Reps vocabulary | "8 to 12", "10 per arm", "max", "30 to 45 s" | "8", "8 to 10", "10 per arm", "max", "30 s" | Yes |
| Exercise ids | library ids `l04` and `ex:<id>` | the person's own exercise ids from `list_exercises` | Different spaces; fine as the flows are separate, but a pasted plan cannot be fed to the connector |
| Warm-up | `"warmup": true` | `warmup: true` | Yes |
| Superset | not in the plan prompt | `superset` label | Plan prompt cannot make or keep supersets; `cleanPlan` drops `group` (:7812-7814) |

**E-01 (P1, M) The paste path never points to the connector.** With a Claude grant seeded, the paste step shows nothing about it (screenshot). `connInfo()` is available (used for the Today card). The only mention is on the preview, web only, inside a closed details: "Using Claude? Connect it once ..." (:8432). The export and day text for a connected person carry the full log and plan data that the connector can read itself. Fix: when `CONN.apps.length`, the adjust and Fix screens show a primary button "Ask Claude" that calls `openInClaude` with a short connector request (get_plan, get_sessions, save_training_day, set_schedule, wording as in `reviewPrompt`), and keep copy and paste as the second option. Copy for AI and Copy workout get one line "If Claude is connected, ask it to read my plan with get_plan instead of pasting this".

**E-02 (P2, S) "Up" disagrees with the app.** reviewPrompt: "up when every working set reached the top ... The app picks the next weight by the same rules when no weight is set, so progress up, hold or down gives the weight you would expect." `progression.js` has `big_jump` ("Same weight: the next step is a big one, so N reps on every set first") and an effort hold (`tooHard`, mean RIR under 1). The connector applies none of that. Example: 8 to 10 kg dumbbells, all sets at top of range: the app says add 4 reps first; the prompt says up to 10 kg. Fix: either add the two rules to the connector (`progress: up` returns hold and the reason) or take the claim out of the prompt and say "if the app would hold the weight for a big jump, hold".

**E-03 (P3, S)** `reviewPrompt` hard-codes tool names and fields (`get_sessions` from/to/detail, `get_notes` date). They match index.ts today (checked lines 1108-1150, 1168). A rename breaks the prompt silently; there is a test for the instructions but I did not find one for the prompt strings (not searched exhaustively).

**E-04 (P3, S)** `reviewPrompt` ends by forbidding removal of logged sets ("ask me first"); the connector has `remove_sets`. Consistent in intent. No finding.

## 4. Three rewrites (proposals, nothing edited)

### R1. Plan request for adjust and fix modes (fixes A-01 to A-04, A-06 to A-08)

Structure: data first in tags, request last, no loaded example, split rule only for first plans.

```
You change the training plan of a Yes Coach user (a workout tracker). Reply with one JSON object and nothing else.

<lifter>
{profile line}
Notes about their body: {notes}
</lifter>

<schedule>
{schedule text}. Sessions a week: {N}. Session length: {text}. Where: {text}.
</schedule>

<progress period="last 3 months">
{one line per exercise: first to latest, best, sessions, trend, weight_step and where it comes from}
</progress>

<exercise_list format="id | name | group | equipment">
{only exercises that fit where they train, plus the ones already in the plan}
</exercise_list>

<own_exercises note="not in the list; write them as ex:<id>">...</own_exercises>

<current_plan>
{json}
</current_plan>

<rules>
- Keep the plan as it is. Change only what the request names. A day that stays keeps its name, order and exercises; unchanged exercises keep sets, reps, target, rest and note exactly. [fix mode: and nothing else]
- Do not change the split or the number of days unless the request asks or a finding below needs it.
- Only use ids from <exercise_list> or <own_exercises>, and only equipment they have. Leave out exercises marked "hard on shoulders" when their notes mention a shoulder.
- Weekly hard sets per muscle (1 for a muscle an exercise mainly trains, 0.5 for one it helps): {bands}. At most 10 for one muscle in one session. At least as many pulling sets as pressing sets. Apply this to what you change.
- reps is a range for every weighted exercise ("8 to 12"); "max" and "30 to 45 s" are allowed. rest_s is seconds.
- target: for an exercise that stays, copy it. For a new one: about 90% of their recent best at the planned reps, rounded to its weight_step; "" when there is no history, for bodyweight and for pin machines.
- note: one short cue, no numbers or dates.
- warmup: true only for a mobility drill or easy cardio.
- weekdays: the days they can train, English codes Mon to Sun.
- If something is unclear, choose, and say what you chose in summary. Do not ask questions.
- {language line}
</rules>

<request>
{what they want changed, or the findings (errors first, at most 3)}
</request>

Answer with JSON only, in this shape (replace the angle-bracket parts):
{"summary": "<2 or 3 sentences on what you changed and why>", "weekdays": ["<Mon>"], "days": [{"name": "<existing or new name>", "kind": "<Push|Pull|Legs|Other>", "focus": "<a few words>", "items": [{"ex": "<id>", "sets": 3, "reps": "<8 to 12>", "target": "<kg as text or empty>", "rest_s": 90, "note": null}]}]}
```
About 3.3k characters of rules and shape instead of 3.6k, no contradictions, the request next to the format. The library stays the dominant cost until A-05 is done.

### R2. Reply-handling text for the paste step (fixes C-01, C-03, B-01)

Screen text:
```
1. Copy the request.
2. Open your AI app, start a new chat and paste it. Wait for the full answer.
3. Copy the whole answer, come back here and paste it below.
```
Under the box, on failure, by cause:
- No JSON: "That answer has no plan. If your AI asked a question, answer it, then say: 'Now send the plan as JSON only.'" [Copy this sentence]
- Cut off: "The answer stops in the middle. Tell your AI: 'Continue; send the whole JSON again.'" [Copy]
- Two objects: "There is more than one plan. Paste only the one you want."
Parser: fenced block, else first balanced object that parses and has `days`.

### R3. Review prompt, connector version (fixes E-02, tightens text)

```
Review my Yes Coach! workout "{name}" from {date}. Read my numbers from the Yes Coach connector; do not guess.

<read>
- get_sessions from={date} to={date} detail=true (if I trained twice that day, the one named "{name}")
- get_plan, and for each exercise in it get_exercise_history (limit 5)
- get_notes date={date}
</read>

<judge>
Per exercise, one line: sets and reps against the target, the weight, and how it compares with last time. Warm-up sets do not count. Mark records, missed reps, a weight that has not moved in three sessions, and anything in my notes about pain. Pin is a machine stack number, not kg. For assisted exercises, less assistance is progress.
</judge>

<next_session>
- up: every working set reached the top of the rep range and the last sets were not close to failure. Go up one weight_step (80 kg with a step of 2.3 becomes 82.3). If that step is more than 10% of the load (for example 8 to 10 kg dumbbells), hold the weight and ask for extra reps first.
- hold: a set fell short, or the last sets were close to failure.
- down one step: three sessions short at the same weight, or a note says it hurt.
</next_session>

{propose: "Do not change my plan yet. Tell me the weights you suggest and ask if I want them applied."
 change: "Then change my plan with save_training_day: progress up, hold or down for each exercise, the rest of the list unchanged."}
If I ask for more in my plan or schedule, do it (save_training_day, set_schedule); that counts as my yes. Otherwise leave the other days and the schedule alone.
Answer each unanswered note from that day with answer_note, in one or two sentences.
Do not add or remove logged sets; if one looks like a typo, ask me.

Reply in {language}. One line per exercise, then what you {changed|suggest changing}, then the one thing to focus on next time.
```
This also needs the connector's `up` to follow the same big-jump rule, or the sentence "the weight you would expect" must stay out.

## 5. Keep

- The plan prompt's labelled sections, the stated answer shape, and `cleanPlan` coercion (sets, rest, ids by name or `L4`, numeric targets as strings): it saves many near-miss answers.
- The app checks the AI's plan itself and sends findings back once, keeping the better answer (`buildPlan`, :8128).
- `fixItems` (ranges, order, rest) done in the app rather than asked of the AI.
- Nothing is applied before a preview with "What changes" (:8366), and the old week can be brought back.
- Language handling of summary, day names and notes in the plan prompt; `Reply in Dutch` in the review.
- The clipboard fallback to a selected textarea; the draft kept across reloads; the "ask for what you do not know" step in the import brief.
- `reviewPrompt` as a model: connector tools named, numbers from the tool, worked weight-step example, the person's own requests counted as a yes.

## 6. Not checked

- The real claude.ai artifact runtime: `sample.json` behaviour (fences, errors, billing), `window.claude.use('db'|'user'|'downloads')` with a real account. I stubbed `sample` in the browser and removed `window.YC_WEB` by routing the page.
- How ChatGPT, Gemini or Claude's phone apps handle a 21 kB paste, and whether their answers follow "JSON only". Not tested; no model was called.
- Whether a real model copies the l04/target "60" example (A-02): reasoned from the guidance on examples, not measured.
- Token counts are estimated by characters.
- Translated prompts: only nl was rendered; the other four languages use the same code paths.
- The food prompt (#9) and `connect.html` text were read, not run end to end.
