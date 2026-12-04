// Yes Coach! connector: an MCP server (Streamable HTTP, JSON replies) that lets a user's own AI read their
// training data and change their plan. One file, no dependencies. Deploy it as the Supabase Edge Function "mcp"
// with "Verify JWT" switched off (it checks the sign-in itself, see README).
//
// Sign-in: Supabase's OAuth 2.1 server. The AI client sends the user's access token; every database call carries
// that token, so row-level security (schema.sql) keeps each user inside their own rows. No admin key is used.
// The AI can change training days, the weekly schedule, add exercises and answer notes, and it can add sets to the log and remove them (never edit one,
// never delete a session document). A removed set is flagged the way the app flags one, so it leaves the history and progress.
// It can also log meals, remove food entries, remember the person's own foods and portion sizes, and keep saved meals. Nutrients are never typed by the AI: they are read from the same NEVO and
// USDA tables the app searches (foods-nevo.json, foods-usda.json, portions-nevo.json, fetched from the app's own site).

declare const Deno: any;

type Env = { url: string; anonKey: string; publicUrl: string; siteUrl: string };
type Json = any;

const PROTOCOLS = ['2025-06-18', '2025-03-26', '2024-11-05'];
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const KINDS = ['Push', 'Pull', 'Legs', 'Other'];
const UNITS = ['kg', 'bw', 'stack', 'assist', 'min'];
const SET_KINDS = ['work', 'warmup', 'drop', 'test'];
const PROGRESS = ['auto', 'up', 'hold', 'down'];
const GROUPS = ['Chest', 'Back', 'Shoulders', 'Arms', 'Legs', 'Core', 'Other'];

const INSTRUCTIONS = [
  'Yes Coach! is a workout tracker. These tools read the signed-in person\'s own plan, log and notes, and change their plan.',
  'Sets can be added to the log and removed from it, but not edited: to fix a set, remove it and add the right one. A removed set leaves the history and Progress. Plan changes show up in their app at once, and the app keeps an undo for the schedule.',
  'Exercises are referenced by id. Loads are in kg. A whole workout can be logged at once under the exercise names the person says, without reading the exercise list.',
  'Weights go up in steps, and every exercise comes with its weight_step and where that step comes from: set (the person chose it), log (the smallest jump between weights they have lifted) or usual (the smallest usual jump for the equipment). The app suggests the last working weight plus one step once every set reached its reps, so 80 kg with a step of 2.3 becomes 82.3 kg.',
  'A plan change can say up, hold or down for an exercise, and the weight is worked out from the log, so the person does not have to be asked which weights their gym has.',
  'Food: search_foods finds foods in the Dutch (NEVO) and international (USDA) tables the app uses; save_custom_food saves a product that is in neither, from the numbers on its label or product page; log_meals saves meals as food ids with grams or a portion; get_food_day and remove_food_entry read and remove entries.',
  'The app reads every nutrient from those tables, so the AI supplies foods and amounts, not nutrient numbers. A search lists the portions a food comes in (a slice, a piece) with grams for one; amounts that are guesses are marked estimated.',
  'A search lists the foods the person logged before at the top, marked yours, with the words they use for them and their own portion sizes; save_my_food and save_meal keep a food, a word, a portion size or a usual meal, and log_meals can log a saved meal.',
  'A dish is logged as what it is: a cookie is a cookie (about 20 to 60 g), not its flavour, and a sandwich with a topping is the bread and the topping, searched and logged together as one meal. When a search says "Nothing matched every word", the foods shown match only some of the words and not_matched names the words left out: they are close, not exact, so the top result is worth checking against what was eaten, a left-out word that is a food of its own (honey on yoghurt, milk in a coffee) is logged as its own food, and a different kind of food that only shares a flavour word (plain white chocolate for a white chocolate cookie) is not the same food.',
  'Amounts people say are portions of the food: "half a bag" is the portion bag with count 0.5, "a large cookie" the large cookie, "two handfuls" the handful with count 2, so grams need no arithmetic. Foods that come in very different sizes (a cookie 15 to 75 g, a bag of crisps 40 to 250 g, a chocolate bar 25 to 100 g) carry size_varies with the sizes in words; a size the person did not say stays an estimate, and a size they give once is kept as their own portion for the next search.',
  'People who switched calories off in the app get results without calories, with a note saying so.',
  'Rice, pasta, meat and eggs are listed both raw and cooked with very different numbers; a search result says which (state), and the amount is the weight in that state. Drinks are counted in millilitres. Common foods can be searched by their English names too.',
  'The plan and every saved training day come with a check of the week: hard sets per muscle per week (a working set counts 1 for the muscles it mainly trains and 0.5 for the ones it helps), the useful range for the person, how often each muscle is trained, minutes per day and findings such as a muscle trained once a week, a missing squat or hinge, more pressing than pulling, or a warm-up drill that counts as working sets.',
  'Every tool result ends with a line giving today\'s date and weekday in the person\'s time zone.',
].join(' ');

// ---------------------------------------------------------------- small helpers
// What a tool sends back: compact JSON without the empty fields (null and ""). A model pays for every character, and an absent
// field says the same as an empty one. 0, false and an empty list stay: they are answers.
const lean = (v: Json): Json => {
  if (Array.isArray(v)) return v.map(lean);
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).filter(([, x]) => x != null && x !== '').map(([k, x]) => [k, lean(x)]));
  return v;
};
const text = (v: Json): string => JSON.stringify(lean(v));
const str = (v: Json, max: number, d = ''): string => (v == null ? d : String(v).trim().slice(0, max));
const int = (v: Json, lo: number, hi: number, d: number): number => { const n = Math.round(Number(v)); return Number.isFinite(n) ? Math.min(hi, Math.max(lo, n)) : d; };
const slug = (s: string): string => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60);
const isDate = (v: Json): boolean => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const today = (): string => new Date().toISOString().slice(0, 10);
class ToolError extends Error {}
const fail: (m: string) => never = (m) => { throw new ToolError(m); };
// a database refusal said by class, so the AI can tell the person what to do: sign in again, tell the app owner, or wait
const dbError = (status: number): string => status === 401 ? 'The sign-in has expired or was withdrawn. Sign in to the connector again. (database ' + status + ')'
  : status === 403 ? 'The database does not allow this change. Tell the app owner: its database settings (connector.sql) may need to be run again. (database ' + status + ')'
  : status >= 500 ? 'The database is not answering well right now. Try again in a minute. (database ' + status + ')'
  : 'The database said no (' + status + '). Try again.';

// ---------------------------------------------------------------- the user's documents (one table, row-level security)
const database = (env: Env, token: string, userId: string, f: typeof fetch) => {
  const headers = (extra: Record<string, string> = {}) => ({ apikey: env.anonKey, authorization: 'Bearer ' + token, 'content-type': 'application/json', ...extra });
  const call = async (path: string, init: RequestInit = {}) => {
    const r = await f(env.url + '/rest/v1/' + path, { ...init, headers: headers(init.headers as Record<string, string>) });
    if (!r.ok) fail(dbError(r.status));
    const raw = await r.text();
    return raw ? JSON.parse(raw) : null;
  };
  return {
    // documents whose path starts with prefix, optionally between two path suffixes, newest or oldest first
    list: async (prefix: string, o: { limit?: number; desc?: boolean; gte?: string; lte?: string } = {}): Promise<{ path: string; data: Json }[]> => {
      const q = new URLSearchParams({ select: 'path,data', order: 'path.' + (o.desc ? 'desc' : 'asc') });
      q.append('path', 'like.' + prefix + '*');
      if (o.gte) q.append('path', 'gte.' + prefix + o.gte);
      if (o.lte) q.append('path', 'lte.' + prefix + o.lte);
      if (o.limit) q.set('limit', String(o.limit));
      return call('docs?' + q.toString());
    },
    get: async (path: string): Promise<Json | null> => {
      const rows = await call('docs?' + new URLSearchParams({ select: 'data', path: 'eq.' + path, limit: '1' }).toString());
      return rows.length ? rows[0].data : null;
    },
    // merge a patch into an existing document in one step (the app's yc_update), so a write from the app or a parallel call
    // at the same moment is not lost; returns the document as it is after the merge
    patch: async (path: string, patch: Json): Promise<Json> => call('rpc/yc_update', { method: 'POST', body: JSON.stringify({ p_path: path, p_patch: patch }) }),
    // create a document only if it is not there yet; an existing one is left exactly as it is
    ensure: async (path: string, data: Json): Promise<void> => {
      await call('docs?on_conflict=user_id,path', { method: 'POST', headers: { prefer: 'resolution=ignore-duplicates,return=minimal' }, body: JSON.stringify({ user_id: userId, path, data, updated_at: new Date().toISOString() }) });
    },
    put: async (path: string, data: Json): Promise<void> => {
      await call('docs?on_conflict=user_id,path', { method: 'POST', headers: { prefer: 'resolution=merge-duplicates,return=minimal' }, body: JSON.stringify({ user_id: userId, path, data, updated_at: new Date().toISOString() }) });
    },
  };
};
type Db = ReturnType<typeof database>;

const idOf = (path: string): string => path.slice(path.lastIndexOf('/') + 1);
const loadExercises = async (db: Db): Promise<Record<string, Json>> => Object.fromEntries((await db.list('yc/exercises/')).map((r) => [idOf(r.path), r.data]));
const loadDays = async (db: Db): Promise<Record<string, Json>> => Object.fromEntries((await db.list('yc/templates/')).map((r) => [idOf(r.path), r.data]));
const exName = (ex: Record<string, Json>, id: string): string => (ex[id] && ex[id].name) || id;
// adhoc days are the hidden days behind custom workouts: they name a logged session but are not part of the plan
const byOrder = (days: Record<string, Json>): string[] => Object.keys(days).filter((id) => !days[id].adhoc).sort((a, b) => (days[a].order || 0) - (days[b].order || 0));

// the weekly schedule as the app stores it (root.schedule), as plain words
const readSchedule = (root: Json, days: Record<string, Json>): Json => {
  const sc = root && root.schedule;
  if (!sc || !sc.enabled) return { mode: 'none', note: 'No schedule set. Each day falls on its own weekday if it has one.' };
  const name = (id: string) => (days[id] ? days[id].name + ' (' + id + ')' : '(missing day ' + id + ')');
  if (sc.mode === 'rotation') return { mode: 'rotation', note: sc.per_week && sc.per_week < (sc.days || []).length ? 'The weekdays are the days the person can train. They train ' + sc.per_week + ' times a week, spread over those days, and the day trained longest ago comes next.' : 'On these weekdays the day trained longest ago comes next.', weekdays: sc.days || [], ...(sc.per_week ? { sessions_per_week: sc.per_week } : {}), rotation: (sc.rotation || []).map(name) };
  return { mode: 'fixed', week: Object.fromEntries(WEEKDAYS.map((w) => [w, sc.week && sc.week[w] ? name(sc.week[w]) : 'rest'])) };
};
// Training days a week as the schedule has them (0 without a schedule). While there is a schedule this is the number the person
// sees in About you, so the profile Claude reads says the same.
const scheduleDays = (sc: Json): number => {
  if (!sc || !sc.enabled) return 0;
  if (sc.mode === 'fixed') return WEEKDAYS.filter((w) => sc.week && sc.week[w]).length;
  const per = Math.round(Number(sc.per_week) || 0);
  return per >= 1 && per <= 7 ? per : Math.min(7, (sc.days || []).length);
};
const profileOut = (root: Json): Json => {
  const p = (root && root.profile) || {};
  const n = scheduleDays(root && root.schedule);
  return n ? { ...p, days_per_week: n } : p;
};
const inWeek = (root: Json): Set<string> => {
  const sc = root && root.schedule;
  if (!sc || !sc.enabled) return new Set();
  return new Set(sc.mode === 'rotation' ? sc.rotation || [] : Object.values(sc.week || {}).filter(Boolean) as string[]);
};
const dayOut = (id: string, d: Json, ex: Record<string, Json>, week: Set<string>, w: Weights): Json => ({
  id, name: d.name, kind: d.kind || 'Other', focus: d.focus || '', in_week: week.has(id),
  exercises: (d.items || []).map((it: Json) => ({ exercise_id: it.ex, exercise: exName(ex, it.ex), ...stepOut(w, it.ex), last_load: w.last(it.ex, it.reps), sets: it.sets, reps: it.reps, target_kg: it.target || '', rest_s: it.rest_s, note: it.note || null, superset: it.group || null, ...(it.kind === 'warmup' ? { warmup: true } : {}) })),
});

// ---------------------------------------------------------------- sessions
const isDone = (st: Json): boolean => !!st && st.done !== false && !st.removed;
const isWork = (st: Json): boolean => !!st && st.kind !== 'warmup' && st.kind !== 'test';

