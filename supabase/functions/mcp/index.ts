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

const PROTOCOLS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05']; // the newest first: it is what a client asking for an unknown version is answered with
// The build stamp in serverInfo.version, so the owner can see which code is live. Set it to the date of the change and a counter whenever this file changes.
const VERSION = '2026-12-23.4';
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const KINDS = ['Push', 'Pull', 'Legs', 'Other'];
const UNITS = ['kg', 'bw', 'stack', 'assist', 'min'];
const SET_KINDS = ['work', 'warmup', 'drop', 'test'];
const PROGRESS = ['auto', 'up', 'hold', 'down'];
const GROUPS = ['Chest', 'Back', 'Shoulders', 'Arms', 'Legs', 'Core', 'Other'];

const INSTRUCTIONS = [
  'Yes Coach! is a workout tracker. These tools read the signed-in person\'s own plan, log, notes and food log, and change their plan. Plan changes show up in their app at once.',
  'Reading: get_overview gives the profile, the logged body weight, the schedule, the day the app offers next and the latest sessions; get_plan every training day with weights and a check of the week; get_sessions and get_exercise_history the log; list_exercises the exercise ids.',
  'Changing the plan: edit_training_day changes one day, save_training_day replaces a day, set_schedule sets the week. Each answers with previous: save_training_day (a day) or set_schedule takes it to undo the change.',
  'Logging: add_sets logs a workout under the names the person says. A set cannot be edited: remove_sets takes the set_ids that add_sets and get_sessions detail give, then add the right one. Food: search_foods, log_meals, get_food_day, remove_food_entry; the app reads nutrients from its tables, so only foods and amounts are given.',
  'Loads and reps in the log are measured; one-rep maxes, suggested weights and food amounts marked estimated are estimates.',
  'A drink with plant milk is the drink plus that milk (a cappuccino with oat milk is coffee plus oat drink), not a milk drink plus more milk.',
  'Units: loads are kg, also for a person who counts in lb. stack is a machine pin number, assist is assistance in kg (less is progress), bw is reps only, min is minutes. Drinks are in ml.',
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
const int = (v: Json, lo: number, hi: number, d: number): number => { const n = v == null || v === '' ? NaN : Math.round(Number(v)); return Number.isFinite(n) ? Math.min(hi, Math.max(lo, n)) : d; };
const slug = (s: string): string => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 60);
const isDate = (v: Json): boolean => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v);
const today = (): string => new Date().toISOString().slice(0, 10);
class ToolError extends Error {}
class ChangedMeanwhile extends ToolError {} // a day was written by the app or another call between the read and the write here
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
    // a document with the moment it was last written, and a write that goes through only while that is still the last one (false: someone wrote in between)
    getAt: async (path: string): Promise<{ data: Json; updated_at: string } | null> => (await call('docs?' + new URLSearchParams({ select: 'data,updated_at', path: 'eq.' + path, limit: '1' }).toString()))[0] || null,
    putAt: async (path: string, at: string, data: Json): Promise<boolean> => {
      const rows = await call('docs?' + new URLSearchParams({ select: 'path', path: 'eq.' + path, updated_at: 'eq.' + at }).toString(), { method: 'PATCH', headers: { prefer: 'return=representation' }, body: JSON.stringify({ data, updated_at: new Date().toISOString() }) });
      return !!rows && rows.length > 0;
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
// keyed by id on an object with no prototype, so an id the AI sends such as "constructor" or "toString" is unknown, not a function
const byId = async (db: Db, prefix: string): Promise<Record<string, Json>> => Object.assign(Object.create(null), Object.fromEntries((await db.list(prefix)).map((r) => [idOf(r.path), r.data])));
const loadExercises = (db: Db) => byId(db, 'yc/exercises/');
const loadDays = (db: Db) => byId(db, 'yc/templates/');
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
// a schedule in the shape set_schedule takes, so the answer can be sent back as it is to restore it
const scheduleIn = (sc: Json): Json => sc.mode === 'rotation'
  ? { mode: 'rotation', weekdays: sc.days || [], day_ids: sc.rotation || [], sessions_per_week: Number(sc.per_week) >= 1 ? Number(sc.per_week) : (sc.days || []).length }
  : { mode: 'fixed', week: Object.fromEntries(Object.entries(sc.week || {}).filter(([, v]) => v)) };
const profileOut = (root: Json): Json => {
  const p = (root && root.profile) || {};
  const n = scheduleDays(root && root.schedule);
  return n ? { ...p, days_per_week: n } : p;
};
// The day the app offers next: the same code as the app (the week in schedhist.js), so both name the same workout. That is the first one planned
// from today on, or from tomorrow when something was trained today; with nothing planned at all, the next in the list. why says how it got there.
// logged: the sessions with a day, oldest first; done: whether a session has a done set. weeks: the documents of the weeks, by their Monday.
const nextDay = (root: Json, days: Record<string, Json>, logged: { date: string; template: string; done: boolean }[], today: string, weeks: Record<string, Json> = {}): Json | null => {
  const pick = (id: string, why: string) => ({ id, name: days[id].name, why });
  const done = logged.filter((s) => s.done);
  const c = { sc: SCHEDHIST.active(root && root.schedule, days), tpls: days, done: done.map((s) => ({ date: s.date, tpl: s.template })), weeks, today, how: root && root.settings && root.settings.on_replace === 'swap' ? 'swap' : 'on' };
  const p = SCHEDHIST.nextPlanned(c, done.some((s) => s.date === today) ? SCHEDHIST.addDays(today, 1) : today);
  if (!p) {
    const l = SCHEDHIST.nextInList(c);
    if (!l) return null;
    if (l.after) return pick(l.tpl, 'The day after ' + days[l.after].name + ' in the list.');
    const wd = String(days[l.tpl].weekday || '').slice(0, 3);
    return pick(l.tpl, wd === WEEKDAYS[(new Date(today + 'T00:00:00Z').getUTCDay() + 6) % 7] ? 'Set for ' + wd + '.' : 'The first day in the list.');
  }
  const wd = WEEKDAYS[(new Date(p.date + 'T00:00:00Z').getUTCDay() + 6) % 7];
  // a workout someone put on a date themselves: added there (Replace, Another workout) or moved to it. In a rolling order one of those has src.
  if (p.key.startsWith('add:') || p.src || ((weeks[SCHEDHIST.mondayOf(p.date)] || {}).moves || {})[p.key]) return pick(p.tpl, p.date === today ? 'Chosen for today.' : 'Put on ' + wd + ' by the person.');
  if (!c.sc) return pick(p.tpl, 'Set for ' + wd + '.');
  if (c.sc.mode === 'fixed') return pick(p.tpl, p.date === today ? 'Planned for today (' + wd + ').' : 'Next in the week: ' + wd + '.');
  const prev = done[done.length - 1], last = [...done].reverse().find((s) => s.template === p.tpl);
  if (prev && days[prev.template] && SCHEDHIST.replacedOn(weeks, prev.date, prev.template)) return pick(p.tpl, 'Rotation: next in the order after ' + days[prev.template].name + '.');
  return pick(p.tpl, last ? 'Rotation: trained longest ago (' + last.date + ').' : 'Rotation: not trained yet.');
};
const inWeek = (root: Json): Set<string> => {
  const sc = root && root.schedule;
  if (!sc || !sc.enabled) return new Set();
  return new Set(sc.mode === 'rotation' ? sc.rotation || [] : Object.values(sc.week || {}).filter(Boolean) as string[]);
};
const dayOut = (id: string, d: Json, ex: Record<string, Json>, week: Set<string>, w: Weights): Json => ({
  id, name: d.name, kind: d.kind || 'Other', focus: d.focus || '', in_week: week.has(id),
  exercises: (d.items || []).map((it: Json) => {
    const last = w.last(it.ex, it.reps, w.own(id, it.ex, it.reps)) ?? w.last(it.ex, it.reps), lb = (w.step(it.ex) || {} as Json).lb;
    return { exercise_id: it.ex, exercise: exName(ex, it.ex), ...stepOut(w, it.ex), last_load: kg2(last), ...(lb && last != null ? { last_load_lb: toLb(last) } : {}), sets: it.sets, reps: it.reps, target_kg: it.target || '', ...(lb ? { target_lb: textLb(it.target) } : {}), rest_s: it.rest_s, note: it.note || null, superset: it.group || null, ...(it.kind === 'warmup' ? { warmup: true } : {}) };
  }),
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

  // the muscles of a compound lift of your own, from its movement
  var PATTERN_MUSCLES = {
    knee: { quads: 1, glutes: 0.5 }, hinge: { hamstrings: 1, glutes: 1 }, hpush: { chest: 1, triceps: 0.5, front_delts: 0.5 },
    vpush: { front_delts: 1, side_delts: 0.5, triceps: 0.5 }, hpull: { back: 1, biceps: 0.5, rear_delts: 0.5 }, vpull: { back: 1, biceps: 0.5 },
  };
  // everything the check needs about one exercise. ex: { name, group, category, unit, primary, secondary, shoulder, library }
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

  // reps text: a range, a fixed number, max, or a time; per arm or leg doubles the work. Read in every language of the app: people type it
  // the way it is shown to them ("8 bis 12 pro Arm")
  function repsInfo(text) {
    var t = String(text == null ? '' : text).toLowerCase();
    var timed = /\d\s*(s|sec|secs|seconds|min|mins|minutes)\b/.test(t);
    var mins = t.match(/(\d+(\.\d+)?)\s*(min|mins|minutes)\b/);
    return { range: /\d+(\.\d+)?\s*(-|–|—|to|tot|bis|a|à)\s*\d+/.test(t), max: /m[aá]x|amrap/.test(t), timed: timed,
      perSide: /per (arm|leg|side|kant|been|braccio|gamba|lato)|each (arm|leg|side)|pro (arm|bein|seite)|por (brazo|pierna|lado)|par (bras|jambe|côté)/.test(t),
      minutes: mins ? Number(mins[1]) : null };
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
    vol_low: '{0} {1} sets a week, range {2} to {3}.',
    vol_low_time: '{0} {1} sets a week, range {2} to {3}, but your sessions are full.',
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
      var perMuscle = {}, mainSets = {}, compoundSets = {}, firstCompound = {}, sawCompound = false, orderFlag = null;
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
        if (x.unknown && !warm) add('error', 'unknown', [it.ex, d.name]);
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
      if (s < b[0]) add('warn', full ? 'vol_low_time' : 'vol_low', [MUSCLE_NAME[m], s, b[0], b[1]]);
      else if (s > b[1] * 1.25 && m !== 'glutes') add('info', 'vol_high', [MUSCLE_NAME[m], s, b[1]]); // more keeps helping a little; recovery, not growth, is the limit. Glutes are skipped: they get full credit from every squat and hinge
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
// PROGRESSION BEGIN: a copy of progression.js made by tools/sync_plancheck.py. Edit progression.js, then run python3 build.py.
const PROGRESSION: any = (() => { const module: any = { exports: {} };
// Progression: the weight and reps to suggest for the next session of one exercise, from what was logged before.
// Pure: no page, no storage. Used by the app (window.YC_PROGRESSION) and by tests/progression.test.mjs.
(function (root) {
  'use strict';

  // Reason lines. English templates; the app shows them as written and the translation tables carry the same text with {0}, {1}, {2}.
  var R = {
    up: '+{0}: all {1} sets reached {2} last time',
    less_help: '-{0}: all {1} sets reached {2} last time',
    up_one: '+{0}: your set reached {1} last time', // one set, so no 'all'
    less_help_one: '-{0}: your set reached {1} last time',
    at_limit: 'Same weight: your last sets were close to failure',
    short: 'Same weight again: not every set reached {0}',
    stuck: 'Stuck at {0}: same weight again',
    deload: 'Down to {0}: you missed reps at this weight three sessions in a row',
    rep_up: 'Same weight, aim for one more rep',
    back: 'Back after {0} days: same weight as last time',
    long_off: 'Down to {0}: {1} days since your last session',
    deload_help: 'More help, {0}: you missed reps at this weight three sessions in a row', // assistance goes up to make it easier
    long_off_help: 'More help, {0}: {1} days since your last session',
    fewer_sets: 'Same weight: last time you did {0} of {1} sets',
    max: 'Beat last time: {0} reps',
    bw_up: 'One more rep on each set',
    bw_load: 'You reached {0} reps on every set: add some weight',
    bw_assist: 'Under 5 reps two sessions in a row: try an assisted version (band or machine) to build up',
    big_jump: 'Same weight: the next step (+{0}) is a big one, so {1} reps on every set first'
  };

  var INC_DEFAULT = 2.5;
  var BARBELL = /barbell|ez-bar|trap bar|safety squat/i;

  var round2 = function (x) { return Math.round(x * 100) / 100; };
  var numStr = function (x) { return String(round2(x)); };
  var fill = function (tpl, args) { return tpl.replace(/\{(\d)\}/g, function (_, i) { return args[Number(i)]; }); };

  // Weights come in these steps. A log or an own step made in the other unit reads 5.51 lb (2.5 kg) or 2.27 kg (5 lb): take the nearest.
  var LB_STEPS = [1, 2.5, 5, 7.5, 10, 12.5, 15, 20, 25];
  var KG_STEPS = [0.5, 1, 1.25, 2, 2.5, 4, 5, 7.5, 10];
  function nearStep(g, steps) { return steps.reduce(function (b, x) { return Math.abs(x - g) < Math.abs(b - g) ? x : b; }); }
  var lbStep = function (g) { return nearStep(g, LB_STEPS); };
  var isOdd = function (v) { return Math.abs(v * 20 - Math.round(v * 20)) > 0.01; }; // no step anyone types or has: made in the other unit
  // the person's own step, or null
  function ownInc(ex) {
    var v = Number(ex.inc);
    if (!(v > 0)) return null;
    return isOdd(v) && ex.unit !== 'stack' ? nearStep(v, ex.lb ? LB_STEPS : KG_STEPS) : round2(v);
  }
  var plateOf = function (ex) { return Number(ex.minPlate) > 0 ? Number(ex.minPlate) : ex.lb ? 2.5 : 1.25; };
  // lifted with a bar and plates. plates: true, the person's own mark on an exercise that is not in the library
  var onBar = function (ex) { return ex.plates === true || BARBELL.test(String(ex.equipment || '')); };

  // The step for one exercise: an own setting wins, else the smallest usual jump for the kind of equipment.
  // ex: { inc, unit, load_basis, equipment, plates, name, group, minPlate, bar, lb }. minPlate: the smallest plate the person has (a bar goes up by two of them).
  // lb: the person works in pounds, and every number here (inc, minPlate, the loads) is in lb: dumbbells and cables go by 5 lb,
  // a bar by two of the smallest plates (2.5 lb, so 5), assistance by 10.
  function defaultInc(ex) {
    ex = ex || {};
    var own = ownInc(ex);
    if (own) return own;
    var lb = !!ex.lb;
    var plate = plateOf(ex);
    if (ex.unit === 'stack') return 1;
    if (ex.unit === 'assist') return lb ? 10 : 5;
    if (ex.unit === 'kg' && ex.load_basis === 'per_side') return plate;
    var eq = String(ex.equipment || '');
    if (/dumbbell|kettlebell/i.test(eq)) return lb ? 5 : 2;
    if (/cable/i.test(eq)) return lb ? 5 : 2.5;
    if (onBar(ex)) return round2(plate * 2);
    return lb ? 5 : INC_DEFAULT;
  }

  // The weights that exist, for a weight the rule makes up: { by, from }, every so much counted from a weight. On a bar that is what the
  // plates make (bar: its weight). In lb it is a multiple of the usual step, since the log may be kg. null: whole steps from the last weight.
  function gridOf(ex) {
    ex = ex || {};
    var unit = ex.unit || 'kg';
    if (unit === 'kg' && ex.load_basis !== 'per_side' && onBar(ex)) {
      var g = { by: round2(plateOf(ex) * 2), from: Number(ex.bar) > 0 ? Number(ex.bar) : ex.lb ? 45 : 20 };
      // also done with dumbbells, a cable or a light EZ-bar: then the bar is not the lightest weight there is (min). ownBar: the person chose the bar for this exercise
      if (!ex.ownBar && /dumbbell|kettlebell|ez-bar|cable|machine/i.test(String(ex.equipment || ''))) g.min = 0;
      return g;
    }
    return ex.lb && (unit === 'kg' || unit === 'assist') ? { by: defaultInc(ex), from: 0 } : null;
  }
  // a kg weight that is a whole or half number of pounds: it was logged in lb, before the person changed to kg
  function wasLb(x) { var p = (x / 0.45359237) * 2; return Math.abs(x * 4 - Math.round(x * 4)) > 0.01 && Math.abs(p - Math.round(p)) < 0.04; }

  // One step heavier (dir 1) or lighter (-1) than L, to a weight that exists. Counted from the grid in lb and for a weight that was logged in lb;
  // any other weight in kg is counted from itself: one the plates cannot make (61 on a 20 kg bar) says the person has a bar or plates the app
  // does not know. The 0.15 forgives a step or a weight that was rounded itself, and a step is never rounded away.
  var baseOf = function (L, grid, lb) { return grid && grid.from != null && (lb || wasLb(L)) ? Number(grid.from) : L; };
  var byOf = function (inc, grid) { return grid && Number(grid.by) > 0 ? Math.min(Number(grid.by), inc) : inc; };
  // the lightest weight to go down to: the bar, unless there is something lighter (min)
  var floorOf = function (L, grid) { var m = grid ? Number(grid.min != null ? grid.min : grid.from) : 0; return m > 0 && L >= m ? m : 0; };
  function oneStep(L, dir, inc, grid, lb) {
    var from = baseOf(L, grid, lb), by = byOf(inc, grid), n = (L + dir * inc - from) / by;
    var to = from === L ? round2(L + dir * inc) : round2(from + by * (dir > 0 ? Math.ceil(n - 0.15) : Math.floor(n + 0.15)));
    return dir > 0 ? to : Math.max(to, floorOf(L, grid));
  }

  // The step the log shows: the smallest gap between two neighbouring weights that were each used for two sets or more.
  // One set at an odd weight (a slip of the finger) proves nothing, and a gap wider than twice the usual jump is a jump over weights, not a step.
  // loads: the load of every working set, repeats included. usual: the jump that applies without this.
  function learnInc(loads, usual) {
    var count = {};
    (loads || []).forEach(function (x) { var v = Number(x); if (x != null && x !== '' && isFinite(v) && v >= 0) count[round2(v)] = (count[round2(v)] || 0) + 1; });
    var seen = Object.keys(count).filter(function (k) { return count[k] >= 2; }).map(Number).sort(function (a, b) { return a - b; });
    var best = null;
    for (var i = 1; i < seen.length; i += 1) {
      var g = round2(seen[i] - seen[i - 1]);
      if (g >= 0.25 && (best == null || g < best)) best = g;
    }
    if (best == null || (Number(usual) > 0 && best > 2 * Number(usual))) return null;
    return best;
  }

  // The step and where it comes from: 'set' (the person's own), 'log' (learned from what they lifted) or 'usual' (the kind of equipment).
  function resolveInc(ex, loads) {
    ex = ex || {};
    if (ownInc(ex)) return { inc: ownInc(ex), from: 'set' };
    var usual = defaultInc(ex);
    var unit = ex.unit || 'kg';
    var learned = unit === 'kg' || unit === 'stack' || unit === 'assist' ? learnInc(loads, usual) : null;
    if (learned != null && ex.lb && unit !== 'stack') learned = lbStep(learned);
    else if (learned != null && unit !== 'stack' && isOdd(learned)) learned = null; // 2.27 kg is 5 lb: it says nothing about the weights in kg
    return learned != null ? { inc: learned, from: 'log' } : { inc: usual, from: 'usual' };
  }

  // Plan reps: "8" or "10 per arm" is fixed, "8-12" is a range, "max" is as many as possible. Anything else gives null.
  // A range is read in every language of the app, since people type it the way it is shown: 8 tot 12, 8 bis 12, 8 a 12, 8 à 12.
  function parseReps(text) {
    var t = String(text == null ? '' : text).toLowerCase().replace(/,/g, '.').trim();
    if (!t) return null;
    if (/m[aá]x|amrap/.test(t)) return { mode: 'max' };
    var nums = (t.match(/\d+(\.\d+)?/g) || []).map(Number);
    if (!nums.length) return null;
    if (nums.length >= 2 && /^\s*\d+(\.\d+)?\s*(-|–|—|to|tot|bis|a|à)\s*\d+/.test(t)) {
      var lo = Math.min(nums[0], nums[1]), hi = Math.max(nums[0], nums[1]);
      return lo === hi ? { mode: 'fixed', n: lo } : { mode: 'range', lo: lo, hi: hi };
    }
    return { mode: 'fixed', n: nums[0] };
  }

  // extra reps before a jump that is more than 10% of the load
  function bigJumpReps(unit, plan, inc, load) {
    if ((unit !== 'kg' && unit !== 'assist') || plan.mode !== 'range' || !(load > 0) || !(inc > 0)) return 0;
    var pct = (inc / load) * 100;
    return pct > 10 ? Math.min(4, Math.max(1, Math.ceil((pct - 10) / 3))) : 0;
  }
  function daysBetween(a, b) {
    var pa = String(a).slice(0, 10).split('-').map(Number), pb = String(b).slice(0, 10).split('-').map(Number);
    return Math.round((Date.UTC(pb[0], pb[1] - 1, pb[2]) - Date.UTC(pa[0], pa[1] - 1, pa[2])) / 864e5);
  }

  var isWork = function (st) { return !!st && (st.kind == null || st.kind === 'work'); };
  var has = function (v) { return v != null && v !== '' && !isNaN(Number(v)); };

  // the load most sets were done at (ties go to the harder one)
  function modeLoad(sets, lowerIsHarder) {
    var count = {};
    sets.forEach(function (s) { count[s.load] = (count[s.load] || 0) + 1; });
    var best = null;
    Object.keys(count).forEach(function (k) {
      var v = Number(k);
      if (best == null || count[k] > count[best] || (count[k] === count[best] && (lowerIsHarder ? v < best : v > best))) best = v;
    });
    return best;
  }

  /* input: {
       unit:    'kg' | 'stack' | 'assist' | 'bw' | 'min'
       reps:    the plan's reps text
       sets:    planned number of sets
       inc:     step for one jump (see defaultInc)
       uw:      unit word shown after a weight ("kg", "pin", "lb")
       lb:      true when every load here (history, inc, grid) is in pounds
       grid:    the weights that exist (see gridOf); left out: whole steps from the last weight
       today:   'YYYY-MM-DD'
       target, targetAt: the plan's own target and the day it was set
       history: sessions of this exercise, newest first: [{ date, sets: [{ n, load, reps, rir, kind }] }]
       seen:    the last day this exercise was done, when that was in a workout that is not in history (see "The same exercise in another
                workout" in the app): time off counts from there
     }
     output: null when the rule has nothing to say (the screen then shows what it always did), else
       { load, reps, repsBySet, kind: 'up' | 'down' | 'same', delta, reason, lastLoad }  */
  function suggest(input) {
    var unit = input.unit || 'kg';
    if (unit === 'min') return null;
    var plan = parseReps(input.reps);
    if (!plan) return null;
    var hist = (input.history || []).map(function (s) { return { date: s.date, sets: (s.sets || []).filter(isWork) }; }).filter(function (s) { return s.sets.length; });
    if (!hist.length) return null;
    var s0 = hist[0];
    // a target the plan set after the last session is the plan's call, not the rule's
    if (String(input.target || '').trim() && (!input.targetAt || String(input.targetAt) > String(s0.date))) return null;

    var uw = input.uw || 'kg';
    var amt = function (x) { return numStr(x) + (uw ? ' ' + uw : ''); };
    var planned = Math.max(1, Number(input.sets) || s0.sets.length);
    var out = function (o) { o.lastLoad = o.lastLoad == null ? null : o.lastLoad; return o; };

    // ---- bodyweight: reps only
    if (unit === 'bw') {
      var last = s0.sets.slice().sort(function (a, b) { return a.n - b.n; });
      var rs = last.map(function (s) { return Number(s.reps) || 0; });
      // two sessions running with no set of 5 reps: say an assisted version exists
      var weak = hist.length >= 2 && hist.slice(0, 2).every(function (s) { return Math.max.apply(null, s.sets.map(function (x) { return Number(x.reps) || 0; })) < 5; });
      if (plan.mode === 'max') {
        var bestBw = Math.max.apply(null, rs);
        return out({ load: null, reps: bestBw + 1, repsBySet: null, kind: 'up', delta: 0, reason: weak ? R.bw_assist : fill(R.max, [bestBw + 1]) });
      }
      var topBw = plan.mode === 'range' ? plan.hi : plan.n;
      if (rs.length >= planned && rs.every(function (r) { return r >= topBw; })) {
        return out({ load: null, reps: topBw, repsBySet: null, kind: 'same', delta: 0, reason: fill(R.bw_load, [topBw]) });
      }
      var per = [];
      for (var i = 0; i < Math.max(planned, rs.length); i += 1) {
        var r0 = i < rs.length ? rs[i] : rs[rs.length - 1];
        per.push(Math.min(topBw, r0 + 1));
      }
      return out({ load: null, reps: per[0], repsBySet: per, kind: 'up', delta: 0, reason: weak ? R.bw_assist : R.bw_up });
    }

    // ---- loaded: kg, pin or assistance
    var assist = unit === 'assist';
    var loaded = function (s) { return { n: s.n, load: has(s.load) ? Number(s.load) : null, reps: has(s.reps) ? Number(s.reps) : 0, rir: has(s.rir) ? Number(s.rir) : null }; };
    var sess = hist.map(function (s) {
      var sets = s.sets.map(loaded).filter(function (x) { return x.load != null; });
      return { date: s.date, sets: sets };
    }).filter(function (s) { return s.sets.length; });
    if (!sess.length) return null;
    var inc = Number(input.inc) > 0 ? Number(input.inc) : INC_DEFAULT;
    var atOrAbove = function (s, L) { return s.sets.filter(function (x) { return assist ? x.load <= L : x.load >= L; }); };
    // the working sets themselves. A heavier set on top fills the number of sets, but its few reps are no miss at the working weight.
    var atLoad = function (s, L) { return s.sets.filter(function (x) { return x.load === L; }); };
    var lowTarget = plan.mode === 'range' ? plan.lo : plan.mode === 'fixed' ? plan.n : 0;
    var L = modeLoad(sess[0].sets, assist);
    var at = atOrAbove(sess[0], L), work = atLoad(sess[0], L);
    var seen = input.seen && String(input.seen) > String(sess[0].date) ? input.seen : sess[0].date;
    var days = daysBetween(seen, input.today || seen);
    // A new weight is one that exists (gridOf), and the reason names that same weight.
    var grid = input.grid || null;
    var by = byOf(inc, grid), from = baseOf(L, grid, input.lb);
    var onto = function (n) { return round2(from + n * by); };
    var nth = function (x) { return (x - from) / by; };
    // ten percent easier: the nearest weight that exists, at least one step away. L itself when there is nothing lighter (an empty bar)
    var easier = function () {
      if (assist) return onto(Math.max(Math.round(nth(L * 1.1)), Math.floor(nth(L) + 1e-6) + 1));
      var x = Math.max(onto(Math.min(Math.ceil(nth(L * 0.9) - 0.5 - 1e-6), Math.ceil(nth(L) - 1e-6) - 1)), floorOf(L, grid));
      return x > 0 && x < L ? x : L;
    };
    var repsFor = function (n) { return plan.mode === 'range' ? plan.lo : plan.mode === 'fixed' ? plan.n : n; };

    // ---- time off
    var back = easier();
    if (days > 28 && back !== L) {
      return out({ load: back, reps: repsFor(0), repsBySet: null, kind: 'down', delta: back - L, reason: fill(assist ? R.long_off_help : R.long_off, [amt(back), days]), lastLoad: L });
    }
    if (days >= 15) {
      return out({ load: L, reps: repsFor(0), repsBySet: null, kind: 'same', delta: 0, reason: fill(R.back, [days]), lastLoad: L });
    }

    // ---- max reps: beat last time at the same weight
    if (plan.mode === 'max') {
      var bestMax = Math.max.apply(null, at.map(function (x) { return x.reps; }));
      return out({ load: L, reps: bestMax + 1, repsBySet: null, kind: 'same', delta: 0, reason: fill(R.max, [bestMax + 1]), lastLoad: L });
    }

    var top = plan.mode === 'range' ? plan.hi : plan.n;
    var rirs = work.filter(function (x) { return x.rir != null; });
    var tooHard = rirs.length > 0 && rirs.reduce(function (a, x) { return a + x.rir; }, 0) / rirs.length < 1;
    var allTop = at.length >= planned && work.every(function (x) { return x.reps >= top; });
    var short = work.some(function (x) { return x.reps < lowTarget; });
    // a heavier weight tried first, missed, and then the sets done lighter: it took the place of a planned set, so the same weight comes again
    var lastWork = Math.max.apply(null, work.map(function (x) { return x.n; }));
    var tried = work.length < planned && at.some(function (x) { return x.load !== L && x.n < lastWork && x.reps < lowTarget; });

    if (allTop && !tried) {
      if (tooHard) return out({ load: L, reps: repsFor(0), repsBySet: null, kind: 'same', delta: 0, reason: R.at_limit, lastLoad: L });
      // a big jump (8 to 10 kg dumbbells is 25%): a few more reps first, about 1 for every 3% above 10%, at most 4.
      // Only for a range on kg or assistance, worked out here each time, nothing stored.
      var up = oneStep(L, assist ? -1 : 1, inc, grid, input.lb), step = Math.abs(up - L);
      if (!step) return out({ load: L, reps: top, repsBySet: null, kind: 'same', delta: 0, reason: fill(R.bw_load, [top]), lastLoad: L }); // no help left to take away
      var extra = bigJumpReps(unit, plan, step, L);
      if (extra && !work.every(function (x) { return x.reps >= top + extra; })) {
        var ordB = work.slice().sort(function (a, b) { return a.n - b.n; });
        var perB = [];
        for (var q = 0; q < Math.max(planned, ordB.length); q += 1) perB.push(Math.min(top + extra, (q < ordB.length ? ordB[q].reps : ordB[ordB.length - 1].reps) + 1));
        return out({ load: L, reps: perB[0], repsBySet: perB, kind: 'same', delta: 0, reason: fill(R.big_jump, [amt(step), top + extra]), lastLoad: L });
      }
      var reached = at.filter(function (x) { return x.reps >= top; }).length;
      return out({ load: up, reps: repsFor(0), repsBySet: null, kind: assist ? 'down' : 'up', delta: up - L, reason: reached === 1 ? fill(assist ? R.less_help_one : R.up_one, [amt(step), top]) : fill(assist ? R.less_help : R.up, [amt(step), reached, top]), lastLoad: L });
    }

    if (short || (allTop && tried)) {
      // sessions in a row that were short at this same weight
      var c = 0;
      for (var j = 0; j < sess.length; j += 1) {
        if (modeLoad(sess[j].sets, assist) !== L) break;
        if (!atLoad(sess[j], L).some(function (x) { return x.reps < lowTarget; })) break;
        c += 1;
      }
      if (c >= 3 && back !== L) {
        return out({ load: back, reps: repsFor(0), repsBySet: null, kind: 'down', delta: back - L, reason: fill(assist ? R.deload_help : R.deload, [amt(back)]), lastLoad: L });
      }
      return out({ load: L, reps: repsFor(0), repsBySet: null, kind: 'same', delta: 0, reason: c >= 2 ? fill(R.stuck, [amt(L)]) : fill(R.short, [lowTarget]), lastLoad: L });
    }

    if (at.length < planned) {
      return out({ load: L, reps: repsFor(0), repsBySet: null, kind: 'same', delta: 0, reason: fill(R.fewer_sets, [at.length, planned]), lastLoad: L });
    }

    // no short sets, not all at the top of the range: one more rep than last time
    if (plan.mode === 'range') {
      var ordered = work.slice().sort(function (a, b) { return a.n - b.n; });
      var per2 = [];
      for (var k = 0; k < Math.max(planned, ordered.length); k += 1) {
        var r1 = k < ordered.length ? ordered[k].reps : ordered[ordered.length - 1].reps;
        per2.push(Math.min(plan.hi, r1 + 1));
      }
      return out({ load: L, reps: per2[0], repsBySet: per2, kind: 'same', delta: 0, reason: R.rep_up, lastLoad: L });
    }
    return out({ load: L, reps: plan.n, repsBySet: null, kind: 'same', delta: 0, reason: fill(R.short, [plan.n]), lastLoad: L }); // not reached for fixed reps: a miss is already a short set
  }

  var api = { suggest: suggest, parseReps: parseReps, defaultInc: defaultInc, learnInc: learnInc, resolveInc: resolveInc, gridOf: gridOf, oneStep: oneStep, bigJumpReps: bigJumpReps, REASONS: R };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.YC_PROGRESSION = api;
})(typeof window !== 'undefined' ? window : this);
return module.exports; })();
// PROGRESSION END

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
// The app's own rule (progression.js: resolveInc, in the copy above). It asks for the kind of equipment, which the app reads from its exercise
// library; tests/parity.test.mjs keeps the lists below the same as that library.
const LIB_DUMBBELL = new Set('l02 l03 l16 l20 l22 l24 l26 l27 l30 l31 l32 l39 l40 l46 l47 l48 l49 l50 l069 l070 l071 l087 l090 l091 l095 l096 l100 l101 l102 l127 l130 l131 l133 l139 l141 l143 l144 l150 l151 l152 l153 l158 l159 l163 l173 l176 l178 l179 l180 l194 l195 l196 l198 l199 l211 l212 l215 l221 l238 l240 l259 l275 l276 l277 l278 l279 l280 l281 l282 l283'.split(' '));
const LIB_CABLE = new Set('l06 l07 l10 l14 l18 l23 l25 l28 l29 l34 l36 l37 l38 l54 l60 l61 l072 l073 l074 l104 l105 l106 l107 l134 l135 l136 l140 l154 l155 l160 l161 l170 l171 l172 l174 l224 l231 l232 l256'.split(' '));
const LIB_BARBELL = new Set('l04 l27 l29 l33 l40 l42 l50 l53 l067 l068 l088 l092 l093 l094 l096 l098 l099 l120 l121 l124 l125 l128 l129 l131 l148 l149 l153 l157 l162 l164 l175 l177 l179 l180 l181 l185 l186 l187 l188 l193 l195 l197 l211 l213 l214 l216 l217 l221 l257 l271 l272 l273 l274 l276 l277'.split(' '));
const LIB_LIGHTBAR = new Set('l33 l53 l149 l162 l175 l181'.split(' ')); // of the barbell ones: also done with a lighter EZ-bar
const OVERVIEW_SESSIONS = 100; // how far back get_overview looks for when each day was last trained
// Body weight: the app keeps one document per day, yc/body/<date> = { kg }; the latest is also the profile's weight_kg.
// The change is worked out as on the app's Progress page: the latest against the entry nearest to 28 days before it (3 to 5 weeks back),
// else against the oldest entry of the last 3 weeks that is at least a week old; since says which.
const BODY_READ = 60;
const dayNo = (d: string): number => Date.parse(d + 'T00:00:00Z') / 864e5;
const bodyOut = (rows: { path: string; data: Json }[]): Json | null => {
  const log = rows.map((r) => ({ date: idOf(r.path), kg: r.data && r.data.kg }))
    .filter((e) => isDate(e.date) && typeof e.kg === 'number' && Number.isFinite(e.kg) && e.kg > 0)
    .sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
  if (!log.length) return null;
  const last = log[log.length - 1];
  const ago = (e: { date: string }) => dayNo(last.date) - dayNo(e.date);
  let base: { date: string; kg: number } | null = null;
  for (const e of log) { const d = ago(e); if (d >= 21 && d <= 35 && (!base || Math.abs(d - 28) < Math.abs(ago(base) - 28))) base = e; }
  if (!base) base = log.find((e) => ago(e) >= 7 && ago(e) < 21) || null;
  return {
    latest_kg: last.kg, date: last.date,
    ...(base ? { change_kg: Math.round((last.kg - base.kg) * 10) / 10, since: base.date } : {}),
    recent: log.filter((e) => ago(e) <= 83).slice(-12).reverse(),
  };
};
const SESSIONS_BUDGET = 40000; // characters of one get_sessions answer with detail
const STEP_SESSIONS = 60; // how far back the log is read for the step and the last weight
const round2 = (x: number): number => Math.round(x * 100) / 100;
const equipmentOf = (e: Json): string => {
  const id = e.library_id || '';
  if (!id) return String(e.name || ''); // one of their own: the name says it ("Dumbbell curl")
  return LIB_DUMBBELL.has(id) ? 'dumbbell' : LIB_CABLE.has(id) ? 'cable' : LIB_LIGHTBAR.has(id) ? 'ez-bar' : LIB_BARBELL.has(id) ? 'barbell' : '';
};
// ---- the measure a set was logged in, and whether it compares with what its exercise counts in now: the app's unitKey, setKey and
// comparable. An exercise switched from pins to kg, or from per side to total, starts afresh there, and so it does here
const unitKey = (e: Json): string => { const u = (e && e.unit) || 'kg'; return u === 'kg' ? 'kg:' + (e && e.load_basis === 'per_side' ? 'per_side' : 'total') : u; };
const setKey = (e: Json, st: Json): string => (st.unit === 'stack' && e && e.pin_kg ? 'kg:total' : st.unit);
const comparable = (e: Json, date: string, st: Json): boolean => !(e && e.trend_since && date < e.trend_since) && (st.unit ? setKey(e, st) === unitKey(e) : !(e && e.unit_since && date < e.unit_since));
// the measure to say with a set: its own, and for an old set without one what the exercise counted in then
const loggedIn = (e: Json, date: string, st: Json): string => setKey(e, st) || (e && e.unit_since && date < e.unit_since ? e.prev_unit || 'unknown' : unitKey(e));
const MEASURE: Record<string, string> = { 'kg:total': 'kg total', 'kg:per_side': 'kg per side', stack: 'pin number', assist: 'kg of assistance', bw: 'bodyweight', min: 'minutes', unknown: 'an earlier measure' };
// ---- a person who counts in lb (settings.weight_unit): everything stored, read and written here is kg, but a step and a new weight have to exist in lb
const LB = 0.45359237;
const countsLb = (root: Json): boolean => !!(root && root.settings && root.settings.weight_unit === 'lb');
const kg2 = (v: Json): Json => (typeof v === 'number' ? round2(v) : v); // 135 lb is kept as 61.23496995 kg and read as 61.23
const toLb = (kg: number): number => Math.round((kg / LB) * 10) / 10; // as the app shows it: 61.23 kg is 135 lb
const textLb = (t: Json): string => String(t ?? '').replace(/\d+(?:[.,]\d+)?/g, (m) => String(toLb(Number(m.replace(',', '.'))))); // a target such as "60 to 65"
// inc: one step, and grid: the weights that exist (progression.js: gridOf), both in lb when lb is true (for someone who counts in lb, on anything but a pin), else as the exercise counts
type Step = { inc: number; from: string; grid: Json; lb: boolean };
// one step up or down from a load in kg, in kg, onto a weight that exists, as the app does it
const stepped = (s: Step, kg: number, dir: number): number => PROGRESSION.oneStep(s.lb ? toLb(kg) : round2(kg), dir, s.inc, s.grid, s.lb) * (s.lb ? LB : 1);
// own: the days of the week with these reps, when the exercise has other reps on another day of it (heavy and light); null when every session counts.
// last and history take it: what was done on the heavy day says nothing about the weight of the light one (the app's sameReps)
type Weights = { step: (id: string) => Step | null; own: (day: string, id: string, reps: Json) => string[] | null; last: (id: string, reps?: Json, own?: string[] | null) => number | null; history: (id: string) => Json[] };
// the reps a plan line asks for, as one number (the low end of a range); null for max, time and the like
const planReps = (t: Json): number | null => {
  const x = String(t == null ? '' : t).toLowerCase();
  const m = x.match(/\d+(\.\d+)?/);
  return m && !/m[aá]x|amrap|\d\s*(s|sec|secs|seconds|min|mins|minutes)\b/.test(x) ? Number(m[0]) : null;
};
// what the log says about every exercise: its step, and its last working weight (see last below)
const weightsOf = (root: Json | null, ex: Record<string, Json>, sessions: { path: string; data: Json }[], days: Record<string, Json> = {}): Weights => {
  const lbs = countsLb(root), own = root && root.settings && root.settings[lbs ? 'plates_lb' : 'plates'];
  const plates = Array.isArray(own) ? own.map(Number).filter((x: number) => x > 0) : [];
  const easy = root && root.easy && root.easy.from && root.easy.to ? root.easy : null;
  const bar = Number(root && root.settings && root.settings[lbs ? 'plate_bar_lb' : 'plate_bar']) || null;
  const loads: Record<string, number[]> = {}, lastSets: Record<string, { day: string; sets: { load: number; reps: number | null }[] }[]> = {}, easySets: typeof lastSets = {};
  const hist: Record<string, Json[]> = {}; // per exercise, newest first, the way progression.js reads a log
  sessions.slice().sort((a, b) => (String(a.data.date) < String(b.data.date) ? 1 : -1)).forEach((r) => {
    const sets = Object.values(r.data.sets || {}).filter((st: Json) => isDone(st) && st.ex && comparable(ex[st.ex], r.data.date, st)) as Json[];
    // an easier week (half the sets, on purpose) says nothing about the next weight: the app leaves it out of that rule
    const light = !!easy && r.data.date >= easy.from && r.data.date <= easy.to;
    const mine: Record<string, Json[]> = {};
    if (!light) sets.forEach((st) => { (mine[st.ex] = mine[st.ex] || []).push({ n: st.n, load: st.load, reps: st.reps, rir: st.rir, kind: st.kind }); });
    Object.entries(mine).forEach(([id, ss]) => (hist[id] = hist[id] || []).push({ date: r.data.date, day: r.data.template, sets: ss }));
    const by: Record<string, { load: number; reps: number | null }[]> = {}, last = light ? easySets : lastSets;
    sets.forEach((st) => { if ((st.kind == null || st.kind === 'work') && typeof st.load === 'number') (by[st.ex] = by[st.ex] || []).push({ load: st.load, reps: typeof st.reps === 'number' ? st.reps : null }); });
    Object.entries(by).forEach(([id, ss]) => {
      (loads[id] = loads[id] || []).push(...ss.map((x) => x.load));
      (last[id] = last[id] || []).push({ day: r.data.template, sets: ss });
    });
  });
  return {
    history: (id) => hist[id] || [],
    step: (id) => {
      const e = ex[id];
      const unit = e ? e.unit || 'kg' : '';
      if (!e || (unit !== 'kg' && unit !== 'stack' && unit !== 'assist')) return null;
      const lb = lbs && unit !== 'stack', shown = lb ? toLb : (x: number) => x;
      const kind = { unit, load_basis: e.load_basis, equipment: equipmentOf(e), plates: e.plates === true, bar, minPlate: plates.length ? Math.min(...plates) : null, inc: Number(e.inc) > 0 ? Number(e.inc) / (lb ? LB : 1) : null, lb };
      return { ...PROGRESSION.resolveInc(kind, (loads[id] || []).map(shown)), grid: PROGRESSION.gridOf(kind), lb };
    },
    own: (day, id, reps) => {
      const mine = PROGRESSION.parseReps(reps), sc = root && root.schedule;
      const ids = [...new Set((sc && sc.enabled && sc.mode === 'rotation' ? (sc.rotation || []).filter((d: string) => days[d]) : Object.values(SCHEDHIST.effective(sc, days).week || {})) as string[])];
      if (!mine || !ids.includes(day)) return null;
      const has = ids.map((d) => {
        const it = d === day ? { reps } : (days[d].items || []).find((x: Json) => x && x.ex === id && x.kind !== 'warmup');
        const r = it && PROGRESSION.parseReps(it.reps);
        return r ? JSON.stringify(r) === JSON.stringify(mine) : null; // null: not on this day
      });
      return has.includes(false) ? ids.filter((_d, i) => has[i]) : null;
    },
    // The weight of the last session's working sets (one in an easier week only when there is no other): the heaviest one at which the sets reached the reps the plan asks for (the lightest
    // help on an assisted machine); with no reps to measure by, or none that reached them, the median working weight. A ramp (45, 47.3, 52,
    // then 5 reps at 59) gives 52, not the top set.
    last: (id, reps, own) => {
      const of = (m: typeof lastSets) => (m[id] || []).find((x) => !own || own.includes(x.day));
      const ss = (of(lastSets) || of(easySets) || { sets: [] }).sets;
      if (!ss.length) return null;
      const assist = !!ex[id] && ex[id].unit === 'assist';
      const want = planReps(reps);
      const hit = want == null ? [] : ss.filter((x) => x.reps != null && x.reps >= want).map((x) => x.load);
      if (hit.length) return assist ? Math.min(...hit) : Math.max(...hit);
      const all = ss.map((x) => x.load).sort((a, b) => a - b);
      return all[assist ? all.length >> 1 : (all.length - 1) >> 1];
    },
  };
};
const stepOut = (w: Weights, id: string): Json => { const s = w.step(id); return { weight_step: s ? (s.lb ? round2(s.inc * LB) : s.inc) : null, ...(s && s.lb ? { weight_step_lb: s.inc } : {}), weight_step_from: s ? s.from : null }; };
const loadWeights = async (db: Db, root: Json | null, ex: Record<string, Json>, days?: Record<string, Json>): Promise<Weights> => weightsOf(root, ex, await db.list('yc/sessions/', { desc: true, limit: STEP_SESSIONS }), days);
// a run set also carries distance (km), climb (m) and where it happened; the pace follows from time and distance
const runOut = (st: Json): Json => {
  if (st.km == null && st.elev == null && !st.where) return {};
  const pace = st.km > 0 && st.minutes > 0 ? Math.round((st.minutes / st.km) * 60) : null;
  return { distance_km: st.km ?? null, altitude_gain_m: st.elev ?? null, where: st.where === 'treadmill' ? 'treadmill' : st.where ? 'outdoors' : null, pace_min_per_km: pace == null ? null : Math.floor(pace / 60) + ':' + String(pace % 60).padStart(2, '0'), speed_kmh: st.km > 0 && st.minutes > 0 ? Math.round((st.km / (st.minutes / 60)) * 10) / 10 : null };
};
// One set in a few characters: "8@60" (reps at load), "8" (bodyweight), "12min 2.1km"; the type in front when it is not a working set,
// then, in brackets, the load in lb for someone who counts so and the measure when it is not the one the exercise counts in now, reps in reserve and the note.
const setLine = (st: Json, more: Json): string => {
  const run = runOut(st);
  const core = st.reps == null && st.minutes != null
    ? st.minutes + 'min' + (st.km != null ? ' ' + st.km + 'km' : '') + (st.elev != null ? ' +' + st.elev + 'm' : '') + (run.where === 'treadmill' ? ' treadmill' : '')
    : (st.reps ?? '?') + (st.load != null ? '@' + kg2(st.load) : '');
  const said = [more.load_lb != null ? more.load_lb + ' lb' : '', more.unit || ''].filter(Boolean).join(', ');
  return (st.kind && st.kind !== 'work' ? st.kind + ' ' : '') + core + (said ? ' (' + said + ')' : '') + (st.rir != null ? ' rir' + st.rir : '') + (st.note ? ' "' + st.note + '"' : '');
};
const sessionOut = (path: string, s: Json, ex: Record<string, Json>, days: Record<string, Json>, root: Json, detail = false): Json => {
  const more = (id: string, st: Json): Json => { const k = loggedIn(ex[id], s.date, st); return { ...(countsLb(root) && st.load != null && /^(kg|assist)/.test(k) ? { load_lb: toLb(st.load) } : {}), ...(ex[id] && k !== unitKey(ex[id]) ? { unit: MEASURE[k] || k } : {}) }; };
  const by: Record<string, Json[]> = {};
  Object.entries(s.sets || {}).filter(([, st]) => isDone(st as Json)).sort((a: Json, b: Json) => (a[1].order || 0) - (b[1].order || 0)).forEach(([key, st]: [string, Json]) => { (by[st.ex] = by[st.ex] || []).push({ ...st, _key: key }); });
  return {
    session_id: idOf(path), date: s.date, label: s.label || '', day: s.template && days[s.template] ? days[s.template].name : null, finished: !!s.finished_at, note: s.note || null,
    exercises: Object.entries(by).map(([id, sets]) => ({
      exercise_id: id, exercise: exName(ex, id), unit: ex[id] && ex[id].unit && ex[id].unit !== 'kg' ? ex[id].unit : null, // once per exercise: the set lines carry none
      sets: detail ? sets.map((st: Json) => ({ set_id: st._key, n: st.n, type: st.kind || 'work', reps: st.reps ?? null, load: kg2(st.load ?? null), ...more(id, st), minutes: st.minutes ?? null, ...runOut(st), rir: st.rir ?? null, note: st.note || null })) : sets.map((st: Json) => setLine(st, more(id, st))).join(', '),
    })),
  };
};
// the best working set of one session for one exercise (Epley estimate for lifts in kg; a pin number or assistance is not a weight lifted)
const bestSet = (sets: Json[], unit: string): Json | null => {
  const timed = unit === 'min';
  const work = sets.filter((st) => isDone(st) && isWork(st) && (timed ? st.minutes != null : st.reps != null));
  if (!work.length) return null;
  if (timed) return { minutes: work.reduce((m, st) => Math.max(m, st.minutes), 0) };
  // as the app: reps count up to 15 (past that a set says little about strength), equal assistance goes by reps
  const est = (st: Json) => Math.round((st.load || 0) * (1 + Math.min(st.reps || 0, 15) / 30) * 10) / 10;
  const score = (st: Json) => (unit === 'bw' ? st.reps : unit === 'assist' ? -(st.load || 0) * 1000 + (st.reps || 0) : est(st));
  const b = work.reduce((a, c) => (score(c) > score(a) ? c : a));
  return { load: kg2(b.load ?? null), reps: b.reps, estimated_1rm: unit === 'kg' ? est(b) : null };
};

// ---------------------------------------------------------------- food: the same tables the app searches
type Food = { src: 'nevo' | 'usda' | 'own'; ref: string; name: string; alt: string; type: string; tf: string; wsyn: string[]; kcal: number; p: number; c: number; f: number; unit: 'g' | 'ml'; w: string[]; w2: string[]; loc?: string; w3?: string[]; wsyn3?: string[]; l3?: string };
type FoodDb = { items: Food[]; byKey: Map<string, Food>; portie: Record<string, Json[]>; l3?: string | null };
// FOODSEARCH BEGIN: a copy of foodsearch.js made by tools/sync_plancheck.py. Edit foodsearch.js, then run python3 build.py.
const FOODSEARCH: any = (() => { const module: any = { exports: {} };
// Food search: one matching, ranking and portion logic for the app and the connector. Pure: no page, no storage, no network.
// The app loads it as window.YC_FOODSEARCH; the connector carries a copy (supabase/functions/mcp/index.ts, between the FOODSEARCH markers),
// kept the same by tools/sync_plancheck.py and tests/foodsearch.test.mjs.
// A food is { src, ref, name, alt, type, w, w2, wsyn, unit, kcal, p, c, f } (w, w2, wsyn: folded singular words of the name, the English name and the synonyms);
// a table food can also carry loc, w3, wsyn3 and l3 (set by localize below, in the app and the connector): its name, the words of its name and its search words
// in the person's language (German, French, Spanish, Italian), for the Dutch foods from foods-names-<lang>.json and for the US foods from their translated parts;
// a db is { items: [food], byKey, portie: { ref: [[measure, grams], ...] }, l3 }.
(function (root) {
  'use strict';
const fold = (t) => String(t).normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ß/g, 'ss').replace(/[œŒ]/g, 'oe').replace(/[æÆ]/g, 'ae').toLowerCase();
const singular = (w) => (w.length > 4 && /(oes|ches|shes|sses|xes)$/.test(w) ? w.slice(0, -2) : w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w);
const wordsOf = (t) => fold(t).split(/[^a-z0-9]+/).filter(Boolean).map(singular);
// what counts as a drink, counted in millilitres (the same words as the app)
const DRINK_RE = /^(melk|milk|karnemelk|drank|drink|juice|sap|smoothie|shake|koffie|coffee|thee|tea)\b/; // the first word of the name: "Melk volle" is a drink, "Tarwebrood wit melk" is bread
const NOT_DRINK_RE = /poeder|powder|gecondenseerd|condensed|ijs|ice cream|pudding|vla|cake|koek|bar\b|reep/;
const isDrink = (it) => !/poeder|powder/.test(fold(it.name + ' ' + (it.alt || ''))) && (it.unit === 'ml' || it.type === 'Drinks' || it.type === 'Alcohol' || ((DRINK_RE.test(fold(it.name)) || DRINK_RE.test(fold(it.alt || ''))) && !NOT_DRINK_RE.test(fold(it.name + ' ' + (it.alt || '')))));

// names in the person's language (foods-names-<lang>.json: { lang, names: { NEVO ref: [name, search words] }, useg: { US name part: translation } }).
// A US name is a comma list ("Beef, brisket, raw"): each part is translated on its own (the English part where there is none) and joined again.
// a part is translated once, so its capital is wherever it first stood: the name starts with a capital, and in French, Spanish and Italian a later part
// starts small ("Salami, cuit, dinde") unless its first word is a brand or a short form in capitals (German nouns keep theirs)
const usdaName = (name, useg, lang) => {
  let any = false;
  const parts = String(name).split(',').map((p) => p.trim()).filter(Boolean).map((p) => { const t = useg[p.toLowerCase()]; if (typeof t === 'string' && t.trim()) { any = true; return t.trim(); } return p; });
  if (!any) return '';
  const small = lang === 'fr' || lang === 'es' || lang === 'it';
  return parts.map((p, i) => (i === 0 ? p.charAt(0).toUpperCase() + p.slice(1) : small && !/^\p{Lu}[\p{Lu}\d'&.-]+\b/u.test(p) ? p.charAt(0).toLowerCase() + p.slice(1) : p)).join(', ');
};
// sets loc (the name to show), w3 and wsyn3 (its words and search words) and l3 (the language) on a table food that has a name in that language
const localize = (it, doc) => {
  if (!doc || !doc.lang || !it) return it;
  let l = null;
  if (it.src === 'nevo' && doc.names) l = doc.names[it.ref];
  else if (it.src === 'usda' && doc.useg) { const n = usdaName(it.name, doc.useg, doc.lang); if (n) l = [n, '']; }
  if (!l || !l[0]) return it;
  it.loc = l[0];
  it.w3 = wordsOf(String(l[0]).replace(/(\p{L})-(\p{L})/gu, '$1$2'));
  it.wsyn3 = wordsOf(l[1] || '');
  it.l3 = doc.lang;
  return it;
};

// the search the app uses (every typed word starts a word of the name; short, plain, Dutch foods first), plus a second pass for
// Dutch compound words ("brood" finds "tarwebrood") when the first pass fills fewer than the limit
const PROCESSED = ['breaded', 'fried', 'battered', 'canned', 'frozen', 'sweetened', 'flavored', 'tender', 'nugget', 'patty', 'microwaved', 'fast', 'restaurant', 'sliced', 'deli', 'roll', 'prepackaged', 'powder', 'luncheon', 'dried', 'gedroogd', 'sauce', 'pie', 'taart', 'strudel', 'turnover', 'flap', 'light', 'zero', 'diet', 'lite', 'suikervrij'];
const STOP = ['met', 'zonder', 'with', 'without', 'and', 'en', 'of', 'de', 'het', 'een', 'a', 'an', 'the', 'in', 'van', 'from', 'on',
  'mit', 'ohne', 'und', 'der', 'die', 'das', 'ein', 'eine', 'avec', 'sans', 'et', 'du', 'des', 'la', 'le', 'les', 'un', 'une', 'au', 'aux', 'con', 'sin', 'y', 'el', 'los', 'las', 'una', 'del', 'senza', 'e', 'di', 'della', 'il', 'lo'];
// the tables say it in different words: NEVO "gekookt" / "boiled", USDA "cooked"; "raw" is "rauw"
const SAME = { cooked: ['boiled', 'gekookt'], boiled: ['cooked', 'gekookt'], gekookt: ['boiled', 'cooked'], raw: ['rauw', 'uncooked'], rauw: ['raw'], fried: ['gebakken'], gebakken: ['fried'], grilled: ['gegrild', 'broiled'], gegrild: ['grilled'], roasted: ['geroosterd'], geroosterd: ['roasted'] };
// a cooked, stewed, dried or tinned form comes after the plain one unless the query asks for it ("komkommer" is the raw cucumber, "komkommer gekookt" the boiled one),
// and a different food that shares the word (sweet potato for "aardappel", potato starch for "potato") comes after the plain food
const PREPARED = ['gekookt', 'boiled', 'cooked', 'gestoofd', 'stewed', 'gebakken', 'fried', 'gebraden', 'roasted', 'geroosterd', 'gegrild', 'grilled', 'zongedroogd', 'gedroogd', 'dried', 'blik', 'canned', 'tinned', 'zoetzuur', 'pickled', 'voorgekookt', 'precooked',
  'gekocht', 'gegart', 'gebraten', 'gebacken', 'frittiert', 'getrocknet', 'konserve', 'cuit', 'cuite', 'grille', 'seche', 'conserve', 'cocido', 'cocida', 'frito', 'frita', 'asado', 'asada', 'hervido', 'hervida', 'conserva', 'cotto', 'cotta', 'fritto', 'fritta', 'arrosto', 'bollito', 'bollita', 'lesso', 'essiccato',
  'gekochte', 'gebratene', 'gebackene', 'getrocknete', 'dose', 'bocal', 'lata', 'scatola', 'barattolo', 'sechee', 'poele', 'poelee', 'cotti', 'cotte', 'fritti', 'fritte', 'bolliti', 'bollite', 'essiccati', 'essiccate', 'arrostito', 'arrostita'];
// the little words for "with" that join a second food to the first in French, Spanish, Italian and German names ("riz au lait", "arroz con leche",
// "pasta alla panna", "mit Käse"): that makes it a dish. "de" and "di" (of) do not: "Œuf de poule" is an egg
const LINK = ['au', 'aux', 'a', 'avec', 'con', 'al', 'alla', 'ai', 'mit'];
const NOT = ['non', 'niet', 'nicht', 'no', 'not', 'sin', 'senza'];
// "of": "Beurre de cacao", "Huile d'olive", "Burro di arachidi", "Mantequilla de cacahuete"
const OF = ['de', 'd', 'du', 'des', 'di', 'del', 'della', 'dello', 'dei', 'degli', 'delle'];
// the words of a name as written (lower case, accents kept)
const rawWords = (t) => String(t).normalize('NFC').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean);
// the first words of the Dutch table's names in the person's language: the foods that exist on their own ("Cacao en poudre", "Cacahuètes"); not the US names, whose
// long lists ("Blé, dur") would make "Pain de blé" a bread named after another food
const HEADS = typeof WeakMap === 'function' ? new WeakMap() : null;
const headsOf = (db) => {
  let h = HEADS ? HEADS.get(db.items) : null;
  if (!h) { h = new Set(); for (const it of db.items) if (it.src === 'nevo' && it.w3 && it.w3[0]) h.add(it.w3[0]); if (HEADS) HEADS.set(db.items, h); }
  return h;
};
// the first halves of compounds in a NEVO name: "Boter chocolade-" has "chocolade"
const modsOf = (it) => (it.mods || (it.mods = fold(it.name).split(/\s+/).slice(1).filter((w) => /[a-z]-$/.test(w)).map((w) => singular(w.replace(/[^a-z0-9]/g, '')))));
const VARIANT = ['zoete', 'sweet', 'zetmeel', 'starch', 'meel', 'flour', 'sap', 'juice', 'poeder', 'powder',
  'suss', 'starke', 'mehl', 'saft', 'pulver', 'douce', 'fecule', 'farine', 'poudre', 'dulce', 'boniato', 'almidon', 'harina', 'zumo', 'jugo', 'polvo', 'dolce', 'amido', 'farina', 'succo', 'polvere'];
const searchOne = (db, q, limit, type = '') => {
  const typed = wordsOf(q);
  const content = typed.filter((t) => !STOP.includes(t));
  const toks = content.length ? content : typed; // "coffee with milk": the little words are not searched for
  if (!toks.length) return [];
  const starts = (ws, t) => ws.some((w) => w.startsWith(t) || (SAME[t] || []).some((x) => w.startsWith(x)));
  const inside = (ws, t) => ws.some((w) => w.startsWith(t) || (w.length > t.length && w.endsWith(t)) || (SAME[t] || []).some((x) => w.startsWith(x))); // or the end of a Dutch compound: "brood" in "tarwebrood"
  const tk = fold(type);
  // words typed with accents ("pâtes", not "pâté"): a name that has them the same way comes first
  const accented = rawWords(q).filter((t) => /[̀-ͯ]/.test(t.normalize('NFD')));
  const hits = [];
  for (const it of db.items) {
    if (tk && (it.tf || fold(it.type)) !== tk) continue;
    let ws = null;
    let penalty = 0;
    let viaSyn = false;
    let local = false;
    const w3 = it.w3 && it.w3.length ? it.w3 : null;
    // the name in the person's language comes first: "poulet", "Hähnchen", and the end of a German compound ("brot" in "Weißbrot").
    // Such a food is not found by the end of a Dutch compound: "poulet" is not "Runderpoulet" (beef stew) for a French speaker
    let exactSyn = false;
    if (w3 && toks.every((t) => starts(w3, t))) { ws = w3; local = true; }
    // a search word typed whole counts as a real match ("papa" for Patatas, "Milch" for Vollmilch); most when it is also the end of a compound in the name
    else if (w3 && it.wsyn3.length && toks.every((t) => starts(w3, t) || it.wsyn3.includes(t)) && toks.some((t) => it.wsyn3.includes(t))) {
      ws = w3.concat(it.wsyn3); local = true;
      exactSyn = toks.some((t) => it.wsyn3.includes(t) && w3.some((w) => w.length > t.length && w.endsWith(t))) ? 27 : 23;
      penalty = exactSyn === 27 ? 6 : 2;
    }
    else if (w3 && toks.every((t) => inside(w3, t))) { ws = w3; penalty = it.l3 === 'de' ? 0 : 4; local = true; } // German puts the food last: "Weizenbrot" is bread
    else if (w3 && it.wsyn3.length && toks.every((t) => starts(w3, t) || starts(it.wsyn3, t))) { ws = w3.concat(it.wsyn3); penalty = 6; viaSyn = true; local = true; }
    else if (toks.every((t) => starts(it.w, t))) ws = it.w;
    else if (it.w2.length && toks.every((t) => starts(it.w2, t))) ws = it.w2;
    else if (!w3 && toks.every((t) => inside(it.w, t))) { ws = it.w; penalty = 4; }
    else if (!w3 && it.w2.length && toks.every((t) => inside(it.w2, t))) { ws = it.w2; penalty = 4; }
    // a synonym ("mosterdkool" for amsoi) only counts when the name does not match, and ranks below real name matches
    else if (it.wsyn.length && toks.every((t) => starts(it.w, t) || starts(it.wsyn, t))) { ws = it.w.concat(it.wsyn); penalty = 25; viaSyn = true; }
    if (!ws) continue;
    // a food with a name in the person's language, found only by its Dutch name ("pasta" is a spread in Dutch) or by part of an English word ("pollo" in "Pollock")
    // (the English name of a US food is its own name)
    if (!local && w3 && (ws !== (it.src === 'usda' ? it.w : it.w2) || !toks.every((t) => ws.includes(t)))) penalty += 12;
    let sc;
    if (local) {
      // A US name in the person's language is its English parts translated one by one, head first ("Poulet, ground, raw"): it comes after the
      // Dutch table's own names ("Filet de poulet cru"), as the US foods come after the Dutch ones in English.
      // French, Spanish and Italian name the food first and add to it after a little word: "Poulet cru" is chicken, "Graisse de poulet" is fat,
      // "Riz au lait" is a pudding. The first real word counts most; a word only found after it counts less; words after "de", "au", "con" that
      // were not typed make it a dish
      const real = ws.filter((w) => !STOP.includes(w));
      const first = real[0] || '';
      const hit = (w) => toks.some((t) => w.startsWith(t) || (w.length > t.length && w.endsWith(t)));
      sc = (exactSyn ? exactSyn : first.startsWith(toks[0]) ? 20 : first.length > toks[0].length && first.endsWith(toks[0]) ? (it.l3 === 'de' ? 20 : 16) : real.some((w) => toks.includes(w)) ? 14 : real.some(hit) ? 10 : 0) + (first === toks[0] ? 5 : 0) - Math.min(12, exactSyn ? w3.filter((w) => !STOP.includes(w)).length : real.length) + (it.src === 'usda' ? -17 : 3) - penalty;
      const li = ws.findIndex((w, i) => i > 0 && LINK.includes(w));
      if (li > 0 && ws.slice(li + 1).some((w) => !STOP.includes(w) && !hit(w))) sc -= 3; // a little: "con pelle" (with skin) is not a dish
      // the food named after another food ("Beurre de cacao", "Burro di arachidi", "Pâté de foie") is a kind of it: the plain one ("Beurre salé") first
      const fi = ws.indexOf(first);
      // (when that other food is a food of its own in the tables: "Pain de blé" is bread, there is no food called "blé")
      if (fi >= 0 && hit(first) && OF.includes(ws[fi + 1])) { const next = ws.slice(fi + 2).find((w) => !STOP.includes(w)); if (next && !hit(next) && headsOf(db).has(next)) sc -= 4; }
    } else sc = (ws[0] ? (ws[0].startsWith(toks[0]) ? 20 : ws[0].length > toks[0].length && ws[0].endsWith(toks[0]) ? 16 : 0) : 0) + (ws[0] === toks[0] ? 5 : 0) - Math.min(12, ws.length) + (it.src === 'nevo' ? 3 : 0) - penalty;
    for (const t of toks) if (ws.includes(t)) sc += 3;
    for (const t of toks) if (ws.includes(t + 'je') || ws.includes(t + 'jes')) sc -= 8; // "broodje" is not "brood"
    for (const w of PROCESSED) if (ws.includes(w) && !toks.includes(w)) sc -= 3;
    if (it.src === 'usda' && /\b[A-Z]{3,}\b/.test(it.name)) sc -= 4;
    if (ws.includes('whole') && !toks.includes('whole')) sc += 2;
    // the food that was typed comes first, in its plain form
    const said = (w) => toks.some((t) => w === t || w.startsWith(t) || (t.length >= 4 && w.endsWith(t)) || (SAME[t] || []).some((x) => w.startsWith(x)));
    if (toks.length > 1 && it.src === 'usda' && ws[0] && !said(ws[0])) sc -= 6; // "brown rice cooked" is rice, not a pork sausage with rice
    for (const w of PREPARED) if (ws.includes(w) && !NOT.includes(ws[ws.indexOf(w) - 1]) && !toks.some((t) => t === w || (SAME[t] || []).includes(w))) sc -= 8; // "non cuites" is raw
    for (const w of VARIANT) if ((ws.includes(w) || (w.length >= 5 && ws.some((x) => x.endsWith(w))) || (it.l3 === 'de' && w === 'suss' && ws.some((x) => x.startsWith(w)))) && !toks.includes(w)) sc -= 10; // also inside a compound (aardappelzetmeel, Süßkartoffel)
    // NEVO writes a compound as "Boter chocolade-" (chocoladeboter, cocoa butter) and "Boter kruiden-" (herb butter): a kind of the food, after the plain one
    if (it.src === 'nevo' && modsOf(it).some((m) => !toks.some((t) => m.startsWith(t) || t.startsWith(m)))) sc -= 2;
    if (accented.length) {
      const names = rawWords([it.loc, it.name, it.alt].filter(Boolean).join(' '));
      const bare = (w) => w.replace(/s$/, '');
      for (const t of accented) sc += names.some((w) => w.startsWith(t)) ? 6 : names.some((w) => bare(w).startsWith(bare(t))) ? 3 : 0;
    }
    hits.push([sc, it, viaSyn]);
  }
  // with three or more real name matches the synonym ones are only noise
  const real = hits.filter((h) => !h[2]);
  return (real.length >= 3 ? real : hits).sort((a, b) => b[0] - a[0]).slice(0, limit).map((h) => h[1]);
};

// what people type (in English, loosely, or in German, French, Spanish or Italian, for a gym and food log) for foods the tables name in Dutch:
// the first search below is the food they most likely mean. Both copies carry this list.
const ALIASES = [
  [['bread', 'brood', 'brot', 'pain', 'pane'], ['tarwebrood'], true],
  [['wholegrain bread', 'whole grain bread', 'wholemeal bread', 'whole wheat bread', 'wholewheat bread', 'volkoren brood', 'volkorenbrood', 'vollkornbrot', 'pain complet', 'pan integral', 'pane integrale'], ['tarwebrood volkoren']],
  [['brown bread', 'bruin brood', 'bruinbrood'], ['tarwebrood bruin']],
  [['white bread', 'wit brood', 'witbrood', 'weissbrot', 'toastbrot', 'pain blanc', 'pan blanco', 'pane bianco'], ['tarwebrood wit']],
  [['multigrain bread', 'multi grain bread', 'meergranen brood', 'mehrkornbrot'], ['meergranenbrood']],
  [['rye bread', 'rogge brood', 'roggenbrot', 'pain de seigle'], ['roggebrood']],
  [['cheese', 'kaas', 'gouda', 'gouda cheese', 'kase', 'fromage', 'queso', 'formaggio'], ['kaas goudse 48+'], true],
  [['cottage cheese', 'cottage', 'huttenkase', 'fromage cottage', 'requeson', 'fiocchi di latte'], ['kaas huttenkase']],
  [['quark', 'kwark', 'magerquark', 'fromage blanc'], ['kwark magere', 'kwark halfvolle'], true],
  [['yoghurt', 'yogurt', 'joghurt', 'naturjoghurt', 'yaourt', 'yaourt nature', 'yogur', 'yogur natural', 'yogurt bianco'], ['yoghurt volle', 'yoghurt halfvolle', 'yoghurt magere'], true],
  [['greek yoghurt', 'greek yogurt', 'griekse yoghurt', 'griechischer joghurt', 'yaourt grec', 'yogur griego', 'yogurt greco'], ['yoghurt griekse']],
  [['cherry tomato', 'cherry tomatoes', 'tomato cherry'], ['tomaat kers']],
  [['passata', 'tomato passata', 'sieved tomato'], ['tomaat gezeefd']],
  [['orange juice', 'jus d orange', 'jus', 'orangensaft', 'zumo de naranja', 'jugo de naranja', 'succo d arancia', 'spremuta'], ['sap sinaasappel']],
  [['apple juice', 'apfelsaft', 'jus de pomme', 'zumo de manzana', 'succo di mela'], ['sap appel']],
  [['red wine', 'rotwein', 'vin rouge', 'vino tinto', 'vino rosso'], ['wijn rode']],
  [['white wine', 'weisswein', 'vin blanc', 'vino blanco', 'vino bianco'], ['wijn witte droge']],
  [['wine', 'wein', 'vin', 'vino'], ['wijn'], true],
  [['beer', 'pils', 'pilsner', 'lager', 'bier', 'biere', 'cerveza', 'birra'], ['bier pils']],
  [['cola', 'coca cola', 'coke', 'pepsi', 'soda', 'soft drink', 'fizzy drink'], ['frisdrank m suiker m cafeine']],
  [['diet coke', 'cola zero', 'coke zero', 'cola light'], ['frisdrank light m cafeine']],
  [['wasser', 'eau', 'agua', 'acqua'], ['water gem']],
  [['fries', 'french fries', 'friet', 'frietjes', 'patat', 'frites', 'pommes', 'pommes frites', 'patatine fritte'], ['frites bereid gem']],
  [['patatas fritas', 'papas fritas'], ['frites bereid gem', 'chips gem']],
  [['kartoffelchips', 'patatine', 'patatine in busta', 'patatas de bolsa', 'patatas chips'], ['chips gem']],
  [['keks', 'kekse', 'galleta', 'biscotto', 'biscotti'], ['cookie'], true],
  [['spaghetti bolognese', 'spaghetti bolognaise', 'spag bol', 'pasta bolognese', 'spaghetti alla bolognese', 'spaghetti a la bolognaise', 'espaguetis a la bolonesa', 'espaguetis bolonesa'], ['spaghetti bolognese', 'pasta witte gem gekookt', 'saus bolognese', 'gehakt runder rul gebakken']],
  [['pasta', 'spaghetti', 'penne', 'macaroni', 'fusilli', 'nudeln'], ['pasta witte gem gekookt']],
  [['rice', 'white rice', 'rijst', 'reis', 'riz', 'arroz', 'riso'], ['rijst witte gekookt']],
  [['brown rice', 'vollkornreis', 'naturreis', 'riz complet', 'arroz integral', 'riso integrale'], ['rijst zilvervlies gekookt']],
  [['oatmeal', 'porridge', 'havermout pap', 'havermoutpap', 'haferbrei', 'bouillie d avoine', 'gachas de avena', 'porridge d avena'], ['pap havermout bereid']],
  [['oats', 'rolled oats', 'oat flakes', 'havermout', 'haver', 'haferflocken', 'hafer', 'flocons d avoine', 'avoine', 'avena', 'copos de avena', 'fiocchi d avena'], ['vlokken haver']],
  [['granola', 'musli'], ['muesli krokante noten']],
  [['mayo', 'mayonnaise'], ['mayonaise']],
  [['chicken breast', 'chicken fillet', 'kipfilet', 'kippenborst', 'hahnchenbrust', 'hahnchenbrustfilet', 'huhnerbrust', 'blanc de poulet', 'filet de poulet', 'escalope de poulet', 'pechuga de pollo', 'pechuga', 'petto di pollo'], ['kipfilet bereid', 'kipfilet rauw']],
  [['minced beef', 'ground beef', 'mince', 'beef mince', 'rundergehakt', 'hackfleisch', 'rinderhack', 'viande hachee', 'steak hache', 'boeuf hache', 'carne picada', 'carne molida', 'carne macinata', 'macinato'], ['gehakt runder rauw', 'gehakt runder rul gebakken']],
  [['steak', 'beef steak', 'biefstuk', 'rumpsteak', 'bifteck', 'filete de ternera', 'bistecca'], ['runderbiefstuk rauw', 'runderbiefstuk bereid']],
  [['tuna', 'thunfisch', 'thon', 'atun', 'tonno'], ['tonijn in water blik', 'tonijn in olie blik'], true],
  [['coffee', 'koffie', 'kaffee', 'cafe', 'caffe'], ['koffie bereid']],
  [['cappuccino'], ['koffie cappuccino vers']],
  [['latte', 'caffe latte', 'cafe latte', 'latte macchiato'], ['koffie latte macchiato']],
  [['milk', 'melk', 'milch', 'lait', 'leche'], ['melk halfvolle', 'melk volle'], true],
  [['semi skimmed milk', 'semi-skimmed milk', 'halfvolle melk', 'fettarme milch', 'lait demi ecreme', 'leche semidesnatada', 'latte parzialmente scremato'], ['melk halfvolle']],
  [['whole milk', 'full fat milk', 'volle melk', 'vollmilch', 'lait entier', 'leche entera', 'latte intero'], ['melk volle']],
  [['skimmed milk', 'skim milk', 'magere melk', 'magermilch', 'lait ecreme', 'leche desnatada', 'latte scremato'], ['melk magere']],
  [['egg', 'eggs', 'ei', 'eieren', 'eier', 'oeuf', 'huevo', 'uovo', 'uova'], ['ei kippen gekookt gem', 'ei kippen gebakken', 'ei kippen rauw gem'], true],
  [['boiled egg', 'boiled eggs', 'gekookt ei', 'gekochtes ei', 'oeuf dur', 'huevo duro', 'huevo cocido', 'uovo sodo'], ['ei kippen gekookt gem']],
  [['fried egg', 'fried eggs', 'gebakken ei', 'spiegelei', 'oeuf au plat', 'huevo frito', 'uovo fritto'], ['ei kippen gebakken']],
  [['scrambled eggs', 'scrambled egg', 'roerei', 'ruhrei', 'oeufs brouilles', 'huevos revueltos', 'uova strapazzate', 'omelette', 'omelet', 'omelett', 'tortilla francesa', 'frittata'], ['omelet roerei']],
  [['pancake', 'pancakes', 'dutch pancake', 'dutch pancakes', 'pannenkoek', 'pfannkuchen', 'crepe', 'panqueque'], ['pannenkoek huishoudelijk bereid m margarine']],
  [['dark chocolate', 'pure chocolade', 'zartbitterschokolade', 'chocolat noir', 'chocolate negro', 'cioccolato fondente'], ['chocolade puur']],
  [['peanut butter', 'pb', 'pindakaas', 'erdnussbutter', 'erdnussmus', 'beurre de cacahuete', 'beurre de cacahouete', 'beurre d arachide', 'crema de cacahuete', 'mantequilla de cacahuete', 'mantequilla de mani', 'burro di arachidi', 'crema di arachidi'], ['pindakaas']],
  [['peanuts', 'pinda', 'erdnusse', 'cacahuetes', 'cacahouetes', 'mani', 'arachidi'], ['pinda ongezouten', 'pinda gezouten']],
  [['almonds', 'mandeln', 'amandes', 'almendras', 'mandorle'], ['noten amandelen']],
  [['nuts', 'mixed nuts', 'nusse', 'noix', 'nueces', 'noci'], ['noten gemengd ongezouten', 'noten gemengd gezouten']],
  [['potato', 'potatoes', 'kartoffel', 'kartoffeln', 'pomme de terre', 'patata', 'patate'], ['aardappelen']],
  [['sweet potato', 'zoete aardappel', 'bataat', 'susskartoffel', 'patate douce', 'batata', 'boniato', 'patata dolce'], ['aardappel zoete rauw', 'aardappel zoete gekookt']],
  [['banane', 'platano'], ['banaan']],
  [['apfel', 'manzana', 'mela'], ['appel m schil']],
  [['spinat', 'epinard', 'espinaca', 'spinaci'], ['spinazie']],
  [['karotte', 'mohre', 'mohren', 'carotte', 'zanahoria', 'carota'], ['wortel']],
  [['brokkoli', 'brocoli'], ['broccoli']],
  [['hummus', 'houmous', 'humus', 'hoemoes'], ['hummus naturel']],
  [['honig', 'miel', 'miele'], ['honing']],
  [['olive oil', 'olijfolie', 'olivenol', 'huile d olive', 'aceite de oliva', 'olio d oliva', 'olio di oliva', 'olio extravergine'], ['olie olijf']],
  [['rice cake', 'rice cakes', 'rijstwafel', 'reiswaffel', 'galette de riz', 'tortita de arroz', 'galletta di riso'], ['wafel rijst naturel']],
  [['whole wheat pita', 'wholegrain pita', 'volkoren pita', 'whole grain pita'], ['bread pita whole wheat']],
  [['salmon', 'baked salmon', 'salmon fillet', 'zalm', 'zalmfilet', 'zalm gebakken', 'lachs', 'lachsfilet', 'saumon', 'salmone'], ['salmon atlantic farmed cooked dry heat', 'zalm kweek']],
  [['protein shake', 'protein powder', 'whey', 'whey protein', 'whey protein powder', 'eiwitpoeder', 'eiwit shake', 'proteine shake', 'proteine poeder', 'proteinshake', 'eiweissshake', 'proteinpulver', 'eiweisspulver', 'shake proteine', 'proteine en poudre', 'batido de proteinas', 'proteina en polvo', 'proteine in polvere'], ['protein powder whey based']],
  [['toast', 'toasted bread', 'geroosterd brood', 'roosterbrood'], ['tarwebrood wit', 'tarwebrood bruin']],
  [['sushi', 'maki', 'sushi roll', 'sushi salmon', 'sushi tuna', 'sushi tonijn'], ['sushi m zalm en komkommer']],
  [['tomato soup', 'tomatensoep', 'soep tomaat'], ['soup tomato canned prepared equal volume water', 'soup tomato canned prepared equal volume milk']],
  [['tomato cream soup', 'cream of tomato soup', 'tomatensoep room'], ['soup tomato canned prepared equal volume milk', 'soup tomato bisque canned prepared']],
  [['tuna sandwich', 'tonijn sandwich', 'broodje tonijn', 'tuna salad', 'tonijnsalade'], ['tonijnsalade', 'tonijn in water blik']],
];
const aliasFor = (q) => { const k = wordsOf(q).join(' '); const hit = ALIASES.find(([keys]) => keys.some((x) => wordsOf(x).join(' ') === k)); return hit ? { to: hit[1], more: hit[2] === true } : null; };
// a loose word looks for the food people most likely mean; the plain search follows only for the general words (cheese, bread, milk) or when that finds nothing
const searchPlain = (db, q, limit, type = '') => {
  const al = aliasFor(q);
  if (!al) return searchOne(db, q, limit, type);
  const out = [];
  // with names in the person's language a word that is found there means what it means there ("latte" is milk in Italian, not the coffee): their own search first
  if (db.l3) { const own = searchOne(db, q, limit, type); const toks = wordsOf(q).filter((t) => !STOP.includes(t)); if (own[0] && own[0].w3 && toks.length && toks.every((t) => own[0].w3.concat(own[0].wsyn3 || []).some((w) => w.startsWith(t) || w.endsWith(t)))) own.forEach((f) => out.push(f)); }
  for (const query of al.to) for (const f of searchOne(db, query, limit, type)) if (!out.includes(f)) out.push(f);
  if (al.more || !out.length) for (const f of searchOne(db, q, limit, type)) if (!out.includes(f)) out.push(f); // the plain search only when the usual food is not there
  return out.slice(0, limit);
};

// ---- typing mistakes: a word of 5 letters or more that starts no word of any name ("chiken", "yoghrt") is read as the closest word that does,
// one letter off (two from 8 letters on). Only when nothing was found as typed, so it never pushes a real match down; the result says which words were read.
const VOCAB = typeof WeakMap === 'function' ? new WeakMap() : null;
const vocabOf = (db) => {
  let v = VOCAB ? VOCAB.get(db.items) : null;
  if (v) return v;
  const count = new Map();
  for (const it of db.items) for (const ws of [it.w, it.w2, it.wsyn, it.w3, it.wsyn3]) if (ws) for (const w of ws) if (w.length >= 3 && !/\d/.test(w)) count.set(w, (count.get(w) || 0) + 1);
  for (const [keys] of ALIASES) for (const k of keys) for (const w of wordsOf(k)) if (w.length >= 3 && !count.has(w)) count.set(w, 1);
  v = { count, words: [...count.keys()] };
  if (VOCAB) VOCAB.set(db.items, v);
  return v;
};
// edit distance with a swap of two letters as one step, stopping early past max
const editDistance = (a, b, max) => {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let p2 = null, p = [];
  for (let j = 0; j <= b.length; j += 1) p.push(j);
  for (let i = 1; i <= a.length; i += 1) {
    const c = [i];
    let low = i;
    for (let j = 1; j <= b.length; j += 1) {
      let v = Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      if (p2 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, p2[j - 2] + 1);
      c.push(v);
      if (v < low) low = v;
    }
    if (low > max) return max + 1;
    p2 = p; p = c;
  }
  return p[b.length];
};
// the closest words for each typed word that matches nothing: { toks, bad: [[index, [replacement, ...]]] } or null
const spellOptions = (db, q) => {
  const toks = wordsOf(q);
  const v = vocabOf(db);
  const known = (t) => v.words.some((w) => w.startsWith(t) || (w.length > t.length && w.endsWith(t))) || (SAME[t] || []).some((x) => v.words.some((w) => w.startsWith(x)));
  const bad = [];
  toks.forEach((t, i) => {
    if (t.length < 5 || STOP.includes(t) || /\d/.test(t) || known(t)) return;
    const max = t.length >= 8 ? 2 : 1;
    const best = new Map(); // replacement -> [distance, how many foods have it]
    const add = (w, d, n) => { const o = best.get(w); if (!o || d < o[0] || (d === o[0] && n > o[1])) best.set(w, [d, n]); };
    for (const [w, n] of v.count) {
      if (Math.abs(w.length - t.length) <= max) { const d = editDistance(t, w, max); if (d <= max) add(w, d, n); }
      // the start of a longer word, typed wrong ("chikc" for "chicken"): a little behind a whole word
      if (w.length > t.length) { const p = w.slice(0, t.length); if (p !== t) { const d = editDistance(t, p, max); if (d <= max) add(p, d + 0.5, n); } }
    }
    const list = [...best].sort((a, b) => a[1][0] - b[1][0] || b[1][1] - a[1][1]).slice(0, 3).map(([w]) => w);
    if (list.length) bad.push([i, list]);
  });
  return bad.length ? { toks, bad } : null;
};
const searchFoods = (db, q, limit, type = '') => {
  const out = searchPlain(db, q, limit, type);
  // "half and half" is a food (cream): it comes before what only has "half" in its name
  const words = plainWords(q).split(' ');
  const called = calledSo(db, ARTICLES[words[0]] ? words.slice(1) : words).filter((f) => !type || fold(f.type) === fold(type));
  if (called.length) return out.filter((f) => called.includes(f)).concat(called.filter((f) => !out.includes(f)).sort((a, b) => a.name.length - b.name.length), out.filter((f) => !called.includes(f))).slice(0, limit);
  if (out.length) return out;
  const o = spellOptions(db, q);
  if (!o) return out;
  // the closest word for every typed word first, then the second and third closest for one word at a time
  const tries = [o.bad.map(([i, l]) => [i, l[0]])];
  o.bad.forEach(([, l], k) => l.slice(1).forEach((w) => tries.push(o.bad.map(([j, m], kk) => [j, kk === k ? w : m[0]]))));
  for (const t of tries) {
    const toks = o.toks.slice();
    t.forEach(([i, w]) => { toks[i] = w; });
    const fixedQ = toks.join(' ');
    const r = searchPlain(db, fixedQ, limit, type);
    if (r.length) { r.fixed = { q: fixedQ, words: t.map(([i, w]) => [o.toks[i], w]) }; return r; }
  }
  return out;
};

// nothing matched every word ("cake slice", "white chocolate cookie"): fewer words, but never without the thing that was eaten. That is the main
// noun: the last word of an English phrase ("cookie"), the word before "met"/"with"/"van" in "koek met witte chocolade". Words that only say how
// much (slice, bowl, plakje) are not searched for; the descriptive words furthest from the main noun go first ("white" before "chocolate").
// A food only counts when the main noun is in its name as a food, not as the first half of a compound ("boterham-" in "Worst boterham-").
const PORTIONISH = ['slice', 'piece', 'bit', 'bowl', 'cup', 'glass', 'handful', 'portion', 'small', 'medium', 'large', 'big', 'half', 'whole', 'plakje', 'stuk', 'stukje', 'schaaltje', 'kom', 'kopje', 'beker', 'glas', 'portie', 'klein', 'groot', 'halve', 'hele'];
// words for a kind of food or dish: when one is in the query, that is what was eaten, and the other words describe it or sit next to it
const FORMS = ['cookie', 'biscuit', 'cake', 'pie', 'tart', 'soup', 'stew', 'sandwich', 'wrap', 'burger', 'bar', 'shake', 'smoothie', 'latte', 'cappuccino', 'coffee', 'tea', 'juice', 'bread', 'muffin', 'brownie', 'croissant', 'pizza', 'salad', 'pasta', 'curry', 'roll', 'bun', 'sauce', 'dip', 'spread', 'yoghurt', 'yogurt', 'porridge', 'pancake', 'waffle', 'noodle', 'omelette', 'kebab', 'taco', 'burrito', 'sushi', 'dessert', 'snack', 'cracker', 'cereal', 'granola', 'drink', 'beer', 'wine',
  'milk', 'melk', 'milch', 'lait', 'leche', 'joghurt', 'yaourt', 'yogur', 'koek', 'koekje', 'taart', 'soep', 'broodje', 'tosti', 'reep', 'sap', 'salade', 'saus', 'pannenkoek', 'wafel', 'vla', 'pap', 'ijs', 'drank', 'bier', 'wijn', 'frites', 'friet'];
// "almond milk", "oat drink": a plant-based version of a dairy food. Plain milk has other numbers, so only the plant drinks and plant yoghurts count
const SUBSTITUTE = ['oat', 'almond', 'soy', 'soya', 'coconut', 'plant', 'vegan', 'rice', 'haver', 'amandel', 'soja', 'kokos', 'rijst', 'plantaardig', 'plantaardige',
  'hafer', 'mandel', 'reis', 'avoine', 'amande', 'riz', 'avena', 'almendra', 'arroz', 'mandorla', 'riso', 'cocco', 'coco', 'soia'];
// the plant in the Dutch table's names ("Drink haver- z suiker", "Plantaardig alternatief voor yoghurt obv soja")
const PLANT_STEM = { oat: 'haver', haver: 'haver', hafer: 'haver', avoine: 'haver', avena: 'haver', almond: 'amandel', amandel: 'amandel', mandel: 'amandel', amande: 'amandel', almendra: 'amandel', mandorla: 'amandel',
  soy: 'soja', soya: 'soja', soja: 'soja', soia: 'soja', coconut: 'kokos', kokos: 'kokos', cocco: 'kokos', coco: 'kokos', rice: 'rijst', rijst: 'rijst', reis: 'rijst', riz: 'rijst', arroz: 'rijst', riso: 'rijst' };
const DAIRY = ['milk', 'drink', 'yoghurt', 'yogurt', 'cream', 'cheese', 'butter', 'melk', 'drank', 'kaas', 'boter', 'room', 'vla', 'milch', 'lait', 'leche', 'joghurt', 'yaourt', 'yogur'];
const CONNECTORS = ['met', 'zonder', 'van', 'in', 'uit', 'op', 'with', 'without', 'from', 'on'];
// the words of a query without the little words and the portion words, and which of them is the food that was eaten
const mainWord = (q) => {
  const all = fold(q).split(/[^a-z0-9]+/).filter(Boolean);
  const core = all.filter((w) => !STOP.includes(singular(w)) && !PORTIONISH.includes(singular(w)));
  if (!core.length) return null;
  const cut = all.findIndex((w) => CONNECTORS.includes(w));
  const before = cut > 0 ? all.slice(0, cut).filter((w) => core.includes(w)) : [];
  const forms = core.filter((w) => FORMS.includes(singular(w)));
  const head = before.length ? before[before.length - 1] : cut === 0 ? core[0] : forms.length ? forms[forms.length - 1] : core[0]; // no kind-of-food word: the first word, a list starts with the main food
  return { all, core, head, hi: core.indexOf(head) };
};
// "almond milk", "oat drink": a plant-based version of a dairy food. Plain milk (or a chocolate with almonds) has other numbers, so a food counts
// only when its name says the words together, also as one word: "Hafermilch", "sojamelk", "amandeldrink"
const PLANT_WORD = new RegExp('\\b(' + Object.keys(PLANT_STEM).join('|') + ')(milch|melk|milk|drink|drank|joghurt|yoghurt)\\b', 'g');
// Italian "latte di riso" is rice milk; a latte on its own stays the coffee ("oat milk latte")
const plantPhrase = (q) => { const m = mainWord(fold(q).replace(PLANT_WORD, '$1 $2').replace(/\blatte (?:di |d )?(riso|soia|mandorla|avena|cocco)\b/g, 'milk $1')); return m && DAIRY.includes(singular(m.head)) && m.core.some((w) => SUBSTITUTE.includes(singular(w))) ? m.core.join(' ') : null; };
const sayPhrase = (f, phrase) => { const n = fold(f.name + ' ' + (f.alt || '')); return n.includes(phrase) || n.includes(phrase.split(' ').reverse().join(' ')) || /haverdrank|amandeldrank|sojadrank|kokosdrank|rijstdrank|plantaardig/.test(n); };
// the foods for a plant phrase: a food named by the very words first ("coconut milk" is Kokosmelk, for cooking), then the table's own plant drinks
// and yoghurts ("oat milk" is "Drink haver-", "soy yoghurt" the soya yoghurt alternative; unsweetened and plain first)
const plantFirst = (db, foods, plant, limit) => {
  const named = foods.filter((f) => fold(f.name + ' ' + (f.alt || '')).includes(plant));
  const own = plantFoods(db, plant).filter((f) => !named.includes(f));
  return named.length || own.length ? named.concat(own).slice(0, limit) : foods.filter((f) => sayPhrase(f, plant));
};
const YOG = ['yoghurt', 'yogurt', 'joghurt', 'yaourt', 'yogur'];
const plantFoods = (db, phrase) => {
  const ws = phrase.split(' ').map(singular);
  const stems = [...new Set(ws.map((w) => PLANT_STEM[w]).filter(Boolean))];
  const yog = ws.some((w) => YOG.includes(w));
  if (!stems.length && !ws.some((w) => /^(plant|vegan|plantaardige?)$/.test(w))) return [];
  const hit = db.items.filter((f) => {
    if (f.src !== 'nevo') return false;
    const n = fold(f.name);
    const kind = yog ? /^plantaardig alternatief voor (vruchten-\/vanille)?yoghurt\b/.test(n) : /^drink (haver|amandel|soja|kokos|rijst)-/.test(n);
    return kind && (!stems.length || stems.some((st) => n.includes(st)));
  });
  const rank = (f) => { const n = fold(f.name); return (/\bm suiker|vruchten|vanille/.test(n) ? 2 : 0) + (/verrijkt/.test(n) ? 1 : 0) + (/alpro|groeidrink|light/.test(n) ? 3 : 0); };
  return hit.sort((a, b) => rank(a) - rank(b) || a.name.length - b.name.length);
};
const looser = (db, q, limit, type = '') => {
  const m = mainWord(q);
  if (!m || m.all.length < 2 || m.all.length > 6 || plantPhrase(q)) return null;
  const { all, core, head, hi } = m;
  const isFood = (f) => new RegExp('(?:^|[^a-z])[a-z]*' + head.replace(/[^a-z0-9]/g, '') + '[a-z]*(?![a-z-])').test(fold(f.name + ' ' + (f.alt || '')));
  for (let k = core.length - (core.length === all.filter((w) => !STOP.includes(singular(w))).length ? 1 : 0); k >= 1; k--) {
    const subs = [];
    const pick = (from, cur) => { if (cur.length === k) { subs.push(cur); return; } for (let i = from; i < core.length; i++) pick(i + 1, [...cur, i]); };
    pick(0, []);
    const near = (s) => s.reduce((n, i) => n + Math.abs(i - hi), 0);
    const out = [];
    let words = '';
    let kept = [];
    for (const sub of subs.filter((x) => x.includes(hi)).sort((x, y) => near(x) - near(y))) {
      const w = sub.map((i) => core[i]).join(' ');
      for (const f of searchOne(db, w, limit * 2, type)) if (isFood(f) && !out.includes(f)) { out.push(f); if (!words) { words = w; kept = sub; } }
      if (out.length) break;
    }
    if (out.length) return { foods: out.slice(0, limit), words, missing: core.filter((_, i) => !kept.includes(i)) };
  }
  return null;
};
// rough small, medium and large portions by kind of food, in grams (the app offers them too)
// Checked against Portie-online: meat portion 100 g, fish 125 g, meat substitute 90 g, a serving spoon of vegetables 55 g, of potatoes 70 g, of rice or beans 60 g,
// a bowl of yoghurt 150 g, a soup bowl 250 g, a handful of nuts 25 g, a biscuit or cake 20 g. Spoon-based sizes are 2, 3 and 4 spoons (vegetables, potatoes) or
// 3, 4 and 5 (rice, pasta, beans). Meals have no RIVM portion: an estimate.
const SIZES = {
  Meals: [200, 350, 500], Restaurant: [200, 350, 500], 'Fast food': [150, 250, 400], Soups: [200, 250, 350],
  Meat: [75, 100, 150], Fish: [75, 125, 175], 'Plant-based': [60, 90, 150], 'Cold cuts': [15, 30, 60],
  Vegetables: [110, 165, 220], Potatoes: [140, 210, 280], Legumes: [180, 240, 300], Fruit: [75, 125, 200],
  Bread: [35, 70, 105], Bakery: [20, 40, 80], Pastry: [20, 40, 80], Cereals: [30, 40, 60],
  Dairy: [100, 150, 250], Cheese: [20, 40, 60], Eggs: [50, 100, 150], 'Nuts and seeds': [15, 25, 50],
  Snacks: [25, 40, 100], Sweets: [15, 30, 60], 'Fats and oils': [5, 10, 20], Spreads: [10, 20, 40], Sauces: [15, 25, 50], Supplements: [15, 30, 60],
};
// which of RIVM's household measures is the everyday one: a normal slice or piece first, spoons and sips last
const measureScore = (m, type, g) => {
  const t = m.toLowerCase();
  if (/afval/.test(t) || (/^stuks/.test(t) && g < 20 && ['Vegetables', 'Potatoes'].includes(type))) return 2; // one green bean is not a portion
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
const FRIES = /^(frites|friet)(?!.*(onbereid|diepvries))/;
const BEER = /^(bier|beer)\b/;
const EXTRA_PORTIONS = [
  [/\b(cornflake|ontbijtgranen|cereal|rice krispies)/, 'kom (bowl)', 40],
  [/^(muesli|granola)|krokante|crunchy muesli/, 'kom (bowl)', 60],
  [/^pap |porridge/, 'kom (bowl)', 250],
  [/(pasta|spaghetti|macaroni|noedels|noodles).*(gekookt|boiled|cooked)/, 'bord (plate)', 250],
  [/(rijst|rice).*(gekookt|boiled|cooked)/, 'bord (plate)', 200],
  [/(couscous|quinoa|bulgur).*(gekookt|boiled|cooked)/, 'bord (plate)', 200],
  [/^pizza\b/, 'hele pizza (whole)', 400],
  [/bolognese/, 'bord (plate)', 400],
  [FRIES, 'klein (small)', 110],
  [FRIES, 'middel (medium)', 175],
  [FRIES, 'groot (large)', 270],
  [BEER, 'glas (glass)', 250],
  [BEER, 'flesje (bottle)', 300],
];
const NOT_EXTRA = /reep|bar\b|saus|sauce|deeg|dough|crust|bodem/;
// foods that come in very different sizes, with the sizes people actually say (Dutch and English): "half a bag of chips" is the portion "zak (bag)" with count 0.5
// and "a large cookie" is the large bakery cookie, so nobody has to guess grams. The result says size_varies; RIVM's own measures stay in the list too.
const LADDERS = [
  { re: /\b(crisps|potato chips|tortilla chips|corn chips|vegetable chips)\b/, not: /frites|fries|prepared av/, sizes: [['handje (handful)', 25], ['klein zakje (small bag)', 40], ['zak (bag)', 175], ['grote zak (large bag)', 250]], note: 'A bag of crisps is 40 g (small), about 175 g (a bag) or 250 g (a large share bag).' },
  { re: /\bcookies?\b|\bkoekjes?\b/, not: /fortune|wafer|dough|dry mix|gingersnap|sandwich|animal|marie|biscuit/, sizes: [['klein koekje (small cookie)', 15], ['koekje (cookie)', 30], ['grote koek (large bakery cookie)', 75]], note: 'A cookie is 15 g (small), 30 g (a normal one) or 75 g (a large bakery cookie).' },
  { re: /^(chocolade (witte|melk|puur|bitter)|chocolate,|candies, (milk chocolate|dark|semisweet|white)|chocoladereep|candybar)/, sizes: [['klein reepje (small bar)', 25], ['reep (bar)', 45], ['grote reep (large bar)', 100], ['tablet (200 g)', 200]], note: 'A chocolate bar is 25 g (small), 45 g (a bar), 100 g (large) or a whole 200 g tablet.' },
  { re: /^(snoepmix|candy mix|candies, )/, not: /chocolate/, sizes: [['handje (handful)', 30], ['zakje (small bag)', 75], ['zak (bag)', 200]], note: 'A handful of sweets is 30 g, a small bag 75 g, a bag 200 g.' },
  { re: /^pizza\b/, sizes: [['punt (slice)', 70], ['hele pizza (whole)', 400]], note: 'A slice of pizza is about 70 g; a whole pizza 400 g.' },
  { re: /^(noten|nuts|pinda|peanuts|almonds|cashew|walnuts)/, not: /taart|cake|butter|ijs|ice cream/, sizes: [['handje (handful)', 30], ['schaaltje (small bowl)', 60]], note: 'A handful of nuts is 30 g.' },
];
// the amounts a food can be given in, best first: RIVM's household measures (grams per one), else rough sizes by kind of food
const portionsOf = (db, it) => {
  const rp = it.src === 'nevo' ? db.portie[it.ref] : null;
  const nm = fold(it.name + ' ' + (it.alt || ''));
  const extra = it.src === 'own' || NOT_EXTRA.test(nm) ? [] : EXTRA_PORTIONS.filter(([re]) => re.test(nm)).map(([, label, grams]) => ({ label, grams }));
  const ladder = it.src === 'own' ? null : LADDERS.find((l) => l.re.test(nm) && !(l.not && l.not.test(nm))) || null;
  const rungs = ladder ? ladder.sizes.map(([label, grams]) => ({ label, grams })) : [];
  const sizes = ladder ? ladder.note : '';
  if (rp && rp.length) {
    const ranked = rp.map((m, i) => [measureScore(String(m[0]), it.type, Number(m[1])), i, m]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    const rivm = ranked.map(([, , m]) => ({ label: String(m[0]), grams: Number(m[1]) })).filter((x) => x.grams > 0);
    return { source: 'RIVM household measures, grams for one', list: [...extra, ...rivm.slice(0, 2), ...rungs, ...rivm.slice(2)], extras: [...extra, ...rungs], sizes };
  }
  const s = SIZES[it.type] || [50, 100, 200];
  return { source: 'rough sizes for this kind of food', list: [...extra, ...rungs, ...['small', 'medium', 'large'].map((label, i) => ({ label, grams: s[i] }))], extras: [...extra, ...rungs], sizes };
};
// raw or cooked, for the foods where it changes the numbers a lot (rice 352 kcal raw, 146 cooked): the amount is the weight in that state
const STATE_GROUPS = ['Meat', 'Fish', 'Grains', 'Potatoes', 'Vegetables', 'Legumes', 'Eggs', 'Plant-based', 'Meals'];
const stateOf = (it) => {
  if (!STATE_GROUPS.includes(it.type)) return '';
  const n = fold(it.name + ' ' + (it.alt || ''));
  if (/\b(rauw|rauwe|onbereid|raw|uncooked|unprepared|dry)\b/.test(n)) return 'raw';
  if (/\b(gekookt|gebakken|gebraden|gegrild|gestoofd|bereid|boiled|cooked|baked|roasted|fried|grilled|steamed|stewed|prepared)\b/.test(n)) return 'cooked';
  return '';
};
  // ---- amounts said with the food: "200g kipfilet", "2 eggs", "half a bag of crisps", "a large cookie", "two handfuls of nuts"
  // numbers as words (to ten), half and quarter, in English, Dutch, German, French, Spanish and Italian (folded: "fünf" is "funf")
  const COUNT_WORDS = {
    one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, couple: 2, half: 0.5, quarter: 0.25,
    een: 1, twee: 2, drie: 3, vier: 4, vijf: 5, zes: 6, zeven: 7, acht: 8, negen: 9, tien: 10, halve: 0.5, kwart: 0.25, anderhalf: 1.5, anderhalve: 1.5,
    eins: 1, zwei: 2, drei: 3, funf: 5, sechs: 6, sieben: 7, neun: 9, zehn: 10, halb: 0.5, halbe: 0.5, halber: 0.5, halbes: 0.5, halben: 0.5, viertel: 0.25, anderthalb: 1.5, eineinhalb: 1.5,
    deux: 2, trois: 3, quatre: 4, cinq: 5, sept: 7, huit: 8, neuf: 9, dix: 10, demi: 0.5, demie: 0.5, moitie: 0.5, quart: 0.25,
    dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6, siete: 7, ocho: 8, nueve: 9, diez: 10, medio: 0.5, media: 0.5, cuarto: 0.25,
    due: 2, tre: 3, quattro: 4, cinque: 5, sei: 6, sette: 7, otto: 8, nove: 9, dieci: 10, mezzo: 0.5, mezza: 0.5, quarto: 0.25,
  };
  // "a", "een", "ein", "un", "une", "uno", "una": one, unless a half follows ("een halve zak", "une demi baguette"); after a half they add nothing ("half a bag")
  const ARTICLES = { a: 1, an: 1, een: 1, ein: 1, eine: 1, einen: 1, einem: 1, un: 1, une: 1, uno: 1, una: 1 };
  const SIZE_WORDS = {
    small: 'small', little: 'small', klein: 'small', kleine: 'small', kleiner: 'small', kleines: 'small', kleinen: 'small', petit: 'small', petite: 'small', petits: 'small', petites: 'small',
    pequeno: 'small', pequena: 'small', pequenos: 'small', pequenas: 'small', piccolo: 'small', piccola: 'small', piccoli: 'small', piccole: 'small',
    medium: 'medium', middel: 'medium', middelgrote: 'medium', middelgroot: 'medium', gemiddelde: 'medium', mittel: 'medium', mittlere: 'medium', mittlerer: 'medium', mittleres: 'medium', mittelgross: 'medium', mittelgrosse: 'medium', mittelgrosser: 'medium',
    moyen: 'medium', moyenne: 'medium', mediano: 'medium', mediana: 'medium',
    large: 'large', big: 'large', groot: 'large', grote: 'large', gross: 'large', grosse: 'large', grosser: 'large', grosses: 'large', grossen: 'large', grand: 'large', grande: 'large', grands: 'large', grandes: 'large', gros: 'large',
    grandi: 'large', grosso: 'large', grossa: 'large',
  };
  const SIZE_RE = { small: /klein|small/, medium: /middel|medium|gemiddeld/, large: /groot|grote|large/ };
  // the unit words people say (singular, folded) and what the portion labels call them (Dutch and English)
  const UNIT_WORDS = {
    bag: /zak|bag/, zak: /zak|bag/, zakje: /zak|bag/, handful: /handje|handful|handvol/, handje: /handje|handful|handvol/, handvol: /handje|handful|handvol/,
    slice: /snee|plak|slice|punt|wedge/, snee: /snee|slice/, plak: /plak|slice/, plakje: /plak|slice/, piece: /stuk|piece/, stuk: /stuk|piece/, stukje: /stuk|piece/,
    bowl: /kom\b|schaal|bowl/, kom: /kom\b|schaal|bowl/, schaaltje: /schaal|bowl/, plate: /bord|plate/, bord: /bord|plate/, glass: /glas|glass/, glas: /glas|glass/,
    cup: /kopje|beker|cup|mug/, kopje: /kopje|beker|cup/, beker: /beker|mug|cup/, can: /blik|can\b/, blikje: /blik|can\b/, bottle: /fles|bottle/, flesje: /fles|bottle/,
    tablespoon: /eetlepel|tablespoon/, eetlepel: /eetlepel|tablespoon/, teaspoon: /theelepel|teaspoon/, theelepel: /theelepel|teaspoon/, spoon: /lepel|spoon/, lepel: /lepel|spoon/,
    bar: /reep|bar\b/, reep: /reep|bar\b/, portion: /portie|portion/, portie: /portie|portion/,
  };
  // the same units in German, French, Spanish and Italian (and Dutch plurals), singular and plural as people say them, folded
  const UNIT_SAID = {
    bag: 'zakken tute tuten beutel packung packchen sachet sachets paquet paquets sac bolsa bolsas bolsita paquete paquetes sacchetto sacchetti busta buste bustina pacchetto pacchetti pack packet package',
    slice: 'scheibe scheiben schnitte schnitten tranche tranches part parts rebanada rebanadas loncha lonchas rodaja rodajas fetta fette',
    snee: 'sneetje sneden', plak: 'plakken', stuk: 'stukken',
    piece: 'stuck stucke stuckchen morceau morceaux piece pieces trozo trozos pieza piezas pezzo pezzi',
    glass: 'glazen glaser verre verres vaso vasos bicchiere bicchieri',
    cup: 'mok tasse tassen taza tazas tazza tazze',
    bowl: 'kommen kommetje schussel schale bol bols cuenco cuencos tazon ciotola ciotole scodella',
    plate: 'borden teller assiette assiettes plato platos piatto piatti',
    can: 'blik dose dosen boite boites canette canettes lata latas lattina lattine',
    bottle: 'fles flessen flasche flaschen bouteille bouteilles botella botellas bottiglia bottiglie',
    handful: 'handvoll poignee poignees punado punados manciata manciate',
    tablespoon: 'essloffel cucharada cucharadas cucchiaio cucchiai',
    teaspoon: 'teeloffel cucharadita cucharaditas cucchiaino cucchiaini',
    spoon: 'loffel cuillere cuilleres cuchara cucharas',
    portion: 'portionen porcion porciones porzione porzioni racion raciones',
    bar: 'repen riegel barre barres barrita barritas barretta barrette',
  };
  const UNIT_OF = {};
  Object.keys(UNIT_SAID).forEach((k) => UNIT_SAID[k].split(' ').forEach((w) => { UNIT_OF[w] = k; }));
  const unitOf = (w) => (UNIT_WORDS[w] ? w : UNIT_WORDS[singular(w)] ? singular(w) : UNIT_OF[w] || UNIT_OF[singular(w)] || null);
  // "of": "a bag of crisps", "een zak van", "deux tranches de pain", "mezzo sacchetto di patatine", "eine Tüte voll"
  const FILLER = ['of', 'van', 'de', 'd', 'du', 'des', 'di', 'del', 'della', 'dello', 'voll', 'vol'];
  // what was typed as plain words with a space between them, "2,5" as 2.5
  const plainWords = (q) => fold(q).replace(/,/g, '.').replace(/['’]/g, ' ').replace(/([a-z])-(?=[a-z])/g, '$1 ').replace(/\s+/g, ' ').trim();
  // { rest: the food words, grams, count, size, unit } or null when no amount is said (or nothing is left to search).
  // named(words) says that a food is called what these words start with ("big mac"): the amount ends there
  const parseAmount = (q, named) => {
    let t = plainWords(q);
    t = t.replace(/\bcuilleres? a (soupe|cafe|the)\b/g, (x, k) => (k === 'soupe' ? 'tablespoon' : 'teaspoon')); // "une cuillère à soupe de"
    const am = {};
    // a weight or volume anywhere: "200g kipfilet", "kipfilet 150 g", "250 ml melk"
    const m = /(?:^|\s)(\d+(?:\.\d+)?)\s*(kg|g|gr|gram|grams|gramm|grammes|gramos|grammi|ml|cl|l)\b/.exec(t);
    // "1.200 g" and "1,200 ml" are twelve hundred, nobody weighs a thousandth of a gram; "1,250 kg" and "0,5 l" are decimals
    if (m) { const n = Number(/^[1-9]\d{0,2}\.\d{3}$/.test(m[1]) && !/^(kg|cl|l)$/.test(m[2]) ? m[1].replace('.', '') : m[1]); am.grams = Math.round(n * ({ kg: 1000, cl: 10, l: 1000 }[m[2]] || 1) * 10) / 10; t = (t.slice(0, m.index) + ' ' + t.slice(m.index + m[0].length)).replace(/\s+/g, ' ').trim(); }
    const words = t.split(' ').filter(Boolean);
    let i = 0, art = false;
    for (; i < words.length - 1; i += 1) { // the food is the last word at least
      const w = words[i];
      const half = COUNT_WORDS[w] != null && COUNT_WORDS[w] < 1;
      if (named && named(words.slice(i))) { if (art) delete am.count; break; } // "a big mac" is no amount, "2 big macs" is two
      if (am.grams == null && /^\d+(\.\d+)?$/.test(w) && am.count == null) am.count = Number(w);
      else if (am.grams == null && /^\d\/\d$/.test(w) && am.count == null) am.count = Number(w[0]) / Number(w[2]);
      else if (am.grams == null && ARTICLES[w] && (am.count == null || am.count < 1)) { if (am.count == null) { am.count = 1; art = true; } } // "half a bag": the article adds nothing
      else if (am.grams == null && COUNT_WORDS[w] != null && (am.count == null || (art && half))) { am.count = COUNT_WORDS[w]; art = false; }
      else if (SIZE_WORDS[w] && !am.size) am.size = SIZE_WORDS[w];
      else if (unitOf(w) && !am.unit && am.grams == null) am.unit = unitOf(w);
      else if (FILLER.includes(w) && i > 0) continue;
      else break;
    }
    am.rest = words.slice(i).join(' ');
    if (!am.rest) return null;
    if (am.grams == null && am.count == null && !am.size && !am.unit) return null; // "a" before a plain food is no amount
    return am;
  };
  // The foods that are called what looks like an amount: "big mac", "half and half", "quattro formaggi", "3 musketeers". The first two words stand next to each other
  // in the name: a size or a figure where the name or a part of it starts ("McDONALD'S, BIG MAC"; further on it says how much is in it, "minimal 2 fruits"),
  // a number word anywhere ("Pizza quattro formaggi"). The other words are in the name too. The names are the ones the tables have: in a translated US name a size is
  // mostly a description ("große Frikadelle").
  const calledSo = (db, words) => {
    const [a, b] = words;
    if (b == null || !(SIZE_WORDS[a] || COUNT_WORDS[a] != null || /^\d+$/.test(a)) || unitOf(b) || FILLER.includes(b)) return [];
    const x = singular(a), y = singular(b);
    if (!/^[a-z0-9]+$/.test(y)) return [];
    const typing = words.length === 2; // the last word can still be on its way: its start is enough
    const re = new RegExp((COUNT_WORDS[a] != null ? '(^|[ (])' : '(^|, )') + a + '[ -]+' + y + (typing ? '' : '(e?s)?(?![a-z0-9])'));
    const toks = wordsOf(words.join(' ')).filter((w) => !STOP.includes(w));
    const fits = (name, ws) => {
      const i = ws ? ws.findIndex((w, k) => w === x && ws[k + 1] && (typing ? ws[k + 1].startsWith(y) : ws[k + 1] === y)) : -1;
      return i >= 0 && (!name || re.test(fold(name))) && toks.every((t) => ws.some((w) => w.startsWith(t)));
    };
    return db.items.filter((f) => fits(f.name, f.w) || fits(f.alt, f.w2) || fits('', f.wsyn) || fits('', f.wsyn3) || (f.src === 'nevo' && !!f.loc && fits(f.loc, wordsOf(f.loc))));
  };
  // a size word that is part of the name ("Petits pois", "Petit pain") is not an amount: only a size was read, and a food's name starts with it
  const amountIn = (db, q) => {
    const am = parseAmount(q, (words) => calledSo(db, words).length > 0);
    if (!am || am.grams != null || am.unit || (am.count != null && am.count !== 1) || !am.size) return am;
    const lead = wordsOf(q).filter((w) => !ARTICLES[w])[0];
    return searchOne(db, q, 4).some((f) => [f.loc, f.name, f.alt].some((n) => n && wordsOf(n)[0] === lead)) ? null : am;
  };
  const englishPart = (label) => { const m = /\(([^)\d]*)\)\s*$/.exec(label); return m ? m[1] : label; };
  // the grams for what was said: a weight as given, or a count of the portion the unit and size name, or of the everyday portion
  const amountFor = (db, it, am) => {
    if (!am) return null;
    if (am.grams != null) return { g: am.grams, label: '' };
    const list = portionsOf(db, it).list.filter((x) => x.grams > 0);
    const test = (x, re) => re.test(fold(x.label));
    let pool = list;
    if (am.unit) pool = pool.filter((x) => test(x, UNIT_WORDS[am.unit]));
    if (am.size) {
      const sized = pool.filter((x) => test(x, SIZE_RE[am.size]));
      if (sized.length || am.unit) pool = sized;
      else pool = list.filter((x) => test(x, SIZE_RE[am.size]));
    } else if (am.unit) {
      const plain = pool.filter((x) => !/klein|small|groot|grote|large|middel|medium/.test(fold(x.label)));
      if (plain.length) pool = plain;
    }
    const hit = pool[0] || (!am.unit && !am.size ? list[0] : null);
    if (!hit) return null;
    const n = am.count != null ? am.count : 1;
    return { g: Math.round(hit.grams * n * 10) / 10, label: (n === 1 ? '' : n === 0.5 ? 'half ' : n + ' × ') + englishPart(hit.label), count: n, portion: hit.label };
  };
  // one search for a typed phrase: the amount words are set aside, a plant version of a dairy food is said to be missing, and when no food has every word the closest ones come with the words left out
  const search = (db, q, opts) => {
    const o = opts || {};
    const limit = o.limit || 8;
    const am = amountIn(db, q);
    const text = am ? am.rest : q;
    let foods = searchFoods(db, text, limit, o.type || '');
    const fixed = foods.fixed || null;
    const plant = plantPhrase(text);
    if (plant) foods = plantFirst(db, foods, plant, limit);
    // "a large cookie", "half a bag of crisps": the foods that have that size or unit come first (a cookie that comes in sizes before a fortune cookie)
    if (am && (am.size || am.unit) && foods.length > 1) {
      const real = (f) => { const x = amountFor(db, f, am); return !!x && !/^(small|medium|large)$/.test(x.portion); };
      foods = foods.filter(real).concat(foods.filter((f) => !real(f)));
    }
    let missing = [], words = '';
    if (!foods.length && !plant) { const l = looser(db, text, limit, o.type || ''); if (l) { foods = l.foods; missing = l.missing; words = l.words; } }
    return { foods: foods, missing: missing, words: words, plant: plant, amount: am, text: text, fixed: (foods.length && !missing.length && fixed) || null };
  };

  var api = { fold: fold, singular: singular, wordsOf: wordsOf, isDrink: isDrink, searchOne: searchOne, searchFoods: searchFoods, aliasFor: aliasFor, mainWord: mainWord, stop: STOP, sizes: SIZES, measureScore: measureScore, plantPhrase: plantPhrase, sayPhrase: sayPhrase, plantFoods: plantFoods, plantFirst: plantFirst, looser: looser, search: search, parseAmount: parseAmount, amountIn: amountIn, localize: localize, spellOptions: spellOptions, editDistance: editDistance, amountFor: amountFor, englishPart: englishPart, portionsOf: portionsOf, stateOf: stateOf, measureScore: measureScore, SIZES: SIZES, STOP: STOP, ALIASES: ALIASES, LADDERS: LADDERS };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.YC_FOODSEARCH = api;
})(typeof window !== 'undefined' ? window : this);
return module.exports; })();
// FOODSEARCH END
// SCHEDHIST BEGIN: a copy of schedhist.js made by tools/sync_plancheck.py. Edit schedhist.js, then run python3 build.py.
const SCHEDHIST: any = (() => { const module: any = { exports: {} };
// Schedule history, personal consistency and the week that is planned. Pure: no page, no storage. Used by the app (window.YC_SCHEDHIST), by the connector
// (supabase/functions/mcp/index.ts, between the SCHEDHIST markers), kept the same by tools/sync_plancheck.py and tests/schedhist.test.mjs.
//
// root.sched_hist is a map { 'YYYY-MM-DD': entry }. An entry says what a week asked of the person from that date on:
//   { v: 1, mode: 'fixed' | 'rotation' | 'none', days: ['Mon', ...], per: n (rotation only), src: 'initial' | 'app' | 'connector' | 'reconcile' | 'restore', at: ms }
// Only the effective date of today is ever written, so a change made today can never rewrite a week that is over. Maps merge key by
// key in the database, so two devices cannot lose each other's entries; a null value stands for "no entry" (an undone change).
// Nothing is reconstructed for the time before the first entry.
(function (root) {
  'use strict';
  var WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  var DATE = /^\d{4}-\d\d-\d\d$/;

  // ---- local calendar dates as 'YYYY-MM-DD' strings, counted in whole days (no time zones: the app hands in the person's own dates)
  function addDays(iso, n) { var d = new Date(iso + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }
  function dowIndex(iso) { return (new Date(iso + 'T12:00:00Z').getUTCDay() + 6) % 7; } // Mon 0 .. Sun 6
  function mondayOf(iso) { return addDays(iso, -dowIndex(iso)); }
  var isDate = function (s) { return typeof s === 'string' && DATE.test(s); };

  // ---- the schedule the app really plans from (active, below), cut down to what sets obligations
  // tpls: { id: { adhoc, weekday } } (the training days). A schedule that names days which no longer exist is no schedule.
  function effective(sc, tpls) {
    tpls = tpls || {};
    var none = { v: 1, mode: 'none', days: [] };
    if (!sc || !sc.enabled) {
      // no schedule: every training day falls on its own weekday, if it has one
      // week: which training day each weekday asks for (the template's id). Exercise edits never touch it; reassigning a weekday does.
      var lw = {};
      var legacy = WD.filter(function (w) { return Object.keys(tpls).some(function (id) { var t = tpls[id]; if (t && !t.adhoc && String(t.weekday || '').slice(0, 3) === w) { if (!lw[w]) lw[w] = id; return true; } return false; }); });
      return legacy.length ? { v: 1, mode: 'fixed', days: legacy, week: lw } : none;
    }
    if (sc.mode === 'fixed') {
      var fixed = WD.filter(function (w) { return sc.week && sc.week[w] && tpls[sc.week[w]]; });
      var fw = {};
      fixed.forEach(function (w) { fw[w] = sc.week[w]; });
      return fixed.length ? { v: 1, mode: 'fixed', days: fixed, week: fw } : none;
    }
    var rot = (sc.rotation || []).filter(function (id) { return tpls[id]; });
    var days = WD.filter(function (w) { return (sc.days || []).indexOf(w) >= 0; });
    if (!days.length || !rot.length) return none;
    var per = Math.round(Number(sc.per_week) || 0);
    per = per >= 1 && per <= 7 ? Math.min(per, days.length) : days.length;
    return { v: 1, mode: 'rotation', days: days, per: per };
  }
  function same(a, b) {
    if (!a || !b) return !a && !b;
    // per belongs to a rotation only: a stale one left on a fixed or none entry (the database merges maps key by key) says nothing
    if (!(a.mode === b.mode && (a.days || []).join() === (b.days || []).join() && (a.mode !== 'rotation' || (a.per || 0) === (b.per || 0)))) return false;
    // which training day a fixed weekday asks for counts only when both entries say (an entry from before it was kept names none: no new
    // version for that alone). A null value is an absent one (the database merges maps key by key).
    if (a.mode === 'fixed' && a.week && b.week) return a.days.every(function (w) { return (a.week[w] || null) === (b.week[w] || null); });
    return true;
  }
  var valid = function (e) { return !!(e && typeof e === 'object' && (e.mode === 'fixed' || e.mode === 'rotation' || e.mode === 'none')); };
  // the dates that hold an entry, oldest first (null and malformed entries are not entries)
  function dates(hist) {
    return Object.keys(hist || {}).filter(function (k) { return isDate(k) && valid(hist[k]); }).sort();
  }
  // the entry in force on a date: the latest one dated on or before it, or null before the first
  function entryAt(hist, date) {
    var ks = dates(hist), found = null;
    for (var i = 0; i < ks.length && ks[i] <= date; i += 1) found = hist[ks[i]];
    return found;
  }
  // what to write so the latest entry equals the effective schedule today: a patch { [today]: entry | null } or null for nothing.
  // The first entry is the initial one (never one for "no schedule" alone). A change undone on the same day removes today's entry.
  function reconcile(hist, eff, today, src, now) {
    var ks = dates(hist);
    if (ks.length && ks[ks.length - 1] > today) return null; // an entry from a clock ahead of this one: leave the history alone
    var cur = ks.indexOf(today) >= 0 ? hist[today] : null;
    // A patch is merged key by key, so a key of today's entry that the new one lacks (per, after a rotation became fixed) would survive:
    // each such key is written as null, which reads as absent.
    var stamp = function (type) {
      var o = { v: 1, mode: eff.mode, days: eff.days.slice(), src: type, at: now || Date.now() };
      if (eff.mode === 'rotation' && eff.per) o.per = eff.per;
      if (eff.mode === 'fixed' && eff.week) {
        o.week = Object.assign({}, eff.week);
        // the week map merges key by key too: a weekday that no longer asks for a day is written as null
        if (cur && cur.week) Object.keys(cur.week).forEach(function (w) { if (!(w in o.week) && cur.week[w] != null) o.week[w] = null; });
      }
      if (cur) Object.keys(cur).forEach(function (k) { if (!(k in o) && cur[k] != null) o[k] = null; });
      var p = {}; p[today] = o; return p;
    };
    var gone = function () { var p = {}; p[today] = null; return p; };
    var before = ks.filter(function (k) { return k < today; });
    var prev = before.length ? hist[before[before.length - 1]] : null;
    if (!ks.length) return eff.mode === 'none' ? null : stamp('initial');
    if (cur) {
      if (!prev) return eff.mode === 'none' ? gone() : same(cur, eff) ? null : stamp(cur.src === 'initial' ? 'initial' : src);
      if (same(prev, eff)) return gone();
      return same(cur, eff) ? null : stamp(src);
    }
    return same(hist[ks[ks.length - 1]], eff) ? null : stamp(src);
  }
  // Entries of a backup that may be added to the history here: dated before the first entry this account has, never over one, and
  // never later than the day the backup was made (cut) or than today. The backup says nothing about the time after cut, so its last
  // entry must not stay in force until this account's own first entry: a 'none' entry dated the day after cut closes that gap, and
  // weekPlan reads a week with such a day as unknown. cut: the backup's date as 'YYYY-MM-DD'; without it, the backup's latest entry date.
  function restoreEntries(have, backup, cut, today, now) {
    var ks = dates(have), first = ks.length ? ks[0] : null, bk = dates(backup), out = {}, n = 0;
    if (!bk.length) return null;
    if (!isDate(cut)) cut = bk[bk.length - 1];
    bk.forEach(function (k) { if (k <= cut && (!isDate(today) || k <= today) && (!first || k < first) && !(have || {})[k]) { out[k] = backup[k]; n += 1; } });
    if (!n) return null;
    var gap = addDays(cut, 1);
    // no gap before the account's own history starts at or before it, and none after today (reconcile refuses a history dated ahead)
    if ((!first || gap < first) && (!isDate(today) || gap <= today) && !(have || {})[gap] && !out[gap]) out[gap] = { v: 1, mode: 'none', days: [], src: 'restore', at: now || Date.now() };
    return out;
  }

  // ---- complete or partial: the finish screen's rule, in one place. Fewer than half of the planned working sets is partial.
  function isPartial(done, planned) { return planned > 0 && done * 2 < planned; }

  // ---- consistency
  // The first week that is counted: the Monday on or after the first entry (a week only part covered is not a week).
  function coverageStart(hist) {
    var ks = dates(hist);
    if (!ks.length) return null;
    return mondayOf(ks[0]) === ks[0] ? ks[0] : addDays(mondayOf(ks[0]), 7);
  }
  // What a week asked of the person, from the entries in force on its days; null when that cannot be known (before the first entry,
  // or a day with no valid schedule). The week keeps what its Monday established; a change made midweek applies from the next Monday:
  //   rotation on Monday: the week's target is that entry's number, whatever the entries say later in the week (also a switch to fixed);
  //   fixed on Monday: each weekday counts under the latest fixed entry in force up to that date. A fixed to fixed change applies from its
  //   day on; a switch to rotation midweek leaves the days after it under the last fixed entry (the rotation starts next Monday).
  // plan.slots: the weekday indexes that ask for a workout (fixed weeks); plan.rot: the week is a rotation week.
  function weekPlan(hist, ws) {
    var cov = coverageStart(hist);
    if (!cov || ws < cov) return null;
    var ents = [], srcs = [], slots = [], tpls = {}, last = null, n = 0, i;
    for (i = 0; i < 7; i += 1) {
      var e = entryAt(hist, addDays(ws, i));
      if (!e || e.mode === 'none') return null;
      ents.push(e);
    }
    var rot = ents[0].mode === 'rotation';
    if (rot) n = ents[0].per || ents[0].days.length;
    else for (i = 0; i < 7; i += 1) {
      if (ents[i].mode === 'fixed') last = ents[i];
      srcs.push(last);
      if (last.days.indexOf(WD[i]) >= 0) { slots.push(i); n += 1; tpls[i] = (last.week && last.week[WD[i]]) || null; }
    }
    return { ws: ws, ents: ents, srcs: srcs, rot: rot, slots: slots, planned: n, tpls: tpls };
  }
  // The planned workout a key of S.weeks[ws].moves stands for: 'tpl@Mon' (a fixed day), 'tpl@2027-01-04' (the date a rotation workout was
  // planned on) or a training day's id (no schedule). Gives the weekday index of the slot, -1 when any open slot of the week is meant,
  // and null for what is not a planned workout of that week: extras ('add:...'), markers ('repl:...'), a weekday the week does not ask
  // for, a date outside the week. A date key counts in a rotation week, and in a fixed week on a day a rotation entry covers.
  function keySlot(plan, key) {
    if (/^(add|repl):/.test(key)) return null;
    var m = /@([^@]+)$/.exec(key);
    if (!m) return plan.rot ? null : -1;
    var x = m[1], i = WD.indexOf(x);
    if (i >= 0) return !plan.rot && plan.slots.indexOf(i) >= 0 ? i : null;
    if (!isDate(x) || mondayOf(x) !== plan.ws) return null;
    if (plan.rot) return -1;
    i = dowIndex(x);
    return plan.ents[i].mode === 'rotation' && plan.slots.indexOf(i) >= 0 ? i : null;
  }
  // What a week's own moves do to it. Each is { key, slot, kind: 'skip' } (removed on purpose) or { key, slot, kind: 'move', to } (the
  // workout is asked for on another date, in this week or another). A replaced workout (marker 'repl:<key>', a date) is a move to the
  // date of the workout that replaced it, not a removal: the new workout is done in its place, in whichever week that date is.
  // One fate for a planned slot, and never more than the week asked for, so stale keys cannot make a negative week.
  // skipped: how many were removed; out: the moves that leave this week; inweek: those that stay in it.
  // weeks (optional): the week documents by Monday. The replacement is looked up on its date, in whichever week that is: if it was
  // removed there it is a removal (the person took the workout out of the plan), if it was moved on, the workout follows it.
  // Several workouts added on that date: any that stays keeps the obligation there, so nothing is erased on a guess.
  function replFate(r, weeks) {
    if (!weeks) return { kind: 'move', to: r };
    var wk = weeks[mondayOf(r)] || {}, adds = (wk.adds || {})[r] || [], mv = wk.moves || {}, dest = null, i;
    if (!adds.length) return { kind: 'move', to: r };
    for (i = 0; i < adds.length; i += 1) {
      var v = mv['add:' + adds[i] + ':' + r];
      if (v === 'skip') continue;
      if (isDate(v) && v !== r) { dest = dest || v; continue; }
      return { kind: 'move', to: r };
    }
    return dest ? { kind: 'move', to: dest } : { kind: 'skip' };
  }
  function weekMoves(plan, wk, weeks) {
    var moves = (wk && wk.moves) || {}, used = {}, all = [];
    Object.keys(moves).sort().forEach(function (k) {
      var slot = keySlot(plan, k);
      if (slot === null || (slot >= 0 && used[slot])) return;
      var v = moves[k], r = moves['repl:' + k], f = null;
      if (v === 'skip') { if (r == null || r === '') f = { kind: 'skip' }; else if (isDate(r)) f = replFate(r, weeks); }
      else if (isDate(v)) f = { kind: 'move', to: v };
      if (!f) return;
      if (slot >= 0) used[slot] = 1;
      f.key = k; f.slot = slot;
      var tm = /^(.+)@[^@]+$/.exec(k); f.tpl = tm ? tm[1] : (slot < 0 && !/@/.test(k) ? k : null);
      all.push(f);
    });
    var fates = all.filter(function (f) { return f.kind === 'skip'; }).concat(all.filter(function (f) { return f.kind === 'move'; })).slice(0, plan.planned);
    var moved = fates.filter(function (f) { return f.kind === 'move'; });
    return {
      fates: fates,
      skipped: fates.length - moved.length,
      out: moved.filter(function (f) { return mondayOf(f.to) !== plan.ws; }),
      inweek: moved.filter(function (f) { return mondayOf(f.to) === plan.ws; }),
    };
  }
  // The planned workouts of one week after its own moves, as slots { date: the date it is asked for, null when no date is known }:
  // fixed weeks: one slot on each day that asks for a workout; rotation weeks: as many undated slots as the week's number.
  function weekSlots(plan, mv) {
    var base = [], i;
    if (plan.rot) for (i = 0; i < plan.planned; i += 1) base.push({ date: null });
    else plan.slots.forEach(function (d) { base.push({ idx: d, date: addDays(plan.ws, d), tpl: (plan.tpls || {})[d] || null }); });
    // a fate that names its day first, so one that names none (a training day's id, no schedule) never takes a day another one names
    mv.fates.filter(function (f) { return f.slot >= 0; }).concat(mv.fates.filter(function (f) { return f.slot < 0; })).forEach(function (f) {
      var at = -1;
      if (f.slot >= 0) for (i = 0; i < base.length; i += 1) if (base[i].idx === f.slot && !base[i].fate) { at = i; break; }
      if (at < 0) for (i = 0; i < base.length; i += 1) if (!base[i].fate) { at = i; break; }
      if (at >= 0) base[at].fate = f;
    });
    var out = [];
    base.forEach(function (b) {
      var mk = function (date, tpl) { var s = { date: date }; if (tpl) s.tpl = tpl; return s; };
      if (!b.fate) out.push(mk(b.date, b.tpl));
      else if (b.fate.kind === 'move' && mondayOf(b.fate.to) === plan.ws) out.push(mk(b.fate.to, b.tpl || b.fate.tpl));
    });
    return out;
  }
  // The consistency of the n weeks before the current one. opts: { hist, weeks: {ws: {moves}}, sessions: [{date, tpl, adhoc, work, planned}],
  // today, n }. sessions are the workouts with something ticked. Every one of the weeks must be known, or there is no figure:
  // { ok: false, covered: how many of the latest weeks are known }.
  // Per week the planned workouts are slots (weekSlots): what the history asked, less those removed on purpose or handed to another
  // week, plus those handed to this one (a moved or replaced workout is a slot on the date it was moved or replaced to). Each logged
  // workout fills at most one slot, and a slot is filled by at most one workout:
  //   1. a workout on the date of a slot fills it;
  //   2. a workout left over fills a slot of its own week that is still open (the app treats a workout of the week as covering the
  //      planned one, as weekSettled does), unless it is an extra: a workout the person put on a date with "adds" for itself
  //      (Change today's workout, a day added on a rest day) fills no open slot. It counts only where a slot was put on its date,
  //      which is what a replacement does. In a rotation week, whose slots have no dates, an added workout on one of the days the
  //      rotation can use takes the place of a rotation workout and counts.
  // So extras add nothing: neither a surplus in one week nor an added workout covers a miss. A workout is counted once per date and
  // training day. A partial one is below half of the sets it planned (isPartial) and fills its slot as partial, not completed.
  function consistency(opts) {
    var n = opts.n || 4, hist = opts.hist || {}, weeks = opts.weeks || {};
    var cur = mondayOf(opts.today);
    var list = [], i;
    for (i = n; i >= 1; i -= 1) list.push(addDays(cur, -7 * i));
    var plans = {};
    list.forEach(function (ws) { plans[ws] = weekPlan(hist, ws); });
    var covered = 0;
    for (var j = list.length - 1; j >= 0 && plans[list[j]]; j -= 1) covered += 1;
    if (covered < n) return { ok: false, covered: covered, n: n };
    // workouts handed over by any week (also those outside the window), by the week that receives them
    var incoming = {};
    Object.keys(weeks).forEach(function (src) {
      var sp = isDate(src) && mondayOf(src) === src ? weekPlan(hist, src) : null;
      if (!sp) return; // a week with no known history asked for nothing we can show
      weekMoves(sp, weeks[src], weeks).out.forEach(function (o) { var d = mondayOf(o.to), s = { date: o.to }; if (o.tpl) s.tpl = o.tpl; (incoming[d] = incoming[d] || []).push(s); });
    });
    // the workouts with something done, each date and training day once (the most complete one when a date is listed twice)
    var byId = {};
    (opts.sessions || []).forEach(function (s) {
      if (!s || !s.tpl || s.adhoc || !(s.work >= 0) || !isDate(s.date)) return;
      var id = s.date + '|' + s.tpl;
      if (!byId[id] || s.work > byId[id].work) byId[id] = s;
    });
    var sessions = Object.keys(byId).sort().map(function (id) {
      var s = byId[id], wk = weeks[mondayOf(s.date)] || {};
      return { date: s.date, tpl: s.tpl, partial: isPartial(s.work, s.planned || 0), added: ((wk.adds || {})[s.date] || []).indexOf(s.tpl) >= 0, used: false };
    }).sort(function (a, b) { return a.partial === b.partial ? 0 : a.partial ? 1 : -1; }); // complete ones first
    var tot = { planned: 0, completed: 0, partial: 0, missed: 0, skipped: 0 };
    list.forEach(function (ws) {
      var plan = plans[ws], mv = weekMoves(plan, weeks[ws], weeks);
      var slots = weekSlots(plan, mv).concat(incoming[ws] || []);
      var mine = sessions.filter(function (s) { return mondayOf(s.date) === ws; });
      var fill = function (sl, ok) {
        for (var k = 0; k < mine.length; k += 1) {
          var s = mine[k];
          if (s.used || !ok(s)) continue;
          s.used = true; sl.by = s;
          return;
        }
      };
      slots.forEach(function (sl) { if (sl.date) fill(sl, function (s) { return s.date === sl.date; }); });
      slots.forEach(function (sl) {
        if (sl.by) return;
        // a fixed slot that names its training day (the entry kept it) is made up by that day only, as weekSettled covers a planned
        // day by a logged one of the same template; Legs trained early does not cover a missed Push
        fill(sl, function (s) { return (!sl.tpl || s.tpl === sl.tpl) && (!s.added || (plan.rot && plan.ents[0].days.indexOf(WD[dowIndex(s.date)]) >= 0)); });
      });
      var c = 0, p = 0;
      slots.forEach(function (sl) { if (sl.by) { if (sl.by.partial) p += 1; else c += 1; } });
      tot.planned += slots.length; tot.completed += c; tot.partial += p; tot.missed += slots.length - c - p; tot.skipped += mv.skipped;
    });
    return { ok: true, n: n, from: list[0], to: addDays(cur, -1), planned: tot.planned, completed: tot.completed, partial: tot.partial, missed: tot.missed, skipped: tot.skipped };
  }

  // ---- a rolling order: which workout comes next (the app's week and the connector's next_day both ask here).
  // rot: the order, as ids (one may be in it more than once). The line holds the places of the order, the next one first. A place that is
  // trained goes to the back, so whatever waited longest is next. Putting another workout on a day uses up the place of that day, and then
  //   how 'on' (the default): the order goes on from the workout that was chosen;
  //   how 'swap': the two trade places, once. Every other day stays as it was.
  // A chosen workout that is not in the order just takes the place of the one it replaces.
  function rolling(rot, how) {
    var q = rot.map(function (_, i) { return i; }), lent = {}; // lent: a place that has the workout of another place this round
    var own = function (i) { return lent[i] == null ? i : lent[i]; }; // the place whose workout is trained here
    var on = function (i) { return rot[own(i)]; };
    var find = function (tpl, not) { for (var k = 0; k < q.length; k += 1) if (k !== not && on(q[k]) === tpl) return k; return -1; };
    var use = function (k) { var i = q[k], o = own(i); q = q.slice(0, k).concat(q.slice(k + 1), [i]); delete lent[i]; return o; };
    return { // take and replace return the place in the order of the workout that is trained, -1 for one that is not in it
      take: function (tpl) { var k = find(tpl); return k < 0 ? -1 : use(k); },
      replace: function (old, tpl) {
        var r = Math.max(0, find(old));
        if (old === tpl) return use(r);
        var c = find(tpl, how === 'swap' ? r : -1);
        if (c < 0) { use(r); return -1; }
        if (how === 'swap') { var o = own(q[c]); lent[q[c]] = own(q[r]); use(r); return o; }
        lent = {};
        var i = q[c];
        q = q.slice(c + 1).concat(q.slice(0, c + 1));
        return i;
      },
      // the next workout, passing over the ones in avoid (an object by id) while there is another
      next: function (avoid) { for (var k = 0; k < q.length; k += 1) if (!avoid || !avoid[on(q[k])]) return on(q[k]); return on(q[0]); },
    };
  }
  // What makes two workouts the same day: push, pull or legs, or else the name without its letter or number (Upper A and Upper B).
  function groupOf(kind, name) {
    if (kind === 'push' || kind === 'pull' || kind === 'legs') return kind;
    var n = String(name || '').toLowerCase().replace(/\([^)]*\)\s*$/, '').trim(), base = n.replace(/(?:[\s._–-]+(?:[a-f]|i{1,3}|iv)|[\s._–-]*\d{1,2})$/, '').trim();
    return 'name:' + (base || n);
  }
  // The workouts of the order to keep off the day after tpl: the same day again (group: id -> groupOf). Two that stand right after each
  // other in the order itself are the person's own choice and stay, and so does an order that is one and the same day (Full body A, B, C).
  function notAfter(rot, group, tpl) {
    var k = group(tpl), out = {};
    if (rot.every(function (id) { return group(id) === k; })) return out;
    rot.forEach(function (id) { if (group(id) === k && !rot.some(function (x, i) { return x === tpl && rot[(i + 1) % rot.length] === id; })) out[id] = true; });
    return out;
  }
  // The workout that tpl took the place of on a date, or null: the marker 'repl:<workout>@<date it was planned on>' in the week's moves,
  // beside the added workout itself: the first of the day in adds, for a workout trained on top of it comes after it. A workout that was
  // moved on or removed after that replaces nothing.
  function replacedOn(weeks, date, tpl) {
    var wk = (weeks || {})[mondayOf(date)] || {}, mv = wk.moves || {}, old = null;
    if (((wk.adds || {})[date] || [])[0] !== tpl || mv['add:' + tpl + ':' + date]) return null;
    Object.keys(mv).sort().forEach(function (k) { var m = /^repl:(.+)@\d{4}-\d\d-\d\d$/.exec(k); if (m && mv[k] === date && !old) old = m[1]; });
    return old;
  }
  // Workouts moved to a later date that is still to come: [{ tpl, was, date }]. Each has had its turn on the date it was planned on, so the
  // order goes on without it until its new date.
  function movedOn(rot, weeks, from) {
    var out = [];
    Object.keys(weeks || {}).sort().forEach(function (w) {
      var mv = (weeks[w] || {}).moves || {};
      Object.keys(mv).sort().forEach(function (k) { var m = /^(.+)@(\d{4}-\d\d-\d\d)$/.exec(k); if (m && isDate(mv[k]) && rot.indexOf(m[1]) >= 0 && mv[k] > m[2] && mv[k] >= from) out.push({ tpl: m[1], was: m[2], date: mv[k] }); });
    });
    return out;
  }
  // the line after everything that was trained. done: [{ date, tpl }], oldest first
  function rollingAfter(rot, done, weeks, how) {
    var L = rolling(rot, how);
    done.forEach(function (s) { var old = replacedOn(weeks, s.date, s.tpl); if (old) L.replace(old, s.tpl); else L.take(s.tpl); });
    return L;
  }

  // ---- the week: which workout is planned on which date. One piece of logic for Train, the week, the month and the calendar of the app
  // (weekModel in src/yes-coach.html) and for next_day of the connector, so they can never name different workouts.
  // c: { sc: active(...), tpls: the training days by id, done: [{ date, tpl }] every workout with something ticked, weeks: { monday: { moves,
  // adds } }, today, how: 'on' | 'swap' }.
  // A planned workout is { key, tpl, date }: key is its name in the moves of its week. It can also have: rolling and placed (from a rolling
  // order: its date is where it ends up already), old (what it replaced), src (the week that holds its move, when that is another one).
  var DAY_KEY = /^(.+)@(\d{4}-\d\d-\d\d)$/, REPL_KEY = /^repl:(.+)@(\d{4}-\d\d-\d\d)$/;
  // The schedule to plan from: null when there is none (each workout on its own weekday), without the workouts that were deleted. An order
  // with no days or no workouts left is a week with nothing in it.
  function active(sc, tpls) {
    if (!sc || !sc.enabled) return null;
    if (sc.mode === 'fixed') return sc;
    var rot = (sc.rotation || []).filter(function (id) { return tpls[id] && !tpls[id].adhoc; });
    return (sc.days || []).length && rot.length ? Object.assign({}, sc, { rotation: rot }) : { enabled: true, mode: 'fixed', week: {} };
  }
  // the workouts of the plan, in the order of the list
  function listed(tpls) { return Object.keys(tpls).filter(function (id) { return tpls[id] && !tpls[id].adhoc; }).sort(function (a, b) { return (tpls[a].order || 0) - (tpls[b].order || 0); }); }
  function groupIn(tpls) { return function (id) { var t = tpls[id] || {}; return groupOf(String(t.kind || '').toLowerCase(), t.name); }; }
  var dayNo = function (iso) { return Math.floor(Date.parse(iso + 'T00:00:00Z') / 864e5); };
  // Which n of the days to train, so that the workouts are as far apart as they can be: the smallest number of days between two of them as
  // large as possible, then the next smallest and so on; then the fewest times three days in a row; then the earliest days. Days are
  // numbers, rising. fixed: days of the same week that are used already. before and after: the last days before it and the first ones after
  // it; without after, the week is followed by itself.
  function spread(days, n, fixed, before, after) {
    var best = [], score = null;
    (function pick(from, got) {
      var i, all, line, g = [], three = 0;
      if (got.length < n) { for (i = from; i <= days.length - (n - got.length); i += 1) pick(i + 1, got.concat(days[i])); return; }
      all = fixed.concat(got).sort(function (a, b) { return a - b; });
      line = before.concat(all, (after || all.map(function (x) { return x + 7; })).slice(0, 2));
      for (i = 1; i < line.length; i += 1) {
        if (i >= before.length && i <= before.length + all.length) g.push(line[i] - line[i - 1]);
        if (i > 1 && line[i] - line[i - 2] === 2) three += 1;
      }
      g.sort(function (a, b) { return a - b; }).push(-three);
      for (i = 0; score && i < g.length && g[i] === score[i];) i += 1;
      if (!score || g[i] > score[i]) { best = got; score = g; }
    })(0, []);
    return best;
  }
  // What was done to a rolling order by hand, in the documents of every week (a workout moved here can be written in a later week).
  // pins: the workouts that were put on a date (moved there, put there as a replacement, or added), oldest document first: { key, tpl, date,
  //   src, in: it is in the order, old, was: the date it was moved from }
  // shut: dates the order gives nothing to any more, because their workout was moved, skipped or replaced
  // used: dates that count as one of the workouts of their week: what was trained, and what was moved, skipped or replaced. A workout that
  //   was added on top does not count, and neither does one that was moved or replaced and then missed: it is still to do.
  function byHand(c) {
    var rot = c.sc.rotation, pins = [], shut = {}, used = {}, own = {}, did = {};
    c.done.forEach(function (s) { if (s.tpl) (did[s.date] = did[s.date] || {})[s.tpl] = 1; });
    var isDone = function (p) { return !!(did[p.date] && did[p.date][p.tpl]); };
    var put = function (p, slots) {
      p.done = isDone(p);
      if (p.done) own[p.date + '|' + p.tpl] = 1;
      if (p.done || p.date >= c.today) slots.forEach(function (d) { used[d] = 1; });
      pins.push(p);
    };
    Object.keys(c.weeks).filter(isDate).sort().forEach(function (ws) {
      var wk = c.weeks[ws] || {}, mv = wk.moves || {}, adds = wk.adds || {}, stood = {}; // stood: by date, the dates of the workouts replaced there
      Object.keys(mv).forEach(function (k) {
        var r = REPL_KEY.exec(k), m = r ? null : DAY_KEY.exec(k), v = mv[k];
        // a replaced day is used, also when its new workout was skipped or moved on; not when that workout is deleted
        if (r && adds[v] && c.tpls[adds[v][0]]) {
          shut[v] = 1;
          // what stood there had been added by hand itself (the app leaves its 'skip' beside the mark): not one of the workouts of the week
          if (r[2] !== v || (!mv['add:' + r[1] + ':' + v] && c.sc.days.indexOf(WD[dowIndex(v)]) >= 0)) (stood[v] = stood[v] || []).push(r[2]);
        }
        if (!m || rot.indexOf(m[1]) < 0) return;
        shut[m[2]] = 1;
        if (v === 'skip') used[m[2]] = 1;
        else if (isDate(v)) put({ key: k, tpl: m[1], date: v, src: ws, in: true, old: null, was: m[2] }, [m[2]]);
      });
      Object.keys(adds).forEach(function (d) {
        (adds[d] || []).forEach(function (tpl, i) {
          var k = 'add:' + tpl + ':' + d, to = mv[k] || d, slots = (!i && stood[d]) || [];
          if (!c.tpls[tpl]) return;
          if (!isDate(to)) slots.forEach(function (x) { used[x] = 1; });
          else put({ key: k, tpl: tpl, date: to, src: ws, in: rot.indexOf(tpl) >= 0, old: replacedOn(c.weeks, d, tpl), was: null }, slots);
        });
      });
    });
    c.done.forEach(function (s) { if (s.tpl && !(c.tpls[s.tpl] || {}).adhoc && !own[s.date + '|' + s.tpl]) used[s.date] = 1; });
    return { pins: pins, shut: shut, used: used };
  }
  // The dates a rolling order has a workout on, from one date to another. sc.days are the days the person can train, sc.per_week how many
  // workouts a week. As many workouts as days (or no number): every one of the days. Fewer: they are spread, week after week. In a week that is
  // going, what was done counts and the rest goes on the days that are left, so a missed day is made up while there are days for it. A day
  // that was changed by hand leaves the other days where they were.
  function orderDates(c, hand, from, upto) {
    var per = Math.round(Number(c.sc.per_week) || 0), all = !(per >= 1 && per < c.sc.days.length), out = {}, idx = [], pinned = {}, i;
    for (i = 0; i < 7; i += 1) if (c.sc.days.indexOf(WD[i]) >= 0) idx.push(i);
    hand.pins.forEach(function (p) { if (!p.done) pinned[p.date] = 1; });
    var used = Object.keys(hand.used).sort().map(dayNo), usual = all ? [] : spread(idx, per, [], [], null).map(function (x) { return x + 7; });
    var ws = mondayOf(from), last = used.filter(function (x) { return x < dayNo(ws) && x >= dayNo(ws) - 7; }).slice(-2); // the last days of the week before
    if (!last.length) last = usual.slice(-2).map(function (x) { return x - 14 + dayNo(ws); }); // nothing then: as if it had been a usual week
    for (; ws <= upto; ws = addDays(ws, 7)) {
      var mon = dayNo(ws), can = idx.filter(function (x) { var d = addDays(ws, x); return d >= from && !hand.shut[d] && (all || !pinned[d]); });
      var fixed = used.map(function (x) { return x - mon; }).filter(function (x) { return x >= 0 && x < 7; });
      can = all ? can : can.filter(function (x) { return fixed.indexOf(x) < 0; });
      var got = all ? can : spread(can, Math.max(0, Math.min(can.length, per - fixed.length)), fixed, last.map(function (x) { return x - mon; }), usual);
      got.forEach(function (x) { out[addDays(ws, x)] = 1; });
      last = last.concat(fixed.concat(got).sort(function (a, b) { return a - b; }).map(function (x) { return x + mon; })).slice(-2);
    }
    return out;
  }
  // The rolling order from today on, over the whole log: the next date gets the workout trained longest ago; workouts never trained come first,
  // in the order of the list. A workout put on a date by hand counts on that date, and the days after it follow on from it. One that was moved
  // leaves its old date free. The order keeps the same workout off the two days before such a date, and two workouts for the same muscles off
  // two days in a row, unless the order itself has them so. A workout that replaces the planned one uses up that day: nothing is pushed back.
  // The order then goes on from the new workout, or the two trade places (how 'swap').
  function orderPlan(c, upto) {
    var rot = c.sc.rotation, group = groupIn(c.tpls), hand = byHand(c), out = [], today = c.today;
    var from = c.done.some(function (s) { return s.date === today; }) ? addDays(today, 1) : today;
    var line = rollingAfter(rot, c.done.filter(function (s) { return s.tpl; }).sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; }), c.weeks, c.how);
    var trained = {}, chosen = {}; // what is trained or planned on a date, for the day after it; what was put on a date by hand, also for the day before
    var on = function (m, d, tpl) { (m[d] = m[d] || []).push(tpl); };
    // What was put on today by hand stays there until it is trained, also when something else was trained today. Not what replaced today's own
    // workout: the day is used by what was trained instead.
    var open = hand.pins.filter(function (p) { return p.date >= today && !p.done && !(p.old && from > today && p.key.slice(-10) === today); });
    open.forEach(function (p) { on(trained, p.date, p.tpl); if (!p.old) on(chosen, p.date, p.tpl); });
    c.done.forEach(function (s) { if (s.tpl && s.date >= addDays(from, -1)) on(trained, s.date, s.tpl); });
    var dates = orderDates(c, hand, from, upto), later = movedOn(rot, c.weeks, today).filter(function (p) { return open.some(function (o) { return o.was === p.was && o.tpl === p.tpl; }); });
    later.filter(function (p) { return p.was < today; }).forEach(function (p) { line.take(p.tpl); });
    for (var d = today; d <= upto; d = addDays(d, 1)) {
      var here = open.filter(function (p) { return p.in && p.date === d; }), off = {};
      later.filter(function (p) { return p.was === d; }).forEach(function (p) { line.take(p.tpl); }); // it has had its turn: tomorrow is for the next one
      // src: the week whose document holds the pin's move, so Move, Remove and drag write there and not to the week being looked at
      here.forEach(function (p) { out.push({ key: p.key, tpl: p.tpl, date: d, rolling: true, placed: true, idx: p.old ? line.replace(p.old, p.tpl) : line.take(p.tpl), src: p.src, old: p.old }); });
      open.filter(function (p) { return !p.in && p.old && p.date === d; }).forEach(function (p) { line.replace(p.old, p.tpl); });
      if (here.length || !dates[d]) continue;
      open.forEach(function (p) { if (p.in && !p.old && p.date > d && p.date <= addDays(d, 2)) off[p.tpl] = true; }); // a replaced day changes the days after it, never the ones before
      var soon = Object.assign({}, off);
      (trained[addDays(d, -1)] || []).forEach(function (x) { Object.assign(off, notAfter(rot, group, x)); });
      (chosen[addDays(d, 1)] || []).forEach(function (x) { rot.forEach(function (id) { if (group(id) === group(x)) off[id] = true; }); });
      var tpl = line.next(off);
      if (off[tpl]) tpl = line.next(soon); // nothing else in the order
      on(trained, d, tpl);
      out.push({ key: tpl + '@' + d, tpl: tpl, date: d, rolling: true, placed: true, idx: line.take(tpl) });
    }
    return out;
  }
  // The planned workouts of one week before the moves of that week. away: only what a move of that week can put in another one (the moves of a
  // rolling order are in orderPlan already).
  function weekItems(c, ws, away) {
    var out = [], sun = addDays(ws, 6), sc = c.sc, roll = !!sc && sc.mode === 'rotation';
    if (roll) { if (!away) out = orderPlan(c, sun).filter(function (p) { return p.date >= ws; }); }
    else if (sc) WD.forEach(function (w, i) { var id = (sc.week || {})[w]; if (id && c.tpls[id]) out.push({ key: id + '@' + w, tpl: id, date: addDays(ws, i) }); });
    else listed(c.tpls).forEach(function (id) { var i = WD.indexOf(String(c.tpls[id].weekday || '').slice(0, 3)); if (i >= 0) out.push({ key: id, tpl: id, date: addDays(ws, i) }); });
    // a workout put on a date by hand (Replace, Another workout, or on a rest day) is one of its own; one from the order is in orderPlan
    var adds = (c.weeks[ws] || {}).adds || {};
    Object.keys(adds).forEach(function (d) {
      (adds[d] || []).forEach(function (tpl) {
        if (!c.tpls[tpl] || d < ws || d > sun || (roll && sc.rotation.indexOf(tpl) >= 0)) return;
        var p = { key: 'add:' + tpl + ':' + d, tpl: tpl, date: d }, old = roll ? replacedOn(c.weeks, d, tpl) : null;
        if (old) p.old = old; // it stands for a workout of the order
        out.push(p);
      });
    });
    return out;
  }
  // Where the planned workouts of a week go, and which of them a finished workout covers: { own, here }, lists of { p, to, skip, done }. own: the
  // workouts of this week, also those that a move took to another one. here: those another week moved into this one.
  // A finished workout covers the one that was planned on its own date first, after the moves. One that is left over then covers another planned
  // day of its week with the same workout, so a day trained early or late is not asked for again. A workout put on a date by hand is covered on
  // that date only: the same workout on another day is not the one that was asked for.
  function weekSettled(c, ws) {
    var sun = addDays(ws, 6), inWeek = function (d) { return d >= ws && d <= sun; };
    var placed = function (w, away) {
      var mv = (c.weeks[w] || {}).moves || {};
      return weekItems(c, w, away).map(function (p) { var v = p.placed ? null : mv[p.key]; return { p: p, to: isDate(v) ? v : p.date, skip: v === 'skip', done: false }; });
    };
    var own = placed(ws), here = [];
    Object.keys(c.weeks).forEach(function (w) {
      var mv = (c.weeks[w] || {}).moves || {};
      if (w === ws || !isDate(w) || !Object.keys(mv).some(function (k) { return isDate(mv[k]) && inWeek(mv[k]); })) return;
      placed(w, true).forEach(function (x) { if (!x.skip && inWeek(x.to)) here.push(Object.assign(x, { p: Object.assign({}, x.p, { src: w }) })); });
    });
    var list = own.concat(here).filter(function (x) { return !x.p.placed; });
    c.done.filter(function (s) { return s.tpl && inWeek(s.date); }).filter(function (s) {
      var on = list.filter(function (x) { return !x.skip && x.to === s.date && x.p.tpl === s.tpl; });
      on.forEach(function (x) { x.done = true; }); // a date has a workout once: two of the same that were put on it are one
      return !on.length;
    }).forEach(function (s) {
      var x = list.filter(function (y) { return !y.done && y.p.tpl === s.tpl && !/^add:/.test(y.p.key); })[0];
      if (x) x.done = true;
    });
    return { own: own, here: here };
  }
  // what is planned in a week and not done yet: { date: [workouts] } for its seven dates
  function weekPlanned(c, ws) {
    var out = {}, w = weekSettled(c, ws), i;
    for (i = 0; i < 7; i += 1) out[addDays(ws, i)] = [];
    w.own.forEach(function (x) { if (!x.done && !x.skip && out[x.to]) out[x.to].push(x.p); });
    w.here.forEach(function (x) {
      // moved here from another week, and trained in that week after all
      if (!x.done && !weekSettled(c, x.p.src).own.some(function (y) { return y.p.key === x.p.key && y.done; })) out[x.to].push(x.p);
    });
    return out;
  }
  // the first planned workout from a date on, within two weeks: { date, tpl, key, ... } or null
  function nextPlanned(c, from) {
    var seen = {}, i, d, ws, p;
    for (i = 0; i < 14; i += 1) {
      d = addDays(from, i); ws = mondayOf(d);
      p = (seen[ws] = seen[ws] || weekPlanned(c, ws))[d][0];
      if (p) return Object.assign({}, p, { date: d });
    }
    return null;
  }
  // Nothing planned at all (no training days chosen): the workout after the last one trained in the list, else the one for today's weekday, else
  // the first. { tpl, after: the last one trained, or null }, null without workouts.
  function nextInList(c) {
    var ids = listed(c.tpls), last = null;
    c.done.forEach(function (s) { if (ids.indexOf(s.tpl) >= 0 && (!last || s.date >= last.date)) last = s; });
    if (last) return { tpl: ids[(ids.indexOf(last.tpl) + 1) % ids.length], after: last.tpl };
    var fit = ids.filter(function (id) { return String(c.tpls[id].weekday || '').slice(0, 3) === WD[dowIndex(c.today)]; })[0];
    return ids.length ? { tpl: fit || ids[0], after: null } : null;
  }

  root.YC_SCHEDHIST = { rolling: rolling, groupOf: groupOf, notAfter: notAfter, movedOn: movedOn, replacedOn: replacedOn, rollingAfter: rollingAfter, WD: WD, addDays: addDays, mondayOf: mondayOf, effective: effective, same: same, dates: dates, entryAt: entryAt, reconcile: reconcile, restoreEntries: restoreEntries, isPartial: isPartial, coverageStart: coverageStart, weekPlan: weekPlan, weekMoves: weekMoves, weekSlots: weekSlots, consistency: consistency, active: active, spread: spread, orderPlan: orderPlan, weekPlanned: weekPlanned, nextPlanned: nextPlanned, nextInList: nextInList };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.YC_SCHEDHIST;
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this));
return module.exports; })();
// SCHEDHIST END
// matching, ranking, portions and amounts: one module for the app and the connector
const { fold, wordsOf, isDrink, searchFoods, looser, plantPhrase, plantFirst, portionsOf, stateOf, amountIn, localize } = FOODSEARCH;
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
// and for a person who counts in lb, what that means here: "135" from them is not 135 kg
const LB_LINE = 'This person counts in lb. Loads here are kg, in what is read and in what is sent: 135 lb is 61.23 (1 lb = 0.4536 kg).';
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

// the foods' names in the person's language (foods-names-<lang>.json, the file the app loads in that language: the Dutch foods' names and
// the parts of the US names): a copy of the tables that searches and shows them, made once per language. The app saves its language in root.settings.lang.
const NAME_LANGS: Record<string, string> = { de: 'german', fr: 'french', es: 'spanish', it: 'italian' };
const langOf = (root: Json): string => { const l = root && root.settings && typeof root.settings.lang === 'string' ? root.settings.lang.slice(0, 2) : ''; return l in NAME_LANGS ? l : ''; };
const loadNames = async (env: Env, f: typeof fetch, tables: FoodDb, lang: string): Promise<FoodDb | null> => {
  const r = await f(env.siteUrl.replace(/\/?$/, '/') + 'foods-names-' + lang + '.json').catch(() => null);
  const doc = r && r.ok ? await r.json().catch(() => null) : null;
  if (!doc || doc.lang !== lang || !doc.names) return null;
  const items = tables.items.map((it) => { const c = localize({ ...it }, doc); return c.loc ? c : it; });
  return { items, byKey: new Map(items.map((it) => [foodKey(it.src, it.ref), it])), portie: tables.portie, l3: lang };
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
    targets: { ...(cal && tg.kcal ? { kcal: tg.kcal } : {}), ...(tg.protein ? { protein_g: tg.protein } : {}), ...(tg.carbs ? { carbs_g: tg.carbs } : {}), ...(tg.fat ? { fat_g: tg.fat } : {}) },
    ...(cal ? {} : { note: 'Calories are hidden for this person: leave them out of your answer.' }),
  };
};
// the day's totals without its entries, for an answer that already lists the entries it touched
const daySummary = (day: ReturnType<typeof foodDayOut>) => { const { entries, ...rest } = day; return { ...rest, entries_today: entries.length }; };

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
// A food of their own is "own:<name>" and its document own-<name>, both from the same cut name (36 characters: an id is 40), so the app finds the
// one by the other. Two names that start the same are two foods: the second one gets a number.
const fullName = (v: Json): string => fold(v).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const ownId = (name: string, n: number): string => { const end = n > 1 ? '-' + n : ''; return fullName(name).slice(0, 36 - end.length).replace(/-$/, '') + end; };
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
// a word they used, or the end of a Dutch compound in the food's name ("brood" finds their Meergranenbrood), as the table search does
const mineMatches = (m: Mine, toks: string[]): boolean => toks.every((t) => m.ws.some((w) => w.startsWith(t) || (t.length >= 4 && w.length > t.length && w.endsWith(t))));
// one remembered food by its key; a food of their own saved before the ids agreed has a document under a longer or shorter id
const mineByKey = async (db: Db, key: string): Promise<Mine | undefined> => {
  const m = toMine(myId(key), await db.get('yc/myfoods/' + myId(key)));
  return m && m.food === key ? m : key.startsWith('own:') ? (await loadMine(db)).find((x) => x.food === key) : undefined;
};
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
// the words and portion sizes a person gives for a food, checked against what it already has
const wordsAndPortions = (old: Mine | undefined, said: Json, given: Json): { aka: Record<string, number>; portions: Record<string, number> } => {
  const aka = newWords(old, (Array.isArray(said) ? said.slice(0, 6) : []).map(sayOf));
  const portions: Record<string, number> = {};
  const have = old ? Object.keys(old.portions).length : 0;
  for (const x of Array.isArray(given) ? given.slice(0, 6) : []) {
    const label = str(x && x.label, 30);
    const grams = round1(Number(x && x.grams));
    if (!label || !(grams > 0) || grams > 5000) fail('A portion needs a name and grams between 0.1 and 5000.');
    if (!(old && label in old.portions) && !(label in portions) && have + Object.keys(portions).length >= PORTIONS_MAX) fail('A food can have at most ' + PORTIONS_MAX + ' portion sizes.');
    portions[label] = grams;
  }
  return { aka, portions };
};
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

// A food by the word the person used, without a search in between. It is taken only when there is no doubt: the one food of
// their own that is called exactly that (its name or a word they used for it), else the one food in the tables with exactly that name.
// Anything else gives the few closest foods back, so nothing is logged under a guess: "rice" is not the rice cakes they had once.
const foodByName = (tables: FoodDb, fdb: FoodDb, mine: Mine[], said: string): { key?: string; options: Food[] } => {
  const toks = wordsOf(said), q = fold(said).trim();
  if (!toks.length) return { options: [] };
  const yours = mine.filter((m) => fdb.byKey.has(m.food) && mineMatches(m, toks)).sort((a, b) => b.n - a.n || b.last - a.last);
  const called = yours.filter((m) => [m.name, ...Object.keys(m.aka)].some((k) => wordsOf(k).join(' ') === toks.join(' '))); // word for word, a plural is the same word
  if (called.length === 1) return { key: called[0].food, options: [] };
  const hits = searchFoods(tables, said, 12);
  if (!called.length) {
    const exact = hits.filter((f) => fold(f.name) === q || fold(f.alt) === q || fold(f.loc || '') === q);
    if (exact.length === 1) return { key: foodKey(exact[0].src, exact[0].ref), options: [] };
  }
  const seen = new Set<string>();
  return { options: [...[...called, ...yours].map((m) => fdb.byKey.get(m.food) as Food), ...hits].filter((f) => { const k = foodKey(f.src, f.ref); return !seen.has(k) && !!seen.add(k); }).slice(0, 4) };
};
// one food of a meal as the AI gave it (a food id, and grams or a portion), checked against the tables and the person's own portion sizes
const resolveItem = (fdb: FoodDb, mineBy: Map<string, Mine>, it: Json): { item: Item; said: string } => {
  if (!it || typeof it !== 'object' || (!it.food && !it.name)) fail('Each food needs a name or a "food" id (from search_foods, like "nevo:123"), and grams or a portion.');
  const key = str(it.food, 40);
  if (!key) fail('Give the food as its "food" id from search_foods, like "nevo:123".');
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
type Ctx = { foods: () => Promise<FoodDb>; library?: () => Promise<Library>; names?: (lang: string) => Promise<FoodDb | null> };
type Tool = { name: string; title: string; description: string; inputSchema: Json; annotations: Json; run: (db: Db, a: Json, ctx: Ctx) => Promise<Json> };
// Hints say only what differs from the spec's defaults (readOnly false, destructive true, idempotent false, openWorld true): every chat carries them all
// All three hints are set on every tool, true or false: ChatGPT's directory review asks for explicit values (they are MCP's defaults, written out)
const RO = { readOnlyHint: true, destructiveHint: false, openWorldHint: false };
const WR = { readOnlyHint: false, destructiveHint: true, openWorldHint: false }; // overwrites plan data
const ADD = { readOnlyHint: false, destructiveHint: false, idempotentHint: true, openWorldHint: false }; // only adds
const LOG = { readOnlyHint: false, destructiveHint: false, openWorldHint: false }; // only adds, and every call adds again
// kept small on purpose: every chat with the connector carries all the schemas, so nothing is said that a model does not need
const obj = (properties: Json, required: string[] = []) => ({ type: 'object', properties, ...(required.length ? { required } : {}) });

// the sets of one exercise, as add_sets takes them
const SETS_IN = { type: 'array', maxItems: 20, description: 'In the order done; each is a done set.', items: obj({
  reps: { type: 'number', description: 'Whole or half (8.5). Needed unless counted in minutes.' }, load: { type: 'number', description: 'kg, also when the person says lb (lb x 0.4536); the pin number for a stack. Left out for bodyweight.' },
  minutes: { type: 'number', description: 'Needed when counted in minutes.' }, type: { type: 'string', enum: SET_KINDS, description: 'Default work; warmup and test do not count in Progress.' },
  rir: { type: 'integer', description: '0 to 10.' }, note: { type: 'string' },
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
const nameWords = (x: Json): string[] => fold(x).replace(/[^a-z0-9]+/g, ' ').trim().split(' ').filter(Boolean).flatMap((w) => (Object.prototype.hasOwnProperty.call(SHORT, w) ? SHORT[w].split(' ') : [w])).map(oneOf);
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

// ---------------------------------------------------------------- plan writes: one exercise of a day, a whole day, and the day as it was
type PlanCtx = { root: Json; ex: Record<string, Json>; days: Record<string, Json>; w: Weights; day: string }; // day: the id of the one being changed, '' for a new one
// "up" the way the app works it out (progression.js): a step up when every set reached the top of the reps; the same weight when the last
// sets were close to failure, when the step is big for the load (more reps first), when reps fell short or after time off.
// null when the rule has nothing to say (no log to read, or a rep scheme it does not know)
const nextUp = (c: PlanCtx, id: string, it: Json): Json | null => {
  const step = c.w.step(id), all = c.w.history(id), own = c.w.own(c.day, id, it.reps), unit = c.ex[id].unit || 'kg';
  const hist = own ? all.filter((h) => own.includes(h.day)) : all;
  if (!step || !hist.length) return null;
  const say = (kg: Json) => (kg == null ? kg : step.lb ? toLb(Number(kg)) : round2(Number(kg)));
  const r = PROGRESSION.suggest({ unit, reps: it.reps, sets: it.sets, inc: step.inc, grid: step.grid, uw: unit === 'stack' ? 'pin' : step.lb ? 'lb' : 'kg', lb: step.lb, today: todayOf(c.root), seen: all[0].date, history: hist.map((h) => ({ ...h, sets: h.sets.map((st: Json) => ({ ...st, load: say(st.load) })) })) });
  if (!r || r.load == null || r.lastLoad == null) return null;
  // the rule ran on the weights as shown, as in the app: one that shows the same as a weight in the log is the kg that was logged
  const kgs = hist.flatMap((h) => h.sets.map((st: Json) => st.load)), back = (v: number) => kgs.find((kg) => kg != null && say(kg) === v) ?? (step.lb ? v * LB : v);
  return { ...r, load: back(r.load), lastLoad: back(r.lastLoad) };
};
// one exercise of a day as it is stored. weights collects what was done with each weight asked for, so the AI can tell the person.
// dayId: the day being replaced, for what the app keeps on an exercise (warm-up mark, the day a target was set).
// old: the exercise as it stands in the day, for a change of some of its values. What is not sent stays exactly as it is there, also when
// this tool would not take it: the app has no limit on a note or a rest.
const buildItem = (c: PlanCtx, it: Json, k: number, dayId: string, weights: Json[], old?: Json): Json => {
  const { root, ex, days, w } = c;
  if (!it || typeof it !== 'object') fail('Exercise ' + (k + 1) + ' has to be an object with exercise_id, sets and reps.');
  const exId = str(it && it.exercise_id, 80);
  if (!ex[exId]) fail('Unknown exercise_id "' + exId + '". Call list_exercises or create_exercise.');
  // nothing is cut or changed quietly: a value that does not fit is refused, with the exercise it belongs to
  const at = 'Exercise ' + (k + 1) + ' (' + ex[exId].name + '): ';
  const kept = (v: Json): boolean => !!old && v == null;
  const sets = kept(it.sets) ? old.sets : Number(it.sets);
  if (!kept(it.sets) && (!Number.isInteger(sets) || sets < 1 || sets > 12)) fail(at + 'sets has to be a whole number from 1 to 12. Nothing was saved.');
  const reps = kept(it.reps) ? old.reps : str(it.reps, 200);
  if (!kept(it.reps) && !reps) fail(at + 'reps is needed, as text like "8" or "8 to 10". Nothing was saved.');
  if (!kept(it.reps) && reps.length > 20) fail(at + 'reps is at most 20 characters. Nothing was saved.');
  const rest = kept(it.rest_s) ? old.rest_s : it.rest_s == null || it.rest_s === '' ? 90 : Number(it.rest_s);
  if (!kept(it.rest_s) && (!Number.isInteger(rest) || rest < 0 || rest > 600)) fail(at + 'rest_s has to be a whole number of seconds from 0 to 600. Nothing was saved.');
  if (it.note && String(it.note).trim().length > 140) fail(at + 'note is at most 140 characters, one short cue. Nothing was saved.');
  let target = kept(it.target_kg) ? String(old.target ?? '') : str(it.target_kg, 20);
  const move = PROGRESS.includes(it.progress) ? it.progress : '';
  const own = w.own(c.day, exId, reps);
  const step = w.step(exId), last = w.last(exId, reps, own), near = last ?? w.last(exId, reps); // near: a weight they can load, for the steps from it
  const assist = ex[exId].unit === 'assist'; // heavier there means less help
  const told = (o: Json, from: number): void => { weights.push({ exercise_id: exId, ...o, last_load: round2(from), ...stepOut(w, exId), target_kg: target, ...(step && step.lb ? { last_load_lb: toLb(from), target_lb: textLb(target) } : {}) }); };
  if (move === 'auto') target = '';
  else if (move && (!step || last == null)) {
    weights.push({ exercise_id: exId, progress: move, target_kg: target, note: 'No working weight in the last ' + STEP_SESSIONS + ' sessions ' + (own ? 'with these reps ' : '') + 'to move from, so ' + (target ? 'target_kg was kept.' : 'the app suggests the weight.') });
  } else if (move && step) {
    const rule = move === 'up' ? nextUp(c, exId, { reps, sets }) : null;
    if (rule) {
      // the app's own rule: a heavier weight than last time moves, anything else holds, and the reason is passed on
      const harder = assist ? rule.load < rule.lastLoad : rule.load > rule.lastLoad;
      target = String(round2(harder ? rule.load : rule.lastLoad));
      told({ progress: move, ...(harder ? {} : { held: true, why: rule.reason }) }, rule.lastLoad);
    } else {
      target = String(round2(move === 'hold' ? last! : stepped(step, last!, (move === 'up') !== assist ? 1 : -1)));
      told({ progress: move }, last!);
    }
  } else if (!kept(it.target_kg) && target && /^\d+([.,]\d+)?$/.test(target.trim()) && step && step.from !== 'usual' && near != null) {
    const asked = Number(target.trim().replace(',', '.')), say = (kg: number) => (step.lb ? toLb(kg) : kg);
    const to = round2(Math.max(0, say(near) + Math.round((say(asked) - say(near)) / step.inc) * step.inc));
    if (to !== say(asked)) { target = String(round2(step.lb ? to * LB : to)); told({ asked_kg: asked, note: 'Moved to the nearest weight the person can load.' }, near); }
  }
  const was = old || ((days[dayId] || {}).items || []).find((o: Json) => o && o.ex === exId);
  const warm = it.warmup === true || (it.warmup !== false && !!was && was.kind === 'warmup'); // a day replaced without the flag keeps the warm-ups the person marked
  return { ex: exId, order: k + 1, sets, reps, target, target_at: kept(it.target_kg) && !move && target ? old.target_at : was && was.target_at && String(was.target == null ? '' : was.target) === String(target == null ? '' : target) ? was.target_at : todayOf(root), rest_s: rest, note: kept(it.note) ? old.note : it.note ? str(it.note, 140) : null, group: it.superset ? str(it.superset, 8) : '', ...(warm ? { kind: 'warmup' } : {}) };
};
// a superset is two or more exercises next to each other; a lone label is dropped, and a label reused further down becomes its own group
const tidyGroups = (items: Json[]): void => {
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
};
// a day in the shape save_training_day takes, so the answer can be sent back as it is to restore the day. Empty fields fall out of an
// answer, so undo says that what is missing was empty (no focus, no warm-up mark, no rest of its own) and not "as it is now"
const dayIn = (id: string, d: Json): Json => ({
  undo: true, id, name: d.name, kind: d.kind || 'Other', focus: d.focus || '',
  exercises: (d.items || []).map((it: Json) => ({ exercise_id: it.ex, sets: it.sets, reps: it.reps, target_kg: it.target || '', target_at: it.target_at || null, rest_s: it.rest_s, note: it.note || null, superset: it.group || null, ...(it.kind === 'warmup' ? { warmup: true } : {}) })),
});
// and one exercise of it back as it was stored: nothing is checked against the limits, moved to another weight or dated today
const itemBack = (it: Json, k: number): Json => {
  const n = (v: Json): number | undefined => (v == null || v === '' ? undefined : Math.max(0, Number(v) || 0));
  const sets = n(it && it.sets), rest = n(it && it.rest_s), ex = str(it && it.exercise_id, 80);
  if (!ex) fail('Exercise ' + (k + 1) + ' of previous has no exercise_id. Send previous back as it was given. Nothing was saved.');
  return { ex, order: k + 1, ...(sets ? { sets } : {}), reps: str(it.reps, 200), target: str(it.target_kg, 200), ...(realDate(it.target_at) ? { target_at: it.target_at } : {}), ...(rest == null ? {} : { rest_s: rest }), note: str(it.note, 5000) || null, ...(it.superset ? { group: str(it.superset, 20) } : {}), ...(it.warmup === true ? { kind: 'warmup' } : {}) };
};
// An exercise stands in a day once: the app keeps the sets of a workout by exercise and number, so two lines of one exercise would share
// their rows and ticking a set of the first ticks one of the second.
const onlyOnce = (name: string): never => fail(name + ' would be in this day twice, and a workout holds an exercise once. Give it once with all its sets, for example sets 4 and reps "5, then 8". Nothing was saved.');
// A new day never gets an id that was used before, not even by a day that is gone: the log names the workouts of a deleted day by its id,
// so they would take the name of the new one.
const newDayId = (): string => 'day-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 4).padEnd(2, '0');
// The history entry for today, when the training days or the schedule now ask something else than the latest entry says. A day written
// here can change what the week asks (with no schedule, a day falls on its own weekday), and the change counts from today, not from the
// next time the app is opened. The same reconcile as the app's; nothing is written when nothing changed or the account has no root yet.
const syncHistory = async (db: Db): Promise<void> => {
  try {
    const [root, days] = await Promise.all([db.get('yc'), loadDays(db)]);
    if (!root) return;
    const p = SCHEDHIST.reconcile(root.sched_hist, SCHEDHIST.effective(root.schedule, days), todayOf(root), 'connector');
    if (p) await db.patch('yc', { sched_hist: p });
  } catch (_e) { /* the day itself is saved; the app writes the same entry when it opens */ }
};
// write a day: an existing one only while it is still the day that was read here (doc holds what the app keeps on it), so of two changes
// at the same moment neither is lost: the check and the write are one step. A new one is created
const writeDay = async (db: Db, id: string, was: Json | null, doc: Json): Promise<void> => {
  if (was) {
    const now = await db.getAt('yc/templates/' + id);
    if (!now || JSON.stringify(now.data) !== JSON.stringify(was) || !(await db.putAt('yc/templates/' + id, now.updated_at, doc))) throw new ChangedMeanwhile('That day was changed in the app or by another call a moment ago. Read the plan again and send the change again. Nothing was saved.');
  } else {
    await db.ensure('yc/templates/' + id, doc);
    const got = await db.get('yc/templates/' + id);
    if (!got || got.name !== doc.name || (got.items || []).map((x: Json) => x.ex).join() !== doc.items.map((x: Json) => x.ex).join()) fail('Another day was created at the same moment. Try again.');
  }
  await syncHistory(db);
};
// a change to a day that lost that race is made again on the day as it is now, so edits sent at the same time all land; after 5 tries it is refused
const onNewest = async (change: () => Promise<Json>): Promise<Json> => {
  for (let left = 4; ; left -= 1) try { return await change(); } catch (e) { if (!(e instanceof ChangedMeanwhile) || !left) throw e; }
};
const libraryOf = async (ctx: Ctx): Promise<Library> => (ctx.library ? ctx.library() : { byId: new Map(), byName: new Map() });
const dayResult = async (c: PlanCtx, ctx: Ctx, id: string, doc: Json, weights: Json[], more: Json): Promise<Json> => {
  const chk = planCheckOut(c.root, { ...c.days, [id]: doc }, c.ex, await libraryOf(ctx));
  return { saved: true, day: dayOut(id, doc, c.ex, inWeek(c.root), c.w), ...more, ...(weights.length ? { weights } : {}), ...(chk ? { plan_check: chk } : {}) };
};

const TOOLS: Tool[] = [
  {
    name: 'get_overview', title: 'Get overview', annotations: RO, inputSchema: obj({}),
    description: 'The person\'s profile, weight_unit (what they count in, kg or lb; loads in these tools are kg either way), body_weight (the latest logged weight and its date, the change over about 4 weeks since the date given, and up to 12 entries of the last 12 weeks, newest first), weekly schedule, training days (with last_trained), next_day (the day the app offers next, and why), the last 5 sessions and how many notes wait for an answer.',
    run: async (db) => {
      const [root, ex, days, rows, weeks, notes, body] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db), db.list('yc/sessions/', { desc: true, limit: OVERVIEW_SESSIONS }), db.list('yc/weeks/', { desc: true, limit: 12 }), db.list('yc/notes/', { desc: true, limit: 100 }), db.list('yc/body/', { desc: true, limit: BODY_READ })]);
      const week = inWeek(root);
      const recent = rows.slice(0, 5);
      // oldest first, with the day each session belongs to: for last_trained and for the day the app offers next
      const logged = rows.slice().reverse().map((r) => ({ date: String(r.data.date || ''), template: r.data.template || '', done: Object.values(r.data.sets || {}).some(isDone) })).sort((x, y) => (x.date < y.date ? -1 : x.date > y.date ? 1 : 0));
      const trained: Record<string, string> = {};
      logged.forEach((s) => { if (s.done && s.template) trained[s.template] = s.date; });
      return {
        profile: profileOut(root), weight_unit: countsLb(root) ? 'lb' : 'kg', body_weight: bodyOut(body), schedule: readSchedule(root, days), next_day: nextDay(root, days, logged, todayOf(root), Object.fromEntries(weeks.map((r) => [idOf(r.path), r.data]))),
        training_days: byOrder(days).map((id) => ({ id, name: days[id].name, kind: days[id].kind || 'Other', exercises: (days[id].items || []).length, in_week: week.has(id), last_trained: trained[id] || null })),
        recent_sessions: recent.map((r) => { const s = sessionOut(r.path, r.data, ex, days, root, true); return { date: s.date, label: s.label, day: s.day, exercises: s.exercises.length, sets: s.exercises.reduce((n: number, e: Json) => n + e.sets.length, 0) }; }),
        notes_waiting: notes.filter((n) => (n.data.status || 'new') === 'new' && !n.data.reply).length,
        today: todayOf(root),
      };
    },
  },
  {
    name: 'get_plan', title: 'Get training plan', annotations: RO, inputSchema: obj({}),
    description: 'The training plan: every training day with its exercises (sets, reps, target_kg, rest, note, weight_step, last_load), whether it is in the week, the schedule, and a check of the week. last_load is the weight of the last session (not one of an easier week, and only in the measure the exercise counts in now): the heaviest at which the working sets reached the planned reps, else the median working weight. The check has hard sets per muscle per week (1 per set for main muscles, 0.5 for helpers) against the useful range, sessions per muscle, minutes per day and findings.',
    run: async (db, _a, ctx) => {
      const [root, ex, days] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db)]);
      const week = inWeek(root);
      const w = await loadWeights(db, root, ex, days);
      const chk = planCheckOut(root, days, ex, await libraryOf(ctx));
      return { schedule: readSchedule(root, days), days: byOrder(days).map((id) => dayOut(id, days[id], ex, week, w)), ...(chk ? { check: chk } : {}) };
    },
  },
  {
    name: 'list_exercises', title: 'List exercises', annotations: RO, inputSchema: obj({}),
    description: 'The person\'s exercises: id, name, body part, unit when the load is not kg, category when not strength, their own note, and weight_step with where it comes from: set (the person chose it), log (the smallest jump between weights they lifted) or usual (typical for the equipment); empty for bodyweight and minutes. Weights go up by one step: 80 kg with a step of 2.3 becomes 82.3 kg.',
    run: async (db) => {
      const [root, ex] = await Promise.all([db.get('yc'), loadExercises(db)]);
      const w = await loadWeights(db, root, ex);
      return Object.entries(ex).map(([id, e]) => ({ id, name: e.name, group: e.group || 'Other', ...(e.unit && e.unit !== 'kg' ? { unit: e.unit } : {}), ...(e.category && e.category !== 'strength' ? { category: e.category } : {}), ...stepOut(w, id), note: e.my_note || null })).sort((a, b) => (a.name < b.name ? -1 : 1));
    },
  },
  {
    name: 'get_sessions', title: 'Get logged sessions', annotations: RO,
    inputSchema: obj({ from: { type: 'string', description: 'First date, YYYY-MM-DD.' }, to: { type: 'string', description: 'Last date, YYYY-MM-DD.' }, limit: { type: 'integer', description: 'Newest first. Default 10, most 60.' }, detail: { type: 'boolean', description: 'Every set as an object with its set_id, and pace and speed for runs.' } }),
    description: 'Logged sessions with at least one done set, newest first. Per exercise, sets is one line in the order done: reps@load ("8@60, 8@60, 7@60"), reps alone for bodyweight, "12min 2.1km" for time and distance. warmup, drop or test stands in front of a set that is not a working set, rir2 means 2 reps in reserve, a note follows in quotes. unit is given once per exercise when the load is not kg; a set logged in another measure than its exercise counts in now has that measure in brackets. With detail, at most 15 sessions come back, and a last line says how to get earlier ones.',
    run: async (db, a) => {
      if (a.from != null && !realDate(a.from)) fail('from must be a real day, like 2026-11-06.');
      if (a.to != null && !realDate(a.to)) fail('to must be a real day, like 2026-11-06.');
      const [root, ex, days, rows] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db), db.list('yc/sessions/', { desc: true, limit: int(a.limit, 1, 60, 10), gte: a.from, lte: a.to ? a.to + '~z' : undefined })]);
      const detail = a.detail === true;
      // a session with no done set (a started or emptied one) says nothing
      const all = rows.map((r) => sessionOut(r.path, r.data, ex, days, root, detail)).filter((s) => s.exercises.length);
      // a set as its own object costs about 140 characters: detail stops at 15 sessions or a size budget, and says how to go on
      let size = 0, shown = all.length;
      if (detail) { shown = Math.min(all.length, 15); for (let i = 0; i < shown; i += 1) { size += text(all[i]).length; if (size > SESSIONS_BUDGET && i > 0) { shown = i; break; } } }
      if (shown >= all.length) return all;
      // cut between two dates, so ask again with to: is the first date not shown (inclusive) and no session of a shared date is skipped or repeated
      while (shown > 1 && all[shown].date === all[shown - 1].date) shown -= 1;
      return [...all.slice(0, shown), { note: 'Showing the ' + shown + ' newest of ' + all.length + ' sessions found. For earlier ones ask again with to: ' + all[shown].date + '.' }];
    },
  },
  {
    name: 'get_exercise_history', title: 'Get exercise history', annotations: RO,
    inputSchema: obj({ exercise_id: { type: 'string' }, limit: { type: 'integer', description: 'Sessions, newest first. Default 20, most 60.' } }, ['exercise_id']),
    description: 'How one exercise went over time: per session the best working set (load, reps, estimated one-rep max for lifts in kg; minutes for exercises counted in minutes) and the number of working sets.',
    run: async (db, a) => {
      const id = str(a.exercise_id, 80);
      const ex = await loadExercises(db);
      if (!ex[id]) fail('Unknown exercise_id "' + id + '". Call list_exercises.');
      const unit = ex[id].unit || 'kg';
      const rows = await db.list('yc/sessions/', { desc: true, limit: 200 });
      const out: Json[] = [], limit = int(a.limit, 1, 60, 20);
      let apart = 0; // sessions with working sets that do not compare: another measure, or from before a fresh trend
      for (const r of rows) {
        const all = Object.values(r.data.sets || {}).filter((st: Json) => st && st.ex === id && isDone(st) && isWork(st)) as Json[];
        const sets = all.filter((st) => comparable(ex[id], r.data.date, st));
        if (all.length && !sets.length) apart += 1;
        const best = bestSet(sets, unit);
        if (best) out.push({ date: r.data.date, working_sets: sets.length, best });
        if (out.length >= limit) break;
      }
      return { exercise: ex[id].name, unit, sessions: out, ...(apart ? { note: 'Left out: ' + apart + (apart === 1 ? ' session' : ' sessions') + ' from before this exercise got another measure or a fresh trend. get_sessions has them.' } : {}) };
    },
  },
  {
    name: 'get_notes', title: 'Get notes', annotations: RO,
    inputSchema: obj({ only_waiting: { type: 'boolean', description: 'Default true: only notes without an answer.' }, date: { type: 'string', description: 'YYYY-MM-DD.' }, limit: { type: 'integer', description: 'Default 20, most 100.' } }),
    description: 'Notes the person wrote to their coach during sessions, about an exercise or the whole session.',
    run: async (db, a) => {
      if (a.date != null && !realDate(a.date)) fail(DATE_ERR);
      const only = a.only_waiting !== false;
      const want = int(a.limit, 1, 100, 20);
      const keep = (r: Json) => (!a.date || r.data.date === a.date) && (!only || (!r.data.reply && (r.data.status || 'new') === 'new'));
      // page back through all notes, newest first: an unanswered or dated note can sit behind many newer ones
      const found: Json[] = [];
      let cursor: string | undefined;
      for (let page = 0; page < 30 && found.length < want; page += 1) {
        const rows = await db.list('yc/notes/', { desc: true, limit: 100, ...(cursor ? { lte: cursor } : {}) });
        const fresh = cursor ? rows.filter((r) => idOf(r.path) !== cursor) : rows;
        found.push(...fresh.filter(keep));
        if (rows.length < 100 || !fresh.length) break;
        cursor = idOf(fresh[fresh.length - 1].path);
      }
      return found.slice(0, want)
        .map((r) => ({ note_id: idOf(r.path), date: r.data.date, about: r.data.about_label || r.data.about, text: r.data.text, status: r.data.status || 'new', reply: r.data.reply || null }));
    },
  },
  {
    name: 'create_exercise', title: 'Create exercise', annotations: ADD,
    inputSchema: obj({ name: { type: 'string' }, group: { type: 'string', enum: GROUPS }, unit: { type: 'string', enum: UNITS, description: 'Default kg.' }, weight_step: { type: 'number', description: 'In kg, the smallest jump at their gym, e.g. 2.3. Left out: the usual jump.' } }, ['name']),
    description: 'Adds an exercise. Returns its id (the existing one if the name is already there).',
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
      id: { type: 'string', description: 'The day to replace. Left out: a new day (refused when a day has that name: send its id).' }, undo: { type: 'boolean', description: 'Part of previous: puts the day back exactly.' }, name: { type: 'string' }, kind: { type: 'string', enum: KINDS }, focus: { type: 'string', description: 'A few words, e.g. "Chest and triceps".' },
      exercises: { type: 'array', maxItems: 12, description: 'The whole list, in order, at most 12, each exercise once. It replaces the old list.', items: obj({
        exercise_id: { type: 'string' }, sets: { type: 'integer', description: '1 to 12.' }, reps: { type: 'string', description: 'Text, e.g. "8", "8 to 10", "10 per arm", "max", "30 s".' },
        progress: { type: 'string', enum: PROGRESS, description: 'Worked out from the log, no target_kg needed: auto (the app picks), up (one weight_step heavier, or less assistance, by the app\'s rule: held, with the reason in weights, when the last sets were close to failure, the step is big for the load, reps fell short or time was off), hold, down (one step lighter).' },
        target_kg: { type: 'string', description: 'Plain number text, e.g. "60", or "" for the app to suggest. Moved to the nearest loadable weight when the step is set or learned (weights says what was saved). Replaces the app\'s suggestion until the next session is logged.' }, rest_s: { type: 'integer' }, note: { type: 'string', description: 'One short coaching cue.' },
        superset: { type: 'string', description: 'A label such as "A": neighbours sharing it are a superset.' },
        warmup: { type: 'boolean', description: 'A warm-up: not working sets. Left out: keeps what it was.' }, target_at: { type: 'string', description: 'Part of previous.' },
      }, ['exercise_id', 'sets', 'reps']) },
    }, ['name', 'exercises']),
    description: 'Create a training day or replace one: name, kind, focus and the whole exercise list. A value that does not fit (over 12 exercises, a note over 140 characters, no reps) is refused with the reason and nothing is saved; a day the app changed meanwhile is not overwritten. A new day is not in the week until the schedule includes it. The answer has the day, weights (what was done with each weight asked for), plan_check and previous, the day as it was, which sent back here undoes the change.',
    run: async (db, a, ctx) => {
      const [root, ex, days] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db)]);
      const undo = a.undo === true && !!days[str(a.id, 40)]; // previous sent back: the day as it was, whatever it was
      const name = str(a.name, undo ? 200 : 40);
      if (!name) fail('Give the day a name.');
      if (!Array.isArray(a.exercises) || (!a.exercises.length && !undo)) fail('A day needs at least one exercise.');
      if (a.exercises.length > 12 && !undo) fail('A day holds at most 12 exercises and ' + a.exercises.length + ' were sent. Nothing was saved; split it into two days or drop some.');
      let id = str(a.id, 40);
      if (id && !days[id]) fail('Unknown day id "' + id + '". Call get_plan, or leave id out to create a new day.');
      // a retry of a new day must not make a second one
      const twin = id ? null : byOrder(days).find((d) => String(days[d].name).trim().toLowerCase() === name.toLowerCase());
      if (twin) fail('A day called "' + days[twin].name + '" already exists (id ' + twin + '). Send id: "' + twin + '" to replace it, or give the new day another name. Nothing was saved.');
      const c: PlanCtx = { root, ex, days, w: await loadWeights(db, root, ex, days), day: id };
      const weights: Json[] = [];
      const items = a.exercises.map((it: Json, k: number) => (undo ? itemBack(it, k) : buildItem(c, it, k, id, weights)));
      // a day that was here is put back as it was, but not one so big that the app cannot open it
      if (undo && (items.length > 40 || items.reduce((n: number, x: Json) => n + (x.sets || 0), 0) > 300)) fail('That is not a day that was here before: too many exercises or sets. Send previous back as it was given. Nothing was saved.');
      const twice = undo ? null : items.find((x: Json, k: number) => items.findIndex((y: Json) => y.ex === x.ex) < k);
      if (twice) onlyOnce(exName(ex, twice.ex));
      if (!undo) tidyGroups(items);
      if (!id) id = newDayId();
      const old = days[id] || { order: Object.values(days).reduce((m: number, d: Json) => (d.adhoc ? m : Math.max(m, d.order || 0)), 0) + 1 };
      const doc = { ...old, name, kind: KINDS.includes(a.kind) ? a.kind : old.kind || 'Other', focus: undo ? str(a.focus, 400) : str(a.focus, 80, old.focus || ''), items };
      await writeDay(db, id, days[id] || null, doc);
      return dayResult(c, ctx, id, doc, weights, { created: !days[id], ...(days[id] ? { previous: dayIn(id, days[id]) } : {}) });
    },
  },
  {
    name: 'edit_training_day', title: 'Edit training day', annotations: WR,
    inputSchema: obj({
      day_id: { type: 'string' },
      rename: { type: 'string', description: 'A new name for the day.' },
      add: { type: 'array', maxItems: 12, description: 'Each as in save_training_day, plus position (1 is first; default last).', items: obj({
        exercise_id: { type: 'string' }, sets: { type: 'integer' }, reps: { type: 'string' }, target_kg: { type: 'string' }, progress: { type: 'string', enum: PROGRESS },
        rest_s: { type: 'integer' }, note: { type: 'string' }, superset: { type: 'string' }, warmup: { type: 'boolean' }, position: { type: 'integer' },
      }, ['exercise_id', 'sets', 'reps']) },
      remove: { type: 'array', maxItems: 12, items: { type: 'string' }, description: 'Ids or names.' },
      replace: { type: 'array', maxItems: 12, description: 'Swap an exercise in place. Sets, reps, rest and note stay unless given; the target stays only for the same body part.', items: obj({
        from: { type: 'string', description: 'Id or name, in the day.' }, to: { type: 'string', description: 'Id or name.' }, sets: { type: 'integer' }, reps: { type: 'string' }, rest_s: { type: 'integer' }, note: { type: 'string' },
      }, ['from', 'to']) },
      set: { type: 'array', maxItems: 12, description: 'Change values; what is left out stays.', items: obj({
        exercise_id: { type: 'string', description: 'Id or name, in the day.' }, sets: { type: 'integer' }, reps: { type: 'string' }, target_kg: { type: 'string' }, progress: { type: 'string', enum: PROGRESS }, rest_s: { type: 'integer' }, note: { type: 'string', description: 'Empty removes it.' },
      }, ['exercise_id']) },
    }, ['day_id']),
    description: 'Change one training day without sending it whole: rename it, then remove, replace, change and add exercises, in that order. Everything else stays: other exercises, notes, supersets, warm-up marks. Values are checked as in save_training_day and nothing is saved when one is refused. The answer has the saved day, plan_check, and previous, the day as it was, which save_training_day takes to undo the change.',
    run: (db, a, ctx) => onNewest(async () => {
      const [root, ex, days] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db)]);
      const id = str(a.day_id, 40);
      if (!id || !days[id]) fail('Unknown day id "' + id + '". Call get_plan.');
      const day = days[id];
      const c: PlanCtx = { root, ex, days, w: await loadWeights(db, root, ex, days), day: id };
      const weights: Json[] = [], notes: string[] = [];
      const list = (v: Json): Json[] => (Array.isArray(v) ? v : []);
      const rename = a.rename == null ? '' : str(a.rename, 40);
      if (a.rename != null && !rename) fail('Give the day a name.');
      if (!rename && !list(a.add).length && !list(a.remove).length && !list(a.replace).length && !list(a.set).length) fail('Nothing to change: give rename, add, remove, replace or set.');
      let items: Json[] = (day.items || []).map((x: Json) => ({ ...x }));
      // an exercise of this day by id or by what the person calls it
      const at = (ref: Json): number => {
        const t = str(ref, 80);
        let i = items.findIndex((x) => x.ex === t);
        if (i < 0 && t) { const exId = findExercise(ex, t); i = items.findIndex((x) => x.ex === exId); }
        if (i < 0) fail('"' + t + '" is not in ' + day.name + '. It has: ' + items.map((x) => exName(ex, x.ex) + ' (' + x.ex + ')').join(', ') + '. Nothing was saved.');
        return i;
      };
      for (const ref of list(a.remove)) items.splice(at(ref), 1);
      for (const r of list(a.replace)) {
        if (!r || typeof r !== 'object') fail('Each replace needs from and to.');
        const i = at(r.from), old = items[i], toId = findExercise(ex, r.to);
        if (toId === old.ex) fail(exName(ex, toId) + ' is already that exercise. Nothing was saved.');
        const same = !!ex[old.ex] && !!ex[toId] && ex[old.ex].group === ex[toId].group; // a target holds for the same body part, as the app's Replace does
        if (items.some((x) => x.ex === toId)) onlyOnce(exName(ex, toId));
        const built = buildItem(c, { exercise_id: toId, sets: r.sets, reps: r.reps, rest_s: r.rest_s, note: r.note, superset: old.group, warmup: old.kind === 'warmup' }, i, '', weights, same ? old : { ...old, target: '', target_at: null });
        if (!same && old.target) notes.push('Target cleared for ' + exName(ex, toId) + ': ' + exName(ex, old.ex) + ' trains another body part.');
        items[i] = built; // a new exercise: nothing else the old one carried comes along
      }
      for (const s of list(a.set)) {
        if (!s || typeof s !== 'object') fail('Each set needs exercise_id.');
        const i = at(s.exercise_id), old = items[i];
        items[i] = { ...old, ...buildItem(c, { ...s, exercise_id: old.ex, superset: old.group, warmup: old.kind === 'warmup' }, i, id, weights, old) };
      }
      for (const n of list(a.add)) {
        const pos = n && n.position != null ? int(n.position, 1, items.length + 1, items.length + 1) : items.length + 1;
        const built = buildItem(c, n, items.length, '', weights);
        if (items.some((x) => x.ex === built.ex)) onlyOnce(exName(ex, built.ex));
        items.splice(pos - 1, 0, built);
      }
      if (!items.length) fail('A day needs at least one exercise, and this change would leave none. Nothing was saved.');
      if (items.length > 12) fail('A day holds at most 12 exercises and this change would make ' + items.length + '. Nothing was saved.');
      items.forEach((x, k) => { x.order = k + 1; });
      tidyGroups(items);
      const doc = { ...day, name: rename || day.name, items };
      await writeDay(db, id, day, doc);
      return dayResult(c, ctx, id, doc, weights, { previous: dayIn(id, day), ...(notes.length ? { notes } : {}) });
    }),
  },
  {
    name: 'set_schedule', title: 'Set weekly schedule', annotations: WR,
    inputSchema: obj({
      mode: { type: 'string', enum: ['rotation', 'fixed'], description: 'rotation: on the weekdays the day trained longest ago comes next. fixed: each weekday has its own day.' },
      weekdays: { type: 'array', items: { type: 'string', enum: WEEKDAYS }, description: 'rotation: the days they can train.' },
      day_ids: { type: 'array', items: { type: 'string' }, description: 'rotation: day ids, the order days not trained yet come in.' },
      sessions_per_week: { type: 'integer', description: 'rotation: 1 up to the number of weekdays; fewer spreads them. Left out: keeps the current number; with none, every weekday is trained.' },
      week: { type: 'object', description: 'fixed: weekday to day id, e.g. {"Mon":"day-1"}; others rest.', additionalProperties: { type: 'string' } },
    }, ['mode']),
    description: 'Set which training days are in the week and when. The answer has the schedule and previous, the one it replaced, which sent back here undoes the change (the app keeps it for its own undo too). Training days a week in About you follow the schedule.',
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
        if (per > wd.length) fail('sessions_per_week is ' + per + ' but only ' + wd.length + ' weekday' + (wd.length === 1 ? ' is' : 's are') + ' given. Give at least as many weekdays, or fewer sessions. Nothing was saved.');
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
      // the dated schedule history (schedhist.js): today's entry, written in the same patch; the same schedule sent twice adds nothing
      const hist = SCHEDHIST.reconcile(root && root.sched_hist, SCHEDHIST.effective(sc, days), todayOf(root), 'connector');
      if (hist) patch.sched_hist = hist;
      if (!root) await db.ensure('yc', { app: 'yes-coach', schema: 1, created_at: Date.now() });
      await db.patch('yc', patch);
      return { saved: true, schedule: readSchedule({ schedule: sc }, days), ...(old ? { previous: scheduleIn(old) } : { note: 'There was no schedule before, so there is no previous to go back to.' }) };
    },
  },
  {
    name: 'answer_note', title: 'Answer note', annotations: WR,
    inputSchema: obj({ note_id: { type: 'string' }, reply: { type: 'string', description: 'A short answer in plain words.' } }, ['note_id', 'reply']),
    description: 'Answer one of the person\'s notes. The reply appears under the note in their app and the note counts as read.',
    run: async (db, a) => {
      const id = str(a.note_id, 80);
      const path = 'yc/notes/' + id;
      const note = id && (await db.get(path));
      if (!note) fail('Unknown note_id. Call get_notes.');
      const reply = str(a.reply, 1500);
      if (!reply) fail('Write a reply.');
      await db.patch(path, { reply, status: 'seen' }); // merged, so an edit the app saved meanwhile stays
      return { saved: true };
    },
  },
  {
    name: 'add_sets', title: 'Add sets to the log', annotations: LOG,
    inputSchema: obj({
      date: { type: 'string', description: 'YYYY-MM-DD, today or earlier. Left out: today in the person\'s time zone.' },
      exercises: { type: 'array', minItems: 1, maxItems: 15, description: 'One exercise or a whole workout, in the order done.', items: obj({ exercise: { type: 'string', description: 'Its id, or its name as the person says it ("bench press").' }, sets: SETS_IN }, ['exercise', 'sets']) },
      session_id: { type: 'string', description: 'For two sessions on one date: the one to add to, e.g. 2026-10-08~day-1.' },
      day_id: { type: 'string', description: 'The training day this workout belongs to.' },
      request_id: { type: 'string', description: 'Optional, from the client: a retry with the same id adds nothing and returns what was saved.' },
    }, ['exercises']),
    description: 'Add done sets to the log, for one exercise or a whole workout, to a session that exists or a new one for that date. Exercises are found by id or name (plurals, hyphens, RDL, OHP, DB, BB understood); a name that fits none or several, or only an exercise with a word the person did not say (assisted, Romanian, incline, machine, dumbbell, cable, smith, leverage), comes back as a question with ids and nothing is saved. Each set gets a set_id, which remove_sets takes. A set cannot be edited: remove it and add the right one.',
    run: async (db, a) => {
      const [root, ex, days] = await Promise.all([db.get('yc'), loadExercises(db), loadDays(db)]);
      // a session_id names its own date, so it does not need the date as well
      const date: string = a.date || (a.session_id ? str(a.session_id, 80).slice(0, 10) : '') || localToday(root) || fail(NO_TZ);
      if (!realDate(date)) fail(DATE_ERR);
      if (date > lastDay(root)) fail('Sets can only be added for today or earlier.');
      const rid = str(a.request_id, 80);
      // a single exercise may also come as exercise (or exercise_id) and sets at the top level
      const asked: Json[] = Array.isArray(a.exercises) && a.exercises.length ? a.exercises : [{ exercise: a.exercise ?? a.exercise_id, sets: a.sets }];
      if (asked.length > 15) fail('At most 15 exercises in one call.');
      let sid = a.session_id ? str(a.session_id, 80) : date;
      if (sid.slice(0, 10) !== date || (sid.length > 10 && sid[10] !== '~')) fail('session_id has to start with the date, like ' + date + ' or ' + date + '~day-1.');
      const dayId = a.day_id ? str(a.day_id, 40) : '';
      if (dayId && !days[dayId]) fail('Unknown day id "' + dayId + '". Call get_plan.');
      // a workout of another training day on a date that already has one is a second session, as the app keys it
      if (dayId && !a.session_id) {
        const first = await db.get('yc/sessions/' + date);
        if (first && first.template && first.template !== dayId) sid = date + '~' + dayId;
      }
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
          const out = sessionOut(path, doc, ex, days, root);
          const mine = new Set(earlier.map(([, st]: [string, Json]) => st.ex));
          return { added: 0, already_saved: true, note: 'This request_id was saved before: ' + earlier.length + ' sets. Nothing was added.', set_ids: earlier.map(([k]) => k), session: { ...out, exercises: out.exercises.filter((x: Json) => mine.has(x.exercise_id)) } };
        }
      }
      const t = dayId ? days[dayId] : null;
      // The working sets the day plans, kept with the workout the way the app does (plan_sets), so Progress can tell a partial
      // workout from a complete one and a later plan change never reclassifies it. A day with none planned, or a custom one, has none.
      // Counted as the app's sessionTally does: every row of every item of the day (at least one, 3 when the day gives no number), the
      // rows of a warm-up item included; a row of a working item that is logged as a warm-up stands for no working set and is taken off.
      const planned = t && !t.adhoc ? (t.items || []).reduce((s: number, it: Json) => {
        const rows = Math.max(1, Number(it.sets) || 3);
        const asWarm = it.kind === 'warmup' ? 0 : groups.filter((g) => g.exId === it.ex).reduce((m, g) => m + g.made.filter((x: Json) => x.kind === 'warmup').length, 0);
        return s + rows - Math.min(rows, asWarm);
      }, 0) : 0;
      const ofDay: Json = t ? { template: dayId, split: ({ Pull: 'Back', Push: 'Chest', Legs: 'Legs' } as Json)[t.kind] || t.name, label: t.name, ...(planned > 0 ? { plan_sets: planned } : {}) } : { template: null, split: 'Other', label: 'workout' };
      if (!doc) {
        const now = Date.now();
        await db.ensure(path, { date, source: 'connector', ...ofDay, note: null, started_at: now, updated_at: now, ...(date < todayOf(root) ? { finished_at: now } : {}), sets: {} });
        doc = await db.get(path);
      }
      // a session that has no training day yet (a run logged at noon) becomes a workout of this day, or the day would never count as trained; a name it has of its own stays
      const joins: Json = t && doc && !doc.template ? { ...ofDay, ...(doc.label && doc.label !== 'workout' ? { label: doc.label } : {}) } : {};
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
        let top = Math.max(9999, ...Object.values(sets).map((st: Json) => (st && st.order) || 0)); // the highest order so far, these sets included: each new exercise comes after the one before it
        pending.forEach((t) => {
          // the next free row for this exercise counts removed rows too, so a new set never lands on an old key
          if (nOf[t.exId] === undefined) {
            nOf[t.exId] = Object.entries(sets).reduce((m, [k, st]: [string, Json]) => (st && st.ex === t.exId ? Math.max(m, parseInt(k.slice(t.exId.length + 1), 10) || 0, st.n || 0) : m), 0);
            orderOf[t.exId] = Object.values(sets).reduce((m: number, st: Json) => (st && st.ex === t.exId ? Math.max(m, st.order || 0) : m), 0) || top + 100;
          }
          nOf[t.exId] += 1; orderOf[t.exId] += 1; top = Math.max(top, orderOf[t.exId]);
          t.key = t.exId + '_' + nOf[t.exId];
          patch[t.key] = { ex: t.exId, n: nOf[t.exId], order: orderOf[t.exId], ...t.m, done: true, at: now, ticked_at: now, unit: t.unit === 'kg' ? 'kg:' + (t.e.load_basis === 'per_side' ? 'per_side' : 'total') : t.unit, via: 'connector', wr: token, ...(rid ? { request_id: rid } : {}) };
        });
        await db.patch(path, { updated_at: now, ...joins, sets: patch });
        await new Promise((r) => setTimeout(r, 120));
        after = (await db.get(path)) || {};
        pending = pending.filter((t) => !after.sets || !after.sets[t.key as string] || after.sets[t.key as string].wr !== token);
      }
      if (pending.length) {
        const say = (t: Todo) => t.e.name + ' ' + (t.m.reps ?? t.m.minutes) + (t.m.load != null ? '@' + t.m.load : '');
        fail('Some sets were not saved because another change to this session kept getting in the way: ' + pending.map(say).join(', ') + '. ' + (todo.length > pending.length ? 'The other sets of this call were saved. ' : 'None of this call was saved. ') + 'Send the sets above again.');
      }
      const added = todo.map((t) => t.key as string);
      const out = sessionOut(path, after, ex, days, root);
      const ids = new Set(groups.map((g: Json) => g.exId));
      return { added: added.length, set_ids: added, session: { ...out, exercises: out.exercises.filter((x: Json) => ids.has(x.exercise_id)) } };
    },
  },
  {
    name: 'remove_sets', title: 'Remove sets from the log', annotations: WR,
    inputSchema: obj({
      session_id: { type: 'string', description: 'A date like 2026-10-08, or 2026-10-08~day-1 for two on one date.' },
      set_ids: { type: 'array', maxItems: 50, items: { type: 'string' } },
      exercise_id: { type: 'string', description: 'Instead of set_ids: every set of this exercise.' },
    }, ['session_id']),
    description: 'Remove logged sets from one session: those in set_ids, or all sets of one exercise. A removed set leaves the history and Progress at once. The answer lists what was removed, with numbers, so it can be added back with add_sets.',
    run: async (db, a) => {
      const sid = str(a.session_id, 80);
      if (!realDate(sid.slice(0, 10)) || (sid.length > 10 && sid[10] !== '~')) fail('session_id looks like 2026-10-08, or 2026-10-08~day-1 when there were two sessions on one date.');
      const ids: string[] = Array.isArray(a.set_ids) ? a.set_ids.map((x: Json) => str(x, 90)).filter(Boolean) : [];
      const exId = str(a.exercise_id, 80);
      if (!ids.length && !exId) fail('Give set_ids, or an exercise_id to remove all its sets from the session.');
      if (ids.length && exId) fail('Give set_ids or exercise_id, not both.');
      const path = 'yc/sessions/' + sid;
      const [doc, ex] = await Promise.all([db.get(path), loadExercises(db)]);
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
      query: { type: 'string', description: 'One or two plain words, Dutch or English (or the person\'s language), e.g. "gouda", "brown bread". Dutch compounds work ("brood" finds "tarwebrood").' },
      type: { type: 'string', description: 'A food group to stay inside, as results show it, e.g. Bread, Cheese, Drinks.' },
      queries: { type: 'array', maxItems: 8, description: 'Instead of query: several searches in one go.', items: obj({ query: { type: 'string' }, type: { type: 'string' } }, ['query']) },
      limit: { type: 'integer', description: 'Per search, 1 to 15. Default 8, or 4 each for several.' },
    }),
    description: 'Search the NEVO (Dutch) and USDA tables the app uses. Each result has a "food" id, nutrients per 100 g and the portions it comes in (a slice, a piece) with grams for one; guessed amounts are marked estimated. Foods the person logged before come first, marked yours, with their words and portion sizes. state says raw or cooked (rice, pasta, meat, eggs): the amount is the weight in that state. Foods with very different sizes (a cookie 15 to 75 g, crisps 40 to 250 g) carry size_varies. A dish is searched as what it is (a cookie, not its flavour), a dish of parts part by part (a sandwich with topping: the bread and the topping). When no food has every word, note says so and not_matched lists the left-out words: the foods are close, not exact; a left-out word that is a food of its own (honey on yoghurt, milk in a coffee) is its own food, a food that only shares a flavour word (plain white chocolate for a white chocolate cookie) is another food. English names work too.',
    run: async (db, a, ctx) => {
      const many = Array.isArray(a.queries) && a.queries.length > 0;
      if (many && a.queries.length > 8) fail('At most 8 searches at once.');
      const asked = (many ? a.queries : [{ query: a.query, type: a.type }]).map((x: Json) => ({ query: str(x && x.query, 80), type: str(x && x.type, 40) }));
      if (asked.some((x: Json) => !x.query)) fail('Give a word to search for.');
      const [plainTables, root, mine] = await Promise.all([ctx.foods(), db.get('yc'), loadMine(db).catch(() => [] as Mine[])]);
      // in the person's language (German, French, Spanish, Italian) the names in that language are searched too, as in the app, and shown next to the Dutch one
      const lang = langOf(root);
      const tables = (lang && ctx.names ? await ctx.names(lang) : null) || plainTables;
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
        // the sizes people say (a bag, a large cookie) always stay in, or "half a bag" has no bag to point at; the rest fills up to most, at least two
        const all = [...own, ...pt.list].filter((x) => !labels.has(fold(x.label)) && !!labels.add(fold(x.label)));
        const must = new Set(pt.extras.map((x) => fold(x.label)));
        const kept = (x: Json) => !!x.yours || must.has(fold(x.label));
        let room = Math.max(2, most - all.filter(kept).length);
        const portions = all.filter((x) => kept(x) || room-- > 0);
        const rough = !/^RIVM/.test(pt.source) && pt.list.length > 0;
        if (pt.list.length) sources.add(rough ? 'rough' : 'rivm');
        return { food: foodKey(it.src, it.ref), name: it.name, ...(it.alt ? { english: it.alt } : {}), ...(it.loc && it.l3 && NAME_LANGS[it.l3] ? { [NAME_LANGS[it.l3]]: it.loc } : {}), type: it.type, ...(stateOf(it) ? { state: stateOf(it) } : {}), ...(it.unit && it.unit !== 'g' ? { unit: it.unit } : {}), per_100: macros(per(it, 100), cal), portions, ...(own.length ? { portions_are: 'the person\'s own portion sizes first' } : {}), ...(rough ? { rough_portions: true } : {}), ...(pt.sizes ? { size_varies: pt.sizes + ' Without a size from the person, one short question settles it; otherwise it stays an estimate.' } : {}), ...(m ? { yours: true, times_logged: m.n, said: Object.keys(m.aka) } : {}) };
      };
      const one = async (x: { query: string; type: string }) => {
        const am = amountIn(tables, x.query);
        const said = (am && am.rest) || x.query; // "half a bag of crisps", "een halve zak chips" are searched as "crisps"; the amount is the AI's to give
        const toks = wordsOf(said);
        const yours = mine.filter((m) => mineMatches(m, toks)).map((m) => [m, fdb.byKey.get(m.food)] as [Mine, Food | undefined])
          .filter((p): p is [Mine, Food] => !!p[1] && (!x.type || fold(p[1].type) === fold(x.type)))
          .sort((p, q) => q[0].n - p[0].n || q[0].last - p[0].last).slice(0, Math.min(5, limit));
        const taken = new Set(yours.map(([m]) => m.food));
        const plant = plantPhrase(said);
        let found = searchFoods(tables, said, limit + taken.size, x.type);
        let other = '';
        // the person's language is not saved yet (the app saves it when opened): a word found in none of the tables is looked up in the other languages' names
        if (!found.length && !lang && ctx.names) for (const l of Object.keys(NAME_LANGS)) {
          const t = await ctx.names(l);
          const r = t ? searchFoods(t, said, limit + taken.size, x.type).filter((it: Food) => it.loc) : [];
          if (r.length) { found = r; other = l; break; }
        }
        const fixed = found.fixed;
        if (plant) found = plantFirst(tables, found, plant, limit + taken.size);
        const hits = found.filter((it: Food) => !taken.has(foodKey(it.src, it.ref))).slice(0, limit - yours.length);
        if (!yours.length && !hits.length) {
          const l = looser(tables, said, limit, x.type);
          if (l) return { results: l.foods.map((it) => out(it)), ...(l.missing.length ? { not_matched: l.missing } : {}), note: 'Nothing matched every word; these match "' + l.words + '"' + (l.missing.length ? ', not "' + l.missing.join('", "') + '"' : '') + '. They are the closest foods, not an exact match. ' + (l.missing.length ? 'If ' + (l.missing.length > 1 ? 'those words are' : 'that word is') + ' another food in the dish (a topping, a drink, a filling), search it and log it as its own item; if it only describes the same food, pick the closest one and take its portion, not a different food. ' : '') + 'The portions shown are for the food as listed.' };
          return { results: [], note: 'Nothing matched' + (x.type ? ' in that group' : '') + '. One plain word in Dutch or English usually works. A dish made of parts (a sandwich with a topping, a latte with oat milk) is searched part by part and logged together as one meal. A product that is in neither table (a plant-based milk, a brand\'s bar) is saved from its label with save_custom_food.' };
        }
        // a word typed one letter off ("chiken") is read as the closest word in the names, only when nothing matched as typed
        return { results: [...yours.map(([m, it]) => out(it, m)), ...hits.map((it: Food) => out(it))], ...(fixed && hits.length ? { note: 'No food has "' + fixed.words.map((w: string[]) => w[0]).join('", "') + '"; these are for "' + fixed.q + '", the closest spelling.' } : {}), ...(other ? { note: 'Found by its ' + NAME_LANGS[other] + ' name.' } : {}) };
      };
      const hidden = cal ? {} : { calories: 'Calories are hidden for this person: leave them out of your answer.' };
      const found = many ? { searches: await Promise.all(asked.map(async (x: Json) => ({ query: x.query, ...(x.type ? { type: x.type } : {}), ...(await one(x)) }))) } : await one(asked[0]);
      return { ...found, ...(sources.size ? { portions_are: 'Grams for one (ml when the food has unit ml). ' + (sources.has('rivm') ? 'RIVM household measures' : '') + (sources.size > 1 ? '; ' : '') + (sources.has('rough') ? 'with rough_portions: rough sizes for this kind of food' : '') + '.' } : {}), ...hidden };
    },
  },
  {
    name: 'get_food_day', title: 'Get food day', annotations: RO,
    inputSchema: obj({ date: { type: 'string', description: 'YYYY-MM-DD, today or earlier. Leave out for today in the person\'s own time zone.' } }),
    description: 'What the person ate on one day: every entry with its id, name, nutrients and items, the day totals and their daily targets. A placeholder entry is a meal noted with one tap and no details; it counts for nothing in the totals.',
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
      date: { type: 'string', description: 'YYYY-MM-DD, not in the future, at most two years back. Left out: today in the person\'s time zone.' },
      request_id: { type: 'string', description: 'Optional, from the client: a retry with the same id adds nothing and returns what was saved.' },
      meals: { type: 'array', minItems: 1, maxItems: 8, description: 'One per meal, in the order eaten; a whole day fits in one call.', items: obj({
        name: { type: 'string', description: 'The person\'s words, e.g. "2 slices bread with egg and cheese". Optional for one food.' },
        saved: { type: 'string', description: 'The id of a saved meal: logged as saved, instead of items.' },
        items: { type: 'array', minItems: 1, maxItems: 12, items: obj({
          name: { type: 'string', description: 'The food in the person\'s words, e.g. "kaas", "banana". Enough for a word they used before or an exact name.' },
          food: { type: 'string', description: 'Instead of name: a search result\'s "food" id, e.g. "nevo:123".' },
          grams: { type: 'number', description: 'Grams (ml for drinks), when the person said a weight.' },
          portion: obj({ label: { type: 'string', description: 'From the food\'s "portions". Left out: its everyday portion.' }, count: { type: 'number', description: 'Default 1.' } }),
          estimated: { type: 'boolean', description: 'false only for an exact weight the person said. Default true.' },
          said: { type: 'string', description: 'The person\'s word for it, e.g. "kaas": remembered, so the next search for it finds this food first.' },
        }) },
      }) },
    }, ['meals']),
    description: 'Save meals to the food log. Each food is a name or a "food" id plus grams or a portion; nutrients come from the tables, so there are no nutrient fields. A name is taken when it is exactly one food: a word the person used for it before, or its name; otherwise nothing is saved and the closest foods come back with ids and portions. Several foods in a meal make one entry with items. Amounts people say are portions: "half a bag" is the portion bag with count 0.5, "two handfuls" the handful with count 2. A size the person did not say stays estimated; one they give is kept as their own portion. Foods and the words used for them are remembered. Returns what was saved and the day totals.',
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
      const cal = caloriesShown(root);
      const path = 'yc/food/' + date;
      const old = a.date ? early : await db.get(path);
      // the same request_id again is a retry: what it saved is read back and nothing is added
      if (rid) {
        const earlier = foodEntries(old).filter(([, e]) => e.request_id === rid);
        if (earlier.length) {
          return { already_saved: true, note: 'This request_id was saved before. Nothing was added.', saved: earlier.map(([id, e]) => entryOut(id, e, cal)), day: daySummary(foodDayOut(date, old, root)) };
        }
      }
      const mineBy = new Map(mine.map((m) => [m.food, m]));
      const uses = new Map<string, { name: string; said: Set<string>; times: number }>();
      const usedSaved = new Map<string, { sm: Saved; times: number }>();
      const note = (i: Item, said: string) => {
        const k = foodKey(i.src, i.ref);
        if (!fdb.byKey.has(k)) return; // only foods the tables know are remembered
        const u = uses.get(k) || { name: i.name, said: new Set<string>(), times: 0 }; u.times += 1; if (said) u.said.add(said); uses.set(k, u);
      };
      // foods given by name: each is looked up once, and the ones that need choosing come back together
      const named = new Map<Json, Json>();
      // a name is looked up in the person's language too (the names file of their language, as search_foods does)
      const lang = a.meals.some((m: Json) => m && Array.isArray(m.items) && m.items.some((it: Json) => it && !it.food && it.name)) ? langOf(root) : '';
      const local = (lang && ctx.names ? await ctx.names(lang) : null) || tables;
      const localDb = local === tables ? fdb : withOwn(local, mine);
      const matched: Json[] = []; // which food each name became, so the AI can tell the person
      const open: string[] = [];
      a.meals.forEach((m: Json) => (Array.isArray(m && m.items) ? m.items : []).slice(0, 12).forEach((it: Json) => {
        if (!it || typeof it !== 'object' || it.food || !str(it.name, 80)) return;
        const said = str(it.name, 80);
        const r = foodByName(local, localDb, mine, said);
        if (r.key) {
          // no amount said: one everyday portion ("a banana")
          named.set(it, { ...it, food: r.key, said: it.said || said, ...(Number(it.grams) > 0 || it.portion ? {} : { portion: { count: 1 } }) });
          matched.push({ said, food: r.key, name: (fdb.byKey.get(r.key) as Food).name });
          return;
        }
        open.push('"' + said + '": ' + (r.options.length ? r.options.map((f) => { const k = foodKey(f.src, f.ref); const own = mineBy.get(k); const ps = [...(own ? Object.entries(own.portions).map(([label, grams]) => ({ label, grams })) : []), ...portionsOf(fdb, f).list].slice(0, 3); const n100 = per(f, 100); return k + ' ' + f.name + (f.loc ? ' / ' + f.loc : '') + ' (per 100 ' + f.unit + ': ' + (cal ? n100.kcal + ' kcal, ' : '') + n100.p + ' g protein)' + (ps.length ? ' [' + ps.map((x) => x.label + ' ' + x.grams + ' g').join(', ') + ']' : ''); }).join('; ') : 'nothing found, try one plain word'));
      }));
      if (open.length) fail('Nothing was saved. These foods need choosing: ' + open.join(' | ') + '. Send the meals again with "food" set to the right id for these; the other names can stay as they are.');
      const meals = a.meals.map((m: Json) => {
        if (m && m.saved) {
          const sm = savedAll.find((x) => x.id === str(m.saved, 60));
          if (!sm) fail('Unknown saved meal "' + str(m.saved, 60) + '". Read the person\'s saved meals to see their ids.');
          // a food of the person's own goes in with the numbers it has now, as in the app
          const items = sm.items.map((i) => { const f = i.src === 'own' ? fdb.byKey.get(foodKey('own', i.ref)) : undefined; return f ? itemOf(f, i.g, !!i.est) : i; });
          items.forEach((i) => note(i, ''));
          usedSaved.set(sm.id, { sm: sm, times: (usedSaved.get(sm.id)?.times || 0) + 1 });
          return { name: str(m.name, 80) || sm.name, items };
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
      // the day's other entries are not repeated here: the totals say where the day stands
      return { saved: Object.entries(add).map(([id, e]) => entryOut(id, e, cal)), ...(matched.length ? { matched } : {}), day: daySummary(foodDayOut(date, after, root)) };
    },
  },
  {
    name: 'get_my_foods', title: 'Get my foods', annotations: RO, inputSchema: obj({}),
    description: 'The foods the person logged before, most used first, with their words and portion sizes, and the meals they saved with foods and totals.',
    run: async (db) => {
      const [mine, meals, root] = await Promise.all([loadMine(db), loadMeals(db), db.get('yc')]);
      const cal = caloriesShown(root);
      // the numbers a food of their own has now, as when the meal is logged
      const own = new Map(mine.filter((m) => m.own).map((m) => [m.food, ownFood(m)]));
      const nowOf = (i: Item): Item => { const f = i.src === 'own' ? own.get(foodKey('own', i.ref)) : undefined; return f ? itemOf(f, i.g, !!i.est) : i; };
      return {
        foods: mine.sort((x, y) => y.n - x.n || y.last - x.last).slice(0, 40).map((m) => ({ food: m.food, name: m.name, said: Object.keys(m.aka), times_logged: m.n, portions: Object.keys(m.portions).length ? m.portions : null })),
        meals: meals.sort((x, y) => y.n - x.n || y.last - x.last).map((m) => savedOut({ ...m, items: m.items.map(nowOf) }, cal)),
        ...(cal ? {} : { calories: 'Calories are hidden for this person: leave them out of your answer.' }),
      };
    },
  },
  {
    name: 'save_my_food', title: 'Save my food', annotations: ADD,
    inputSchema: obj({
      food: { type: 'string', description: 'The "food" value of a search result, e.g. "nevo:723".' },
      said: { type: 'array', maxItems: 6, items: { type: 'string' }, description: 'Their words for it, e.g. ["kaas","cheese"]: a search for these finds it first.' },
      portions: { type: 'array', maxItems: 6, description: 'Their own portion sizes, e.g. [{"label":"slice","grams":40}].', items: obj({ label: { type: 'string' }, grams: { type: 'number' } }, ['label', 'grams']) },
    }, ['food']),
    description: 'Remember which food the person means by a word, and their own portion sizes for it, used when a meal is logged with that portion name. Saving again adds; a portion with the same name is replaced.',
    run: async (db, a, ctx) => {
      const fdb = await ctx.foods();
      const key = str(a.food, 40);
      const old = await mineByKey(db, key);
      const id = old ? old.id : myId(key);
      const food = key.startsWith('own:') ? (old && old.own ? ownFood(old) : undefined) : fdb.byKey.get(key);
      if (!food) fail('Unknown food "' + key + '". Use the "food" value of a search result, like "nevo:123".');
      if (!old && (await loadMine(db)).length >= MINE_MAX) fail('The list of remembered foods is full.');
      const { aka, portions } = wordsAndPortions(old, a.said, a.portions);
      const after = await upsertMine(db, id, key, food.name, { aka, portions }, old);
      return { saved: { food: key, name: food.name, said: Object.keys(numMap(after && after.aka, AKA_MAX, 40)), portions: numMap(after && after.portions, PORTIONS_MAX, 30) } };
    },
  },
  {
    name: 'save_custom_food', title: 'Save custom food', annotations: ADD,
    inputSchema: obj({
      name: { type: 'string', description: 'What the person calls it, e.g. "Mama\'s lasagne".' },
      unit: { type: 'string', enum: ['g', 'ml'], description: 'The numbers below are per 100 of this unit. Default g.' },
      kcal_per_100: { type: 'number', description: 'Calories, 0 to 900.' },
      protein_per_100: { type: 'number', description: 'Grams of protein, 0 to 100.' },
      carbs_per_100: { type: 'number', description: 'Grams of carbohydrate, 0 to 100.' },
      fat_per_100: { type: 'number', description: 'Grams of fat, 0 to 100.' },
      source: { type: 'string', description: 'Where the numbers come from: a product page address or "package label". Shown in the app.' },
      said: { type: 'array', maxItems: 6, items: { type: 'string' }, description: 'Their other words for it.' },
      portions: { type: 'array', maxItems: 6, description: 'Their own portion sizes, e.g. [{"label":"scoop","grams":30}].', items: obj({ label: { type: 'string' }, grams: { type: 'number' } }, ['label', 'grams']) },
    }, ['name', 'kcal_per_100', 'protein_per_100', 'carbs_per_100', 'fat_per_100']),
    description: 'Save a food that is not in the tables (home-made, or a branded product) with its numbers per 100 g or 100 ml, as given by the person or read from the package or the maker\'s or a shop\'s product page. Nothing is searched online or estimated: the numbers are saved as given, with their source. Saving the same name again replaces them. The food then comes first in searches, marked yours, with a "food" id like "own:lasagne".',
    run: async (db, a) => {
      const name = str(a.name, 200);
      if (!name || !ownId(name, 1)) fail('Give the food a name with letters or numbers.');
      if (name.length > 60) fail('A food name is at most 60 characters. Give a shorter one that still tells this food from the others. Nothing was saved.'); // cut, two products could end up with one name
      const u = a.unit === 'ml' ? 'ml' : 'g';
      const num = (v: Json, label: string, max: number): number => {
        const x = Number(v);
        if (v == null || v === '' || !Number.isFinite(x) || x < 0 || x > max) fail(label + ' per 100 ' + u + ' has to be a number from 0 to ' + max + '. Use the number on the label or product page, per 100 ' + u + '; a guess is not saved.');
        return round1(x);
      };
      const own: Own = { kcal: Math.round(num(a.kcal_per_100, 'Calories', 900)), p: num(a.protein_per_100, 'Protein', 100), c: num(a.carbs_per_100, 'Carbs', 100), f: num(a.fat_per_100, 'Fat', 100), u };
      if (own.p + own.c + own.f > 105) fail('Protein, carbs and fat together can not be more than 100 g in 100 ' + u + '. Check the numbers with the person.');
      const mine = await loadMine(db), old = mine.find((m) => m.own && fullName(m.name) === fullName(name));
      if (!old && mine.length >= MINE_MAX) fail('The list of the person\'s foods is full.');
      const { aka, portions } = wordsAndPortions(old, a.said, a.portions);
      const source = sourceOf(a.source);
      let food = old ? old.food : '', id = old ? old.id : '';
      // a new food takes the first id that is free, and looks whether it is really there: another one saved at the same moment can have taken it
      for (let n = 1; !id; n += 1) {
        if (n > MINE_MAX) fail('The food could not be saved. Try again in a moment.');
        food = 'own:' + ownId(name, n);
        const at = myId(food);
        if (mine.some((m) => m.id === at)) continue;
        await db.ensure('yc/myfoods/' + at, { food, name, aka: {}, n: 0, last: 0, portions: {} });
        const there = await db.get('yc/myfoods/' + at);
        if (there && (there.gone || fullName(there.name || '') === fullName(name))) id = at;
      }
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
      name: { type: 'string', description: 'E.g. "my usual breakfast". The same name replaces the saved meal.' },
      items: { type: 'array', minItems: 1, maxItems: 12, description: 'The foods, as in log_meals.', items: obj({
        food: { type: 'string' }, grams: { type: 'number' }, portion: obj({ label: { type: 'string' }, count: { type: 'number' } }, ['label']), estimated: { type: 'boolean' },
      }, ['food']) },
      from_entry: obj({ date: { type: 'string', description: 'YYYY-MM-DD' }, entry_id: { type: 'string' } }, ['date', 'entry_id']),
    }, ['name']),
    description: 'Save a meal the person eats often, to log again with one tap in the app or by its id. Give the foods, or point at an entry in the food log (from_entry). Nutrients are worked out from the tables when it is saved.',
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
        const withMine = withOwn(fdb, mine);
        items = raw.map((it: Json) => resolveItem(withMine, mineBy, it).item);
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
    description: 'Forget one remembered food (its words and portion sizes) or remove one saved meal. Entries already in the food log stay.',
    run: async (db, a) => {
      if (!!a.food === !!a.meal) fail('Give either a food or a meal, not both.');
      if (a.food) {
        const key = str(a.food, 40);
        const hit = await mineByKey(db, key);
        if (!hit) return fail('That food is not remembered.');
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
    description: 'Remove one entry from the food log. It can be logged again.',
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
  const namesLoad = new Map<string, Promise<FoodDb | null>>(); // per language, loaded the first time someone with that language searches
  const ctx: Ctx = { foods: () => { if (!foodsLoad) foodsLoad = loadFoods(env, f).catch((e) => { foodsLoad = null; throw e; }); return foodsLoad; },
    names: (lang: string) => {
      if (!namesLoad.has(lang)) namesLoad.set(lang, ctx.foods().then((t) => loadNames(env, f, t, lang)).then((d) => { if (!d) namesLoad.delete(lang); return d; }, () => { namesLoad.delete(lang); return null; }));
      return namesLoad.get(lang) as Promise<FoodDb | null>;
    },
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
  const tzSeen = new Map<string, { tz: string; lb: boolean; until: number }>();
  const dayLine = async (db: Db, userId: string): Promise<string> => {
    let hit = tzSeen.get(userId);
    if (!hit || hit.until <= Date.now()) {
      const root = await db.get('yc').catch(() => null);
      hit = { tz: root && root.settings && typeof root.settings.tz === 'string' ? root.settings.tz : '', lb: countsLb(root), until: Date.now() + 60000 };
      if (tzSeen.size > 500) tzSeen.clear();
      tzSeen.set(userId, hit);
    }
    return todayLine(hit.tz) + (hit.lb ? ' ' + LB_LINE : '');
  };
  const rpc = async (db: Db, m: Json, userId: string): Promise<Json | null> => {
    const id = m && m.id;
    if (!m || m.jsonrpc !== '2.0' || typeof m.method !== 'string') return rpcErr(id, -32600, 'Invalid request');
    if (id === undefined) return null; // a notification
    if (m.method === 'initialize') {
      const asked = m.params && m.params.protocolVersion;
      return rpcOk(id, { protocolVersion: PROTOCOLS.includes(asked) ? asked : PROTOCOLS[0], capabilities: { tools: { listChanged: false } }, serverInfo: { name: 'yes-coach', title: 'Yes Coach!', version: VERSION }, instructions: INSTRUCTIONS + ' ' + (await dayLine(db, userId)) });
    }
    if (m.method === 'ping') return rpcOk(id, {});
    if (m.method === 'tools/list') return rpcOk(id, { tools: TOOLS.map(({ name, title, description, inputSchema, annotations }) => ({ name, title, description, inputSchema, annotations })) });
    if (m.method === 'tools/call') {
      const tool = TOOLS.find((t) => t.name === (m.params && m.params.name));
      if (!tool) return rpcErr(id, -32602, 'Unknown tool');
      try {
        const args = (m.params && m.params.arguments) || {};
        if (typeof args !== 'object' || Array.isArray(args)) fail('The arguments have to be an object with the names the tool lists.');
        argError(tool.inputSchema, args, '');
        const out = await tool.run(db, args, ctx);
        // the result object also as structuredContent (a list is wrapped, since that has to be an object)
        return rpcOk(id, { content: [{ type: 'text', text: text(out) }, { type: 'text', text: await dayLine(db, userId) }], structuredContent: Array.isArray(out) ? { items: lean(out) } : lean(out) });
      } catch (e) {
        if (!(e instanceof ToolError)) console.error('tool', m.params && m.params.name, e); // the person only hears "something went wrong"; the owner can read why in the function logs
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