// PLANCHECK BEGIN: a copy of plancheck.js made by tools/sync_plancheck.py. Edit plancheck.js, then run python3 build.py.
const PLANCHECK: any = (() => { const module: any = { exports: {} };
// Plan check: is a training plan a good one? Sets per muscle per week, sessions per muscle, the time a day takes, the movements
// covered, and plain findings. Pure: no page, no storage. The app loads it as window.YC_PLANCHECK; the connector carries a copy
// (supabase/functions/mcp/index.ts, between the PLANCHECK markers), kept the same by tools/sync_plancheck.py and tests/plancheck.test.mjs.
// The rules and numbers are in PLAN_MAKER.md.
(function (root) {
  'use strict';

  var MUSCLES = ['chest', 'back', 'front_delts', 'side_delts', 'rear_delts', 'biceps', 'triceps', 'quads', 'hamstrings', 'glutes', 'calves', 'core'];
  var MAJOR = ['chest', 'back', 'quads', 'hamstrings', 'glutes'];
  var SMALL = ['side_delts', 'rear_delts', 'biceps', 'triceps', 'calves'];
  var MUSCLE_NAME = { chest: 'Chest', back: 'Back', front_delts: 'Front delts', side_delts: 'Side delts', rear_delts: 'Rear delts', biceps: 'Biceps', triceps: 'Triceps', quads: 'Quads', hamstrings: 'Hamstrings', glutes: 'Glutes', calves: 'Calves', core: 'Core' };

  // the library's muscle words (free text) to fixed muscles; words not here (grip, lower back, hip flexors, heart and lungs) are not counted
  var TAGS = [
    [/^(upper |lower |inner )?chest$/, { chest: 1 }],
    [/^(lats|mid back|upper back|back|lower traps)$/, { back: 1 }],
    [/^front and side delts$/, { front_delts: 1, side_delts: 0.5 }],
    [/^front delts$/, { front_delts: 1 }],
    [/^side delts$/, { side_delts: 1 }],
    [/^rear delts$/, { rear_delts: 1 }],
    [/^shoulders$/, { front_delts: 0.5, side_delts: 0.5 }],
    [/^(biceps|brachialis|brachioradialis)\b/, { biceps: 1 }],
    [/^triceps\b/, { triceps: 1 }],
    [/^quads$/, { quads: 1 }],
    [/^hamstrings$/, { hamstrings: 1 }],
    [/^(glutes|glute max|glute medius|hip abductors)\b/, { glutes: 1 }],
    [/^(calves|soleus)$/, { calves: 1 }],
    [/^(abs|lower abs|obliques|deep core|core)$/, { core: 1 }],
    [/^legs$/, { quads: 0.5, hamstrings: 0.5, glutes: 0.5 }],
    [/^arms$/, { biceps: 0.5, triceps: 0.5 }],
  ];
  // an exercise of your own, with nothing but its body part
  var GROUP_MUSCLES = {
    chest: { chest: 1, triceps: 0.5, front_delts: 0.5 }, back: { back: 1, biceps: 0.5 }, shoulders: { front_delts: 0.5, side_delts: 0.5 },
    arms: { biceps: 0.5, triceps: 0.5 }, biceps: { biceps: 1 }, triceps: { triceps: 1 }, legs: { quads: 0.5, hamstrings: 0.5, glutes: 0.5 },
    quads: { quads: 1, glutes: 0.5 }, 'hamstrings and glutes': { hamstrings: 1, glutes: 1 }, calves: { calves: 1 }, core: { core: 1 },
  };

  // an exercise of your own, from its name (before its body part)
  var NAME_MUSCLES = [
    [/calf|calves/, { calves: 1 }],
    [/leg curl|hamstring curl|nordic/, { hamstrings: 1 }],
    [/leg extension/, { quads: 1 }],
    [/abduct/, { glutes: 1 }],
    [/lateral raise|side raise|lat raise/, { side_delts: 1 }],
    [/face pull|rear delt|reverse fly|reverse pec/, { rear_delts: 1 }],
    [/tricep|pushdown|push-down|skull|kickback|french press/, { triceps: 1 }],
    [/curl/, { biceps: 1 }],
    [/crunch|plank|sit-?up|leg raise|ab wheel|rollout|dead ?bug|pallof/, { core: 1 }],
    [/fly|flye|pec deck|crossover/, { chest: 1, front_delts: 0.5 }],
    [/shrug/, {}],
  ];
  // "Hip abductors (glute medius, glute minimus), core" is two words, not three
  function splitTags(text) {
    var out = [], depth = 0, cur = '';
    String(text || '').split('').forEach(function (ch) {
      if (ch === '(') depth += 1;
      if (ch === ')') depth = Math.max(0, depth - 1);
      if (ch === ',' && depth === 0) { out.push(cur); cur = ''; } else cur += ch;
    });
    out.push(cur);
    return out.map(function (t) { return t.trim().toLowerCase(); }).filter(function (t) { return t && t !== 'none'; });
  }
  function tagMuscles(tag) {
    for (var i = 0; i < TAGS.length; i += 1) if (TAGS[i][0].test(tag)) return TAGS[i][1];
    return null;
  }
  // per muscle the share of one set it gets: primary 1, secondary half; a muscle is credited once per exercise (its largest share)
  function musclesOf(entry) {
    var out = {};
    var add = function (map, k) { Object.keys(map).forEach(function (m) { out[m] = Math.max(out[m] || 0, map[m] * k); }); };
    splitTags(entry && entry.primary).forEach(function (t) { var m = tagMuscles(t); if (m) add(m, 1); });
    splitTags(entry && entry.secondary).forEach(function (t) { var m = tagMuscles(t); if (m) add(m, 0.5); });
    return out;
  }

  // the movement, from the name (works for your own exercises too)
  var PATTERNS = [
    ['legcurl', /leg curl|hamstring curl|nordic|ball curl|glute[- ]ham/],
    ['vpull', /pull-?ups?\b|chin-?ups?\b|pull-?down|lat pull/],
    ['hpull', /\brows?\b|t-bar/],
    ['vpush', /overhead press|shoulder press|military press|arnold press|push press|pike push|handstand push|landmine press/],
    ['hpush', /bench press|chest press|push-?ups?\b|press-?ups?\b|\bdips?\b|floor press|dumbbell press|incline press|decline press|svend/],
    ['hinge', /deadlift|\brdl\b|good morning|hip thrust|glute bridge|back extension|hyperextension|kettlebell swing|pull-through|hip hinge/],
    ['knee', /squat|leg press|lunge|step-?ups?\b|hack|pistol|belt squat/],
  ];
  var COMPOUND = { knee: 1, hinge: 1, hpush: 1, vpush: 1, hpull: 1, vpull: 1 };
  var CARDIO = /\b(run|running|walk|walking|jog|bike|cycling|cycle|rower|rowing machine|elliptical|cardio|treadmill|jump rope|stairs|swim|hike|hiking|rucking)\b/;
  var WARMUP_NAME = /warm-?up|mobility|stretch|rotation|cat-cow|foam roll|activation|dislocat/;
  function patternOf(name) {
    var n = String(name || '').toLowerCase();
    if (/upright row|reverse nordic/.test(n)) return '';
    for (var i = 0; i < PATTERNS.length; i += 1) if (PATTERNS[i][1].test(n)) return PATTERNS[i][0];
    return '';
  }

  // everything the check needs about one exercise. ex: { name, group, category, unit, primary, secondary, shoulder, library }
  // the muscles of a compound lift of your own, from its movement
  var PATTERN_MUSCLES = {
    knee: { quads: 1, glutes: 0.5 }, hinge: { hamstrings: 1, glutes: 1 }, hpush: { chest: 1, triceps: 0.5, front_delts: 0.5 },
    vpush: { front_delts: 1, side_delts: 0.5, triceps: 0.5 }, hpull: { back: 1, biceps: 0.5, rear_delts: 0.5 }, vpull: { back: 1, biceps: 0.5 },
  };
  function describe(ex) {
    if (!ex) return { name: '', pattern: '', role: 'isolation', muscles: {}, estimated: false, unknown: true, shoulder: '', unit: 'kg', warmupName: false };
    var name = String(ex.name || '');
    var low = name.toLowerCase();
    var pattern = patternOf(name);
    var muscles, estimated = false;
    if (ex.primary) muscles = musclesOf(ex); // a library exercise: its own muscles, also when none of them is counted (shrugs, grip)
    else {
      estimated = true;
      var byName = null;
      for (var i = 0; i < NAME_MUSCLES.length && !byName; i += 1) if (NAME_MUSCLES[i][0].test(low)) byName = NAME_MUSCLES[i][1];
      muscles = byName || PATTERN_MUSCLES[pattern] || GROUP_MUSCLES[String(ex.group || '').toLowerCase()] || {};
    }
    // squats, leg presses and lunges barely train the hamstrings (they stay about the same length): no credit for them
    if (pattern === 'knee' && muscles.hamstrings && muscles.hamstrings < 1) { muscles = Object.assign({}, muscles); delete muscles.hamstrings; }
    var cardio = ex.category === 'cardio' || ex.unit === 'min' || (CARDIO.test(low) && !pattern);
    var role = cardio ? 'cardio' : COMPOUND[pattern] ? 'compound' : (muscles.core && Object.keys(muscles).length === 1) ? 'core' : 'isolation';
    return { name: name, pattern: pattern, role: role, muscles: cardio ? {} : muscles, estimated: estimated && !cardio && Object.keys(muscles).length > 0,
      unknown: false, shoulder: ex.shoulder || '', unit: ex.unit || 'kg', warmupName: WARMUP_NAME.test(low) };
  }

  // reps text: a range, a fixed number, max, or a time; per arm or leg doubles the work
  function repsInfo(text) {
    var t = String(text == null ? '' : text).toLowerCase();
    var timed = /\d\s*(s|sec|secs|seconds|min|mins|minutes)\b/.test(t);
    return { range: /\d+(\.\d+)?\s*(-|–|—|to)\s*\d+/.test(t), max: /max|amrap/.test(t), timed: timed, perSide: /per (arm|leg|side)|each (arm|leg|side)|per kant|per been|per arm/.test(t),
      minutes: (t.match(/(\d+(\.\d+)?)\s*(min|mins|minutes)\b/) || [])[1] ? Number(t.match(/(\d+(\.\d+)?)\s*(min|mins|minutes)\b/)[1]) : null };
  }

  var BANDS = { 'new': { major: [6, 10], small: [3, 8] }, some: { major: [10, 16], small: [6, 10] }, years: { major: [12, 20], small: [8, 14] } };
  function bandsFor(experience, goal) {
    var b = BANDS[experience] || BANDS.some;
    var low = goal === 'lose' ? 2 : 0; // losing weight: the low end is lower, the top stays
    return { major: [Math.max(2, b.major[0] - low), b.major[1]], small: [Math.max(2, b.small[0] - low), b.small[1]] };
  }
  var LENGTH_MIN = { short: 45, medium: 60, long: 90 };
  var MUST = [['knee', 'squat or leg press'], ['hinge', 'hinge (deadlift, hip thrust or back extension)'], ['push', 'press for chest or shoulders'], ['pull', 'row, pull-up or pulldown']];
  var NOTE_NUMBERS = /hold\b.{0,40}?\buntil|\d+(\.\d+)?\s*(kg|lbs?|pin)\b|\b\d{1,2}\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}\b|\d{4}-\d{2}-\d{2}|@\s*\d|\d+\s*[x×]\s*\d+\s*(@|at)\s*\d/i;

  var r1 = function (x) { return Math.round(x * 10) / 10; };
  var fill = function (tpl, args) { return tpl.replace(/\{(\d)\}/g, function (_, i) { return args[Number(i)]; }); };
  var T = {
    unknown: '{0} is not an exercise in the list.',
    over_time: '{0} takes about {1} minutes, more than the {2} you have.',
    missing: 'No {0} in the week.',
    shoulder_skip: '{0} is hard on the shoulders.',
    freq: 'Trained less than twice a week: {0}. Twice works better.',
    attendance: 'You train about {0} times a week and the plan is set for {1}, so each day comes round less often than planned. Fewer, fuller days fit better.',
    vol_low: '{0}: {1} hard sets a week, the range for you is {2} to {3}.',
    vol_low_time: '{0}: {1} hard sets a week, below {2} to {3}, but your sessions are full.',
    vol_high: '{0}: {1} hard sets a week, above {2}. More sets add less from here.',
    session_muscle: '{0}: {1} hard sets for {2} in one session, more than 10.',
    pull_push: 'More pressing ({0} sets) than pulling ({1} sets) a week.',
    order: '{0}: {1} comes before a heavier lift.',
    consecutive: '{0} and {1} come one after the other and both load {2}.',
    fixed_reps: 'A fixed number of reps: {0}. A range such as 8 to 12 lets the weight go up in smaller steps.',
    note_numbers: 'Notes with numbers or dates that go out of date: {0}.',
    warmup_unmarked: '{0} looks like a warm-up but counts as working sets.',
    estimated: 'Counted from the name or body part: {0}.',
    extras: 'Not in the week, if there is room: {0}.',
  };
  var EXTRA_WORD = { vpush: 'an overhead press', legcurl: 'a leg curl', vpull: 'a pull-up or pulldown', hpull: 'a row' };

  /* plan: { days: [{ name, items: [{ ex, sets, reps, rest_s, kind, group, note }] }], perWeek }
     ctx:  { lookup(exId) -> exercise fields (see describe), experience: 'new' | 'some' | 'years', goal, length: 'short' | 'medium' | 'long' or minutes,
             shoulder: true when the person has a shoulder limit, legacy: true for a plan saved before rep ranges were the rule,
             tracked(exId) -> true for an exercise they log with a weight and build up (never called a warm-up),
             actualPerWeek: sessions a week they log (left out when there is too little to tell) }
     plan.days[i].perWeek: how often that day comes round in a week, when not every day comes round equally (a rotation with repeats);
     plan.order: the order the days come in, as indexes into plan.days, for the check on two heavy days in a row
     out:  { weekly: { muscle: { sets, sessions } }, minutes: [per day], findings: [{ level, code, args, text }], bands, perWeek } */
  function check(plan, ctx) {
    ctx = ctx || {};
    var kept = [];
    var days = (plan && plan.days || []).filter(function (d, i) { var ok = d && (d.items || []).length; if (ok) kept.push(i); return ok; });
    var perWeek = Math.max(1, Number(plan && plan.perWeek) || days.length || 1);
    var f = days.length ? perWeek / days.length : 0; // how often each day comes round in a week, unless the day says (d.perWeek: a rotation with repeats)
    var bands = bandsFor(ctx.experience, ctx.goal);
    var minutesAllowed = typeof ctx.length === 'number' ? ctx.length : LENGTH_MIN[ctx.length] || 60;
    var findings = [];
    var add = function (level, code, args) { findings.push({ level: level, code: code, args: args, text: fill(T[code], args) }); };
    var weekly = {};
    MUSCLES.forEach(function (m) { weekly[m] = { sets: 0, sessions: 0 }; });
    var seen = {}, estimated = [], fixed = [], noted = [], pushSets = 0, pullSets = 0, minutes = [], daySets = [];
    var lookup = function (id) { return describe(ctx.lookup ? ctx.lookup(id) : null); };

    days.forEach(function (d) {
      var perMuscle = {}, mainSets = {}, compoundSets = {}, total = 0, firstCompound = {}, sawCompound = false, orderFlag = null;
      var fd = d.perWeek != null && isFinite(Number(d.perWeek)) ? Number(d.perWeek) : f;
      var sec = 5 * 60; // getting started
      var items = d.items;
      for (var i = 0; i < items.length; i += 1) {
        var it = items[i] || {};
        var x = lookup(it.ex);
        var sets = Math.max(0, Number(it.sets) || 0);
        var rp = repsInfo(it.reps);
        var rest = it.rest_s == null ? 90 : Number(it.rest_s) || 0;
        var nextSame = it.group && items[i + 1] && items[i + 1].group === it.group;
        var warm = it.kind === 'warmup';
        if (x.unknown && !warm) add('error', 'unknown', [it.ex]);
        // time: the work, the rest (once per round in a superset), ramp-up sets for the first heavy lift of a muscle, a minute to change over
        if (warm || x.role === 'cardio') sec += (rp.minutes ? rp.minutes * 60 : 60) * Math.max(1, sets);
        else {
          sec += sets * (rp.perSide ? 80 : 40) + (nextSame ? 0 : sets * rest) + 60;
          if (x.role === 'compound' && x.unit === 'kg') {
            var main = Object.keys(x.muscles).filter(function (m) { return x.muscles[m] >= 1; })[0] || x.pattern;
            sec += firstCompound[main] ? 90 : 180;
            firstCompound[main] = true;
          }
        }
        if (warm) continue;
        var strengthAfter = items.slice(i + 1).some(function (o) { return o && o.kind !== 'warmup' && lookup(o.ex).role !== 'cardio'; });
        // a drill they log with a weight and build up (shoulder rehab) is theirs to track: not called a warm-up, not counted as muscle work
        if (x.warmupName && ctx.tracked && ctx.tracked(it.ex)) continue;
        if (x.warmupName || (x.role === 'cardio' && i === 0 && strengthAfter)) { add('warn', 'warmup_unmarked', [x.name || it.ex]); continue; } // a drill is not a working set: flagged, not counted
        if (x.role === 'cardio') continue;
        if (x.estimated && estimated.indexOf(x.name) < 0) estimated.push(x.name);
        if (x.shoulder === 'skip' && ctx.shoulder) add('error', 'shoulder_skip', [x.name]);
        if (it.note && NOTE_NUMBERS.test(String(it.note)) && noted.indexOf(x.name) < 0) noted.push(x.name);
        if (!rp.range && !rp.max && !rp.timed && x.unit !== 'bw' && x.unit !== 'min' && x.role !== 'core' && fixed.indexOf(x.name) < 0) fixed.push(x.name);
        if (x.role === 'compound') { if (orderFlag && !sawCompound) orderFlag.after = true; sawCompound = true; }
        else if (x.role === 'isolation' && !sawCompound && !orderFlag) orderFlag = { name: x.name, after: false };
        if (x.pattern) seen[x.pattern] = true;
        if (x.pattern === 'hpush' || x.pattern === 'vpush') pushSets += sets * fd;
        if (x.pattern === 'hpull' || x.pattern === 'vpull' || (x.muscles.rear_delts || 0) >= 1) pullSets += sets * fd; // rear-delt work (face pulls) counts as pulling
        Object.keys(x.muscles).forEach(function (m) {
          perMuscle[m] = (perMuscle[m] || 0) + sets * x.muscles[m];
          if (x.muscles[m] >= 1) mainSets[m] = (mainSets[m] || 0) + sets;
          if (x.role === 'compound' && x.muscles[m] >= 1) compoundSets[m] = (compoundSets[m] || 0) + sets;
        });
        total += sets;
      }
      if (orderFlag && orderFlag.after) add('warn', 'order', [d.name, orderFlag.name]);
      Object.keys(perMuscle).forEach(function (m) {
        weekly[m].sets += perMuscle[m] * fd;
        if (perMuscle[m] >= 2) weekly[m].sessions += fd;
      });
      Object.keys(mainSets).forEach(function (m) { if (mainSets[m] > 10 && MUSCLE_NAME[m] && m !== 'glutes') add('warn', 'session_muscle', [d.name, mainSets[m], MUSCLE_NAME[m].toLowerCase()]); });
      minutes.push(Math.round(sec / 60));
      daySets.push(compoundSets);
      if (sec / 60 > minutesAllowed * 1.2) add('error', 'over_time', [d.name, Math.round(sec / 60), minutesAllowed]);
    });

    // the week must have these; the rest is filled in when there is room
    MUST.forEach(function (m) {
      var has = m[0] === 'push' ? seen.hpush || seen.vpush : m[0] === 'pull' ? seen.hpull || seen.vpull : seen[m[0]];
      if (days.length && !has) add('error', 'missing', [m[1]]);
    });
    var full = minutes.length && minutes.every(function (x) { return x >= minutesAllowed * 0.8; });
    var once = [];
    MAJOR.forEach(function (m) { if (perWeek >= 3 && days.length >= 2 && weekly[m].sets > 0 && weekly[m].sessions < 1.5) once.push(MUSCLE_NAME[m]); });
    if (once.length) add('warn', 'freq', [once.join(', ')]);
    MAJOR.concat(SMALL).forEach(function (m) {
      var b = MAJOR.indexOf(m) >= 0 ? bands.major : bands.small;
      var s = r1(weekly[m].sets);
      if (s < b[0]) add(full ? 'info' : 'warn', full ? 'vol_low_time' : 'vol_low', [MUSCLE_NAME[m], s, b[0], b[1]]);
      else if (s > b[1] * 1.25 && m !== 'glutes') add('info', 'vol_high', [MUSCLE_NAME[m], s, b[1]]); // more keeps helping a little; recovery, not growth, is the limit // glutes get counted in full from every squat and hinge
    });
    if (pushSets > pullSets * 1.1 + 1) add('warn', 'pull_push', [r1(pushSets), r1(pullSets)]);
    // what they log against what the plan is set for (ctx.actualPerWeek: sessions a week over the last weeks)
    var actual = Number(ctx.actualPerWeek);
    if (ctx.actualPerWeek != null && isFinite(actual) && actual < perWeek * 0.7) add('warn', 'attendance', [r1(actual), perWeek]);
    // the same muscles heavy on two days that follow each other in the order of the days (plan.order: a rotation with repeats, as day indexes)
    var given = Array.isArray(plan && plan.order) ? plan.order.map(function (i) { return kept.indexOf(i); }).filter(function (i) { return i >= 0; }) : [];
    var ord = given.length >= 2 ? given : days.map(function (_, i) { return i; });
    var pairsSeen = {};
    if (days.length >= 2 && perWeek >= 4) for (var k = 0; k < ord.length; k += 1) {
      if (k === ord.length - 1 && ord.length === 2) break;
      var ia = ord[k], ib = ord[(k + 1) % ord.length];
      if (ia === ib || pairsSeen[ia + '>' + ib]) continue;
      pairsSeen[ia + '>' + ib] = true;
      var a = daySets[ia], b2 = daySets[ib];
      var both = MAJOR.filter(function (m) { return (a[m] || 0) >= 3 && (b2[m] || 0) >= 3; });
      if (both.length) add('warn', 'consecutive', [days[ia].name, days[ib].name, both.map(function (m) { return MUSCLE_NAME[m].toLowerCase(); }).join(', ')]);
    }
    var extras = ['vpush', 'legcurl', 'vpull', 'hpull'].filter(function (p) { return !seen[p] && !(ctx.shoulder && p === 'vpush'); }).map(function (p) { return EXTRA_WORD[p]; });
    if (extras.length && !full) add('info', 'extras', [extras.join(', ')]);
    var few = function (list) { return list.slice(0, 3).join(', ') + (list.length > 3 ? ' and ' + (list.length - 3) + ' more' : ''); };
    if (fixed.length) add(ctx.legacy ? 'info' : 'warn', 'fixed_reps', [few(fixed)]);
    if (noted.length) add('warn', 'note_numbers', [noted.join(', ')]); // every name: a fix request may change only what it names
    if (estimated.length) add('info', 'estimated', [few(estimated)]);

    var rank = { error: 0, warn: 1, info: 2 };
    findings.sort(function (x, y) { return rank[x.level] - rank[y.level]; });
    var out = {};
    MUSCLES.forEach(function (m) { out[m] = { sets: r1(weekly[m].sets), sessions: r1(weekly[m].sessions) }; });
    return { weekly: out, minutes: minutes, findings: findings, bands: bands, perWeek: perWeek, minutesAllowed: minutesAllowed };
  }

  var api = { check: check, describe: describe, musclesOf: musclesOf, patternOf: patternOf, splitTags: splitTags, bandsFor: bandsFor, repsInfo: repsInfo, MUSCLES: MUSCLES, MAJOR: MAJOR, SMALL: SMALL, MUSCLE_NAME: MUSCLE_NAME, TEXT: T };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.YC_PLANCHECK = api;
})(typeof window !== 'undefined' ? window : this);
return module.exports; })();
// PLANCHECK END

// ---------------------------------------------------------------- plan check, with the app's exercise library (exercise-library.json on the site)
type Library = { byId: Map<string, Json>; byName: Map<string, Json> };
const libKey = (s: Json): string => fold(s).replace(/[^a-z0-9]+/g, ' ').trim();
const loadLibrary = async (env: Env, f: typeof fetch): Promise<Library> => {
  const r = await f(env.siteUrl.replace(/\/?$/, '/') + 'exercise-library.json').catch(() => null);
  const d = r && r.ok ? await r.json().catch(() => null) : null;
  const list: Json[] = (d && Array.isArray(d.exercises)) ? d.exercises : [];
  return { byId: new Map(list.map((l) => [l.id, l])), byName: new Map(list.map((l) => [libKey(l.name), l])) };
};
// a person's exercise in the library: by its library id, else by name ("Bench Press (Barbell)" is Barbell bench press)
const libFor = (lib: Library, e: Json): Json | null => {
  if (e && e.library_id && lib.byId.has(e.library_id)) return lib.byId.get(e.library_id);
  const n = String((e && e.name) || '');
  const m = n.match(/^(.*?)\s*\(([^)]*)\)\s*$/);
  for (const t of m ? [n, m[2] + ' ' + m[1], m[1]] : [n]) { const hit = lib.byName.get(libKey(t)); if (hit) return hit; }
  return null;
};
// the days in the week and how often they come round, checked: sets and sessions per muscle, minutes, findings
const planCheckOut = (root: Json, days: Record<string, Json>, ex: Record<string, Json>, lib: Library): Json | null => {
  const sc = root && root.schedule;
  let ids: string[] = [];
  let perWeek = 0;
  let slots: string[] = []; // the rotation with its repeats, or the fixed week: how often each day comes round
  if (sc && sc.enabled && sc.mode === 'rotation') { slots = ((sc.rotation || []) as string[]).filter((id) => days[id]); ids = [...new Set(slots)]; perWeek = Math.min(7, Number(sc.per_week) || (sc.days || []).length || ids.length); }
  else if (sc && sc.enabled) { slots = WEEKDAYS.map((w) => sc.week && sc.week[w]).filter((id) => id && days[id]) as string[]; ids = [...new Set(slots)]; perWeek = slots.length; }
  if (!ids.length) return null;
  const p = (root && root.profile) || {};
  const order = slots.map((id) => ids.indexOf(id));
  const r = PLANCHECK.check({ perWeek, order, days: ids.map((id, i) => ({ name: days[id].name, items: days[id].items || [], perWeek: (order.filter((x) => x === i).length * perWeek) / order.length })) }, {
    lookup: (id: string) => { const e = ex[id]; if (!e) return null; const l = libFor(lib, e); return { name: e.name, group: e.group, unit: e.unit, category: e.category, ...(l ? { primary: l.primary, secondary: l.secondary, shoulder: l.shoulder } : {}) }; },
    experience: p.experience, goal: p.goal, length: p.session_length, legacy: true,
  });
  const sets: Record<string, number> = {}, sessions: Record<string, number> = {};
  for (const [m, v] of Object.entries(r.weekly as Record<string, Json>)) if (v.sets > 0) { sets[m] = v.sets; sessions[m] = v.sessions; }
  return { sessions_a_week: perWeek, hard_sets_per_week: sets, sessions_per_week_per_muscle: sessions, useful_hard_sets_per_week: { chest_back_quads_hamstrings_glutes: r.bands.major.join(' to '), arms_delts_calves: r.bands.small.join(' to ') },
    minutes_per_day: Object.fromEntries(ids.map((id, i) => [days[id].name, r.minutes[i]])), minutes_they_have: r.minutesAllowed, findings: r.findings
      // two lines that only name what was counted loosely ("and 14 more") give nothing to act on
      .filter((x: Json) => !(x.level === 'info' && (x.code === 'fixed_reps' || x.code === 'estimated')))
      .map((x: Json) => x.level + ': ' + x.text + (x.code === 'warmup_unmarked' ? ' Fix: save the day with warmup true on that exercise.' : '')) };
};

// ---------------------------------------------------------------- weight steps
// The app's own rule (progression.js: defaultInc, learnInc, resolveInc), copied because an Edge Function cannot import from the page.
// tests/parity.test.mjs keeps the equipment lists below the same as the app's exercise library.
const LIB_DUMBBELL = new Set('l02 l03 l16 l20 l22 l24 l26 l27 l30 l31 l32 l39 l40 l46 l47 l48 l49 l50 l069 l070 l071 l087 l090 l091 l095 l096 l100 l101 l102 l127 l130 l131 l133 l139 l141 l143 l144 l150 l151 l152 l153 l158 l159 l163 l173 l176 l178 l179 l180 l194 l195 l196 l198 l199 l211 l212 l215 l221 l238 l240 l259 l275 l276 l277 l278 l279 l280 l281 l282 l283'.split(' '));
const LIB_CABLE = new Set('l06 l07 l10 l14 l18 l23 l25 l28 l29 l34 l36 l37 l38 l54 l60 l61 l072 l073 l074 l104 l105 l106 l107 l134 l135 l136 l140 l154 l155 l160 l161 l170 l171 l172 l174 l224 l231 l232 l256'.split(' '));
const LIB_BARBELL = new Set('l04 l27 l29 l33 l40 l42 l50 l53 l067 l068 l088 l092 l093 l094 l096 l098 l099 l120 l121 l124 l125 l128 l129 l131 l148 l149 l153 l157 l162 l164 l175 l177 l179 l180 l181 l185 l186 l187 l188 l193 l195 l197 l211 l213 l214 l216 l217 l221 l257 l271 l272 l273 l274 l276 l277'.split(' '));
const SESSIONS_BUDGET = 40000; // characters of one get_sessions answer with detail
const STEP_SESSIONS = 60; // how far back the log is read for the step and the last weight
const round2 = (x: number): number => Math.round(x * 100) / 100;
const usualStep = (e: Json, minPlate: number): number => {
  const unit = e.unit || 'kg';
  if (unit === 'stack') return 1;
  if (unit === 'assist') return 5;
  if (unit === 'kg' && e.load_basis === 'per_side') return minPlate;
  const id = e.library_id || '', name = String(e.name || '');
  if (LIB_DUMBBELL.has(id) || (!id && /dumbbell|kettlebell/i.test(name))) return 2;
  if (LIB_CABLE.has(id) || (!id && /cable/i.test(name))) return 2.5;
  if (LIB_BARBELL.has(id) || (!id && /barbell|ez-bar|trap bar|safety squat/i.test(name))) return round2(minPlate * 2);
  return 2.5;
};
// the smallest gap between two neighbouring weights that were each used for two sets or more; a gap over twice the usual jump is a jump over weights
const learnStep = (loads: number[], usual: number): number | null => {
  const count: Record<string, number> = {};
  loads.forEach((x) => { const v = Number(x); if (x != null && isFinite(v) && v >= 0) count[round2(v)] = (count[round2(v)] || 0) + 1; });
  const seen = Object.keys(count).filter((k) => count[k] >= 2).map(Number).sort((a, b) => a - b);
  let best: number | null = null;
  for (let i = 1; i < seen.length; i += 1) { const g = round2(seen[i] - seen[i - 1]); if (g >= 0.25 && (best == null || g < best)) best = g; }
  return best == null || best > 2 * usual ? null : best;
};
type Weights = { step: (id: string) => { inc: number; from: string } | null; last: (id: string, reps?: Json) => number | null };
// the reps a plan line asks for, as one number (the low end of a range); null for max, time and the like
const planReps = (t: Json): number | null => {
  const x = String(t == null ? '' : t).toLowerCase();
  const m = x.match(/\d+(\.\d+)?/);
  return m && !/max|amrap|\d\s*(s|sec|secs|seconds|min|mins|minutes)\b/.test(x) ? Number(m[0]) : null;
};
// what the log says about every exercise: its step, and its last working weight (see last below)
const weightsOf = (root: Json | null, ex: Record<string, Json>, sessions: { path: string; data: Json }[]): Weights => {
  const plates = root && root.settings && Array.isArray(root.settings.plates) ? root.settings.plates.map(Number).filter((x: number) => x > 0) : [];
  const minPlate = plates.length ? Math.min(...plates) : 1.25;
  const loads: Record<string, number[]> = {}, lastSets: Record<string, { load: number; reps: number | null }[]> = {};
  sessions.slice().sort((a, b) => (String(a.data.date) < String(b.data.date) ? 1 : -1)).forEach((r) => {
    const by: Record<string, { load: number; reps: number | null }[]> = {};
    Object.values(r.data.sets || {}).forEach((st: Json) => { if (isDone(st) && (st.kind == null || st.kind === 'work') && st.ex && typeof st.load === 'number') (by[st.ex] = by[st.ex] || []).push({ load: st.load, reps: typeof st.reps === 'number' ? st.reps : null }); });
    Object.entries(by).forEach(([id, ss]) => {
      (loads[id] = loads[id] || []).push(...ss.map((x) => x.load));
      if (lastSets[id] === undefined) lastSets[id] = ss;
    });
  });
  return {
    step: (id) => {
      const e = ex[id];
      const unit = e ? e.unit || 'kg' : '';
      if (!e || (unit !== 'kg' && unit !== 'stack' && unit !== 'assist')) return null;
      if (Number(e.inc) > 0) return { inc: Number(e.inc), from: 'set' };
      const usual = usualStep(e, minPlate);
      const learned = learnStep(loads[id] || [], usual);
      return learned != null ? { inc: learned, from: 'log' } : { inc: usual, from: 'usual' };
    },
    // The weight of the last session's working sets: the heaviest one at which the sets reached the reps the plan asks for (the lightest
    // help on an assisted machine); with no reps to measure by, or none that reached them, the median working weight. A ramp (45, 47.3, 52,
    // then 5 reps at 59) gives 52, not the top set.
    last: (id, reps) => {
      const ss = lastSets[id];
      if (!ss || !ss.length) return null;
      const assist = !!ex[id] && ex[id].unit === 'assist';
      const want = planReps(reps);
      const hit = want == null ? [] : ss.filter((x) => x.reps != null && x.reps >= want).map((x) => x.load);
      if (hit.length) return assist ? Math.min(...hit) : Math.max(...hit);
      const all = ss.map((x) => x.load).sort((a, b) => a - b);
      return all[assist ? all.length >> 1 : (all.length - 1) >> 1];
    },
  };
};
const stepOut = (w: Weights, id: string): Json => { const s = w.step(id); return { weight_step: s ? s.inc : null, weight_step_from: s ? s.from : null }; };
const loadWeights = async (db: Db, root: Json | null, ex: Record<string, Json>): Promise<Weights> => weightsOf(root, ex, await db.list('yc/sessions/', { desc: true, limit: STEP_SESSIONS }));
// a run set also carries distance (km), climb (m) and where it happened; the pace follows from time and distance
const runOut = (st: Json): Json => {
  if (st.km == null && st.elev == null && !st.where) return {};
  const pace = st.km > 0 && st.minutes > 0 ? Math.round((st.minutes / st.km) * 60) : null;
  return { distance_km: st.km ?? null, altitude_gain_m: st.elev ?? null, where: st.where === 'treadmill' ? 'treadmill' : st.where ? 'outdoors' : null, pace_min_per_km: pace == null ? null : Math.floor(pace / 60) + ':' + String(pace % 60).padStart(2, '0'), speed_kmh: st.km > 0 && st.minutes > 0 ? Math.round((st.km / (st.minutes / 60)) * 10) / 10 : null };
};
// One set in a few characters: "8@60" (reps at load), "8" (bodyweight), "12min 2.1km"; the type in front when it is not a working set,
// then reps in reserve and the note.
const setLine = (st: Json): string => {
  const run = runOut(st);
  const core = st.reps == null && st.minutes != null
    ? st.minutes + 'min' + (st.km != null ? ' ' + st.km + 'km' : '') + (st.elev != null ? ' +' + st.elev + 'm' : '') + (run.where === 'treadmill' ? ' treadmill' : '')
    : (st.reps ?? '?') + (st.load != null ? '@' + st.load : '');
  return (st.kind && st.kind !== 'work' ? st.kind + ' ' : '') + core + (st.rir != null ? ' rir' + st.rir : '') + (st.note ? ' "' + st.note + '"' : '');
};
const sessionOut = (path: string, s: Json, ex: Record<string, Json>, days: Record<string, Json>, detail = false): Json => {
  const by: Record<string, Json[]> = {};
  Object.entries(s.sets || {}).filter(([, st]) => isDone(st as Json) && !(st as Json).removed).sort((a: Json, b: Json) => (a[1].order || 0) - (b[1].order || 0)).forEach(([key, st]: [string, Json]) => { (by[st.ex] = by[st.ex] || []).push({ ...st, _key: key }); });
  return {
    session_id: idOf(path), date: s.date, label: s.label || '', day: s.template && days[s.template] ? days[s.template].name : null, finished: !!s.finished_at, note: s.note || null,
    exercises: Object.entries(by).map(([id, sets]) => ({
      exercise_id: id, exercise: exName(ex, id), unit: ex[id] && ex[id].unit && ex[id].unit !== 'kg' ? ex[id].unit : null, // once per exercise: the set lines carry none
      sets: detail ? sets.map((st: Json) => ({ set_id: st._key, n: st.n, type: st.kind || 'work', reps: st.reps ?? null, load: st.load ?? null, minutes: st.minutes ?? null, ...runOut(st), rir: st.rir ?? null, note: st.note || null })) : sets.map(setLine).join(', '),
    })),
  };
};
// the best working set of one session for one exercise (Epley estimate for loaded lifts)
const bestSet = (sets: Json[], unit: string): Json | null => {
  const work = sets.filter((st) => isDone(st) && isWork(st) && st.reps != null);
  if (!work.length) return null;
  const score = (st: Json) => (unit === 'bw' ? st.reps : unit === 'assist' ? -(st.load || 0) : (st.load || 0) * (1 + st.reps / 30));
  const b = work.reduce((a, c) => (score(c) > score(a) ? c : a));
  return { load: b.load ?? null, reps: b.reps, estimated_1rm: unit === 'kg' || unit === 'stack' ? Math.round((b.load || 0) * (1 + b.reps / 30) * 10) / 10 : null };
};

// ---------------------------------------------------------------- food: the same tables the app searches
type Food = { src: 'nevo' | 'usda' | 'own'; ref: string; name: string; alt: string; type: string; tf: string; wsyn: string[]; kcal: number; p: number; c: number; f: number; unit: 'g' | 'ml'; w: string[]; w2: string[] };
type FoodDb = { items: Food[]; byKey: Map<string, Food>; portie: Record<string, Json[]> };
const fold = (t: Json): string => String(t).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const singular = (w: string): string => (w.length > 4 && /(oes|ches|shes|sses|xes)$/.test(w) ? w.slice(0, -2) : w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w);
const wordsOf = (t: Json): string[] => fold(t).split(/[^a-z0-9]+/).filter(Boolean).map(singular);
const foodKey = (src: string, ref: Json): string => src + ':' + ref;
const realDate = (v: Json): boolean => isDate(v) && !Number.isNaN(Date.parse(v + 'T00:00:00Z')) && new Date(v + 'T00:00:00Z').toISOString().slice(0, 10) === v;
// today in the person's own time zone, which the app saves in root.settings.tz when it is opened. Until then it is not known,
// and a guess would put a meal on the wrong day for anyone outside it: the caller asks for the date instead.
const localToday = (root: Json): string | null => {
  const tz = root && root.settings && typeof root.settings.tz === 'string' ? root.settings.tz : '';
  if (!tz) return null;
  try {
    const parts = new Intl.DateTimeFormat('en-GB', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date());
    const get = (t: string) => (parts.find((x) => x.type === t) || { value: '' }).value;
    const d = get('year') + '-' + get('month') + '-' + get('day');
    return realDate(d) ? d : null;
  } catch (e) { return null; } // not a time zone this runtime knows
};
const NO_TZ = 'The person\'s time zone is not saved yet (it is saved when they open Yes Coach! on their phone). Give the date as YYYY-MM-DD.';
// one line for the end of every tool result: the date, so a chat that does not know it (or an old chat) does not guess
const todayLine = (tz: string): string => {
  const date = localToday({ settings: { tz } });
  if (date) {
    try { return 'Today is ' + new Intl.DateTimeFormat('en-GB', { timeZone: tz, weekday: 'long' }).format(new Date()) + ' ' + date + ' (' + tz + ').'; } catch (e) { /* below */ }
  }
  const utc = today();
  return 'Today is ' + new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', weekday: 'long' }).format(new Date()) + ' ' + utc + ' (UTC; the person\'s time zone is not saved yet).';
};
const badDate = (v: Json): boolean => v != null && v !== '' && !realDate(v);
const DATE_ERR = 'date must be a real day, like 2026-11-06.';
// The person's own today, the one day everything agrees on (the UTC date only before their time zone is known).
const todayOf = (root: Json): string => localToday(root) || today();
// the last day a date may name: the person's own today; before the time zone is known, UTC's tomorrow (their zone could be ahead)
const lastDay = (root: Json): string => localToday(root) || new Date(Date.now() + 864e5).toISOString().slice(0, 10);
// food days are read and written for a reasonable range: not in the future, not more than two years back
const foodDate = (date: string, root: Json): void => {
  if (date > lastDay(root)) fail('date can not be in the future (today is ' + todayOf(root) + ').');
  if (date < new Date(Date.now() - 731 * 864e5).toISOString().slice(0, 10)) fail('date is more than two years back. Check it.');
};
const n0 = (v: Json): number => (typeof v === 'number' && Number.isFinite(v) ? v : 0);
const round1 = (n: number): number => Math.round(n * 10) / 10;
const FOOD_FILES = ['foods-nevo.json', 'foods-usda.json', 'portions-nevo.json'];
// what counts as a drink, counted in millilitres (the same words as the app)
const DRINK_RE = /^(melk|milk|karnemelk|drank|drink|juice|sap|smoothie|shake|koffie|coffee|thee|tea)\b/; // the first word of the name: "Melk volle" is a drink, "Tarwebrood wit melk" is bread
const NOT_DRINK_RE = /poeder|powder|gecondenseerd|condensed|ijs|ice cream|pudding|vla|cake|koek|bar\b|reep/;
const isDrink = (it: Food): boolean => !/poeder|powder/.test(fold(it.name + ' ' + (it.alt || ''))) && (it.unit === 'ml' || it.type === 'Drinks' || it.type === 'Alcohol' || ((DRINK_RE.test(fold(it.name)) || DRINK_RE.test(fold(it.alt || ''))) && !NOT_DRINK_RE.test(fold(it.name + ' ' + (it.alt || '')))));

const loadFoods = async (env: Env, f: typeof fetch): Promise<FoodDb> => {
  const base = env.siteUrl.replace(/\/?$/, '/');
  const docs: Json[] = await Promise.all(FOOD_FILES.map(async (name) => {
    const r = await f(base + name).catch(() => null);
    if (!r || !r.ok) fail('The food tables could not be loaded. Try again in a minute.');
    return r.json();
  }));
  const items: Food[] = [];
  let portie: Record<string, Json[]> = {};
  for (const d of docs) {
    if (d.src === 'portie') portie = d.p || {};
    else if (d.src === 'nevo') for (const [ref, nl, en, syn, g, kcal, p, c, fat, unit] of d.foods) items.push({ src: 'nevo', ref: String(ref), name: nl, alt: en || '', type: d.groups[g], kcal: kcal || 0, p: p || 0, c: c || 0, f: fat || 0, unit: unit === 'ml' ? 'ml' : 'g', w: wordsOf(nl), wsyn: wordsOf(syn || ''), tf: fold(d.groups[g]), w2: wordsOf(en || '') });
    else if (d.src === 'usda') for (const [ref, name, g, kcal, p, c, fat] of d.foods) items.push({ src: 'usda', ref: String(ref), name, alt: '', type: d.groups[g], kcal: kcal || 0, p: p || 0, c: c || 0, f: fat || 0, unit: 'g', w: wordsOf(name), wsyn: [], tf: fold(d.groups[g]), w2: [] });
  }
  if (!items.length) fail('The food tables could not be loaded. Try again in a minute.');
  for (const it of items) it.unit = isDrink(it) ? 'ml' : 'g';
  return { items, byKey: new Map(items.map((it) => [foodKey(it.src, it.ref), it])), portie };
};

// the search the app uses (every typed word starts a word of the name; short, plain, Dutch foods first), plus a second pass for
// Dutch compound words ("brood" finds "tarwebrood") when the first pass fills fewer than the limit
const PROCESSED = ['breaded', 'fried', 'battered', 'canned', 'frozen', 'sweetened', 'flavored', 'tender', 'nugget', 'patty', 'microwaved', 'fast', 'restaurant', 'sliced', 'deli', 'roll', 'prepackaged', 'powder', 'luncheon', 'dried', 'gedroogd', 'sauce', 'pie', 'taart', 'strudel', 'turnover', 'flap', 'light', 'zero', 'diet', 'lite', 'suikervrij'];
const STOP = ['met', 'zonder', 'with', 'without', 'and', 'en', 'of', 'de', 'het', 'een', 'a', 'an', 'the', 'in', 'van', 'from', 'on'];
// the tables say it in different words: NEVO "gekookt" / "boiled", USDA "cooked"; "raw" is "rauw"
const SAME: Record<string, string[]> = { cooked: ['boiled', 'gekookt'], boiled: ['cooked', 'gekookt'], gekookt: ['boiled', 'cooked'], raw: ['rauw', 'uncooked'], rauw: ['raw'], fried: ['gebakken'], gebakken: ['fried'], grilled: ['gegrild', 'broiled'], gegrild: ['grilled'], roasted: ['geroosterd'], geroosterd: ['roasted'] };
const searchOne = (db: FoodDb, q: string, limit: number, type = ''): Food[] => {
  const typed = wordsOf(q);
  const toks = typed.filter((t) => !STOP.includes(t)).length ? typed.filter((t) => !STOP.includes(t)) : typed; // "coffee with milk": the little words are not searched for
  if (!toks.length) return [];
  const starts = (ws: string[], t: string) => ws.some((w) => w.startsWith(t) || (SAME[t] || []).some((x) => w.startsWith(x)));
  const inside = (ws: string[], t: string) => ws.some((w) => w.startsWith(t) || (w.length > t.length && w.endsWith(t)) || (SAME[t] || []).some((x) => w.startsWith(x))); // or the end of a Dutch compound: "brood" in "tarwebrood"
  const tk = fold(type);
  const hits: [number, Food, boolean][] = [];
  for (const it of db.items) {
    if (tk && it.tf !== tk) continue;
    let ws: string[] | null = null;
    let penalty = 0;
    let viaSyn = false;
    if (toks.every((t) => starts(it.w, t))) ws = it.w;
    else if (it.w2.length && toks.every((t) => starts(it.w2, t))) ws = it.w2;
    else if (toks.every((t) => inside(it.w, t))) { ws = it.w; penalty = 4; }
    else if (it.w2.length && toks.every((t) => inside(it.w2, t))) { ws = it.w2; penalty = 4; }
    // a synonym ("mosterdkool" for amsoi) only counts when the name does not match, and ranks below real name matches
    else if (it.wsyn.length && toks.every((t) => starts(it.w, t) || starts(it.wsyn, t))) { ws = it.w.concat(it.wsyn); penalty = 25; viaSyn = true; }
    if (!ws) continue;
    let sc = (ws[0] ? (ws[0].startsWith(toks[0]) ? 20 : ws[0].length > toks[0].length && ws[0].endsWith(toks[0]) ? 16 : 0) : 0) + (ws[0] === toks[0] ? 5 : 0) - Math.min(12, ws.length) + (it.src === 'nevo' ? 3 : 0) - penalty;
    for (const t of toks) if (ws.includes(t)) sc += 3;
    for (const t of toks) if (ws.includes(t + 'je') || ws.includes(t + 'jes')) sc -= 8; // "broodje" is not "brood"
    for (const w of PROCESSED) if (ws.includes(w) && !toks.includes(w)) sc -= 3;
    if (it.src === 'usda' && /\b[A-Z]{3,}\b/.test(it.name)) sc -= 4;
    if (ws.includes('whole') && !toks.includes('whole')) sc += 2;
    hits.push([sc, it, viaSyn]);
  }
  // with three or more real name matches the synonym ones are only noise
  const real = hits.filter((h) => !h[2]);
  return (real.length >= 3 ? real : hits).sort((a, b) => b[0] - a[0]).slice(0, limit).map((h) => h[1]);
};

// what people type in English (or loosely) for foods the tables name in Dutch: the first search below is the food they most likely mean. Both copies carry this list.
const ALIASES = [
  [['bread', 'brood'], ['tarwebrood'], true],
  [['wholegrain bread', 'whole grain bread', 'wholemeal bread', 'whole wheat bread', 'wholewheat bread', 'volkoren brood', 'volkorenbrood'], ['tarwebrood volkoren']],
  [['brown bread', 'bruin brood', 'bruinbrood'], ['tarwebrood bruin']],
  [['white bread', 'wit brood', 'witbrood'], ['tarwebrood wit']],
  [['multigrain bread', 'multi grain bread', 'meergranen brood'], ['meergranenbrood']],
  [['rye bread', 'rogge brood'], ['roggebrood']],
  [['cheese', 'kaas', 'gouda', 'gouda cheese'], ['kaas goudse 48+'], true],
  [['cherry tomato', 'cherry tomatoes', 'tomato cherry'], ['tomaat kers']],
  [['passata', 'tomato passata', 'sieved tomato'], ['tomaat gezeefd']],
  [['orange juice', 'jus d orange', 'jus'], ['sap sinaasappel']],
  [['apple juice'], ['sap appel']],
  [['red wine'], ['wijn rode']],
  [['white wine'], ['wijn witte droge']],
  [['wine'], ['wijn'], true],
  [['beer', 'pils', 'pilsner', 'lager'], ['bier pils']],
  [['cola', 'coca cola', 'coke', 'pepsi', 'soda', 'soft drink', 'fizzy drink'], ['frisdrank m suiker m cafeine']],
  [['diet coke', 'cola zero', 'coke zero', 'cola light'], ['frisdrank light m cafeine']],
  [['fries', 'french fries', 'friet', 'frietjes', 'patat'], ['frites bereid gem']],
  [['pasta', 'spaghetti', 'penne', 'macaroni', 'fusilli'], ['pasta witte gem gekookt']],
  [['rice', 'white rice', 'rijst'], ['rijst witte gekookt']],
  [['brown rice'], ['rijst zilvervlies gekookt']],
  [['oatmeal', 'porridge', 'havermout pap'], ['pap havermout bereid']],
  [['oats', 'rolled oats', 'oat flakes', 'havermout', 'haver'], ['vlokken haver']],
  [['granola'], ['muesli krokante noten']],
  [['mayo', 'mayonnaise'], ['mayonaise']],
  [['chicken breast', 'chicken fillet', 'kipfilet'], ['kipfilet bereid', 'kipfilet rauw']],
  [['coffee', 'koffie'], ['koffie bereid']],
  [['cappuccino'], ['koffie cappuccino vers']],
  [['latte', 'caffe latte', 'cafe latte', 'latte macchiato'], ['koffie latte macchiato']],
  [['milk', 'melk'], ['melk halfvolle', 'melk volle'], true],
  [['semi skimmed milk', 'semi-skimmed milk', 'halfvolle melk'], ['melk halfvolle']],
  [['whole milk', 'full fat milk', 'volle melk'], ['melk volle']],
  [['skimmed milk', 'skim milk', 'magere melk'], ['melk magere']],
  [['greek yoghurt', 'greek yogurt', 'griekse yoghurt'], ['yoghurt griekse']],
  [['egg', 'eggs', 'ei', 'eieren'], ['ei kippen gekookt gem', 'ei kippen gebakken', 'ei kippen rauw gem'], true],
  [['boiled egg', 'boiled eggs', 'gekookt ei'], ['ei kippen gekookt gem']],
  [['fried egg', 'fried eggs', 'gebakken ei', 'spiegelei'], ['ei kippen gebakken']],
  [['pancake', 'pancakes', 'dutch pancake', 'dutch pancakes', 'pannenkoek'], ['pannenkoek huishoudelijk bereid m margarine']],
  [['dark chocolate', 'pure chocolade'], ['chocolade puur']],
  [['whole wheat pita', 'wholegrain pita', 'volkoren pita', 'whole grain pita'], ['bread pita whole wheat']],
  [['salmon', 'baked salmon', 'salmon fillet', 'zalm', 'zalmfilet', 'zalm gebakken'], ['salmon atlantic farmed cooked dry heat', 'zalm kweek']],
  [['protein shake', 'protein powder', 'whey', 'whey protein', 'whey protein powder', 'eiwitpoeder', 'eiwit shake', 'proteine shake', 'proteine poeder'], ['protein powder whey based']],
  [['toast', 'toasted bread', 'geroosterd brood', 'roosterbrood'], ['tarwebrood wit', 'tarwebrood bruin']],
  [['sushi', 'maki', 'sushi roll', 'sushi salmon', 'sushi tuna', 'sushi tonijn'], ['sushi m zalm en komkommer']],
  [['tomato soup', 'tomatensoep', 'soep tomaat'], ['soup tomato canned prepared equal volume water', 'soup tomato canned prepared equal volume milk']],
  [['tomato cream soup', 'cream of tomato soup', 'tomatensoep room'], ['soup tomato canned prepared equal volume milk', 'soup tomato bisque canned prepared']],
  [['tuna sandwich', 'tonijn sandwich', 'broodje tonijn', 'tuna salad', 'tonijnsalade'], ['tonijnsalade', 'tonijn in water blik']],
];
const aliasFor = (q: string): { to: string[]; more: boolean } | null => { const k = wordsOf(q).join(' '); const hit = ALIASES.find(([keys]) => (keys as string[]).some((x) => wordsOf(x).join(' ') === k)); return hit ? { to: hit[1] as string[], more: hit[2] === true } : null; };
// a loose word looks for the food people most likely mean; the plain search follows only for the general words (cheese, bread, milk) or when that finds nothing
const searchFoods = (db: FoodDb, q: string, limit: number, type = ''): Food[] => {
  const al = aliasFor(q);
  if (!al) return searchOne(db, q, limit, type);
  const out: Food[] = [];
  for (const query of al.to) for (const f of searchOne(db, query, limit, type)) if (!out.includes(f)) out.push(f);
  if (al.more || !out.length) for (const f of searchOne(db, q, limit, type)) if (!out.includes(f)) out.push(f); // the plain search only when the usual food is not there
  return out.slice(0, limit);
};

// nothing matched every word ("cake slice", "white chocolate cookie"): fewer words, but never without the thing that was eaten. That is the main
// noun: the last word of an English phrase ("cookie"), the word before "met"/"with"/"van" in "koek met witte chocolade". Words that only say how
// much (slice, bowl, plakje) are not searched for; the descriptive words furthest from the main noun go first ("white" before "chocolate").
// A food only counts when the main noun is in its name as a food, not as the first half of a compound ("boterham-" in "Worst boterham-").
const PORTIONISH = ['slice', 'piece', 'bit', 'bowl', 'cup', 'glass', 'handful', 'portion', 'small', 'medium', 'large', 'big', 'half', 'whole', 'plakje', 'stuk', 'stukje', 'schaaltje', 'kom', 'kopje', 'beker', 'glas', 'portie', 'klein', 'groot', 'halve', 'hele'];
// words for a kind of food or dish: when one is in the query, that is what was eaten, and the other words describe it or sit next to it
const FORMS = ['cookie', 'biscuit', 'cake', 'pie', 'tart', 'soup', 'stew', 'sandwich', 'wrap', 'burger', 'bar', 'shake', 'smoothie', 'latte', 'cappuccino', 'coffee', 'tea', 'juice', 'bread', 'muffin', 'brownie', 'croissant', 'pizza', 'salad', 'pasta', 'curry', 'roll', 'bun', 'sauce', 'dip', 'spread', 'yoghurt', 'yogurt', 'porridge', 'pancake', 'waffle', 'noodle', 'omelette', 'kebab', 'taco', 'burrito', 'sushi', 'dessert', 'snack', 'cracker', 'cereal', 'granola', 'drink', 'beer', 'wine',
  'milk', 'melk', 'koek', 'koekje', 'taart', 'soep', 'broodje', 'tosti', 'reep', 'sap', 'salade', 'saus', 'pannenkoek', 'wafel', 'vla', 'pap', 'ijs', 'drank', 'bier', 'wijn', 'frites', 'friet'];
// "almond milk", "oat drink": a plant-based version of a dairy food. The tables have none, and plain milk has other numbers, so it finds nothing
const SUBSTITUTE = ['oat', 'almond', 'soy', 'soya', 'coconut', 'plant', 'vegan', 'rice', 'haver', 'amandel', 'soja', 'kokos', 'plantaardig', 'plantaardige'];
const DAIRY = ['milk', 'drink', 'yoghurt', 'yogurt', 'cream', 'cheese', 'butter', 'melk', 'drank', 'kaas', 'boter', 'room', 'vla'];
const CONNECTORS = ['met', 'zonder', 'van', 'in', 'uit', 'op', 'with', 'without', 'from', 'on'];
// the words of a query without the little words and the portion words, and which of them is the food that was eaten
const mainWord = (q: string): { all: string[]; core: string[]; head: string; hi: number } | null => {
  const all = fold(q).split(/[^a-z0-9]+/).filter(Boolean);
  const core = all.filter((w) => !STOP.includes(singular(w)) && !PORTIONISH.includes(singular(w)));
  if (!core.length) return null;
  const cut = all.findIndex((w) => CONNECTORS.includes(w));
  const before = cut > 0 ? all.slice(0, cut).filter((w) => core.includes(w)) : [];
  const forms = core.filter((w) => FORMS.includes(singular(w)));
  const head = before.length ? before[before.length - 1] : cut === 0 ? core[0] : forms.length ? forms[forms.length - 1] : core[0]; // no kind-of-food word: the first word, a list starts with the main food
  return { all, core, head, hi: core.indexOf(head) };
};
// "almond milk", "oat drink": a plant-based version of a dairy food. The tables have none, and plain milk (or a chocolate with almonds) has other
// numbers: a food counts only when its name says the words together
const plantPhrase = (q: string): string | null => { const m = mainWord(q); return m && DAIRY.includes(singular(m.head)) && m.core.some((w) => SUBSTITUTE.includes(singular(w))) ? m.core.join(' ') : null; };
const sayPhrase = (f: Food, phrase: string): boolean => { const n = fold(f.name + ' ' + (f.alt || '')); return n.includes(phrase) || n.includes(phrase.split(' ').reverse().join(' ')) || /haverdrank|amandeldrank|sojadrank|kokosdrank|rijstdrank|plantaardig/.test(n); };
const looser = (db: FoodDb, q: string, limit: number, type = ''): { foods: Food[]; words: string; missing: string[] } | null => {
  const m = mainWord(q);
  if (!m || m.all.length < 2 || m.all.length > 6 || plantPhrase(q)) return null;
  const { all, core, head, hi } = m;
  const isFood = (f: Food) => new RegExp('(?:^|[^a-z])[a-z]*' + head.replace(/[^a-z0-9]/g, '') + '[a-z]*(?![a-z-])').test(fold(f.name + ' ' + (f.alt || '')));
  for (let k = core.length - (core.length === all.filter((w) => !STOP.includes(singular(w))).length ? 1 : 0); k >= 1; k--) {
    const subs: number[][] = [];
    const pick = (from: number, cur: number[]) => { if (cur.length === k) { subs.push(cur); return; } for (let i = from; i < core.length; i++) pick(i + 1, [...cur, i]); };
    pick(0, []);
    const near = (s: number[]) => s.reduce((n, i) => n + Math.abs(i - hi), 0);
    const out: Food[] = [];
    let words = '';
    let kept: number[] = [];
    for (const sub of subs.filter((x) => x.includes(hi)).sort((x, y) => near(x) - near(y))) {
      const w = sub.map((i) => core[i]).join(' ');
      for (const f of searchOne(db, w, limit * 2, type)) if (isFood(f) && !out.includes(f)) { out.push(f); if (!words) { words = w; kept = sub; } }
      if (out.length) break;
    }
    if (out.length) return { foods: out.slice(0, limit), words, missing: core.filter((_, i) => !kept.includes(i)) };
  }
  return null;
};
// rough small, medium and large portions by kind of food, in grams (the same table the app falls back on)
const SIZES: Record<string, number[]> = {
  Meals: [200, 350, 500], Restaurant: [200, 350, 500], 'Fast food': [150, 250, 400], Soups: [200, 250, 350],
  Meat: [75, 100, 150], Fish: [75, 125, 175], 'Plant-based': [60, 90, 150], 'Cold cuts': [15, 30, 60],
  Vegetables: [110, 165, 220], Potatoes: [140, 210, 280], Legumes: [180, 240, 300], Fruit: [75, 125, 200],
  Bread: [35, 70, 105], Bakery: [20, 40, 80], Pastry: [20, 40, 80], Cereals: [30, 40, 60],
  Dairy: [100, 150, 250], Cheese: [20, 40, 60], Eggs: [50, 100, 150], 'Nuts and seeds': [15, 25, 50],
  Snacks: [25, 40, 100], Sweets: [15, 30, 60], 'Fats and oils': [5, 10, 20], Spreads: [10, 20, 40], Sauces: [15, 25, 50], Supplements: [15, 30, 60],
};
// which of RIVM's household measures is the everyday one: a normal slice or piece first, spoons and sips last (the app's ranking)
const measureScore = (m: string, type: string, g: number): number => {
  const t = m.toLowerCase();
  if (/afval/.test(t) || (/^stuks/.test(t) && g < 20 && ['Vegetables', 'Potatoes'].includes(type))) return 2;
  if (/^(hoeveelheid|voor 1 toastje|voor 1 beschuit|scheutje|snufje|mespunt)/.test(t)) return 0;
  if (/^slok/.test(t)) return 1;
  if (/^(theelepel|dessert\/paplepel|dessertlepel)/.test(t)) return 2;
  if (/^(eetlepel|sauslepel)/.test(t)) return 3;
  if (/^(opscheplepel|groentelepel|aardappellepel)/.test(t)) return ['Vegetables', 'Potatoes', 'Legumes'].includes(type) ? 7 : 4;
  if (/^voor 1 snee\b/.test(t) && ['Spreads', 'Cheese', 'Cold cuts', 'Sweets', 'Fats and oils'].includes(type)) return 9;
  if (/^voor/.test(t)) return 3;
  if (/^stuks? (gemiddeld|middel|medium|\(m\)|gem)/.test(t) || /^stuks (medium|m) /.test(t)) return 12;
  if (/^stuks$/.test(t) || /^stuks (enkel|kippen)/.test(t)) return 11;
  if (/^glas$/.test(t)) return 10;
  if (/^snee$/.test(t)) return 11;
  if (/^(glas|beker\/mok|kopje|portie|schaaltje|soepbord|plakje)$/.test(t) || /^(glas|portie|plakje) /.test(t)) return 9;
  if (/^(broodje\/bolletje)$/.test(t)) return 10;
  if (/^stuks/.test(t)) return /klein|small|\(s\)|mini|kriel/.test(t) ? 6 : /groot|large|\(l\)|xl/.test(t) ? 5 : 8;
  if (/^snee/.test(t)) return /zonder korst|dun/.test(t) ? 6 : 7;
  return 5;
};
// household amounts people say that the RIVM table does not list for these foods: a bowl of cereal, a plate of pasta, a whole pizza, a beer; they come first
const EXTRA_PORTIONS: [RegExp, string, number][] = [
  [/\b(cornflake|ontbijtgranen|cereal|rice krispies)/, 'kom (bowl)', 40],
  [/^(muesli|granola)|krokante|crunchy muesli/, 'kom (bowl)', 60],
  [/^pap |porridge/, 'kom (bowl)', 250],
  [/(pasta|spaghetti|macaroni|noedels|noodles).*(gekookt|boiled|cooked)/, 'bord (plate)', 250],
  [/(rijst|rice).*(gekookt|boiled|cooked)/, 'bord (plate)', 200],
  [/(couscous|quinoa|bulgur).*(gekookt|boiled|cooked)/, 'bord (plate)', 200],
  [/^pizza\b/, 'hele pizza (whole)', 400],
  [/bolognese/, 'bord (plate)', 400],
  [/^(frites|friet)(?!.*(onbereid|diepvries))/, 'klein (small)', 110],
  [/^(frites|friet)(?!.*(onbereid|diepvries))/, 'middel (medium)', 175],
  [/^(frites|friet)(?!.*(onbereid|diepvries))/, 'groot (large)', 270],
  [/^(bier|beer)\b/, 'glas (glass)', 250],
  [/^(bier|beer)\b/, 'flesje (bottle)', 300],
];
const NOT_EXTRA = /reep|bar\b|saus|sauce|deeg|dough|crust|bodem/;
// foods that come in very different sizes, with the sizes people actually say (Dutch and English): "half a bag of chips" is the portion "zak (bag)" with count 0.5
// and "a large cookie" is the large bakery cookie, so nobody has to guess grams. The result says size_varies; RIVM's own measures stay in the list too.
const LADDERS: { re: RegExp; not?: RegExp; sizes: [string, number][]; note: string }[] = [
  { re: /\b(crisps|potato chips|tortilla chips|corn chips|vegetable chips)\b/, not: /frites|fries|prepared av/, sizes: [['handje (handful)', 25], ['klein zakje (small bag)', 40], ['zak (bag)', 175], ['grote zak (large bag)', 250]], note: 'A bag of crisps is 40 g (small), about 175 g (a bag) or 250 g (a large share bag).' },
  { re: /\bcookies?\b|\bkoekjes?\b/, not: /fortune|wafer|dough|dry mix|gingersnap|sandwich|animal|marie|biscuit/, sizes: [['klein koekje (small cookie)', 15], ['koekje (cookie)', 30], ['grote koek (large bakery cookie)', 75]], note: 'A cookie is 15 g (small), 30 g (a normal one) or 75 g (a large bakery cookie).' },
  { re: /^(chocolade (witte|melk|puur|bitter)|chocolate,|candies, (milk chocolate|dark|semisweet|white)|chocoladereep|candybar)/, sizes: [['klein reepje (small bar)', 25], ['reep (bar)', 45], ['grote reep (large bar)', 100], ['tablet (200 g)', 200]], note: 'A chocolate bar is 25 g (small), 45 g (a bar), 100 g (large) or a whole 200 g tablet.' },
  { re: /^(snoepmix|candy mix|candies, )/, not: /chocolate/, sizes: [['handje (handful)', 30], ['zakje (small bag)', 75], ['zak (bag)', 200]], note: 'A handful of sweets is 30 g, a small bag 75 g, a bag 200 g.' },
  { re: /^pizza\b/, sizes: [['punt (slice)', 70], ['hele pizza (whole)', 400]], note: 'A slice of pizza is about 70 g; a whole pizza 400 g.' },
  { re: /^(noten|nuts|pinda|peanuts|almonds|cashew|walnuts)/, not: /taart|cake|butter|ijs|ice cream/, sizes: [['handje (handful)', 30], ['schaaltje (small bowl)', 60]], note: 'A handful of nuts is 30 g.' },
];
// the amounts a food can be given in, best first: RIVM's household measures (grams per one), else rough sizes by kind of food
const portionsOf = (db: FoodDb, it: Food): { source: string; list: { label: string; grams: number }[]; sizes?: string } => {
  const rp = it.src === 'nevo' ? db.portie[it.ref] : null;
  const nm = fold(it.name + ' ' + (it.alt || ''));
  const extra = it.src === 'own' || NOT_EXTRA.test(nm) ? [] : EXTRA_PORTIONS.filter(([re]) => re.test(nm)).map(([, label, grams]) => ({ label, grams }));
  const ladder = it.src === 'own' ? null : LADDERS.find((l) => l.re.test(nm) && !(l.not && l.not.test(nm))) || null;
  const rungs = ladder ? ladder.sizes.map(([label, grams]) => ({ label, grams })) : [];
  const sizes = ladder ? ladder.note : '';
  if (rp && rp.length) {
    const ranked = rp.map((m: Json, i: number) => [measureScore(String(m[0]), it.type, Number(m[1])), i, m] as [number, number, Json]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    const rivm = ranked.map(([, , m]) => ({ label: String(m[0]), grams: Number(m[1]) })).filter((x) => x.grams > 0);
    return { source: 'RIVM household measures, grams for one', list: [...extra, ...rivm.slice(0, 2), ...rungs, ...rivm.slice(2)], sizes };
  }
  const s = SIZES[it.type] || [50, 100, 200];
  return { source: 'rough sizes for this kind of food', list: [...extra, ...rungs, ...['small', 'medium', 'large'].map((label, i) => ({ label, grams: s[i] }))], sizes };
};
// raw or cooked, for the foods where it changes the numbers a lot (rice 352 kcal raw, 146 cooked): the amount is the weight in that state
const STATE_GROUPS = ['Meat', 'Fish', 'Grains', 'Potatoes', 'Vegetables', 'Legumes', 'Eggs', 'Plant-based', 'Meals'];
const stateOf = (it: Food): string => {
  if (!STATE_GROUPS.includes(it.type)) return '';
  const n = fold(it.name + ' ' + (it.alt || ''));
  if (/\b(rauw|rauwe|onbereid|raw|uncooked|unprepared|dry)\b/.test(n)) return 'raw';
  if (/\b(gekookt|gebakken|gebraden|gegrild|gestoofd|bereid|boiled|cooked|baked|roasted|fried|grilled|steamed|stewed|prepared)\b/.test(n)) return 'cooked';
  return '';
};
const per = (it: Food, g: number) => { const k = g / 100; return { kcal: Math.round(it.kcal * k), p: round1(it.p * k), c: round1(it.c * k), f: round1(it.f * k) }; };
const caloriesShown = (root: Json): boolean => {
  const v = root && root.settings && root.settings.show_calories;
  if (typeof v === 'boolean') return v;
  return !!(root && root.nutrition && (root.nutrition.kcal || root.nutrition.protein));
};
const foodEntries = (doc: Json): [string, Json][] => Object.entries((doc && doc.entries) || {}).filter(([, e]) => e && typeof e === 'object' && typeof (e as Json).name === 'string' && (e as Json).name).sort((a, b) => ((a[1] as Json).at || 0) - ((b[1] as Json).at || 0)) as [string, Json][];
// an entry the person noted with one tap and no details ("I ate something") holds no numbers and is left out of the totals
const totalsOf = (entries: [string, Json][]) => entries.filter(([, e]) => !e.quick).reduce((t, [, e]) => ({ kcal: t.kcal + n0(e.kcal), p: round1(t.p + n0(e.p)), c: round1(t.c + n0(e.c)), f: round1(t.f + n0(e.f)) }), { kcal: 0, p: 0, c: 0, f: 0 });
const macros = (n: { kcal: number | null; p: number; c: number; f: number }, cal: boolean) => ({ ...(cal ? { kcal: n.kcal } : {}), protein_g: n.p, carbs_g: n.c, fat_g: n.f });
const isoOf = (at: Json): string | null => { const d = new Date(n0(at)); return n0(at) > 0 && Number.isFinite(d.getTime()) ? d.toISOString() : null; };
const kcalOf = (e: Json): number | null => (typeof e.kcal === 'number' && Number.isFinite(e.kcal) ? e.kcal : null); // missing is unknown, not 0
const amountOf = (g: number, u: string | undefined, est: Json): string => (est ? '~' : '') + g + ' ' + (u || 'g');
// one entry of a day by its id; only the day's own entries count, so an id such as "constructor" finds nothing
const entryAt = (doc: Json, id: string): Json => {
  const entries = doc && doc.entries && typeof doc.entries === 'object' ? doc.entries : {};
  const e = id && Object.prototype.hasOwnProperty.call(entries, id) ? entries[id] : null;
  return e && typeof e === 'object' && e.name ? e : fail('No entry with that id on that day. Read the day to see its entries.');
};
const entryOut = (id: string, e: Json, cal: boolean) => ({
  id, name: e.name, ...(e.quick ? { placeholder: true, logged_at: isoOf(e.at) } : {}), ...(e.rough ? { rough: true } : {}), ...macros({ kcal: kcalOf(e), p: n0(e.p), c: n0(e.c), f: n0(e.f) }, cal), ...(n0(e.g) ? { amount: amountOf(e.g, e.u, e.est) } : {}),
  ...(Array.isArray(e.items) ? { items: e.items.filter((i: Json) => i && typeof i === 'object').map((i: Json) => ({ name: String(i.name || ''), amount: amountOf(n0(i.g), i.u, i.est), ...macros({ kcal: kcalOf(i), p: n0(i.p), c: n0(i.c), f: n0(i.f) }, cal) })) } : {}),
});
const foodDayOut = (date: string, doc: Json, root: Json) => {
  const entries = foodEntries(doc);
  const cal = caloriesShown(root);
  const tg = (root && root.nutrition) || {};
  const noKcal = entries.filter(([, e]) => !e.quick && kcalOf(e) === null).length;
  return {
    date, entries: entries.map(([id, e]) => entryOut(id, e, cal)), totals: macros(totalsOf(entries), cal),
    ...(cal && noKcal ? { calories_note: noKcal + (noKcal === 1 ? ' entry has' : ' entries have') + ' no calories (kcal is null), so the calorie total is a minimum.' } : {}),
    targets: { ...(cal && tg.kcal ? { kcal: tg.kcal } : {}), ...(tg.protein ? { protein_g: tg.protein } : {}) },
    ...(cal ? {} : { note: 'Calories are hidden for this person: leave them out of your answer.' }),
  };
};

// ---------------------------------------------------------------- one food in an entry, and the person's own foods and meals
// An item is what an entry and a saved meal keep for one food. The nutrients are worked out once, from the tables.
type Item = { src: string; ref: string; name: string; g: number; u: string; kcal: number; p: number; c: number; f: number; est?: true };
const itemOf = (food: Food, g: number, est: boolean): Item => ({ src: food.src, ref: food.ref, name: food.name, g, u: food.unit, ...per(food, g), ...(est ? { est: true as const } : {}) });
// what is stored could have been written by any connected app: keep only what is a real food with real numbers
const cleanItem = (x: Json): Item | null => {
  if (!x || typeof x !== 'object' || typeof x.name !== 'string' || !x.name || !(n0(x.g) > 0)) return null;
  return { src: x.src === 'usda' ? 'usda' : x.src === 'own' ? 'own' : 'nevo', ref: str(x.ref, 40), name: str(x.name, 120), g: n0(x.g), u: x.u === 'ml' ? 'ml' : 'g', kcal: n0(x.kcal), p: n0(x.p), c: n0(x.c), f: n0(x.f), ...(x.est ? { est: true as const } : {}) };
};
// the foods of a meal added up, rounded the way an entry keeps them
const sumItems = (items: Item[]) => { const t = items.reduce((a, x) => ({ kcal: a.kcal + x.kcal, p: a.p + x.p, c: a.c + x.c, f: a.f + x.f }), { kcal: 0, p: 0, c: 0, f: 0 }); return { kcal: Math.round(t.kcal), p: round1(t.p), c: round1(t.c), f: round1(t.f) }; };
// one food becomes a normal entry the app can reopen; several become one entry with the foods inside
const entryOf = (name: string, items: Item[], at: number): Json => {
  if (items.length === 1) { const x = items[0]; return { name: name || x.name, kcal: x.kcal, p: x.p, c: x.c, f: x.f, at, src: x.src, ref: x.ref, g: x.g, u: x.u, ...(x.est ? { est: true } : {}), via: 'connector' }; }
  return { name: name || items.map((x) => x.name).join(', ').slice(0, 80), ...sumItems(items), at, via: 'connector', items };
};
const itemOut = (i: Item) => ({ name: i.name, amount: amountOf(i.g, i.u, i.est) });

// yc/myfoods/<id>: a food the person logged before { food: "nevo:123", name, aka: { word: 1 }, n, last, portions: { label: grams } }
// own: a food the person made themselves (id "own:<name>"), with its numbers per 100 g or 100 ml
type Own = { kcal: number; p: number; c: number; f: number; u: 'g' | 'ml' };
type Mine = { id: string; food: string; name: string; aka: Record<string, number>; ws: string[]; n: number; last: number; portions: Record<string, number>; own?: Own };
const MINE_MAX = 500, AKA_MAX = 12, PORTIONS_MAX = 8;
// where a custom food's numbers come from: a product page (kept only when it is a real http or https address) or a short note
const sourceOf = (v: Json): string => {
  const s = str(v, 300);
  if (!/^https?:\/\//i.test(s)) return s.slice(0, 120);
  try { const u = new URL(s); return u.protocol === 'http:' || u.protocol === 'https:' ? u.href.slice(0, 300) : ''; } catch { return ''; }
};
const MINE_READ = 2000; // forgotten foods stay as { gone: true } documents: read well past the live cap
const myId = (key: string): string => fold(key).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40);
const sayOf = (v: Json): string => fold(str(v, 40)).replace(/\s+/g, ' ').trim();
const numMap = (v: Json, max: number, keyMax: number): Record<string, number> => {
  const out: Record<string, number> = {};
  if (v && typeof v === 'object' && !Array.isArray(v)) for (const [k, x] of Object.entries(v)) { const key = str(k, keyMax); if (key && Object.keys(out).length < max && typeof x === 'number' && Number.isFinite(x) && x > 0 && x <= 100000) out[key] = x; }
  return out;
};
const toMine = (id: string, d: Json): Mine | null => {
  if (!d || typeof d !== 'object' || d.gone || typeof d.food !== 'string' || !d.food) return null;
  const name = str(d.name, 120);
  const aka = numMap(d.aka, AKA_MAX, 40);
  const o = d.own;
  const own: Own | undefined = o && typeof o === 'object' && str(d.food, 40).startsWith('own:') ? { kcal: n0(o.kcal), p: n0(o.p), c: n0(o.c), f: n0(o.f), u: o.u === 'ml' ? 'ml' : 'g' } : undefined;
  return { id, food: str(d.food, 40), name, aka, ws: wordsOf(name + ' ' + Object.keys(aka).join(' ')), n: n0(d.n), last: n0(d.last), portions: numMap(d.portions, PORTIONS_MAX, 30), ...(own ? { own } : {}) };
};
// the person's own foods, shaped like table foods so search, portions and logging treat them the same
const ownFood = (m: Mine): Food => ({ src: 'own', ref: m.food.slice(4), name: m.name, alt: '', type: 'Your own', tf: fold('Your own'), wsyn: [], kcal: m.own!.kcal, p: m.own!.p, c: m.own!.c, f: m.own!.f, unit: m.own!.u, w: wordsOf(m.name), w2: [] });
// the tables plus the person's own foods, for one call (the tables themselves are shared and never changed)
const withOwn = (fdb: FoodDb, mine: Mine[]): FoodDb => {
  const own = mine.filter((m) => m.own).map(ownFood);
  if (!own.length) return fdb;
  const byKey = new Map(fdb.byKey);
  own.forEach((f) => byKey.set(foodKey(f.src, f.ref), f));
  return { ...fdb, byKey };
};
const loadMine = async (db: Db): Promise<Mine[]> => (await db.list('yc/myfoods/', { limit: MINE_READ })).map((r) => toMine(idOf(r.path), r.data)).filter(Boolean) as Mine[];
const mineMatches = (m: Mine, toks: string[]): boolean => toks.every((t) => m.ws.some((w) => w.startsWith(t)));
// the words to add to what a food already has: new ones only, up to the cap
const newWords = (old: Mine | undefined, words: Iterable<string>): Record<string, number> => {
  const out: Record<string, number> = {};
  let n = old ? Object.keys(old.aka).length : 0;
  for (const w of words) if (w && !(old && w in old.aka) && !(w in out) && n < AKA_MAX) { out[w] = 1; n += 1; }
  return out;
};
// merge what changed into a remembered food, creating its document first when it is new (a forgotten food comes back as new)
const upsertMine = (db: Db, id: string, food: string, name: string, patch: Json, old?: Mine): Promise<Json> =>
  (old ? Promise.resolve() : db.ensure('yc/myfoods/' + id, { food, name, aka: {}, n: 0, last: 0, portions: {} }))
    .then(() => db.patch('yc/myfoods/' + id, { food, name, ...patch, ...(old ? {} : { gone: null }) }));
// a food gets remembered when it is logged: how often, the words the person used for it, and (below) their portion sizes
const learn = async (db: Db, mine: Mine[], uses: Map<string, { name: string; said: Set<string>; times: number }>): Promise<void> => {
  const have = new Map(mine.map((m) => [m.food, m]));
  let room = MINE_MAX - mine.length;
  await Promise.all([...uses].map(async ([food, u]) => {
    const old = have.get(food);
    if (!old) { if (room <= 0) return; room -= 1; }
    await upsertMine(db, old ? old.id : myId(food), food, u.name, { aka: newWords(old, u.said), n: (old ? old.n : 0) + u.times, last: Date.now() }, old);
  }));
};

// yc/meals/<id>: a saved meal { name, items: [Item], n, last }; { gone: true } once removed
type Saved = { id: string; name: string; items: Item[]; n: number; last: number };
const SAVED_MAX = 200;
const SAVED_READ = 600; // removed meals stay as { gone: true } documents too
const toSaved = (id: string, d: Json): Saved | null => {
  if (!d || typeof d !== 'object' || d.gone || typeof d.name !== 'string' || !d.name || !Array.isArray(d.items)) return null;
  const items = d.items.slice(0, 12).map(cleanItem).filter(Boolean) as Item[];
  return items.length ? { id, name: str(d.name, 60), items, n: n0(d.n), last: n0(d.last) } : null;
};
const loadMeals = async (db: Db): Promise<Saved[]> => (await db.list('yc/meals/', { limit: SAVED_READ })).map((r) => toSaved(idOf(r.path), r.data)).filter(Boolean) as Saved[];
const savedOut = (m: Saved, cal: boolean) => ({ id: m.id, name: m.name, times_logged: m.n, items: m.items.map(itemOut), ...macros(sumItems(m.items), cal) });

// one food of a meal as the AI gave it (a food id, and grams or a portion), checked against the tables and the person's own portion sizes
// A food by the word the person used, without a search in between. It is taken only when there is no doubt: the one food of
// their own that the word fits (or the one they call exactly that), else the one food in the tables with exactly that name.
// Anything else gives the few closest foods back, so nothing is logged under a guess.
const foodByName = (tables: FoodDb, fdb: FoodDb, mine: Mine[], said: string): { key?: string; options: Food[] } => {
  const toks = wordsOf(said), q = fold(said).trim();
  if (!toks.length) return { options: [] };
  const yours = mine.filter((m) => fdb.byKey.has(m.food) && mineMatches(m, toks)).sort((a, b) => b.n - a.n || b.last - a.last);
  if (yours.length === 1) return { key: yours[0].food, options: [] };
  const called = yours.filter((m) => fold(m.name) === q || Object.keys(m.aka).some((k) => fold(k) === q));
  if (called.length === 1) return { key: called[0].food, options: [] };
  const hits = searchFoods(tables, said, 12);
  if (!yours.length) {
    const exact = hits.filter((f) => fold(f.name) === q || fold(f.alt) === q);
    if (exact.length === 1) return { key: foodKey(exact[0].src, exact[0].ref), options: [] };
  }
  const seen = new Set<string>();
  return { options: [...yours.map((m) => fdb.byKey.get(m.food) as Food), ...hits].filter((f) => { const k = foodKey(f.src, f.ref); return !seen.has(k) && !!seen.add(k); }).slice(0, 4) };
};
const resolveItem = (fdb: FoodDb, mineBy: Map<string, Mine>, it: Json): { item: Item; said: string } => {
  if (!it || typeof it !== 'object' || (!it.food && !it.name)) fail('Each food needs a name or a "food" id, and grams or a portion.');
  const key = str(it.food, 40);
  const food = fdb.byKey.get(key);
  if (!food) fail('Unknown food "' + key + '". Use the "food" value of a search result, like "nevo:123".');
  const fd = food;
  const own = mineBy.get(key);
  let g: number;
  if (Number(it.grams) > 0) g = Number(it.grams);
  else if (it.portion && (it.portion.label || Number(it.portion.count) > 0)) {
    const mineAll = own ? Object.entries(own.portions) : [];
    const list = portionsOf(fdb, fd).list;
    // no label: the everyday portion, the person's own before the table's (the first one a search shows)
    const want = it.portion.label ? fold(it.portion.label) : fold(mineAll.length ? mineAll[0][0] : list.length ? list[0].label : '');
    const mineHit = mineAll.find(([l]) => fold(l) === want);
    const hit = mineHit ? { grams: mineHit[1] } : list.find((x) => fold(x.label) === want);
    if (!hit && !it.portion.label) fail('No portion size is known for ' + fd.name + '. Give grams.');
    if (!hit) return fail('"' + it.portion.label + '" is not a portion of ' + fd.name + '. Its portions: ' + [...(own ? Object.entries(own.portions).map(([l, gr]) => ({ label: l, grams: gr })) : []), ...list].slice(0, 8).map((x) => x.label + ' (' + x.grams + ' g)').join(', ') + '. Or give grams.');
    const count = Number(it.portion.count);
    g = hit.grams * (count > 0 ? count : 1);
  } else fail('Give grams or a portion for ' + fd.name + '.');
  g = Math.round(g * 10) / 10;
  if (!(g > 0) || g > 5000) fail('The amount of ' + fd.name + ' has to be at least 0.1 and at most 5000.');
  return { item: itemOf(fd, g, it.estimated !== false), said: sayOf(it.said) };
};

// ---------------------------------------------------------------- tools
type Ctx = { foods: () => Promise<FoodDb>; library?: () => Promise<Library> };
type Tool = { name: string; title: string; description: string; inputSchema: Json; annotations: Json; run: (db: Db, a: Json, ctx: Ctx) => Promise<Json> };
const RO = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };
const WR = { readOnlyHint: false, destructiveHint: true, idempotentHint: false, openWorldHint: false }; // overwrites plan data
const ADD = { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: false }; // only adds
const LOG = { readOnlyHint: false, destructiveHint: false, idempotentHint: false, openWorldHint: false }; // only adds, and every call adds again
// kept small on purpose: every chat with the connector carries all the schemas, so nothing is said that a model does not need
const obj = (properties: Json, required: string[] = []) => ({ type: 'object', properties, ...(required.length ? { required } : {}) });

// the sets of one exercise, as add_sets takes them
const SETS_IN = { type: 'array', maxItems: 20, description: 'The sets, in the order they were done. Each is a done set, as if the person had ticked it.', items: obj({
  reps: { type: 'number', description: 'Whole or half reps (8 or 8.5). Needed unless the exercise is counted in minutes.' }, load: { type: 'number', description: 'kg, machine pin, or assistance kg, as the exercise is counted. Leave out for bodyweight.' },
  minutes: { type: 'number', description: 'Needed when the exercise is counted in minutes.' }, type: { type: 'string', enum: SET_KINDS, description: 'work (default), warmup, drop or test (not counted in Progress).' },
  rir: { type: 'integer', description: 'Reps in reserve, 0 to 10.' }, note: { type: 'string' },
  distance_km: { type: 'number' }, altitude_gain_m: { type: 'number' }, where: { type: 'string', enum: ['outdoor', 'treadmill'] },
}) };
// An exercise by its id or by what the person calls it. Words are compared singular, without hyphens and spaces ("pull ups" is "Pull-up"),
// with a few short forms spelled out (RDL, OHP, DB, BB). One exact name wins; else the one exercise whose name has every word that was said.
// None or several: the call is refused with the closest ones, and so is a single partial match that adds a word the person did not say
// (a deadlift is not a Romanian deadlift, dips are not assisted dips): that comes back as a question with its id. Nothing is logged under a guess.
const SHORT: Record<string, string> = { rdl: 'romanian deadlift', ohp: 'overhead press', db: 'dumbbell', bb: 'barbell', calves: 'calf' };
const MODIFIERS = ['assisted', 'romanian', 'incline', 'decline', 'machine', 'dumbbell', 'cable', 'smith', 'leverage'];
// singular for an exercise word, also the short ones ("ups", "dips"); the same rule on both sides, so only the match matters
const oneOf = (w: string): string => (w.length > 4 && /(oes|ches|shes|sses|xes)$/.test(w) ? w.slice(0, -2) : w.length > 2 && w.endsWith('s') && !/(ss|us)$/.test(w) ? w.slice(0, -1) : w);
const nameWords = (x: Json): string[] => fold(x).replace(/[^a-z0-9]+/g, ' ').trim().split(' ').filter(Boolean).flatMap((w) => (SHORT[w] ? SHORT[w].split(' ') : [w])).map(oneOf);
const findExercise = (ex: Record<string, Json>, said: Json): string => {
  const t = str(said, 80);
  if (!t) fail('Say which exercise: its id or its name.');
  if (ex[t]) return t;
  const qw = nameWords(t), q = qw.join('');
  const all = Object.entries(ex).map(([id, e]) => ({ id, name: String(e.name || id), w: nameWords(e.name || id), k: nameWords(e.name || id).join(''), ik: nameWords(id).join('') }));
  const exact = all.filter((x) => x.k === q || x.ik === q);
  if (exact.length === 1) return exact[0].id;
  const within = exact.length ? exact : all.filter((x) => qw.length > 0 && qw.every((v) => x.w.includes(v)));
  const show = (l: { id: string; name: string }[]) => l.slice(0, 8).map((x) => x.id + ' (' + x.name + ')').join(', ');
  if (within.length === 1) {
    const extra = MODIFIERS.filter((m) => within[0].w.includes(m) && !qw.includes(m));
    if (exact.length || !extra.length) return within[0].id;
    fail('"' + t + '" could be ' + within[0].name + ' (' + within[0].id + '), which is ' + extra.join(' and ') + ': that is not what was said. Ask the person, then use its id. Nothing was saved.');
  }
  if (within.length > 1) fail('Several exercises fit "' + t + '": ' + show(within) + '. Use the id of the right one. Nothing was saved.');
  const near = all.map((x) => ({ ...x, s: qw.filter((v) => x.w.some((w) => w === v || (v.length > 3 && (w.startsWith(v) || v.startsWith(w))))).length })).filter((x) => x.s > 0).sort((a, b) => b.s - a.s);
  return fail('No exercise is called "' + t + '".' + (near.length ? ' Closest: ' + show(near) + '. Use one of these ids, or' : ' Call list_exercises, or') + ' create_exercise for a new one. Nothing was saved.');
};

const TOOLS: Tool[] = [
  {
    name: 'get_overview', title: 'Get overview', annotations: RO, inputSchema: obj({}),
    description: 'Start here. The person\'s profile (goal, days per week, session length, where they train), their weekly schedule, their training days, the last 5 sessions and how many notes wait for an answer.',
    run: async (db) => {
      const [root, ex, days, recent, notes] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db), db.list('yc/sessions/', { desc: true, limit: 5 }), db.list('yc/notes/', { desc: true, limit: 100 })]);
      const week = inWeek(root);
      return {
        profile: profileOut(root), schedule: readSchedule(root, days),
        training_days: byOrder(days).map((id) => ({ id, name: days[id].name, kind: days[id].kind || 'Other', exercises: (days[id].items || []).length, in_week: week.has(id) })),
        recent_sessions: recent.map((r) => { const s = sessionOut(r.path, r.data, ex, days, true); return { date: s.date, label: s.label, day: s.day, exercises: s.exercises.length, sets: s.exercises.reduce((n: number, e: Json) => n + e.sets.length, 0) }; }),
        notes_waiting: notes.filter((n) => (n.data.status || 'new') === 'new' && !n.data.reply).length,
        today: todayOf(root),
      };
    },
  },
  {
    name: 'get_plan', title: 'Get training plan', annotations: RO, inputSchema: obj({}),
    description: 'The training plan: every training day with its exercises (sets, reps, starting load in kg, rest, note, the weight step with where it comes from, and last_load, the weight of the last session: the heaviest one at which the working sets reached the planned reps, else the median working weight), whether it is in the week, the weekly schedule, and a check of the week: hard sets per muscle per week against the useful range for the person, sessions per muscle, minutes per day, and findings.',
    run: async (db, _a, ctx) => {
      const [root, ex, days] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db)]);
      const week = inWeek(root);
      const w = await loadWeights(db, root, ex);
      const chk = planCheckOut(root, days, ex, ctx.library ? await ctx.library() : { byId: new Map(), byName: new Map() });
      return { schedule: readSchedule(root, days), days: byOrder(days).map((id) => dayOut(id, days[id], ex, week, w)), ...(chk ? { check: chk } : {}) };
    },
  },
  {
    name: 'list_exercises', title: 'List exercises', annotations: RO, inputSchema: obj({}),
    description: 'The person\'s exercises: id, name, body part, unit when the load is not counted in kg (stack = machine pin, bw = bodyweight reps, assist = assistance in kg, min = minutes), category when it is not strength, the weight step with where it comes from (set by the person, log: the smallest jump between weights they lifted, or usual for the equipment; empty for bodyweight and minutes) and their own note for the exercise.',
    run: async (db) => {
      const [root, ex] = await Promise.all([db.get('yc'), loadExercises(db)]);
      const w = await loadWeights(db, root, ex);
      return Object.entries(ex).map(([id, e]) => ({ id, name: e.name, group: e.group || 'Other', ...(e.unit && e.unit !== 'kg' ? { unit: e.unit } : {}), ...(e.category && e.category !== 'strength' ? { category: e.category } : {}), ...stepOut(w, id), note: e.my_note || null })).sort((a, b) => (a.name < b.name ? -1 : 1));
    },
  },
  {
    name: 'get_sessions', title: 'Get logged sessions', annotations: RO,
    inputSchema: obj({ from: { type: 'string', description: 'First date, YYYY-MM-DD. Optional.' }, to: { type: 'string', description: 'Last date, YYYY-MM-DD. Optional.' }, limit: { type: 'integer', description: 'How many sessions, newest first. Default 10, most 60.' }, detail: { type: 'boolean', description: 'true: every set as its own object with its set_id (what removing a set takes), and pace and speed for runs. Default false.' } }),
    description: 'Logged sessions with at least one done set, newest first. Per exercise, sets is one line in the order done: each set as reps@load ("8@60, 8@60, 7@60"), reps alone for bodyweight, "12min 2.1km" for time and distance; warmup, drop or test stands in front of a set that is not a working set, rir2 means 2 reps in reserve, and a note follows in quotes. unit is given once per exercise when the load is not kg (stack = machine pin, assist = assistance kg, bw = bodyweight, min = minutes). With detail, at most 15 sessions come back, and a last line says how to get the earlier ones.',
    run: async (db, a) => {
      if (a.from != null && !isDate(a.from)) fail('from must be YYYY-MM-DD.');
      if (a.to != null && !isDate(a.to)) fail('to must be YYYY-MM-DD.');
      const [ex, days, rows] = await Promise.all([loadExercises(db), loadDays(db), db.list('yc/sessions/', { desc: true, limit: int(a.limit, 1, 60, 10), gte: a.from, lte: a.to ? a.to + '~z' : undefined })]);
      const detail = a.detail === true;
      // a session with no done set (a started or emptied one) says nothing
      const all = rows.map((r) => sessionOut(r.path, r.data, ex, days, detail)).filter((s) => s.exercises.length);
      // a set as its own object costs about 140 characters: detail stops at 15 sessions or a size budget, and says how to go on
      let size = 0, shown = all.length;
      if (detail) { shown = Math.min(all.length, 15); for (let i = 0; i < shown; i += 1) { size += text(all[i]).length; if (size > SESSIONS_BUDGET && i > 0) { shown = i; break; } } }
      if (shown >= all.length) return all;
      const last = all[shown - 1].date as string;
      const before = new Date(Date.parse(last + 'T00:00:00Z') - 864e5).toISOString().slice(0, 10);
      return [...all.slice(0, shown), { note: 'Showing the ' + shown + ' newest of ' + all.length + ' sessions found. For earlier ones ask again with to: ' + before + '.' }];
    },
  },
  {
    name: 'get_exercise_history', title: 'Get exercise history', annotations: RO,
    inputSchema: obj({ exercise_id: { type: 'string' }, limit: { type: 'integer', description: 'Sessions to look back through, newest first. Default 20, most 60.' } }, ['exercise_id']),
    description: 'How one exercise went over time: per session the best working set (load, reps, estimated one-rep max for loaded lifts) and the number of working sets.',
    run: async (db, a) => {
      const id = str(a.exercise_id, 80);
      const ex = await loadExercises(db);
      if (!ex[id]) fail('Unknown exercise_id "' + id + '". Call list_exercises.');
      const unit = ex[id].unit || 'kg';
      const rows = await db.list('yc/sessions/', { desc: true, limit: 200 });
      const out: Json[] = [];
      for (const r of rows) {
        const sets = Object.values(r.data.sets || {}).filter((st: Json) => st.ex === id);
        const best = bestSet(sets as Json[], unit);
        if (best) out.push({ date: r.data.date, working_sets: (sets as Json[]).filter((st) => isDone(st) && isWork(st)).length, best });
        if (out.length >= int(a.limit, 1, 60, 20)) break;
      }
      return { exercise: ex[id].name, unit, sessions: out };
    },
  },
  {
    name: 'get_notes', title: 'Get notes', annotations: RO,
    inputSchema: obj({ only_waiting: { type: 'boolean', description: 'Only notes without an answer. Default true.' }, date: { type: 'string', description: 'Only notes written on this day, YYYY-MM-DD. Optional.' }, limit: { type: 'integer', description: 'Default 20, most 100.' } }),
    description: 'Notes the person wrote to their coach during sessions (about an exercise or the whole session).',
    run: async (db, a) => {
      const rows = await db.list('yc/notes/', { desc: true, limit: 100 });
      const only = a.only_waiting !== false;
      if (a.date != null && !isDate(a.date)) fail('date must be YYYY-MM-DD.');
      return rows.filter((r) => !a.date || r.data.date === a.date).filter((r) => !only || (!r.data.reply && (r.data.status || 'new') === 'new')).slice(0, int(a.limit, 1, 100, 20))
        .map((r) => ({ note_id: idOf(r.path), date: r.data.date, about: r.data.about_label || r.data.about, text: r.data.text, status: r.data.status || 'new', reply: r.data.reply || null }));
    },
  },
  {
    name: 'create_exercise', title: 'Create exercise', annotations: ADD,
    inputSchema: obj({ name: { type: 'string' }, group: { type: 'string', enum: GROUPS }, unit: { type: 'string', enum: UNITS, description: 'kg weights, stack machine pin, bw bodyweight reps, assist assistance kg, min minutes.' }, weight_step: { type: 'number', description: 'The smallest jump in weight at their gym, e.g. 2.3. Leave out for the usual jump.' } }, ['name']),
    description: 'Adds a new exercise to the exercise list. Returns its id (the existing one if the name is already there).',
    run: async (db, a) => {
      const name = str(a.name, 60);
      if (!name || !slug(name)) fail('Give the exercise a name.');
      const ex = await loadExercises(db);
      const found = Object.entries(ex).find(([, e]) => String(e.name).trim().toLowerCase() === name.toLowerCase());
      if (found) return { id: found[0], created: false };
      let id = slug(name);
      for (let n = 2; ex[id]; n += 1) id = slug(name) + '-' + n;
      const unit = UNITS.includes(a.unit) ? a.unit : 'kg';
      await db.put('yc/exercises/' + id, { name, group: GROUPS.includes(a.group) ? a.group : 'Other', category: unit === 'min' ? 'cardio' : 'strength', unit, better: unit === 'assist' ? 'lower' : 'higher', per_side: false, rest_s: unit === 'stack' ? 75 : 90, shoulder: null, library_id: null, ...(Number(a.weight_step) > 0 && Number(a.weight_step) <= 100 ? { inc: Math.round(Number(a.weight_step) * 100) / 100 } : {}) });
      return { id, created: true };
    },
  },
  {
    name: 'save_training_day', title: 'Save training day', annotations: WR,
    inputSchema: obj({
      id: { type: 'string', description: 'An existing day id to replace. Leave out to create a new day.' }, name: { type: 'string' }, kind: { type: 'string', enum: KINDS }, focus: { type: 'string', description: 'A few words, e.g. "Chest and triceps".' },
      exercises: { type: 'array', maxItems: 12, description: 'The whole list of exercises for the day, in order, at most 12. It replaces the old list.', items: obj({
        exercise_id: { type: 'string' }, sets: { type: 'integer', description: '1 to 8.' }, reps: { type: 'string', description: 'Needed. Text, e.g. "8", "8 to 10", "10 per arm", "max", "30 s".' },
        progress: { type: 'string', enum: PROGRESS, description: 'How the weight moves from the last working weight, worked out here from the log: auto (the app picks the next weight from the last sessions, the same as an empty target_kg), up (one weight step heavier; for assistance exercises one step less assistance), hold (the same weight) or down (one step lighter; for assistance exercises one step more assistance). With up, hold or down no target_kg is needed and the result says which weight was saved.' },
        target_kg: { type: 'string', description: 'Load in kg as a plain number in text, e.g. "60", or "". Empty lets the app suggest the next weight from the last sessions. A number is moved to the nearest weight the person can load (their last working weight plus or minus whole steps) when the step is known from their setting or their log; the result says what was saved. A load set here replaces the app\'s suggestion until the next session is logged.' }, rest_s: { type: 'integer' }, note: { type: 'string', description: 'One short coaching cue.' },
        superset: { type: 'string', description: 'A short label such as "A". Exercises next to each other with the same label are done as a superset: one set of each in turn, rest after the round. Leave it out for a normal exercise.' },
        warmup: { type: 'boolean', description: 'true for a warm-up exercise (a mobility drill, easy cardio): its sets are not working sets and get no next weight. Left out: an exercise that is already in the day keeps what it was.' },
      }, ['exercise_id', 'sets', 'reps']) },
    }, ['name', 'exercises']),
    description: 'Create a training day or replace an existing one (name, kind, focus and the whole exercise list). The exercise list given replaces the old one. A value that does not fit (more than 12 exercises, sets above 8, no reps, rest above 600 s, a note over 140 characters) is refused with the reason, not changed. A day the app changed in the meantime is not overwritten. A new day is not part of the week until the schedule includes it.',
    run: async (db, a, ctx) => {
      const [root, ex, days] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db)]);
      const name = str(a.name, 40);
      if (!name) fail('Give the day a name.');
      if (!Array.isArray(a.exercises) || !a.exercises.length) fail('A day needs at least one exercise.');
      if (a.exercises.length > 12) fail('A day holds at most 12 exercises and ' + a.exercises.length + ' were sent. Nothing was saved; split it into two days or drop some.');
      const w = await loadWeights(db, root, ex);
      const weights: Json[] = []; // what was done with each weight that was asked for, so the AI can tell the person
      const items = a.exercises.map((it: Json, k: number) => {
        if (!it || typeof it !== 'object') fail('Exercise ' + (k + 1) + ' has to be an object with exercise_id, sets and reps.');
        const exId = str(it && it.exercise_id, 80);
        if (!ex[exId]) fail('Unknown exercise_id "' + exId + '". Call list_exercises or create_exercise.');
        // nothing is cut or changed quietly: a value that does not fit is refused, with the exercise it belongs to
        const at = 'Exercise ' + (k + 1) + ' (' + ex[exId].name + '): ';
        const sets = Number(it.sets);
        if (!Number.isInteger(sets) || sets < 1 || sets > 8) fail(at + 'sets has to be a whole number from 1 to 8. Nothing was saved.');
        const reps = str(it.reps, 200);
        if (!reps) fail(at + 'reps is needed, as text like "8" or "8 to 10". Nothing was saved.');
        if (reps.length > 20) fail(at + 'reps is at most 20 characters. Nothing was saved.');
        const rest = it.rest_s == null || it.rest_s === '' ? 90 : Number(it.rest_s);
        if (!Number.isInteger(rest) || rest < 0 || rest > 600) fail(at + 'rest_s has to be a whole number of seconds from 0 to 600. Nothing was saved.');
        if (it.note && String(it.note).trim().length > 140) fail(at + 'note is at most 140 characters, one short cue. Nothing was saved.');
        let target = str(it.target_kg, 20);
        const move = PROGRESS.includes(it.progress) ? it.progress : '';
        const step = w.step(exId), last = w.last(exId, it.reps);
        const assist = ex[exId].unit === 'assist'; // heavier there means less help
        if (move === 'auto') target = '';
        else if (move && (!step || last == null)) {
          weights.push({ exercise_id: exId, progress: move, target_kg: target, note: 'No working weight in the last ' + STEP_SESSIONS + ' sessions to move from, so ' + (target ? 'target_kg was kept.' : 'the app suggests the weight.') });
        } else if (move && step) {
          const to = move === 'hold' ? last! : (move === 'up') !== assist ? last! + step.inc : Math.max(0, last! - step.inc);
          target = String(round2(to));
          weights.push({ exercise_id: exId, progress: move, last_load: last, weight_step: step.inc, weight_step_from: step.from, target_kg: target });
        } else if (target && /^\d+([.,]\d+)?$/.test(target.trim()) && step && step.from !== 'usual' && last != null) {
          const asked = Number(target.trim().replace(',', '.'));
          const to = round2(Math.max(0, last + Math.round((asked - last) / step.inc) * step.inc));
          if (to !== asked) { weights.push({ exercise_id: exId, asked_kg: asked, target_kg: String(to), last_load: last, weight_step: step.inc, weight_step_from: step.from, note: 'Moved to the nearest weight the person can load.' }); target = String(to); }
        }
        const was = ((days[str(a.id, 40)] || {}).items || []).find((o: Json) => o && o.ex === exId);
        const warm = it.warmup === true || (it.warmup !== false && !!was && was.kind === 'warmup'); // a day replaced without the flag keeps the warm-ups the person marked
        return { ex: exId, order: k + 1, sets, reps, target, target_at: was && was.target_at && String(was.target == null ? '' : was.target) === String(target == null ? '' : target) ? was.target_at : todayOf(root), rest_s: rest, note: it.note ? str(it.note, 140) : null, group: it.superset ? str(it.superset, 8) : '', ...(warm ? { kind: 'warmup' } : {}) } as Json;
      });
      // a superset is two or more exercises next to each other; a lone label is dropped, and a label reused further down becomes its own group
      const used = new Set<string>();
      for (let i = 0; i < items.length;) {
        const g = items[i].group;
        let j = i + 1;
        while (g && j < items.length && items[j].group === g) j += 1;
        if (g && j - i >= 2) {
          let n = g;
          for (let c = 2; used.has(n); c += 1) n = g.slice(0, 6) + c;
          used.add(n);
          for (let k = i; k < j; k += 1) items[k].group = n;
        } else for (let k = i; k < j; k += 1) delete items[k].group;
        i = j;
      }
      let id = str(a.id, 40);
      if (id && !days[id]) fail('Unknown day id "' + id + '". Call get_plan, or leave id out to create a new day.');
      if (!id) { let n = 1; while (days['day-' + n]) n += 1; id = 'day-' + n; }
      const old = days[id] || { order: Object.values(days).reduce((m: number, d: Json) => (d.adhoc ? m : Math.max(m, d.order || 0)), 0) + 1 };
      const doc = { ...old, name, kind: KINDS.includes(a.kind) ? a.kind : old.kind || 'Other', focus: str(a.focus, 80, old.focus || ''), items };
      if (days[id]) {
        // the day is merged in, so what the app keeps on it stays; and if the app changed it since it was read here, nothing is overwritten
        if (JSON.stringify(await db.get('yc/templates/' + id)) !== JSON.stringify(days[id])) fail('That day was changed in the app a moment ago. Read the plan again and send the day again. Nothing was saved.');
        await db.patch('yc/templates/' + id, { name: doc.name, kind: doc.kind, focus: doc.focus, items });
      } else {
        await db.ensure('yc/templates/' + id, doc);
        const got = await db.get('yc/templates/' + id);
        if (!got || got.name !== name || (got.items || []).map((x: Json) => x.ex).join() !== items.map((x: Json) => x.ex).join()) fail('Another day was created at the same moment. Try again.');
      }
      const chk = planCheckOut(root, { ...days, [id]: doc }, ex, ctx && ctx.library ? await ctx.library() : { byId: new Map(), byName: new Map() });
      return { saved: true, day: dayOut(id, doc, ex, inWeek(root), w), created: !days[id], ...(weights.length ? { weights } : {}), ...(chk ? { plan_check: chk } : {}) };
    },
  },
  {
    name: 'set_schedule', title: 'Set weekly schedule', annotations: WR,
    inputSchema: obj({
      mode: { type: 'string', enum: ['rotation', 'fixed'], description: 'rotation: on the chosen weekdays the day trained longest ago comes next; day_ids sets the order of days not trained yet. fixed: each weekday has its own day.' },
      weekdays: { type: 'array', items: { type: 'string', enum: WEEKDAYS }, description: 'rotation: the weekdays they can train.' },
      day_ids: { type: 'array', items: { type: 'string' }, description: 'rotation: day ids in the order they repeat.' },
      sessions_per_week: { type: 'integer', description: 'rotation: how many sessions a week, 1 to 7. With fewer than the weekdays given, the sessions are spread over those weekdays. Leave out to keep the number it has now; with none, every weekday given is trained.' },
      week: { type: 'object', description: 'fixed: weekday to day id, e.g. {"Mon":"day-1","Wed":"day-2"}. Leave a weekday out for rest.', additionalProperties: { type: 'string' } },
    }, ['mode']),
    description: 'Set which training days are in the week and when. The old schedule is kept so the person can undo it in the app, unless the schedule sent is the one already set. Without sessions_per_week a rotation keeps the number of sessions a week it had. The training days a week in About you follow the schedule, as they do in the app.',
    run: async (db, a) => {
      const [root, days] = await Promise.all([db.get('yc'), loadDays(db)]);
      const known = (id: string) => { if (!days[id]) fail('Unknown day id "' + id + '". Call get_plan.'); return id; };
      // "Thursday", "thu" and "Thu" are Thu; anything else is refused instead of being left out
      const weekday = (w: Json): string => { const x = String(w).trim(); const d = x.slice(0, 1).toUpperCase() + x.slice(1, 3).toLowerCase(); if (!WEEKDAYS.includes(d)) fail('"' + x + '" is not a weekday. Use Mon, Tue, Wed, Thu, Fri, Sat or Sun.'); return d; };
      const old = root && root.schedule && root.schedule.enabled ? root.schedule : null;
      let sc: Json;
      if (a.mode === 'rotation') {
        const wd = [...new Set((Array.isArray(a.weekdays) ? a.weekdays : []).map(weekday))].sort((x, y) => WEEKDAYS.indexOf(x as string) - WEEKDAYS.indexOf(y as string));
        const ids = (Array.isArray(a.day_ids) ? a.day_ids : []).map((x: Json) => known(str(x, 40)));
        if (!wd.length || !ids.length) fail('rotation needs weekdays and day_ids.');
        // not said: the number of sessions a week stays what it was (when it still fits the weekdays)
        const kept = old && old.mode === 'rotation' && Number(old.per_week) >= 1 && Number(old.per_week) <= wd.length ? Math.round(Number(old.per_week)) : 0;
        const per = a.sessions_per_week == null || a.sessions_per_week === '' ? kept : int(a.sessions_per_week, 1, 7, 0);
        sc = { enabled: true, mode: 'rotation', days: wd, rotation: ids, ...(per ? { per_week: per } : {}) };
      } else if (a.mode === 'fixed') {
        const week: Record<string, string> = {};
        WEEKDAYS.forEach((w) => { week[w] = ''; });
        if (a.week && typeof a.week === 'object') for (const [k, v] of Object.entries(a.week)) if (v) week[weekday(k)] = known(str(v, 40));
        if (!Object.values(week).some(Boolean)) fail('fixed needs at least one weekday with a day.');
        sc = { enabled: true, mode: 'fixed', week };
      } else fail('mode must be "rotation" or "fixed".');
      // The merge keeps keys it is not given, so a key the old document has and the new one lacks is set to null. A patch, not a whole
      // document: anything the app saved in between (settings, intro flags) stays.
      const blank = (was: Json, next: Json): Json => {
        if (!was || typeof was !== 'object' || Array.isArray(was) || !next || typeof next !== 'object' || Array.isArray(next)) return next;
        const out: Json = { ...next };
        for (const k of Object.keys(was)) out[k] = k in next ? blank(was[k], next[k]) : null;
        return out;
      };
      // compared without key order (the database keeps keys in its own order) and without empty keys
      const canon = (v: Json): string => JSON.stringify(v, (_k, x) => (x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.entries(x).filter(([, y]) => y != null).sort(([p], [q]) => (p < q ? -1 : 1))) : x));
      const same = (x: Json, y: Json) => canon(x || null) === canon(y || null);
      // the undo copy is the schedule being replaced, and only when this call changes it: the same schedule sent twice must not push the original out
      const keep = old && !same(old, sc) ? old : null;
      const n = scheduleDays(sc);
      const patch: Json = { schedule: blank(root && root.schedule, sc) };
      if (keep) patch.schedule_before = blank(root.schedule_before, keep);
      if (n && Number(((root && root.profile) || {}).days_per_week) !== n) patch.profile = { days_per_week: n }; // derived from the schedule, the way the app does
      if (!root) await db.ensure('yc', { app: 'yes-coach', schema: 1, created_at: Date.now() });
      await db.patch('yc', patch);
      return { saved: true, schedule: readSchedule({ schedule: sc }, days) };
    },
  },
  {
    name: 'answer_note', title: 'Answer note', annotations: WR,
    inputSchema: obj({ note_id: { type: 'string' }, reply: { type: 'string', description: 'A short answer in plain words. The person sees it under their note.' } }, ['note_id', 'reply']),
    description: 'Answer one of the person\'s notes. The reply appears under the note in their app and the note counts as read.',
    run: async (db, a) => {
      const id = str(a.note_id, 80);
      const path = 'yc/notes/' + id;
      const note = id && (await db.get(path));
      if (!note) fail('Unknown note_id. Call get_notes.');
      const reply = str(a.reply, 1500);
      if (!reply) fail('Write a reply.');
      await db.put(path, { ...note, reply, status: 'seen' });
      return { saved: true };
    },
  },
  {
    name: 'add_sets', title: 'Add sets to the log', annotations: LOG,
    inputSchema: obj({
      date: { type: 'string', description: 'YYYY-MM-DD, today or earlier. Leave out for today in the person\'s own time zone.' },
      exercises: { type: 'array', minItems: 1, maxItems: 15, description: 'One exercise or a whole workout: every exercise with its sets, in the order done.', items: obj({ exercise: { type: 'string', description: 'Its id, or its name as the person says it ("bench press").' }, sets: SETS_IN }, ['exercise', 'sets']) },
      session_id: { type: 'string', description: 'Only when the person did two sessions on one date: the session_id of the one to add to, e.g. 2026-10-08~day-1. Leave out to use the date\'s own session.' },
      day_id: { type: 'string', description: 'Only when no session exists on that date yet: the training day it belongs to. Leave out for a session without a plan day.' },
      request_id: { type: 'string', description: 'Optional, made by the client: the same id for a retry of the same request. A request_id that was saved before adds nothing and returns what it saved. Leave out when two identical sets were done on purpose and are sent as new.' },
    }, ['exercises']),
    description: 'Add done sets to the log, for one exercise or a whole workout at once, to a session that is there or to a new one for that date. Exercises are found by id or by name (plurals, hyphens and RDL, OHP, DB, BB are understood), so the exercise list is not needed to log; a name that fits none or several, or only fits an exercise with a word the person did not say (assisted, Romanian, incline, machine, dumbbell, cable, smith, leverage), comes back as a question with the ids and nothing is saved. Each set gets a set_id. A set cannot be edited afterwards: to correct one, remove it and add the right one.',
    run: async (db, a) => {
      const [root, ex, days] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db)]);
      const date: string = a.date || localToday(root) || fail(NO_TZ);
      if (!realDate(date)) fail(DATE_ERR);
      if (date > lastDay(root)) fail('Sets can only be added for today or earlier.');
      const rid = str(a.request_id, 80);
      const asked: Json[] = Array.isArray(a.exercises) && a.exercises.length ? a.exercises : [{ exercise: a.exercise ?? a.exercise_id, sets: a.sets }];
      if (asked.length > 15) fail('At most 15 exercises in one call.');
      const sid = a.session_id ? str(a.session_id, 80) : date;
      if (sid.slice(0, 10) !== date || (sid.length > 10 && sid[10] !== '~')) fail('session_id has to start with the date, like ' + date + ' or ' + date + '~day-1.');
      const dayId = a.day_id ? str(a.day_id, 40) : '';
      if (dayId && !days[dayId]) fail('Unknown day id "' + dayId + '". Call get_plan.');
      const path = 'yc/sessions/' + sid;
      // whole: a whole number; half: whole or half (8.5 reps)
      const num = (v: Json, what: string, lo: number, hi: number, whole = false, half = false): number | null => {
        if (v == null || v === '') return null;
        const n = Number(v);
        if (!Number.isFinite(n) || n < lo || n > hi || (whole && !Number.isInteger(n)) || (half && n * 2 !== Math.round(n * 2))) fail(what + ' has to be ' + (whole ? 'a whole number' : half ? 'a whole or half number (8 or 8.5)' : 'a number') + ' from ' + lo + ' to ' + hi + '.');
        return Math.round(n * 100) / 100;
      };
      // everything is checked before anything is written: one wrong name or number refuses the whole call
      const groups = asked.map((g: Json) => {
        const exId = findExercise(ex, g && g.exercise);
        const e = ex[exId];
        const who = asked.length > 1 ? e.name + ', ' : '';
        if (!Array.isArray(g.sets) || !g.sets.length) fail(who ? who + 'give at least one set.' : 'Give at least one set.');
        if (g.sets.length > 20) fail('At most 20 sets ' + (who ? 'for one exercise.' : 'in one call.'));
        const unit = e.unit || 'kg';
        const made = g.sets.map((raw: Json, i: number) => {
          const st = raw || {};
          const at = who + (who ? 'set ' : 'Set ') + (i + 1) + ': ';
          const reps = num(st.reps, at + 'reps', 1, 1000, false, true);
          const minutes = num(st.minutes, at + 'minutes', 0.1, 1000);
          if (unit === 'min' ? minutes == null : reps == null) fail(at + (unit === 'min' ? 'minutes are needed, because this exercise is counted in minutes.' : 'reps are needed.'));
          const out: Json = { kind: SET_KINDS.includes(st.type) ? st.type : 'work', reps, load: num(st.load, at + 'load', 0, 1000), minutes, rir: num(st.rir, at + 'rir', 0, 10, true), note: st.note ? str(st.note, 140) : null };
          const km = num(st.distance_km, at + 'distance_km', 0, 1000);
          const elev = num(st.altitude_gain_m, at + 'altitude_gain_m', 0, 20000);
          if (km != null) out.km = km;
          if (elev != null) out.elev = elev;
          if (st.where === 'outdoor' || st.where === 'treadmill') out.where = st.where;
          return out;
        });
        return { exId, e, unit, made };
      });
      // a new session starts like one the app starts; a past date is complete, today may still be going
      let doc = await db.get(path);
      // the same request_id again is a retry: what it saved is read back and nothing is added
      if (rid && doc) {
        const earlier = Object.entries(doc.sets || {}).filter(([, st]: [string, Json]) => st && st.request_id === rid).sort((x: Json, y: Json) => (x[1].order || 0) - (y[1].order || 0));
        if (earlier.length) {
          const out = sessionOut(path, doc, ex, days);
          const mine = new Set(earlier.map(([, st]: [string, Json]) => st.ex));
          return { added: 0, already_saved: true, note: 'This request_id was saved before: ' + earlier.length + ' sets. Nothing was added.', set_ids: earlier.map(([k]) => k), session: { ...out, exercises: out.exercises.filter((x: Json) => mine.has(x.exercise_id)) } };
        }
      }
      if (!doc) {
        const t = dayId ? days[dayId] : null;
        const now = Date.now();
        await db.ensure(path, { date, source: 'connector', template: dayId || null, split: t ? ({ Pull: 'Back', Push: 'Chest', Legs: 'Legs' } as Json)[t.kind] || t.name : 'Other', label: t ? t.name : 'workout', note: null, started_at: now, updated_at: now, ...(date < todayOf(root) ? { finished_at: now } : {}), sets: {} });
        doc = await db.get(path);
      }
      const now = Date.now();
      // Row keys stay exId_n, which the app reads. The number comes from a read, so two calls at once can pick the same one and one
      // merge overwrites the other. Each set carries this call's token; after writing, the session is read back (a moment later, so
      // a write that lands just after ours is seen) and every set whose key now holds someone else's set is written again under the
      // next free number, up to 3 rounds.
      const token = Math.random().toString(36).slice(2, 10) + now.toString(36);
      type Todo = { exId: string; e: Json; unit: string; m: Json; key?: string };
      const todo: Todo[] = groups.flatMap(({ exId, e, unit, made }: Json) => made.map((m: Json) => ({ exId, e, unit, m })));
      let current: Json = (doc && doc.sets) || {};
      let after: Json = doc || {};
      let pending: Todo[] = todo;
      for (let round = 0; round < 3 && pending.length; round += 1) {
        if (round) current = ((await db.get(path)) || {}).sets || {};
        const sets: Json = { ...current };
        const patch: Json = {};
        const nOf: Record<string, number> = {}, orderOf: Record<string, number> = {};
        pending.forEach((t) => {
          // the next free row for this exercise counts removed rows too, so a new set never lands on an old key
          if (nOf[t.exId] === undefined) {
            nOf[t.exId] = Object.entries(sets).reduce((m, [k, st]: [string, Json]) => (st && st.ex === t.exId ? Math.max(m, parseInt(k.slice(t.exId.length + 1), 10) || 0, st.n || 0) : m), 0);
            orderOf[t.exId] = Object.values(sets).reduce((m: number, st: Json) => (st && st.ex === t.exId ? Math.max(m, st.order || 0) : m), 0) || Math.max(9999, ...Object.values(sets).map((st: Json) => (st && st.order) || 0)) + 100;
          }
          nOf[t.exId] += 1; orderOf[t.exId] += 1;
          t.key = t.exId + '_' + nOf[t.exId];
          patch[t.key] = { ex: t.exId, n: nOf[t.exId], order: orderOf[t.exId], ...t.m, done: true, at: now, ticked_at: now, unit: t.unit === 'kg' ? 'kg:' + (t.e.load_basis === 'per_side' ? 'per_side' : 'total') : t.unit, via: 'connector', wr: token, ...(rid ? { request_id: rid } : {}) };
        });
        await db.patch(path, { updated_at: now, sets: patch });
        await new Promise((r) => setTimeout(r, 120));
        after = (await db.get(path)) || {};
        pending = pending.filter((t) => !after.sets || !after.sets[t.key as string] || after.sets[t.key as string].wr !== token);
      }
      if (pending.length) {
        const say = (t: Todo) => t.e.name + ' ' + (t.m.reps ?? t.m.minutes) + (t.m.load != null ? '@' + t.m.load : '');
        fail('Some sets were not saved because another change to this session kept getting in the way: ' + pending.map(say).join(', ') + '. ' + (todo.length > pending.length ? 'The other sets of this call were saved. ' : 'None of this call was saved. ') + 'Send the sets above again.');
      }
      const added = todo.map((t) => t.key as string);
      const out = sessionOut(path, after, ex, days);
      const ids = new Set(groups.map((g: Json) => g.exId));
      return { added: added.length, set_ids: added, session: { ...out, exercises: out.exercises.filter((x: Json) => ids.has(x.exercise_id)) } };
    },
  },
  {
    name: 'remove_sets', title: 'Remove sets from the log', annotations: WR,
    inputSchema: obj({
      session_id: { type: 'string', description: 'The session, as listed with the logged sessions: a date like 2026-10-08, or 2026-10-08~day-1 when there were two on one date.' },
      set_ids: { type: 'array', maxItems: 50, items: { type: 'string' }, description: 'The set_id of each set to remove.' },
      exercise_id: { type: 'string', description: 'Instead of set_ids: remove every set of this exercise from the session.' },
    }, ['session_id']),
    description: 'Remove logged sets from one session, either the sets named by set_ids or all sets of one exercise. A removed set leaves the history and Progress at once. The result lists what was removed, with its numbers, so it can be added back.',
    run: async (db, a) => {
      const sid = str(a.session_id, 80);
      if (!realDate(sid.slice(0, 10)) || (sid.length > 10 && sid[10] !== '~')) fail('session_id looks like 2026-10-08, or 2026-10-08~day-1 when there were two sessions on one date.');
      const ids: string[] = Array.isArray(a.set_ids) ? a.set_ids.map((x: Json) => str(x, 90)).filter(Boolean) : [];
      const exId = str(a.exercise_id, 80);
      if (!ids.length && !exId) fail('Give set_ids, or an exercise_id to remove all its sets from the session.');
      if (ids.length && exId) fail('Give set_ids or exercise_id, not both.');
      const path = 'yc/sessions/' + sid;
      const [doc, ex, days] = await Promise.all([db.get(path), loadExercises(db), loadDays(db)]);
      if (!doc) fail('No session ' + sid + '. Call get_sessions for the session_id.');
      const live = (k: string): Json | null => { const st = (doc.sets || {})[k]; return st && st.ex && !st.removed ? st : null; };
      let keys: string[];
      if (ids.length) {
        const unknown = ids.filter((k) => !live(k));
        if (unknown.length) fail('No such set in this session: ' + unknown.join(', ') + '. Nothing was removed.');
        keys = [...new Set(ids)];
      } else {
        keys = Object.keys(doc.sets || {}).filter((k) => live(k) && live(k)!.ex === exId);
        if (!keys.length) fail('No sets of ' + (ex[exId] ? ex[exId].name : exId) + ' in this session.');
      }
      const now = Date.now();
      // the app's own way of taking a set away: unticked and flagged, in one merge step so a set added meanwhile stays
      await db.patch(path, { updated_at: now, sets: Object.fromEntries(keys.map((k) => [k, { done: false, removed: true, at: now }])) });
      const removed = keys.map((k) => { const st = (doc.sets || {})[k]; return { set_id: k, exercise_id: st.ex, exercise: exName(ex, st.ex), type: st.kind || 'work', reps: st.reps ?? null, load: st.load ?? null, minutes: st.minutes ?? null, ...runOut(st), rir: st.rir ?? null, note: st.note || null, was_done: isDone(st) }; });
      return { removed: removed.length, sets: removed, date: doc.date, session_id: sid };
    },
  },
  {
    name: 'search_foods', title: 'Search foods', annotations: RO,
    inputSchema: obj({
      query: { type: 'string', description: 'One or two plain words, Dutch or English, e.g. "gouda", "brown bread", "ei gekookt". Dutch compound words work: "brood" also finds "tarwebrood". It works best with the food itself: "cookie", "latte", "brood" and "pindakaas" as separate searches rather than "oat milk latte".' },
      type: { type: 'string', description: 'Optional food group to stay inside, as results show it: Bread, Cheese, Eggs, Dairy, Meat, Fish, Vegetables, Fruit, Grains, Spreads, Drinks, Meals and more.' },
      queries: { type: 'array', maxItems: 8, description: 'Several foods in one go, instead of query: one search each, e.g. [{"query":"tarwebrood bruin"},{"query":"goudse","type":"Cheese"}].', items: obj({ query: { type: 'string' }, type: { type: 'string' } }, ['query']) },
      limit: { type: 'integer', description: 'Results per search, 1 to 15. Default 8 for one search, 4 each for several.' },
    }),
    description: 'Search the NEVO (Dutch) and USDA food tables the app uses. Each result has a "food" id, its nutrients per 100 g, and the portions it can be given in (a slice, a piece) with grams for one. Foods the person logged before come first, marked yours, with the words they use for them and their own portion sizes; plain, common foods rank next. Rice, pasta, meat and eggs come both raw and cooked: each result says which (state), and the amount is the weight in that state. Drinks are in ml. When no food has every word, the result says so in note and lists the words it left out in not_matched: those foods are close, not exact, so the top one is worth checking against what was eaten, and a left-out word that is a food of its own is searched on its own. An empty result means nothing matched; one plain word in Dutch or English usually finds it, and a dish made of parts is searched part by part.',
    run: async (db, a, ctx) => {
      const many = Array.isArray(a.queries) && a.queries.length > 0;
      if (many && a.queries.length > 8) fail('At most 8 searches at once.');
      const asked = (many ? a.queries : [{ query: a.query, type: a.type }]).map((x: Json) => ({ query: str(x && x.query, 80), type: str(x && x.type, 40) }));
      if (asked.some((x: Json) => !x.query)) fail('Give a word to search for.');
      const [tables, root, mine] = await Promise.all([ctx.foods(), db.get('yc'), loadMine(db).catch(() => [] as Mine[])]);
      const fdb = withOwn(tables, mine);
      const cal = caloriesShown(root);
      const limit = int(a.limit, 1, 15, many ? 4 : 8);
      const most = many ? 4 : 6; // portions shown per food
      const sources = new Set<string>();
      const out = (it: Food, m?: Mine) => {
        const pt = portionsOf(fdb, it);
        const own = m ? Object.entries(m.portions).map(([label, grams]) => ({ label, grams, yours: true })) : [];
        // one portion per label (the first is the everyday one), the unit only when it is not grams, and where the sizes come from once per reply
        const labels = new Set<string>();
        const portions = [...own, ...pt.list].filter((x) => !labels.has(fold(x.label)) && !!labels.add(fold(x.label))).slice(0, most);
        const rough = !/^RIVM/.test(pt.source) && pt.list.length > 0;
        if (pt.list.length) sources.add(rough ? 'rough' : 'rivm');
        return { food: foodKey(it.src, it.ref), name: it.name, ...(it.alt ? { english: it.alt } : {}), type: it.type, ...(stateOf(it) ? { state: stateOf(it) } : {}), ...(it.unit && it.unit !== 'g' ? { unit: it.unit } : {}), per_100: macros(per(it, 100), cal), portions, ...(own.length ? { portions_are: 'the person\'s own portion sizes first' } : {}), ...(rough ? { rough_portions: true } : {}), ...(pt.sizes ? { size_varies: pt.sizes + ' Without a size from the person, one short question settles it; otherwise it stays an estimate.' } : {}), ...(m ? { yours: true, times_logged: m.n, said: Object.keys(m.aka) } : {}) };
      };
      const one = (x: { query: string; type: string }) => {
        const toks = wordsOf(x.query);
        const yours = mine.filter((m) => mineMatches(m, toks)).map((m) => [m, fdb.byKey.get(m.food)] as [Mine, Food | undefined])
          .filter((p): p is [Mine, Food] => !!p[1] && (!x.type || fold(p[1].type) === fold(x.type)))
          .sort((p, q) => q[0].n - p[0].n || q[0].last - p[0].last).slice(0, Math.min(5, limit));
        const taken = new Set(yours.map(([m]) => m.food));
        const plant = plantPhrase(x.query);
        const hits = searchFoods(tables, x.query, limit + taken.size, x.type).filter((it) => !taken.has(foodKey(it.src, it.ref)) && (!plant || sayPhrase(it, plant))).slice(0, limit - yours.length);
        if (!yours.length && !hits.length) {
          const l = looser(tables, x.query, limit, x.type);
          if (l) return { results: l.foods.map((it) => out(it)), ...(l.missing.length ? { not_matched: l.missing } : {}), note: 'Nothing matched every word; these match "' + l.words + '"' + (l.missing.length ? ', not "' + l.missing.join('", "') + '"' : '') + '. They are the closest foods, not an exact match. ' + (l.missing.length ? 'If ' + (l.missing.length > 1 ? 'those words are' : 'that word is') + ' another food in the dish (a topping, a drink, a filling), search it and log it as its own item; if it only describes the same food, pick the closest one and take its portion, not a different food. ' : '') + 'The portions shown are for the food as listed.' };
          return { results: [], note: 'Nothing matched' + (x.type ? ' in that group' : '') + '. One plain word in Dutch or English usually works. A dish made of parts (a sandwich with a topping, a latte with oat milk) is searched part by part and logged together as one meal. A product that is in neither table (a plant-based milk, a brand\'s bar) is saved from its label with save_custom_food.' };
        }
        return { results: [...yours.map(([m, it]) => out(it, m)), ...hits.map((it) => out(it))] };
      };
      const hidden = cal ? {} : { calories: 'Calories are hidden for this person: leave them out of your answer.' };
      const found = many ? { searches: asked.map((x: Json) => ({ query: x.query, ...(x.type ? { type: x.type } : {}), ...one(x) })) } : one(asked[0]);
      return { ...found, ...(sources.size ? { portions_are: 'Grams for one (ml when the food has unit ml). ' + (sources.has('rivm') ? 'RIVM household measures' : '') + (sources.size > 1 ? '; ' : '') + (sources.has('rough') ? 'with rough_portions: rough sizes for this kind of food' : '') + '.' } : {}), ...hidden };
    },
  },
  {
    name: 'get_food_day', title: 'Get food day', annotations: RO,
    inputSchema: obj({ date: { type: 'string', description: 'YYYY-MM-DD, today or earlier. Leave out for today in the person\'s own time zone.' } }),
    description: 'What the person ate on one day: every entry with its id, name, nutrients and items, the day totals, and their daily targets. An entry marked placeholder is a meal the person noted with one tap and no details; it has the time it was noted and counts for nothing in the totals.',
    run: async (db, a) => {
      if (badDate(a.date)) fail(DATE_ERR);
      const [root, early] = await Promise.all([db.get('yc'), a.date ? db.get('yc/food/' + a.date) : Promise.resolve(null)]);
      const date = a.date || localToday(root) || fail(NO_TZ);
      foodDate(date, root);
      return foodDayOut(date, a.date ? early : await db.get('yc/food/' + date), root);
    },
  },
  {
    name: 'log_meals', title: 'Log meals', annotations: LOG,
    inputSchema: obj({
      date: { type: 'string', description: 'YYYY-MM-DD, the day it was eaten: not in the future, not more than two years back. Leave out for today in the person\'s own time zone.' },
      request_id: { type: 'string', description: 'Optional, made by the client: the same id for a retry of the same request. A request_id that was saved before adds nothing and returns what it saved. Leave out when the same meal was eaten twice and is sent as new.' },
      meals: { type: 'array', minItems: 1, maxItems: 8, description: 'One entry per meal, in the order eaten. A whole day can go in one call.', items: obj({
        name: { type: 'string', description: 'The person\'s own words, short, e.g. "2 slices bread with egg, cheese and mustard". Optional for a single food.' },
        saved: { type: 'string', description: 'The id of one of the person\'s saved meals: logs it as it was saved. Use it instead of items.' },
        items: { type: 'array', minItems: 1, maxItems: 12, items: obj({
          name: { type: 'string', description: 'The food in the person\'s words, one or two plain words, e.g. "kaas", "banana". Enough for a food they logged before or one with exactly that name; no search is needed then.' },
          food: { type: 'string', description: 'Instead of name: the "food" id of a search result, e.g. "nevo:123".' },
          grams: { type: 'number', description: 'Amount in grams (millilitres for drinks). Use it when the person said a weight.' },
          portion: obj({ label: { type: 'string', description: 'A label from that food\'s "portions", including the person\'s own. Leave out for the food\'s everyday portion (a slice, a piece).' }, count: { type: 'number', description: 'How many of that portion. Default 1.' } }),
          estimated: { type: 'boolean', description: 'false only when the person said the exact weight. Default true: a guess or a typical portion.' },
          said: { type: 'string', description: 'The word the person used for this food, e.g. "kaas". It is remembered, so the next search for that word finds this food first.' },
        }) },
      }) },
    }, ['meals']),
    description: 'Save one or more meals to the person\'s food log. Each food is a name or a "food" id, plus grams or a portion; the app reads the nutrients from its tables, so there are no nutrient fields. A name is taken when it can only mean one food; otherwise nothing is saved and the closest foods come back with their ids and portions. A meal with several foods becomes one entry with its items inside; a meal with one food is a normal entry. A saved meal can be logged by its id. Foods are remembered for next time. Returns what was saved and the day totals.',
    run: async (db, a, ctx) => {
      if (badDate(a.date)) fail(DATE_ERR);
      if (!Array.isArray(a.meals) || !a.meals.length) fail('Give at least one meal.');
      if (a.meals.length > 8) fail('At most 8 meals in one go. Nothing was saved; send the rest in a second call.');
      const wantsSaved = a.meals.some((m: Json) => m && m.saved);
      // the remembered foods only improve things: when they can not be read, the meal is still logged
      let mineRead = true;
      const [tables, root, mine, savedAll, early] = await Promise.all([ctx.foods(), db.get('yc'), loadMine(db).catch(() => { mineRead = false; return [] as Mine[]; }), wantsSaved ? loadMeals(db) : Promise.resolve([] as Saved[]), a.date ? db.get('yc/food/' + a.date) : Promise.resolve(null)]);
      const fdb = withOwn(tables, mine);
      const date = a.date || localToday(root) || fail(NO_TZ);
      foodDate(date, root);
      const rid = str(a.request_id, 80);
      const path = 'yc/food/' + date;
      const old = a.date ? early : await db.get(path);
      // the same request_id again is a retry: what it saved is read back and nothing is added
      if (rid) {
        const earlier = foodEntries(old).filter(([, e]) => e.request_id === rid);
        if (earlier.length) {
          const cal0 = caloriesShown(root);
          const { entries: _x, ...dayTotals } = foodDayOut(date, old, root);
          return { already_saved: true, note: 'This request_id was saved before. Nothing was added.', saved: earlier.map(([id, e]) => entryOut(id, e, cal0)), day: { ...dayTotals, entries_today: foodEntries(old).length } };
        }
      }
      const mineBy = new Map(mine.map((m) => [m.food, m]));
      const uses = new Map<string, { name: string; said: Set<string>; times: number }>();
      const usedSaved = new Map<string, { sm: Saved; times: number }>();
      const note = (i: Item, said: string) => { const k = foodKey(i.src, i.ref); if (!fdb.byKey.has(k)) return; // only foods the tables know are remembered
         const u = uses.get(k) || { name: i.name, said: new Set<string>(), times: 0 }; u.times += 1; if (said) u.said.add(said); uses.set(k, u); };
      // foods given by name: each is looked up once, and the ones that need choosing come back together
      const cal = caloriesShown(root);
      const named = new Map<Json, Json>();
      const matched: Json[] = []; // which food each name became, so the AI can tell the person
      const open: string[] = [];
      a.meals.forEach((m: Json) => (Array.isArray(m && m.items) ? m.items : []).slice(0, 12).forEach((it: Json) => {
        if (!it || typeof it !== 'object' || it.food || !str(it.name, 80)) return;
        const said = str(it.name, 80);
        const r = foodByName(tables, fdb, mine, said);
        if (r.key) {
          // no amount said: one everyday portion ("a banana")
          named.set(it, { ...it, food: r.key, said: it.said || said, ...(Number(it.grams) > 0 || it.portion ? {} : { portion: { count: 1 } }) });
          matched.push({ said, food: r.key, name: (fdb.byKey.get(r.key) as Food).name });
          return;
        }
        open.push('"' + said + '": ' + (r.options.length ? r.options.map((f) => { const k = foodKey(f.src, f.ref); const own = mineBy.get(k); const ps = [...(own ? Object.entries(own.portions).map(([label, grams]) => ({ label, grams })) : []), ...portionsOf(fdb, f).list].slice(0, 3); const n100 = per(f, 100); return k + ' ' + f.name + ' (per 100 ' + f.unit + ': ' + (cal ? n100.kcal + ' kcal, ' : '') + n100.p + ' g protein)' + (ps.length ? ' [' + ps.map((x) => x.label + ' ' + x.grams + ' g').join(', ') + ']' : ''); }).join('; ') : 'nothing found, try one plain word'));
      }));
      if (open.length) fail('Nothing was saved. These foods need choosing: ' + open.join(' | ') + '. Send the meals again with "food" set to the right id for these; the other names can stay as they are.');
      const meals = a.meals.map((m: Json) => {
        if (m && m.saved) {
          const sm = savedAll.find((x) => x.id === str(m.saved, 60));
          if (!sm) fail('Unknown saved meal "' + str(m.saved, 60) + '". Read the person\'s saved meals to see their ids.');
          sm.items.forEach((i) => note(i, ''));
          usedSaved.set(sm.id, { sm: sm, times: (usedSaved.get(sm.id)?.times || 0) + 1 });
          return { name: str(m.name, 80) || sm.name, items: sm.items };
        }
        const raw = Array.isArray(m && m.items) ? m.items : [];
        if (raw.length > 12) fail('At most 12 foods in one meal. Nothing was saved; split it into two meals.');
        const items = raw.map((it: Json) => { const r = resolveItem(fdb, mineBy, named.get(it) || it); note(r.item, r.said); return r.item; });
        if (!items.length) fail('Each meal needs at least one food or a saved meal.');
        return { name: str(m && m.name, 80), items };
      });
      if (foodEntries(old).length + meals.length > 100) fail('That day already has a lot of entries. Read the day first.');
      const add: Record<string, Json> = {};
      let at = Date.now();
      meals.forEach((m: { name: string; items: Item[] }) => {
        add['e' + at.toString(36) + Math.random().toString(36).slice(2, 5)] = { ...entryOf(m.name, m.items, at), ...(rid ? { request_id: rid } : {}) };
        at += 1;
      });
      // the day is created only if it is missing, then the meals are merged in: two calls at once both keep their meals
      if (!old) await db.ensure(path, { date, entries: {} });
      const after = await db.patch(path, { entries: add });
      // remembering foods is best effort: the meal is already saved, so a hiccup here does not fail the call
      try {
        await Promise.all([mineRead ? learn(db, mine, uses) : Promise.resolve(), ...[...usedSaved.values()].map((u) => db.patch('yc/meals/' + u.sm.id, { n: u.sm.n + u.times, last: Date.now() }))]);
      } catch (e) { /* ignored */ }
      const day = foodDayOut(date, after, root);
      // the day's other entries are not repeated here: the totals say where the day stands
      const { entries: _all, ...dayTotals } = day;
      return { saved: Object.entries(add).map(([id, e]) => entryOut(id, e, cal)), ...(matched.length ? { matched } : {}), day: { ...dayTotals, entries_today: (_all || []).length } };
    },
  },
  {
    name: 'get_my_foods', title: 'Get my foods', annotations: RO, inputSchema: obj({}),
    description: 'The foods this person logged before, most used first, with the words they use for them and their own portion sizes, and the meals they saved with their foods and totals.',
    run: async (db) => {
      const [mine, meals, root] = await Promise.all([loadMine(db), loadMeals(db), db.get('yc')]);
      const cal = caloriesShown(root);
      return {
        foods: mine.sort((x, y) => y.n - x.n || y.last - x.last).slice(0, 40).map((m) => ({ food: m.food, name: m.name, said: Object.keys(m.aka), times_logged: m.n, portions: Object.keys(m.portions).length ? m.portions : null })),
        meals: meals.sort((x, y) => y.n - x.n || y.last - x.last).map((m) => savedOut(m, cal)),
        ...(cal ? {} : { calories: 'Calories are hidden for this person: leave them out of your answer.' }),
      };
    },
  },
  {
    name: 'save_my_food', title: 'Save my food', annotations: ADD,
    inputSchema: obj({
      food: { type: 'string', description: 'The "food" value of a search result, e.g. "nevo:723".' },
      said: { type: 'array', maxItems: 6, items: { type: 'string' }, description: 'Words the person uses for it, e.g. ["kaas","cheese"]. A search for these finds it first.' },
      portions: { type: 'array', maxItems: 6, description: 'The person\'s own portion sizes: a name and the grams of one, e.g. [{"label":"slice","grams":40}].', items: obj({ label: { type: 'string' }, grams: { type: 'number' } }, ['label', 'grams']) },
    }, ['food']),
    description: 'Remember which food the person means by a word, and their own portion sizes for it. A portion saved here is used when a meal is logged with that portion name. Saving again adds to what is there; a portion with the same name is replaced.',
    run: async (db, a, ctx) => {
      const fdb = await ctx.foods();
      const key = str(a.food, 40);
      const id = myId(key);
      const old = toMine(id, await db.get('yc/myfoods/' + id)) || undefined;
      const food = key.startsWith('own:') ? (old && old.own && old.food === key ? ownFood(old) : undefined) : fdb.byKey.get(key);
      if (!food) fail('Unknown food "' + key + '". Use the "food" value of a search result, like "nevo:123".');
      if (!old && (await loadMine(db)).length >= MINE_MAX) fail('The list of remembered foods is full.');
      const aka = newWords(old, (Array.isArray(a.said) ? a.said.slice(0, 6) : []).map(sayOf));
      const portions: Record<string, number> = {};
      const have = old ? Object.keys(old.portions).length : 0;
      for (const x of Array.isArray(a.portions) ? a.portions.slice(0, 6) : []) {
        const label = str(x && x.label, 30);
        const grams = round1(Number(x && x.grams));
        if (!label || !(grams > 0) || grams > 5000) fail('A portion needs a name and grams between 0.1 and 5000.');
        if (!(old && label in old.portions) && !(label in portions) && have + Object.keys(portions).length >= PORTIONS_MAX) fail('A food can have at most ' + PORTIONS_MAX + ' portion sizes.');
        portions[label] = grams;
      }
      const after = await upsertMine(db, id, key, food.name, { aka, portions }, old);
      return { saved: { food: key, name: food.name, said: Object.keys(numMap(after && after.aka, AKA_MAX, 40)), portions: numMap(after && after.portions, PORTIONS_MAX, 30) } };
    },
  },
  {
    name: 'save_custom_food', title: 'Save custom food', annotations: ADD,
    inputSchema: obj({
      name: { type: 'string', description: 'What the person calls it, e.g. "Mama\'s lasagne" or "Protein shake (Jumbo)".' },
      unit: { type: 'string', enum: ['g', 'ml'], description: 'g for foods, ml for drinks. All numbers below are per 100 of this unit. Default g.' },
      kcal_per_100: { type: 'number', description: 'Calories, 0 to 900.' },
      protein_per_100: { type: 'number', description: 'Grams of protein, 0 to 100.' },
      carbs_per_100: { type: 'number', description: 'Grams of carbohydrate, 0 to 100.' },
      fat_per_100: { type: 'number', description: 'Grams of fat, 0 to 100.' },
      source: { type: 'string', description: 'Where the numbers come from: the web address of the product page, or a short note such as "package label". Shown next to the food in the app.' },
      said: { type: 'array', maxItems: 6, items: { type: 'string' }, description: 'Other words the person uses for it. A search for these finds it first.' },
      portions: { type: 'array', maxItems: 6, description: 'The person\'s own portion sizes: a name and the grams (or ml) of one, e.g. [{"label":"scoop","grams":30}].', items: obj({ label: { type: 'string' }, grams: { type: 'number' } }, ['label', 'grams']) },
    }, ['name', 'kcal_per_100', 'protein_per_100', 'carbs_per_100', 'fat_per_100']),
    description: 'Save a food that is not in the NEVO or USDA tables (home-made, or a branded product) with its numbers per 100 g or 100 ml. The numbers are the ones on the package or on the maker\'s or a shop\'s product page, given by the person or read from that page when they ask for a product to be looked up. This does not search the internet and does not estimate: the numbers are saved as given, with where they come from. Saving the same name again replaces them. The food then comes first in food searches, marked yours, with a "food" id like "own:lasagne".',
    run: async (db, a) => {
      const name = str(a.name, 60);
      const slug = myId(name);
      if (!name || !slug) fail('Give the food a name with letters or numbers.');
      const u = a.unit === 'ml' ? 'ml' : 'g';
      const num = (v: Json, label: string, max: number): number => {
        const x = Number(v);
        if (v == null || v === '' || !Number.isFinite(x) || x < 0 || x > max) fail(label + ' per 100 ' + u + ' has to be a number from 0 to ' + max + '. Use the number on the label or product page, per 100 ' + u + '; a guess is not saved.');
        return round1(x);
      };
      const own: Own = { kcal: Math.round(num(a.kcal_per_100, 'Calories', 900)), p: num(a.protein_per_100, 'Protein', 100), c: num(a.carbs_per_100, 'Carbs', 100), f: num(a.fat_per_100, 'Fat', 100), u };
      if (own.p + own.c + own.f > 105) fail('Protein, carbs and fat together can not be more than 100 g in 100 ' + u + '. Check the numbers with the person.');
      const food = 'own:' + slug;
      const id = myId(food);
      const old = toMine(id, await db.get('yc/myfoods/' + id)) || undefined;
      if (!old && (await loadMine(db)).length >= MINE_MAX) fail('The list of the person\'s foods is full.');
      const aka = newWords(old, (Array.isArray(a.said) ? a.said.slice(0, 6) : []).map(sayOf));
      const portions: Record<string, number> = {};
      const have = old ? Object.keys(old.portions).length : 0;
      for (const x of Array.isArray(a.portions) ? a.portions.slice(0, 6) : []) {
        const label = str(x && x.label, 30);
        const grams = round1(Number(x && x.grams));
        if (!label || !(grams > 0) || grams > 5000) fail('A portion needs a name and an amount between 0.1 and 5000.');
        if (!(old && label in old.portions) && !(label in portions) && have + Object.keys(portions).length >= PORTIONS_MAX) fail('A food can have at most ' + PORTIONS_MAX + ' portion sizes.');
        portions[label] = grams;
      }
      const source = sourceOf(a.source);
      await upsertMine(db, id, food, name, { aka, portions, own, source: source || null }, old); // new numbers carry their own source: an old one is dropped
      // calories that do not fit the macros usually mean a per-serving number slipped in; saved all the same, with a note to check it
      const expect = Math.round(4 * own.p + 4 * own.c + 9 * own.f);
      const off = Math.abs(own.kcal - expect) > Math.max(60, 0.3 * Math.max(own.kcal, expect));
      return {
        saved: { food, name, unit: u, per_100: { kcal: own.kcal, protein_g: own.p, carbs_g: own.c, fat_g: own.f }, portions, ...(source ? { source } : {}) },
        replaced: !!(old && old.own),
        ...(off ? { check: 'Protein, carbs and fat add up to about ' + expect + ' kcal per 100 ' + u + ', but ' + own.kcal + ' was saved. Alcohol and fibre explain some difference; a per-serving number does not. Compare with the label before relying on it.' } : {}),
      };
    },
  },
  {
    name: 'save_meal', title: 'Save meal', annotations: WR,
    inputSchema: obj({
      name: { type: 'string', description: 'What the person calls it, e.g. "my usual breakfast". A saved meal with the same name is replaced.' },
      items: { type: 'array', minItems: 1, maxItems: 12, description: 'The foods, as for logging a meal.', items: obj({
        food: { type: 'string' }, grams: { type: 'number' }, portion: obj({ label: { type: 'string' }, count: { type: 'number' } }, ['label']), estimated: { type: 'boolean' },
      }, ['food']) },
      from_entry: obj({ date: { type: 'string', description: 'YYYY-MM-DD' }, entry_id: { type: 'string', description: 'The id of an entry in the food log.' } }, ['date', 'entry_id']),
    }, ['name']),
    description: 'Save a meal the person eats often, so it can be logged again with one tap in the app or by its id. Give the foods, or point at an entry already in the food log. The nutrients are worked out from the tables when it is saved.',
    run: async (db, a, ctx) => {
      const name = str(a.name, 60);
      if (!name) fail('Give the meal a name.');
      let items: Item[];
      let all: Saved[];
      let root: Json;
      if (a.from_entry) {
        if (!realDate(a.from_entry.date)) fail(DATE_ERR);
        let doc: Json;
        [doc, all, root] = await Promise.all([db.get('yc/food/' + a.from_entry.date), loadMeals(db), db.get('yc')]);
        const e = entryAt(doc, str(a.from_entry.entry_id, 60));
        items = (Array.isArray(e.items) ? e.items : e.src && e.g ? [{ src: e.src, ref: e.ref, name: e.name, g: e.g, u: e.u, kcal: e.kcal, p: e.p, c: e.c, f: e.f, est: e.est }] : []).slice(0, 12).map(cleanItem).filter(Boolean) as Item[];
        if (!items.length) fail('That entry has no foods to save: it was typed in by hand.');
      } else {
        const raw = Array.isArray(a.items) ? a.items : [];
        if (!raw.length) fail('Give the foods, or an entry to save.');
        if (raw.length > 12) fail('At most 12 foods in a saved meal.');
        const [fdb, mine, saved, rootDoc] = await Promise.all([ctx.foods(), loadMine(db), loadMeals(db), db.get('yc')]);
        all = saved;
        root = rootDoc;
        const mineBy = new Map(mine.map((m) => [m.food, m]));
        items = raw.map((it: Json) => resolveItem(withOwn(fdb, mine), mineBy, it).item);
      }
      const same = all.find((m) => fold(m.name) === fold(name));
      if (!same && all.length >= SAVED_MAX) fail('There are already ' + SAVED_MAX + ' saved meals.');
      const base = slug(name) || 'meal';
      let id = same ? same.id : base;
      if (!same) for (let n = 2; all.some((m) => m.id === id); n += 1) id = base + '-' + n;
      await db.put('yc/meals/' + id, { name, items, ...sumItems(items), n: same ? same.n : 0, last: Date.now() });
      return { saved: savedOut({ id, name, items, n: same ? same.n : 0, last: Date.now() }, caloriesShown(root)), replaced: !!same };
    },
  },
  {
    name: 'remove_saved', title: 'Remove saved food or meal', annotations: WR,
    inputSchema: obj({
      food: { type: 'string', description: 'The "food" value of a remembered food, to forget it.' },
      meal: { type: 'string', description: 'The id of a saved meal, to remove it.' },
    }),
    description: 'Forget one remembered food (its words and portion sizes) or remove one saved meal, for when the person asks. Entries already in the food log stay as they are.',
    run: async (db, a) => {
      if (!!a.food === !!a.meal) fail('Give either a food or a meal, not both.');
      if (a.food) {
        const key = str(a.food, 40);
        const hit = toMine(myId(key), await db.get('yc/myfoods/' + myId(key)));
        if (!hit || hit.food !== key) fail('That food is not remembered.');
        await db.put('yc/myfoods/' + hit.id, { gone: true });
        return { removed: { food: hit.food, name: hit.name } };
      }
      const id = str(a.meal, 60);
      const hit = toSaved(id, await db.get('yc/meals/' + id));
      if (!hit) fail('No saved meal with that id.');
      await db.put('yc/meals/' + hit.id, { gone: true });
      return { removed: { meal: hit.id, name: hit.name } };
    },
  },
  {
    name: 'remove_food_entry', title: 'Remove food entry', annotations: WR,
    inputSchema: obj({ date: { type: 'string', description: 'YYYY-MM-DD of the entry.' }, entry_id: { type: 'string', description: 'The id of a food entry, as listed for that day.' } }, ['date', 'entry_id']),
    description: 'Remove one entry from the food log, for when the person asks or an entry was logged by mistake. The entry is gone from their day; it can be logged again.',
    run: async (db, a) => {
      if (!realDate(a.date)) fail(DATE_ERR);
      const path = 'yc/food/' + a.date;
      const id = str(a.entry_id, 60);
      const [doc, root] = await Promise.all([db.get(path), db.get('yc')]);
      const gone = entryAt(doc, id);
      // one merge step that empties this entry (the app skips empty entries), so an entry added meanwhile stays
      const after = await db.patch(path, { entries: { [id]: null } });
      return { removed: entryOut(id, gone, caloriesShown(root)), day: foodDayOut(a.date, after, root) };
    },
  },
];

// Arguments that have the wrong shape (a text where a list is expected) are said so, with the name of the argument, instead of failing
// somewhere inside. Only the shape is checked: numbers may come as text, and values outside a list of choices are handled by each tool.
const argError = (schema: Json, v: Json, at: string): void => {
  if (v == null || !schema || !schema.type) return;
  const bad = (what: string): never => fail('The argument "' + at + '" has to be ' + what + '.');
  if (schema.type === 'array') {
    if (!Array.isArray(v)) bad('a list');
    if (schema.items) (v as Json[]).slice(0, 50).forEach((x, i) => argError(schema.items, x, at + '[' + i + ']'));
  } else if (schema.type === 'object') {
    if (typeof v !== 'object' || Array.isArray(v)) bad('an object');
    for (const [k, sub] of Object.entries(schema.properties || {})) argError(sub, v[k], at ? at + '.' + k : k);
  } else if (schema.type === 'integer' || schema.type === 'number') {
    if (typeof v === 'boolean' || typeof v === 'object' || (typeof v === 'string' && !Number.isFinite(Number(v)))) bad('a number');
  } else if (schema.type === 'boolean') {
    if (typeof v !== 'boolean') bad('true or false');
  } else if (schema.type === 'string') {
    if (typeof v === 'object') bad('text');
  }
};

// ---------------------------------------------------------------- MCP over HTTP
const CORS = { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'authorization, content-type, mcp-protocol-version, mcp-session-id, accept', 'access-control-allow-methods': 'POST, GET, OPTIONS', 'access-control-expose-headers': 'www-authenticate' };
const reply = (body: Json, status = 200, extra: Record<string, string> = {}) => new Response(body == null ? null : JSON.stringify(body), { status, headers: { ...CORS, ...(body == null ? {} : { 'content-type': 'application/json' }), ...extra } });
const rpcOk = (id: Json, result: Json) => ({ jsonrpc: '2.0', id, result });
const rpcErr = (id: Json, code: number, message: string) => ({ jsonrpc: '2.0', id: id ?? null, error: { code, message } });

export const createHandler = (env: Env, f: typeof fetch = fetch) => {
  let foodsLoad: Promise<FoodDb> | null = null; // the food tables, fetched once per running copy of the function
  let libLoad: Promise<Library> | null = null;
  const ctx: Ctx = { foods: () => { if (!foodsLoad) foodsLoad = loadFoods(env, f).catch((e) => { foodsLoad = null; throw e; }); return foodsLoad; },
    library: () => { if (!libLoad) libLoad = loadLibrary(env, f).then((l) => { if (!l.byId.size) libLoad = null; return l; }); return libLoad; } };
  const seen = new Map<string, { id: string; until: number }>(); // token -> user, so a busy chat does not ask Supabase every time
  const who = async (token: string): Promise<string | null> => {
    if (token.length > 4096 || token.split('.').length !== 3) return null; // not a JWT: no need to ask Supabase
    const hit = seen.get(token);
    if (hit && hit.until > Date.now()) return hit.id;
    const r = await f(env.url + '/auth/v1/user', { headers: { apikey: env.anonKey, authorization: 'Bearer ' + token } }).catch(() => null);
    if (!r || !r.ok) return null;
    const u = await r.json().catch(() => null);
    if (!u || !u.id) return null;
    seen.set(token, { id: u.id, until: Date.now() + 60000 });
    if (seen.size > 500) seen.clear();
    return u.id;
  };
  const tzSeen = new Map<string, { tz: string; until: number }>();
  const dayLine = async (db: Db, userId: string): Promise<string> => {
    let tz = '';
    const hit = tzSeen.get(userId);
    if (hit && hit.until > Date.now()) tz = hit.tz;
    else {
      try { const root = await db.get('yc'); tz = root && root.settings && typeof root.settings.tz === 'string' ? root.settings.tz : ''; } catch (e) { tz = ''; }
      tzSeen.set(userId, { tz, until: Date.now() + 60000 });
      if (tzSeen.size > 500) tzSeen.clear();
    }
    return todayLine(tz);
  };
  const rpc = async (db: Db, m: Json, userId: string): Promise<Json | null> => {
    const id = m && m.id;
    if (!m || m.jsonrpc !== '2.0' || typeof m.method !== 'string') return rpcErr(id, -32600, 'Invalid request');
    if (id === undefined) return null; // a notification
    if (m.method === 'initialize') {
      const asked = m.params && m.params.protocolVersion;
      return rpcOk(id, { protocolVersion: PROTOCOLS.includes(asked) ? asked : PROTOCOLS[0], capabilities: { tools: { listChanged: false } }, serverInfo: { name: 'yes-coach', title: 'Yes Coach!', version: '0.1.0' }, instructions: INSTRUCTIONS + ' ' + (await dayLine(db, userId)) });
    }
    if (m.method === 'ping') return rpcOk(id, {});
    if (m.method === 'tools/list') return rpcOk(id, { tools: TOOLS.map(({ name, title, description, inputSchema, annotations }) => ({ name, title, description, inputSchema, annotations: { title, ...annotations } })) });
    if (m.method === 'tools/call') {
      const tool = TOOLS.find((t) => t.name === (m.params && m.params.name));
      if (!tool) return rpcErr(id, -32602, 'Unknown tool');
      try {
        const args = (m.params && m.params.arguments) || {};
        if (typeof args !== 'object' || Array.isArray(args)) fail('The arguments have to be an object with the names the tool lists.');
        argError(tool.inputSchema, args, '');
        const out = await tool.run(db, args, ctx);
        return rpcOk(id, { content: [{ type: 'text', text: text(out) }, { type: 'text', text: await dayLine(db, userId) }] });
      } catch (e) {
        return rpcOk(id, { content: [{ type: 'text', text: e instanceof ToolError ? e.message : 'Something went wrong. Try again.' }, { type: 'text', text: await dayLine(db, userId) }], isError: true });
      }
    }
    return rpcErr(id, -32601, 'Method not found');
  };
  return async (req: Request): Promise<Response> => {
    const { pathname } = new URL(req.url);
    if (req.method === 'OPTIONS') return reply(null, 204);
    // how an AI client finds out where to sign in (RFC 9728)
    if (pathname.endsWith('/.well-known/oauth-protected-resource')) return reply({ resource: env.publicUrl, authorization_servers: [env.url + '/auth/v1'], bearer_methods_supported: ['header'], resource_name: 'Yes Coach!' });
    if (req.method !== 'POST') return reply(rpcErr(null, -32000, 'Use POST'), 405, { allow: 'POST' });
    const token = (req.headers.get('authorization') || '').replace(/^Bearer\s+/i, '');
    const userId = token ? await who(token) : null;
    if (!userId) return reply(rpcErr(null, -32001, 'Sign in required'), 401, { 'www-authenticate': 'Bearer resource_metadata="' + env.publicUrl + '/.well-known/oauth-protected-resource"' });
    if (Number(req.headers.get('content-length') || 0) > 200000) return reply(rpcErr(null, -32600, 'Request too large'), 413);
    let body: Json;
    try { const raw = await req.text(); if (raw.length > 200000) return reply(rpcErr(null, -32600, 'Request too large'), 413); body = JSON.parse(raw); } catch (e) { return reply(rpcErr(null, -32700, 'Parse error'), 400); }
    const db = database(env, token, userId, f);
    if (Array.isArray(body) && body.length > 20) return reply(rpcErr(null, -32600, 'Too many requests in one batch'), 400);
    if (Array.isArray(body)) {
      const out = (await Promise.all(body.map((m) => rpc(db, m, userId)))).filter((x) => x !== null);
      return out.length ? reply(out) : reply(null, 202);
    }
    const out = await rpc(db, body, userId);
    return out ? reply(out) : reply(null, 202);
  };
};

if (typeof Deno !== 'undefined' && Deno.serve) {
  const url = Deno.env.get('SUPABASE_URL') as string;
  Deno.serve(createHandler({ url, anonKey: (Deno.env.get('YC_ANON_KEY') || Deno.env.get('SUPABASE_ANON_KEY')) as string, publicUrl: Deno.env.get('MCP_PUBLIC_URL') || url + '/functions/v1/mcp', siteUrl: Deno.env.get('YC_SITE_URL') || 'https://godellovbp.github.io/yes-coach/' }));
}
