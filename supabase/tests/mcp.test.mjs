// Tests for the connector against a mock Supabase (auth + PostgREST with the same row-level rule as schema.sql).
// Run: node --experimental-strip-types --no-warnings supabase/tests/mcp.test.mjs
import http from 'node:http';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHandler } from '../functions/mcp/index.ts';

const USERS = { 'tok.anna.x': 'u-anna', 'tok.ben.x': 'u-ben', 'tok.cleo.x': 'u-cleo', 'tok.dina.x': 'u-dina', 'tok.eve.x': 'u-eve', 'tok.finn.x': 'u-finn', 'tok.gus.x': 'u-gus', 'tok.hal.x': 'u-hal', 'tok.hal2.x': 'u-hal2', 'tok.ivy.x': 'u-ivy', 'tok.jan.x': 'u-jan', 'tok.kim.x': 'u-kim', 'tok.lou.x': 'u-lou' };
const rows = []; // {user_id, path, data, updated_at}
const SITE = {}; // files of the app's site to serve instead of the real ones (a test fixture), by path
let clock = Date.UTC(2026, 0, 1); // when a row was last written, as the database keeps it: a new moment for every write
const stamp = () => new Date((clock += 1)).toISOString().replace('Z', '+00:00');
const seed = (u, path, data) => rows.push({ user_id: u, path, data, updated_at: stamp() });
let authCalls = 0;
// a jsonb column gives the keys of an object back by length, then by name, not in the order they were written
const jsonb = (v) => (Array.isArray(v) ? v.map(jsonb) : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort((a, b) => a.length - b.length || (a < b ? -1 : 1)).map((k) => [k, jsonb(v[k])])) : v);

const deepMerge = (a, b) => (a && b && typeof a === 'object' && typeof b === 'object' && !Array.isArray(a) && !Array.isArray(b) ? Object.fromEntries([...new Set([...Object.keys(a), ...Object.keys(b)])].map((k) => [k, k in a && k in b ? deepMerge(a[k], b[k]) : k in b ? b[k] : a[k]])) : b);
const like = (path, pat) => path.startsWith(pat.replace(/\*$/, ''));
const mock = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://x');
  const tok = (req.headers.authorization || '').replace('Bearer ', '');
  const uid = USERS[tok];
  const send = (code, body) => { res.writeHead(code, { 'content-type': 'application/json' }); res.end(body == null ? '' : JSON.stringify(body)); };
  let buf = '';
  req.on('data', (c) => (buf += c));
  req.on('end', () => setTimeout(() => {
    if (url.pathname.startsWith('/site/')) { // the app's own site: the food tables
      if (SITE[url.pathname.slice(6)]) { res.writeHead(200, { 'content-type': 'application/json' }); return res.end(SITE[url.pathname.slice(6)]); }
      try { const b = readFileSync(new URL('../../' + url.pathname.slice(6), import.meta.url)); res.writeHead(200, { 'content-type': 'application/json' }); return res.end(b); } catch (e) { return send(404, {}); }
    }
    if (url.pathname === '/auth/v1/user') { authCalls += 1; return uid ? send(200, { id: uid }) : send(401, { msg: 'bad' }); }
    if (!uid) return send(401, { message: 'JWT' });
    if (url.pathname === '/rest/v1/rpc/yc_update' && req.method === 'POST') { // the app's merge, under the same row-level rule
      const { p_path, p_patch } = JSON.parse(buf);
      const row = rows.find((r) => r.user_id === uid && r.path === p_path);
      if (!row) return send(404, { code: 'P0002', message: 'not found' });
      row.data = deepMerge(row.data, p_patch); row.updated_at = stamp();
      return send(200, jsonb(row.data));
    }
    if (url.pathname !== '/rest/v1/docs') return send(404, {});
    if (req.method === 'GET') {
      let out = rows.filter((r) => r.user_id === uid); // row-level security
      for (const v of url.searchParams.getAll('path')) {
        const [op, ...rest] = v.split('.'); const val = rest.join('.');
        if (op === 'like') out = out.filter((r) => like(r.path, val));
        if (op === 'eq') out = out.filter((r) => r.path === val);
        if (op === 'gte') out = out.filter((r) => r.path >= val);
        if (op === 'lte') out = out.filter((r) => r.path <= val);
      }
      out.sort((a, b) => (a.path < b.path ? -1 : 1) * (url.searchParams.get('order') === 'path.desc' ? -1 : 1));
      if (url.searchParams.get('limit')) out = out.slice(0, +url.searchParams.get('limit'));
      return send(200, out.map((r) => ({ path: r.path, data: jsonb(r.data), ...(/updated_at/.test(url.searchParams.get('select') || '') ? { updated_at: r.updated_at } : {}) })));
    }
    if (req.method === 'PATCH') { // an update of the rows the filters find, with those rows as the answer
      const is = (k) => (url.searchParams.get(k) || '').replace(/^eq\./, '');
      const hit = rows.filter((r) => r.user_id === uid && r.path === is('path') && (!url.searchParams.has('updated_at') || r.updated_at === is('updated_at')));
      hit.forEach((r) => { r.data = JSON.parse(buf).data; r.updated_at = stamp(); });
      return send(200, hit.map((r) => ({ path: r.path })));
    }
    if (req.method === 'POST') {
      const b = JSON.parse(buf);
      if (b.user_id !== uid) return send(403, { message: 'rls' }); // with check (user_id = auth.uid())
      const i = rows.findIndex((r) => r.user_id === uid && r.path === b.path);
      if (i >= 0 && /ignore-duplicates/.test(req.headers.prefer || '')) return send(201, null); // on conflict do nothing
      if (i >= 0) rows[i] = b; else rows.push(b);
      return send(201, null);
    }
    send(405, {});
  }, (url.searchParams.get('path') || '').includes('yc/food/') ? 15 : 0));
});
await new Promise((r) => mock.listen(0, r));
const base = 'http://127.0.0.1:' + mock.address().port;
const PUB = 'https://fn.example/functions/v1/mcp';
const handler = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' });

let id = 0;
const post = (tok, body) => handler(new Request(PUB, { method: 'POST', headers: { 'content-type': 'application/json', ...(tok ? { authorization: 'Bearer ' + tok } : {}) }, body: JSON.stringify(body) }));
const rpc = async (tok, method, params) => { const r = await post(tok, { jsonrpc: '2.0', id: ++id, method, params }); return { status: r.status, body: await r.json().catch(() => null) }; };
const call = async (tok, name, args = {}) => {
  const { body } = await rpc(tok, 'tools/call', { name, arguments: args });
  const t = body.result.content[0].text;
  return { err: !!body.result.isError, text: t, json: body.result.isError ? null : JSON.parse(t) };
};
const daysAgo = (k) => new Date(Date.now() - k * 864e5).toISOString().slice(0, 10);
let n = 0; const ok = (c, m) => { n += 1; assert.ok(c, m); };

// ---- data
const ex = (name, group, unit = 'kg') => ({ name, group, unit, category: 'strength' });
const A = 'u-anna', B = 'u-ben';
const rowA = (path) => rows.find((x) => x.user_id === A && x.path === path);
seed(A, 'yc', { app: 'yes-coach', profile: { goal: 'strength', days_per_week: 3 }, schedule: { enabled: true, mode: 'rotation', days: ['Mon', 'Wed', 'Fri'], rotation: ['day-1', 'day-2'] }, intro_seen: true, settings: { tz: 'Europe/Amsterdam' } });
seed(A, 'yc/exercises/bench', ex('Bench press', 'Chest'));
seed(A, 'yc/exercises/row', ex('Row', 'Back'));
seed(A, 'yc/exercises/pullup', ex('Pull-up', 'Back', 'bw'));
seed(A, 'yc/templates/day-1', { name: 'Push', order: 1, kind: 'Push', focus: 'Chest', items: [{ ex: 'bench', order: 1, sets: 3, reps: '8', target: '60', rest_s: 120, note: 'Slow down' }] });
seed(A, 'yc/templates/day-2', { name: 'Pull', order: 2, kind: 'Pull', focus: 'Back', items: [{ ex: 'row', order: 1, sets: 3, reps: '10', target: '50', rest_s: 90, note: null }] });
const sess = (date, sets, extra = {}) => ({ date, label: 'Push', template: 'day-1', finished_at: 1, sets, ...extra });
seed(A, 'yc/sessions/2026-10-01', sess('2026-10-01', { a: { ex: 'bench', n: 1, order: 1, kind: 'work', reps: 8, load: 60, done: true }, b: { ex: 'bench', n: 2, order: 2, kind: 'work', reps: 6, load: 65, done: true }, w: { ex: 'bench', n: 0, order: 0, kind: 'warmup', reps: 10, load: 30, done: true }, z: { ex: 'bench', n: 3, order: 3, kind: 'work', reps: 5, load: 70, done: false } }));
seed(A, 'yc/sessions/2026-10-08~day-1', sess('2026-10-08', { a: { ex: 'bench', n: 1, order: 1, kind: 'work', reps: 8, load: 62.5, done: true }, p: { ex: 'pullup', n: 1, order: 2, kind: 'work', reps: 7, done: true } }));
seed(A, 'yc/sessions/2026-10-15', sess('2026-10-15', { a: { ex: 'row', n: 1, order: 1, kind: 'work', reps: 10, load: 50, done: true } }, { template: 'day-2', label: 'Pull' }));
seed(A, 'yc/notes/n1', { text: 'Shoulder pinches on bench', about: 'bench', about_label: 'Bench press', date: '2026-10-08', status: 'new' });
seed(A, 'yc/notes/n2', { text: 'Fine', date: '2026-10-01', status: 'seen', reply: 'Good' });
seed(B, 'yc', { profile: { goal: 'secret-ben' } });
seed(B, 'yc/exercises/squat', ex('Squat', 'Legs'));
seed(B, 'yc/notes/n1', { text: 'ben private', status: 'new' });
const snapshot = () => JSON.stringify(rows.filter((r) => r.user_id === A && r.path.startsWith('yc/sessions/')));

// ---- protocol + auth
{
  let r = await rpc(null, 'initialize', {});
  ok(r.status === 401, 'no token -> 401');
  const resp = await post(null, { jsonrpc: '2.0', id: 1, method: 'ping' });
  ok(resp.headers.get('www-authenticate') === `Bearer resource_metadata="${PUB}/.well-known/oauth-protected-resource"`, 'www-authenticate header');
  ok(resp.headers.get('access-control-expose-headers').includes('www-authenticate'), 'cors exposes header');
  ok((await rpc('bad.tok.x', 'ping')).status === 401, 'bad token -> 401');
  const calls0 = authCalls; ok((await rpc('notajwt', 'ping')).status === 401 && authCalls === calls0, 'a token that is not shaped like a JWT is refused without asking Supabase');
  const meta = await handler(new Request(PUB + '/.well-known/oauth-protected-resource'));
  const mj = await meta.json();
  ok(meta.status === 200 && mj.resource === PUB && mj.authorization_servers[0] === base + '/auth/v1', 'resource metadata');
  ok((await handler(new Request(PUB, { method: 'OPTIONS' }))).status === 204, 'options');
  ok((await handler(new Request(PUB, { method: 'GET' }))).status === 405, 'GET 405');
  r = await rpc('tok.anna.x', 'initialize', { protocolVersion: '2025-06-18' });
  ok(r.body.result.protocolVersion === '2025-06-18' && r.body.result.serverInfo.name === 'yes-coach' && r.body.result.capabilities.tools, 'initialize');
  ok((await rpc('tok.anna.x', 'initialize', { protocolVersion: '1999-01-01' })).body.result.protocolVersion === '2025-11-25', 'unknown version falls back');
  const note = await post('tok.anna.x', { jsonrpc: '2.0', method: 'notifications/initialized' });
  ok(note.status === 202, 'notification 202');
  ok((await rpc('tok.anna.x', 'nope')).body.error.code === -32601, 'unknown method');
  const bad = await handler(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer tok.anna.x' }, body: '{' }));
  ok(bad.status === 400, 'parse error');
  const batch = await post('tok.anna.x', [{ jsonrpc: '2.0', id: 1, method: 'ping' }, { jsonrpc: '2.0', method: 'notifications/initialized' }]);
  ok((await batch.json()).length === 1, 'batch drops notifications');
  const big = await handler(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer tok.anna.x' }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'ping', pad: 'x'.repeat(250000) }) }));
  ok(big.status === 413, 'oversized request refused');
  ok((await post('tok.anna.x', Array.from({ length: 21 }, (_, i) => ({ jsonrpc: '2.0', id: i, method: 'ping' })))).status === 400, 'huge batch refused');
  const before = authCalls; await rpc('tok.anna.x', 'ping'); await rpc('tok.anna.x', 'ping');
  ok(authCalls === before, 'token check is cached');
  const list = await rpc('tok.anna.x', 'tools/list');
  const names = list.body.result.tools.map((t) => t.name);
  ok(names.length === 22 && !names.some((x) => /delete|remove|session/.test(x) && !['get_sessions', 'remove_food_entry', 'remove_saved', 'remove_sets'].includes(x)), 'tool list: ' + names);
  ok(list.body.result.tools.every((t) => t.inputSchema.type === 'object' && t.annotations && t.description && t.title && t.name.length <= 64 && ['readOnlyHint', 'destructiveHint', 'openWorldHint'].every((h) => typeof t.annotations[h] === 'boolean') && !(t.annotations.readOnlyHint && t.annotations.destructiveHint) && t.annotations.openWorldHint === false), 'schemas, titles, and all three hints set to true or false on every tool (ChatGPT directory review)');
  ok(list.body.result.tools.every((t) => !/\b(always|never|must|should|instruction|ignore|before calling|call this)/i.test(t.description)), 'descriptions are plain, no directives');
  { const size = JSON.stringify(list.body.result).length + (await rpc('tok.anna.x', 'initialize', {})).body.result.instructions.length; ok(size < 32000, 'tools/list plus instructions stay under about 9k tokens (owner decision, 4 Dec 2026: the 4.5k target is dropped), every chat carries them: ' + size + ' characters (about ' + Math.round(size / 3.6) + ' tokens)'); }
  const init = (await rpc('tok.anna.x', 'initialize', {})).body.result.instructions;
  ok(!/\b(always|never|must|should|call this)\b/i.test(init), 'server instructions are descriptive: ' + init);
  // today's date: the last line of every result and of the instructions, in the person's time zone (UTC until it is saved)
  {
    const dayIn = (tz) => { const d = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date()); return new Intl.DateTimeFormat('en-GB', { timeZone: tz, weekday: 'long' }).format(new Date()) + ' ' + d; };
    const res = await rpc('tok.anna.x', 'tools/call', { name: 'get_overview', arguments: {} });
    const blocks = res.body.result.content;
    ok(blocks.length === 2 && blocks[1].text === 'Today is ' + dayIn('Europe/Amsterdam') + ' (Europe/Amsterdam).', 'result ends with the date in their time zone: ' + JSON.stringify(blocks[1]));
    ok(JSON.parse(blocks[0].text), 'the data is still its own block');
    ok(init.endsWith('Today is ' + dayIn('Europe/Amsterdam') + ' (Europe/Amsterdam).'), 'instructions end with the date');
    const ben = await rpc('tok.ben.x', 'tools/call', { name: 'get_overview', arguments: {} });
    ok(ben.body.result.content[1].text === 'Today is ' + dayIn('UTC') + ' (UTC; the person\'s time zone is not saved yet).', 'no time zone saved: UTC, and it says so: ' + ben.body.result.content[1].text);
    const bad = await rpc('tok.anna.x', 'tools/call', { name: 'get_sessions', arguments: { date: 'tomorrow' } });
    ok(bad.body.result.content[bad.body.result.content.length - 1].text.startsWith('Today is '), 'an error carries it too');
  }
  ok(list.body.result.tools.filter((t) => t.annotations.destructiveHint === true).map((t) => t.name).sort().join() === 'answer_note,edit_training_day,remove_food_entry,remove_saved,remove_sets,save_meal,save_training_day,set_schedule', 'overwriting tools are destructive');
  ok(list.body.result.tools.find((t) => t.name === 'log_meals').annotations.idempotentHint !== true, 'logging a meal twice adds it twice, so it is not idempotent');
  ok(list.body.result.tools.filter((t) => t.annotations.readOnlyHint).length === 9, 'read-only hints');
  ok((await rpc('tok.anna.x', 'tools/call', { name: 'zzz' })).body.error.code === -32602, 'unknown tool');
}

// ---- reads
{
  const o = (await call('tok.anna.x', 'get_overview')).json;
  ok(o.profile.goal === 'strength' && o.training_days.length === 2 && o.training_days[0].in_week, 'overview');
  ok(o.recent_sessions.length === 3 && o.recent_sessions[0].date === '2026-10-15', 'recent newest first');
  ok(o.notes_waiting === 1, 'one note waiting');
  ok(!JSON.stringify(o).includes('secret-ben') && !JSON.stringify(o).includes('ben private'), 'no leak of other user');
  const p = (await call('tok.anna.x', 'get_plan')).json;
  ok(p.schedule.mode === 'rotation' && p.schedule.rotation[0] === 'Push (day-1)', 'schedule words');
  ok(p.days[0].exercises[0].exercise === 'Bench press' && p.days[0].exercises[0].target_kg === '60', 'plan day');
  const e = (await call('tok.anna.x', 'list_exercises')).json;
  ok(e.length === 3 && e[0].name === 'Bench press' && !e.some((x) => x.name === 'Squat'), 'exercises scoped to user');
  const s = (await call('tok.anna.x', 'get_sessions', { limit: 10, detail: true })).json;
  ok(s.length === 3 && s[0].date === '2026-10-15', 'sessions newest first');
  const s1 = s.find((x) => x.date === '2026-10-01');
  ok(s1.exercises[0].sets.length === 3 && !s1.exercises[0].sets.some((t) => t.load === 70), 'unticked set left out');
  ok(s1.exercises[0].sets[0].type === 'warmup', 'warmup typed');
  ok((await call('tok.anna.x', 'get_sessions', { from: '2026-10-08', to: '2026-10-08' })).json.length === 1, 'date filter incl. suffixed path');
  ok((await call('tok.anna.x', 'get_sessions', { from: 'nope' })).err, 'bad date rejected');
  ok((await call('tok.anna.x', 'get_sessions', { limit: 1 })).json.length === 1, 'limit');
  const h = (await call('tok.anna.x', 'get_exercise_history', { exercise_id: 'bench' })).json;
  ok(h.sessions.length === 2 && h.sessions[0].date === '2026-10-08' && h.sessions[1].best.load === 65 && h.sessions[1].working_sets === 2, 'history ignores warmup + unticked');
  ok(h.sessions[1].best.estimated_1rm === 78, 'epley ' + h.sessions[1].best.estimated_1rm);
  const hb = (await call('tok.anna.x', 'get_exercise_history', { exercise_id: 'pullup' })).json;
  ok(hb.sessions[0].best.reps === 7 && hb.sessions[0].best.estimated_1rm === undefined, 'bodyweight history');
  ok((await call('tok.anna.x', 'get_exercise_history', { exercise_id: 'squat' })).err, 'other user exercise unknown');
  const nt = (await call('tok.anna.x', 'get_notes')).json;
  ok(nt.length === 1 && nt[0].note_id === 'n1', 'waiting notes');
  ok((await call('tok.anna.x', 'get_notes', { only_waiting: false })).json.length === 2, 'all notes');
  ok((await call('tok.anna.x', 'get_notes', { only_waiting: false, date: '2026-10-08' })).json.length === 1 && (await call('tok.anna.x', 'get_notes', { only_waiting: false, date: '2026-10-08' })).json[0].note_id === 'n1' && (await call('tok.anna.x', 'get_notes', { date: 'soon' })).err, 'notes from one day');
  ok((await call('tok.ben.x', 'get_notes')).json[0].text === 'ben private', 'ben sees his own');
}

// ---- writes
{
  const sessionsBefore = snapshot();
  let r = await call('tok.anna.x', 'create_exercise', { name: 'Lateral raise', group: 'Shoulders' });
  ok(r.json.id === 'lateral-raise' && r.json.created, 'create exercise');
  ok((await call('tok.anna.x', 'create_exercise', { name: ' lateral RAISE ' })).json.created === false, 'dedupe by name');
  ok((await call('tok.anna.x', 'create_exercise', { name: '' })).err, 'empty name rejected');
  ok((await call('tok.ben.x', 'list_exercises')).json.length === 1, 'ben unaffected');
  // nothing is cut quietly: too many sets, rest or note, a missing reps, or more than 12 exercises are refused with a reason and nothing is saved
  {
    const dayRows = () => rows.filter((x) => x.user_id === A && x.path.startsWith('yc/templates/')).length;
    const n0 = dayRows();
    const tryDay = (exercises) => call('tok.anna.x', 'save_training_day', { name: 'Refused', exercises });
    r = await tryDay([{ exercise_id: 'lateral-raise', sets: 99, reps: '12' }]);
    ok(r.err && /Lateral raise\): sets has to be a whole number from 1 to 12/.test(r.text), 'sets above 12 are refused: ' + r.text);
    r = await tryDay([{ exercise_id: 'bench', sets: 3, reps: '5', rest_s: 5000 }]);
    ok(r.err && /rest_s/.test(r.text), 'rest above 600 is refused: ' + r.text);
    r = await tryDay([{ exercise_id: 'bench', sets: 3, reps: '5', note: 'x'.repeat(300) }]);
    ok(r.err && /note is at most 140/.test(r.text), 'a long note is refused, not cut: ' + r.text);
    r = await tryDay([{ exercise_id: 'bench', sets: 3 }]);
    ok(r.err && /reps is needed/.test(r.text), 'missing reps is an error, not "10": ' + r.text);
    r = await tryDay(Array.from({ length: 13 }, () => ({ exercise_id: 'bench', sets: 3, reps: '5' })));
    ok(r.err && /at most 12 exercises and 13 were sent/.test(r.text), '13 exercises are refused, not cut to 12: ' + r.text);
    ok(dayRows() === n0, 'and none of them saved a day');
  }
  r = await call('tok.anna.x', 'save_training_day', { name: 'Shoulders', kind: 'Push', focus: 'Delts', exercises: [{ exercise_id: 'lateral-raise', sets: 8, reps: '12', target_kg: '8', rest_s: 600, note: 'x'.repeat(140) }, { exercise_id: 'bench', sets: 3, reps: '5' }] });
  const d3 = r.json.day.id; // a new day gets an id nobody had before, not the next free number
  ok(!r.err && /^day-[a-z0-9]{8,}$/.test(d3) && r.json.created && !r.json.day.in_week, r.text);
  // warm-up exercises: marked with warmup, kept when the day is replaced without the flag, shown in the plan
  {
    let w = await call('tok.anna.x', 'save_training_day', { name: 'Warm test', exercises: [{ exercise_id: 'row', sets: 1, reps: '10', warmup: true }, { exercise_id: 'bench', sets: 3, reps: '8 to 10' }] });
    const wid = w.json.day.id;
    const items = () => rows.find((x) => x.user_id === A && x.path === 'yc/templates/' + wid).data.items;
    ok(!w.err && items()[0].kind === 'warmup' && items()[1].kind === undefined && w.json.day.exercises[0].warmup === true && w.json.day.exercises[1].warmup === undefined, 'a warm-up exercise is stored and shown as one: ' + w.text.slice(0, 200));
    w = await call('tok.anna.x', 'save_training_day', { id: wid, name: 'Warm test', exercises: [{ exercise_id: 'row', sets: 2, reps: '10' }, { exercise_id: 'bench', sets: 3, reps: '8 to 10' }] });
    ok(!w.err && items()[0].kind === 'warmup' && items()[0].sets === 2, 'replacing the day without the flag keeps the warm-up mark');
    w = await call('tok.anna.x', 'save_training_day', { id: wid, name: 'Warm test', exercises: [{ exercise_id: 'row', sets: 2, reps: '10', warmup: false }, { exercise_id: 'bench', sets: 3, reps: '8 to 10' }] });
    ok(!w.err && items()[0].kind === undefined, 'warmup false takes the mark away');
    items()[1].target = '60'; items()[1].target_at = '2026-01-05';
    w = await call('tok.anna.x', 'save_training_day', { id: wid, name: 'Warm test', exercises: [{ exercise_id: 'row', sets: 2, reps: '10' }, { exercise_id: 'bench', sets: 3, reps: '8 to 10', target_kg: 60 }] });
    ok(!w.err && items()[1].target_at === '2026-01-05', 'an unchanged target keeps its date, so the next weight still comes from the log: ' + JSON.stringify(items()[1]));
    w = await call('tok.anna.x', 'save_training_day', { id: wid, name: 'Warm test', exercises: [{ exercise_id: 'row', sets: 2, reps: '10' }, { exercise_id: 'bench', sets: 3, reps: '8 to 10', target_kg: 62.5 }] });
    ok(!w.err && items()[1].target_at !== '2026-01-05' && String(items()[1].target) === '62.5', 'a new target gets a new date');
    ok((await call('tok.anna.x', 'get_plan')).json.days.some((d) => d.id === wid), 'the day is in the plan');
  }
  // the plan comes with a check of the week, also after saving a day
  {
    const pl = (await call('tok.anna.x', 'get_plan')).json;
    ok(pl.check && pl.check.sessions_a_week === 3 && pl.check.hard_sets_per_week.chest > 0 && pl.check.findings.some((x) => /^error: No squat or leg press in the week/.test(x)) && pl.check.findings.some((x) => /^error: No hinge/.test(x)), 'get_plan checks the week: ' + JSON.stringify(pl.check));
    ok(pl.check.useful_hard_sets_per_week.chest_back_quads_hamstrings_glutes === '10 to 16' && pl.check.minutes_per_day.Push > 0, 'with the useful range and the minutes per day');
    const sv = await call('tok.anna.x', 'save_training_day', { id: 'day-2', name: 'Pull', exercises: [{ exercise_id: 'row', sets: 3, reps: '10' }, { exercise_id: 'pullup', sets: 3, reps: 'max' }] });
    ok(!sv.err && sv.json.plan_check && Array.isArray(sv.json.plan_check.findings), 'saving a day returns the check of the whole week');
  }
  { const again = await call('tok.anna.x', 'save_training_day', { id: 'day-1', name: 'Push', exercises: [{ exercise_id: 'bench', sets: 3, reps: '8', target_kg: '60', rest_s: 120, note: 'Slow down' }] }); ok(!again.err && again.json.day.id === 'day-1' && again.json.day.in_week === true, 'saving a day that is in the week says so: ' + again.text.slice(0, 160)); }
  const t = rows.find((x) => x.user_id === A && x.path === 'yc/templates/' + d3).data;
  ok(t.items[0].sets === 8 && t.items[0].rest_s === 600 && t.items[0].note.length === 140 && t.order === 3 && t.items[1].order === 2, 'clamped like the app');
  ok((await call('tok.anna.x', 'save_training_day', { name: 'X', exercises: [{ exercise_id: 'ghost', sets: 3, reps: '5' }] })).err, 'unknown exercise rejected');
  ok((await call('tok.anna.x', 'save_training_day', { name: 'X', exercises: [] })).err, 'empty day rejected');
  ok((await call('tok.anna.x', 'save_training_day', { id: 'day-9', name: 'X', exercises: [{ exercise_id: 'bench', sets: 3, reps: '5' }] })).err, 'unknown day id rejected');
  ok((await call('tok.anna.x', 'save_training_day', { name: 'X', exercises: [{ exercise_id: 'squat', sets: 3, reps: '5' }] })).err, 'other user exercise rejected');
  r = await call('tok.anna.x', 'save_training_day', { id: 'day-1', name: 'Push A', exercises: [{ exercise_id: 'bench', sets: 4, reps: '6', target_kg: '62.5' }] });
  const t1 = rows.find((x) => x.user_id === A && x.path === 'yc/templates/day-1').data;
  ok(!r.err && !r.json.created && t1.name === 'Push A' && t1.order === 1 && t1.kind === 'Push' && t1.items.length === 1 && t1.focus === 'Chest', 'replace keeps order/kind/focus');
  ok(!rows.some((x) => x.user_id === B && x.path.startsWith('yc/templates/')), 'nothing written to ben');

  r = await call('tok.anna.x', 'save_training_day', { name: 'Arms', exercises: [{ exercise_id: 'bench', sets: 3, reps: '5', superset: 'A' }, { exercise_id: 'lateral-raise', sets: 3, reps: '12', superset: 'A' }, { exercise_id: 'row', sets: 3, reps: '5', superset: 'B' }] });
  const ts = rows.find((x) => x.user_id === A && x.path === 'yc/templates/' + r.json.day.id).data;
  ok(!r.err && ts.items[0].group === 'A' && ts.items[1].group === 'A' && !('group' in ts.items[2]), 'superset kept on neighbours, dropped on a lone item');
  ok(r.json.day.exercises[0].superset === 'A' && r.json.day.exercises[2].superset === undefined, 'superset is read back');
  const dip = (await call('tok.anna.x', 'create_exercise', { name: 'Dip', group: 'Chest', unit: 'bw' })).json.id;
  r = await call('tok.anna.x', 'save_training_day', { name: 'Split', exercises: [{ exercise_id: 'bench', sets: 3, reps: '5', superset: 'A' }, { exercise_id: 'lateral-raise', sets: 3, reps: '5', superset: 'A' }, { exercise_id: 'row', sets: 3, reps: '5' }, { exercise_id: 'pullup', sets: 3, reps: '5', superset: 'A' }, { exercise_id: dip, sets: 3, reps: '5', superset: 'A' }] });
  const t2 = rows.find((x) => x.user_id === A && x.path === 'yc/templates/' + r.json.day.id).data;
  ok(t2.items[0].group === 'A' && t2.items[3].group && t2.items[3].group !== 'A' && t2.items[3].group === t2.items[4].group, 'a label reused further down is a separate group');

  const rootBefore = JSON.parse(JSON.stringify(rows.find((x) => x.user_id === A && x.path === 'yc').data));
  r = await call('tok.anna.x', 'set_schedule', { mode: 'fixed', week: { Mon: 'day-1', Thu: 'day-2', Sat: d3 } });
  const root = rows.find((x) => x.user_id === A && x.path === 'yc').data;
  ok(!r.err && root.schedule.mode === 'fixed' && root.schedule.week.Thu === 'day-2' && root.schedule.week.Tue === '', 'fixed schedule');
  ok(JSON.stringify(jsonb(root.schedule_before)) === JSON.stringify(jsonb(rootBefore.schedule)) && root.profile.goal === 'strength' && root.intro_seen, 'undo copy kept, rest of root kept');
  ok(r.json.schedule.week.Tue === 'rest' && r.json.schedule.week.Mon === 'Push A (day-1)', 'schedule echo');
  ok(root.profile.days_per_week === 3, 'a fixed week of 3 days: About you says 3 days a week too');
  {
    // the schedule history (schedhist.js): the first entry, written with the schedule, and nothing new for the same schedule
    const hk = Object.keys(root.sched_hist || {});
    ok(hk.length === 1 && root.sched_hist[hk[0]].mode === 'fixed' && root.sched_hist[hk[0]].days.join() === 'Mon,Thu,Sat' && root.sched_hist[hk[0]].src === 'initial' && JSON.stringify(Object.entries(root.sched_hist[hk[0]].week || {}).sort()) === JSON.stringify([['Mon', 'day-1'], ['Sat', d3], ['Thu', 'day-2']]) && !('items' in root.sched_hist[hk[0]]) && !('exercises' in root.sched_hist[hk[0]]) && root.sched_hist[hk[0]].per == null, 'set_schedule starts the schedule history: ' + JSON.stringify(root.sched_hist));
    const at0 = root.sched_hist[hk[0]].at;
    await call('tok.anna.x', 'set_schedule', { mode: 'fixed', week: { Mon: 'day-1', Thu: 'day-2', Sat: d3 } });
    const again = rows.find((x) => x.user_id === A && x.path === 'yc').data.sched_hist;
    ok(Object.keys(again).length === 1 && again[hk[0]].at === at0, 'the same schedule sent again adds no entry');
    const ov0 = JSON.stringify((await call('tok.anna.x', 'get_overview', {})).json);
    ok(!ov0.includes('sched_hist'), 'the history is not offered back through the connector');
  }
  {
    const ov = await call('tok.anna.x', 'get_overview', {});
    ok(ov.json.profile.days_per_week === 3, 'overview: days a week follow the schedule');
    const stale = rows.find((x) => x.user_id === A && x.path === 'yc').data;
    stale.profile.days_per_week = 4;
    ok((await call('tok.anna.x', 'get_overview', {})).json.profile.days_per_week === 3, 'overview: an old profile number does not win over the schedule');
    stale.profile.days_per_week = 3;
  }
  r = await call('tok.anna.x', 'set_schedule', { mode: 'rotation', weekdays: ['Fri', 'Mon', 'Mon', 'Wed'], day_ids: ['day-1', 'day-2', d3] });
  ok(!r.err && JSON.stringify(rows.find((x) => x.user_id === A && x.path === 'yc').data.schedule.days) === '["Mon","Wed","Fri"]', 'rotation sorted, deduped');
  ok(rows.find((x) => x.user_id === A && x.path === 'yc').data.profile.days_per_week === 3, 'a rotation on 3 weekdays: 3 days a week');
  r = await call('tok.anna.x', 'set_schedule', { mode: 'rotation', weekdays: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri'], day_ids: ['day-1', 'day-2', d3], sessions_per_week: 4 });
  ok(rows.find((x) => x.user_id === A && x.path === 'yc').data.profile.days_per_week === 4, 'sessions_per_week 4 on 5 weekdays: 4 days a week, not 5');
  r = await call('tok.anna.x', 'set_schedule', { mode: 'rotation', weekdays: ['Fri', 'Mon', 'Mon', 'Wed'], day_ids: ['day-1', 'day-2', d3] });
  ok((await call('tok.anna.x', 'set_schedule', { mode: 'rotation', weekdays: ['Mon'], day_ids: ['nope'] })).err, 'unknown day in schedule');
  {
    // a day twice in the rotation comes round twice as often, and the check counts it so
    const chest = async (ids) => { await call('tok.anna.x', 'set_schedule', { mode: 'rotation', weekdays: ['Mon', 'Wed', 'Fri'], day_ids: ids, sessions_per_week: 3 }); return (await call('tok.anna.x', 'get_plan')).json.check.hard_sets_per_week.chest || 0; };
    const once = await chest(['day-1', 'day-2', d3]);
    const twice = await chest(['day-1', 'day-2', 'day-1', d3]);
    ok(rowA('yc').data.schedule.rotation.join() === 'day-1,day-2,day-1,' + d3 && twice > once, 'repeats in the rotation are kept and weigh in the check: ' + once + ' then ' + twice);
  }
  r = await call('tok.anna.x', 'set_schedule', { mode: 'rotation', weekdays: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], day_ids: ['day-1', 'day-2', d3], sessions_per_week: 4 });
  ok(!r.err && r.json.schedule.sessions_per_week === 4 && /4 times a week, spread over those days/.test(r.json.schedule.note) && rowA('yc').data.schedule.per_week === 4, 'sessions a week is saved and read back: ' + r.text.slice(0, 200));
  r = await call('tok.anna.x', 'set_schedule', { mode: 'rotation', weekdays: ['Mon', 'Wed', 'Fri'], day_ids: ['day-1', 'day-2', d3] });
  ok(!r.err && r.json.schedule.sessions_per_week === undefined && rowA('yc').data.schedule.per_week == null, 'without it every weekday given is used (the old 4 does not fit 3 weekdays)');
  ok((await call('tok.anna.x', 'set_schedule', { mode: 'rotation', weekdays: [], day_ids: ['day-1'] })).err, 'rotation needs weekdays');
  ok((await call('tok.anna.x', 'set_schedule', { mode: 'fixed', week: {} })).err, 'fixed needs a day');
  ok((await call('tok.anna.x', 'set_schedule', { mode: 'weird' })).err, 'bad mode');

  r = await call('tok.anna.x', 'answer_note', { note_id: 'n1', reply: 'Try a narrower grip.' });
  const nn = rows.find((x) => x.user_id === A && x.path === 'yc/notes/n1').data;
  ok(!r.err && nn.reply === 'Try a narrower grip.' && nn.status === 'seen' && nn.text === 'Shoulder pinches on bench', 'note answered');
  ok((await call('tok.anna.x', 'get_overview')).json.notes_waiting === 0, 'no notes waiting');
  ok((await call('tok.anna.x', 'answer_note', { note_id: 'zzz', reply: 'x' })).err, 'unknown note');
  ok((await call('tok.anna.x', 'answer_note', { note_id: 'n1', reply: '  ' })).err, 'empty reply');
  r = await call('tok.anna.x', 'answer_note', { note_id: 'n1', reply: 'x' }); // ben has a note n1 too
  ok(rows.find((x) => x.user_id === B && x.path === 'yc/notes/n1').data.text === 'ben private' && !rows.find((x) => x.user_id === B && x.path === 'yc/notes/n1').data.reply, 'ben note untouched');
  ok(snapshot() === sessionsBefore, 'logged sessions never changed');
}

// ---- food: search, log, read, remove
{
  const T = 'tok.anna.x';
  const dayIn = (tz) => { const p = new Intl.DateTimeFormat('en-GB', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date()); const g = (t) => p.find((x) => x.type === t).value; return g('year') + '-' + g('month') + '-' + g('day'); };
  const day = dayIn('Europe/Amsterdam'); // her saved time zone
  const foodRow = (u, d) => rows.find((x) => x.user_id === u && x.path === 'yc/food/' + d);
  const search = async (q, limit) => (await call(T, 'search_foods', { query: q, limit })).json;

  // search
  let r = await search('kaas');
  ok(r.results.length === 8 && r.results.every((x) => /^(nevo|usda):/.test(x.food) && x.per_100.protein_g != null && x.portions.length && x.unit === undefined) && /grams for one/i.test(r.portions_are), 'search: ids, nutrients per 100, portions, and where the sizes come from said once: ' + r.portions_are);
  ok(!('kcal' in r.results[0].per_100) && /hidden/.test(r.calories), 'calories hidden by default, and the result says so');
  ok((await search('kaas', 3)).results.length === 3, 'search limit');
  // loose and English words find the food people mean (from a test with blind agents that logged 52 meals)
  {
    const top = async (q, n = 1) => (await search(q, n)).results.map((x) => x.name);
    const want = [['wholegrain bread', /^Tarwebrood volkoren/], ['whole wheat bread', /^Tarwebrood volkoren/], ['white bread', /^Tarwebrood wit/], ['brown bread', /^Tarwebrood bruin/], ['cheese', /^Kaas Goudse 48\+/], ['kaas', /^Kaas Goudse 48\+/], ['cherry tomatoes', /^Tomaat kers/], ['orange juice', /^Sap sinaasappel/], ['granola', /^Muesli krokante/], ['passata', /^Tomaat gezeefd/], ['fries', /^Frites bereid/], ['pasta', /^Pasta witte gem gekookt/], ['white rice', /^Rijst witte gekookt/], ['cola', /^Frisdrank m suiker m cafeine/], ['pils', /^Bier pils/], ['beer', /^Bier pils/], ['oatmeal', /^Pap havermout/], ['chicken breast', /^Kipfilet bereid/], ['coffee', /^Koffie bereid/], ['latte', /^Koffie latte macchiato/], ['greek yoghurt', /^Yoghurt Griekse/], ['boiled egg', /^Ei kippen- gekookt/], ['mayo', /^Mayonaise$/], ['pancake', /^Pannenkoek huishoudelijk/], ['volkoren pita', /^Bread, pita, whole-wheat/], ['baked salmon', /^Fish, salmon, Atlantic, farmed, cooked/], ['protein shake', /Protein powder whey based/], ['toast', /^Tarwebrood/], ['brood wit', /^Tarwe.*brood wit/], ['coffee with milk', /^(Koffie|Melk)/], ['koffie met melk', /^(Koffie|Melk)/]];
    for (const [q, re] of want) { const got = await top(q); ok(re.test(got[0] || ''), 'search "' + q + '" finds ' + re + ', got ' + got[0]); }
    ok((await top('brood', 3)).every((n) => /^Tarwebrood/.test(n)), 'bare "brood" leads with bread, not rolls and pastries: ' + (await top('brood', 3)));
    ok((await top('pils', 8)).length === 1 && (await top('latte', 8)).length === 1, 'a loose word does not drag in unrelated foods behind the right one');
    ok((await top('cheese', 8)).length === 8, 'general words (cheese) still fill the list');
    ok((await top('tomatoes', 8)).some((n) => /^Tomaat/.test(n)), 'plural English words find the food (tomatoes, sandwiches)');
    ok(!(await top('chicken', 6)).some((n) => /^Tarwebrood/.test(n)), 'ordinary searches are unchanged');
    // nothing matches every word: the foods that match fewer, and it says so
    const loose = await search('cake slice', 4);
    ok(loose.results.length > 0 && /Nothing matched every word/.test(loose.note) && /"cake"/.test(loose.note) && loose.results.every((x) => /cake|Cake|taart|koek/i.test(x.name + (x.english || ''))), 'a search with a word too many still finds the food: ' + JSON.stringify(loose.note));
    ok((await search('tomato cream soup', 2)).results.length > 0 && (await search('sushi tuna', 2)).results.length > 0 && (await search('tuna sandwich', 2)).results.length > 0, 'soup, sushi and tuna sandwich are found');
    ok((await call(T, 'search_foods', { query: 'zzzqq xxyyzz' })).json.results.length === 0, 'and nonsense still finds nothing');
    // a word too many must not turn the food into something else (users: "white chocolate cookie" was logged as a piece of white chocolate)
    {
      const cookie = await search('white chocolate cookie', 6);
      ok(cookie.results.length > 0 && cookie.results.every((x) => /cookie|koek|biscuit/i.test(x.name + ' ' + (x.english || ''))), 'a white chocolate cookie finds cookies, not white chocolate: ' + cookie.results.map((x) => x.name));
      ok(JSON.stringify(cookie.not_matched) === '["white"]' && /not "white"/.test(cookie.note) && /another food|its own item/.test(cookie.note), 'and says which word it left out and what to do with it: ' + cookie.note);
      ok(!cookie.results.some((x) => /^Chocolade/.test(x.name)), 'plain chocolate is not among them');
      const sandwich = await call(T, 'search_foods', { query: 'boterham met pindakaas' });
      ok(sandwich.json.results.every((x) => !/^Worst/.test(x.name)) && (!sandwich.json.results.length ? /part by part/.test(sandwich.json.note) : true), 'a sandwich with a topping is not sandwich sausage: ' + JSON.stringify(sandwich.json.results.map((x) => x.name)));
      const latte = await search('oat milk latte', 4);
      ok(latte.results.length > 0 && latte.results.every((x) => /latte|koffie|coffee/i.test(x.name + ' ' + (x.english || ''))) && latte.not_matched.includes('oat'), 'an oat milk latte finds the latte, not porridge or goat milk: ' + latte.results.map((x) => x.name));
      const yog = await search('greek yoghurt honey', 3);
      ok(/Yoghurt Griekse/.test(yog.results[0].name) && yog.not_matched.join() === 'honey', 'yoghurt with honey finds the yoghurt and leaves the honey to its own search: ' + yog.results[0].name);
      const cooked = await search('rice cooked', 3);
      ok(/^Rijst witte gekookt/.test(cooked.results[0].name), 'cooked finds boiled and gekookt: ' + cooked.results.map((x) => x.name));
      const almond = await search('almond milk', 4);
      ok(almond.results.length > 0 && almond.results.every((x) => /almond milk|^Drink amandel-/i.test(x.name)), 'almond milk finds almond milk and the almond drinks, not a chocolate with almonds: ' + almond.results.map((x) => x.name));
      const plant = await call(T, 'search_foods', { query: 'oat milk' });
      ok(plant.json.results.length > 0 && plant.json.results.every((x) => /^Drink haver-/.test(x.name)) && /z suiker$/.test(plant.json.results[0].name), 'oat milk finds the oat drinks, unsweetened first, not porridge or cow milk: ' + plant.json.results.map((x) => x.name));
      ok((await call(T, 'search_foods', { query: 'oat milk latte' })).json.results.every((x) => /latte|coffee|koffie/i.test(x.name + ' ' + (x.english || ''))), 'but a latte with oat milk still finds the latte');
      const kept = await search('banana bread slice', 3);
      ok(/^Bananenbrood/.test(kept.results[0].name) && !kept.not_matched, 'a portion word (slice) is not a missing word');
      const fromDutch = await search('koek met witte chocolade', 3);
      ok(fromDutch.results.every((x) => /koek|biscuit|cake|kruidnoot/i.test(x.name + ' ' + (x.english || ''))) && fromDutch.not_matched.includes('witte'), 'Dutch: the word before "met" is the food: ' + fromDutch.results.map((x) => x.name));
    }
    // raw or cooked is said, and drinks count in millilitres
    const rice = (await search('rijst witte', 8)).results;
    ok(rice.find((x) => /gekookt/.test(x.name)).state === 'cooked' && rice.find((x) => /rauw/.test(x.name)).state === 'raw', 'rice says raw or cooked');
    ok((await search('koffie bereid', 1)).results[0].state === undefined, 'drinks have no raw/cooked');
    const bread = (await search('tarwebrood wit melk', 1)).results[0], milk = (await search('melk volle', 1)).results[0], porridge = (await search('pap havermout', 1)).results[0];
    ok(bread.unit === undefined && porridge.unit === undefined && milk.unit === 'ml', 'only drinks are ml: milk is, bread made with milk and porridge are not: ' + [bread.unit, porridge.unit, milk.unit]);
    ok((await search('protein powder', 1)).results[0].unit === undefined, 'a protein powder is counted in grams, not ml');
    const cola = (await search('cola', 1)).results[0];
    ok(cola.unit === 'ml', 'a soft drink is counted in ml');
    r = await call(T, 'log_meals', { date: '2026-10-26', meals: [{ name: 'cola', items: [{ food: cola.food, grams: 330 }] }] });
    ok(!r.err && /330 ml/.test(JSON.stringify(r.json)), 'and logged as ml: ' + r.text.slice(0, 200));
    // household amounts the RIVM table lacks come first
    const label = async (q) => (await search(q, 1)).results[0].portions[0].label;
    ok((await label('cornflakes')) === 'kom (bowl)' && (await label('pasta')) === 'bord (plate)' && (await label('white rice')) === 'bord (plate)', 'a bowl of cereal, a plate of pasta and rice');
    const pasta = (await search('pasta', 1)).results[0].portions[0];
    ok(pasta.grams === 250, 'a plate of pasta is 250 g');
    const fries = (await search('friet', 1)).results[0].portions.map((x) => x.label + ' ' + x.grams);
    ok(fries.includes('klein (small) 110') && fries.includes('middel (medium) 175') && fries.includes('groot (large) 270'), 'snack bar fries come in small, medium and large: ' + fries);
    ok((await search('spaghetti bolognese', 1)).results[0].portions[0].label === 'bord (plate)', 'a plate of bolognese');
    const beer = (await search('beer', 1)).results[0].portions.map((x) => x.label);
    ok(beer.includes('glas (glass)') && beer.includes('flesje (bottle)'), 'a glass and a bottle of beer: ' + beer);
    // sizes people say: a bag of crisps, a large cookie (a user logged half a bag as 75 g, and a large bakery cookie as a small one)
    {
      const chips = (await search('chips', 1)).results[0];
      const labels = chips.portions.map((x) => x.label + ' ' + x.grams);
      ok(labels.includes('zak (bag) 175') && labels.includes('grote zak (large bag) 250') && labels.includes('klein zakje (small bag) 40'), 'crisps come in a small bag, a bag and a large bag: ' + labels);
      const many = (await call(T, 'search_foods', { queries: [{ query: 'chips paprika' }, { query: 'banaan' }] })).json.searches[0].results[0].portions.map((x) => x.label);
      ok(many.includes('zak (bag)') && many.includes('grote zak (large bag)') && many.length >= 6, 'with several searches at once the bag sizes still show: ' + many);
      ok(/size_varies/.test(JSON.stringify(Object.keys(chips))) && /40 g/.test(chips.size_varies) && /one short question|estimate/.test(chips.size_varies), 'and the result says the size varies, in words: ' + chips.size_varies);
      const half = await call(T, 'log_meals', { date: '2026-10-26', meals: [{ name: 'half a bag of chips', items: [{ food: chips.food, portion: { label: 'zak (bag)', count: 0.5 } }] }] });
      ok(!half.err && /87\.5 g/.test(JSON.stringify(half.json)), 'half a bag is 0.5 of the bag, 87.5 g, with no arithmetic by the AI: ' + half.text.slice(0, 260));
      const cookie = (await search('chocolate chip cookie', 1)).results[0];
      ok(cookie.portions.some((x) => /large bakery cookie/.test(x.label) && x.grams === 75) && cookie.size_varies, 'a large bakery cookie is a size it can pick: ' + cookie.portions.map((x) => x.label + ' ' + x.grams));
      const plain = (await search('kaas', 1)).results[0];
      ok(!plain.size_varies, 'a food whose size does not vary does not say so');
      const fries = (await search('french fries', 1)).results[0];
      ok(!fries.size_varies && fries.portions.some((x) => /large/.test(x.label)), 'fries keep their own sizes and are not mistaken for crisps');
      ok((await search('white chocolate', 1)).results[0].portions.some((x) => /reep \(bar\)/.test(x.label)), 'a chocolate bar has a bar, a large bar and a tablet');
    }
    r = await call(T, 'log_meals', { date: '2026-10-26', meals: [{ name: 'bowl of cornflakes', items: [{ food: (await search('cornflakes', 1)).results[0].food, portion: { label: 'kom (bowl)' } }] }] });
    ok(!r.err && /40 g/.test(JSON.stringify(r.json)), 'a bowl of cornflakes can be logged by its label: ' + r.text.slice(0, 200));
  }
  r = await search('bruin brood');
  ok(r.results.some((x) => x.name === 'Tarwebrood bruin'), 'a Dutch compound word is found by its last part: ' + r.results.map((x) => x.name));
  r = await search('Ei gekookt');
  ok(r.results.length > 0 && /ei/i.test(r.results[0].name), 'search is case and accent tolerant: ' + r.results.map((x) => x.name));
  r = (await call(T, 'search_foods', { query: 'brood', type: 'bread' })).json;
  ok(r.results.length > 0 && r.results.every((x) => x.type === 'Bread') && r.results.some((x) => /brood/i.test(x.name) && !/^Broodje/.test(x.name)), 'a group keeps the search inside it, case-insensitively: ' + r.results.map((x) => x.name));
  r = (await call(T, 'search_foods', { query: 'kaas', type: 'Cheese', limit: 15 })).json;
  ok(r.results.length === 15 && r.results.every((x) => x.type === 'Cheese') && !r.results.some((x) => /^Pindakaas/.test(x.name)), 'kaas inside Cheese leaves out peanut butter');
  r = (await call(T, 'search_foods', { query: 'kaas', type: 'Cars' })).json;
  ok(r.results.length === 0 && /in that group/.test(r.note), 'an unknown group finds nothing and says so');
  r = await search('zzzzqqqq');
  ok(r.results.length === 0 && /Nothing matched/.test(r.note), 'nothing found says so');
  ok((await call(T, 'search_foods', { query: '  ' })).err, 'empty query rejected');

  // a word one letter off is read as the closest word, and the reply says so; only when nothing matched as typed
  r = await search('chiken breast', 4);
  ok(r.results.length > 0 && /^Kipfilet/.test(r.results[0].name) && /"chiken"/.test(r.note) && /"chicken breast"/.test(r.note) && /closest spelling/.test(r.note), 'chiken breast: the chicken fillet, and the note says which words were read: ' + r.note);
  ok(!(await search('kipfilet', 4)).note, 'a word that is found has no spelling note');
  // dish words and other languages' words for common foods
  ok(/^Spaghetti bolognese/.test((await search('spaghetti bolognese', 6)).results[0].name) && (await search('spaghetti bolognese', 6)).results.some((x) => /^Saus bolognese/.test(x.name)), 'spaghetti bolognese: the dish and its parts');
  ok((await search('Erdnussbutter', 3)).results[0].name === 'Pindakaas' && /^Frites bereid gem/.test((await search('Pommes', 3)).results[0].name), 'Erdnussbutter is peanut butter, Pommes are fries');
  // amounts in other languages are set aside before the search
  ok(/^Chips/.test((await search('een halve zak chips', 3)).results[0].name) && /^Tarwestokbrood/.test((await search('une demi baguette', 3)).results[0].name), 'een halve zak chips and une demi baguette are searched as chips and baguette');

  // the person's language (root.settings.lang, saved by the app): the names in it are searched and shown next to the Dutch one
  {
    const root = rows.find((x) => x.user_id === A && x.path === 'yc').data;
    const before = JSON.stringify(await search('beurre', 8));
    root.settings.lang = 'fr';
    let f = await search('beurre', 8);
    ok(['Boter gezouten', 'Boter ongezouten'].includes(f.results[0].name) && /^Beurre/.test(f.results[0].french) && f.results.findIndex((x) => x.name === 'Boter chocolade-') > 1, 'French: "beurre" is butter, shown in French next to the Dutch name: ' + f.results.slice(0, 4).map((x) => x.french + ' / ' + x.name));
    ok(JSON.stringify(f).length < 1.2 * Math.max(before.length, 4000), 'the French names add little to the reply: ' + JSON.stringify(f).length + ' characters');
    f = await search('pâtes', 4);
    ok(f.results.every((x) => /^Pâtes /.test(x.french)), 'French "pâtes": pasta, not pâté: ' + f.results.map((x) => x.french));
    ok((await search('pâté', 2)).results.every((x) => /^Pâté /.test(x.french)), 'French "pâté": pâté');
    f = await search('kipfilet', 3);
    ok(f.results.length && f.results.every((x) => /poulet/i.test(x.french || '')), 'the Dutch word still works and shows the French name');
    f = await search('deux tranches de pain', 3);
    ok(f.results.length && /^Pain/.test(f.results[0].french), 'French amounts are set aside: ' + f.results.map((x) => x.french));
    // a name in the person's language is enough for log_meals when it is exactly one food's name
    seed('u-eve', 'yc', { app: 'yes-coach', settings: { tz: 'Europe/Paris', lang: 'fr' } });
    const lg = await call('tok.eve.x', 'log_meals', { date: daysAgo(3), meals: [{ items: [{ name: 'Beurre salé', grams: 10 }] }] });
    ok(!lg.err && lg.json.matched[0].food === 'nevo:879', 'log_meals takes the exact French name: ' + lg.text.slice(0, 200));
    // US foods: their names are composed from the translated parts in the same file (useg)
    root.settings.lang = 'it';
    const it = JSON.parse(readFileSync(new URL('../../foods-names-it.json', import.meta.url), 'utf8'));
    SITE['foods-names-it.json'] = JSON.stringify({ ...it, useg: { chicken: 'Pollo', 'broilers or fryers': 'polli da carne', breast: 'petto', 'meat only': 'solo carne', cooked: 'cotto', roasted: 'arrosto' } });
    const fresh = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' }); // its own copy of the files, read again
    f = JSON.parse((await (await fresh(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer ' + T }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'search_foods', arguments: { query: 'petto di pollo arrosto', limit: 8 } } }) }))).json()).result.content[0].text);
    ok(f.results.some((x) => x.food === 'usda:171477' && x.italian === 'Pollo, polli da carne, petto, solo carne, cotto, arrosto' && x.name === 'Chicken, broilers or fryers, breast, meat only, cooked, roasted'), 'Italian: a US food is found by its composed Italian name and shows it: ' + f.results.map((x) => x.food + ' ' + (x.italian || x.name)).join(' | '));
    delete SITE['foods-names-it.json'];
    // without a saved language: a word that is in no table is looked up in the other languages' names
    delete root.settings.lang;
    f = await search('Kräuterbutter', 3);
    ok(f.results.length && f.results.every((x) => x.german && /Kräuterbutter/.test(x.german)) && /german name/.test(f.note), 'no language saved: a German word is found by its German name, and the note says so: ' + JSON.stringify(f).slice(0, 200));
    ok(!(await search('kaas', 3)).results.some((x) => x.german || x.french), 'and an ordinary search shows no other language');
  }
  const pick = async (q) => (await search(q, 1)).results[0];
  const bread = await pick('tarwebrood bruin'), egg = await pick('ei gekookt'), cheese = await pick('kaas goudse 48+'), mustard = await pick('mosterd');
  ok([bread, egg, cheese, mustard].every(Boolean) && /snee|stuk/i.test(bread.portions[0].label), 'the everyday portion of bread comes first: ' + JSON.stringify(bread.portions[0]));

  // log one meal with several foods
  const meal = { name: '2 slices bread with egg, cheese and mustard', items: [{ food: bread.food, portion: { label: bread.portions[0].label, count: 2 } }, { food: egg.food, grams: 50, estimated: false }, { food: cheese.food, grams: 20 }, { food: mustard.food, grams: 5 }] };
  r = await call(T, 'log_meals', { meals: [meal] });
  ok(!r.err, r.text);
  const doc = foodRow(A, day).data, [[id1, e1]] = Object.entries(doc.entries);
  ok(doc.date === day && e1.name === meal.name && e1.items.length === 4 && e1.via === 'connector' && !('src' in e1), 'one entry, with its items inside');
  const bg = bread.portions[0].grams * 2;
  ok(e1.items[0].g === bg && e1.items[0].est === true && e1.items[1].g === 50 && !('est' in e1.items[1]), 'portion times count; estimated unless the weight was said');
  const expectP = Math.round((bread.per_100.protein_g * bg / 100 + egg.per_100.protein_g * 0.5 + cheese.per_100.protein_g * 0.2 + mustard.per_100.protein_g * 0.05) * 10) / 10;
  ok(Math.abs(e1.p - expectP) <= 0.3 && e1.p > 0, 'the entry protein is the sum from the tables: ' + e1.p + ' vs ' + expectP);
  ok(Math.abs(e1.items.reduce((t, i) => t + i.p, 0) - e1.p) <= 0.3, 'entry protein adds up from its items');
  ok(Math.abs(e1.kcal - e1.items.reduce((t, i) => t + i.kcal, 0)) <= 2, 'entry kcal adds up from its items');
  ok(r.json.saved.length === 1 && r.json.saved[0].id === id1 && r.json.saved[0].items.length === 4 && !('kcal' in r.json.saved[0]), 'the reply lists what was saved, without calories');
  ok(r.json.day.totals.protein_g === e1.p && r.json.day.entries_today === 1 && r.json.day.entries === undefined, 'the reply has the day totals, not the whole day again');

  // a second call adds to the same day without touching the first entry
  r = await call(T, 'log_meals', { meals: [{ items: [{ food: (await pick('appel')).food, portion: { label: (await pick('appel')).portions[0].label } }] }] });
  const doc2 = foodRow(A, day).data;
  ok(!r.err && Object.keys(doc2.entries).length === 2 && JSON.stringify(doc2.entries[id1]) === JSON.stringify(e1), 'a second meal is added, the first stays as it was');
  const e2 = Object.values(doc2.entries).find((e) => e !== doc2.entries[id1]);
  ok(e2.src && e2.ref && e2.g > 0 && e2.u === 'g' && e2.at >= e1.at && !('items' in e2), 'one food becomes a normal entry the app can reopen');

  // several meals and another day in one call
  r = await call(T, 'log_meals', { date: '2026-11-01', meals: [{ name: 'Breakfast', items: [{ food: bread.food, grams: 70 }, { food: cheese.food, grams: 20 }] }, { name: 'Lunch', items: [{ food: egg.food, grams: 100 }, { food: bread.food, grams: 70 }] }] });
  const d3 = foodRow(A, '2026-11-01').data, ents = Object.values(d3.entries).sort((a, b) => a.at - b.at);
  ok(!r.err && ents.length === 2 && ents[0].name === 'Breakfast' && ents[1].name === 'Lunch' && ents[0].at < ents[1].at && !foodRow(A, day).data.entries.zzz, 'a whole day in one call, in order, on the date given');

  // refused input
  const bad = async (args, re, m) => { const x = await call(T, 'log_meals', args); ok(x.err && re.test(x.text), m + ': ' + x.text); };
  const before = JSON.stringify(rows.filter((x) => x.path.startsWith('yc/food/')));
  await bad({ meals: [{ items: [{ food: 'nevo:99999999', grams: 10 }] }] }, /Unknown food/, 'unknown food');
  await bad({ meals: [{ items: [{ food: bread.food }] }] }, /grams or a portion/, 'no amount');
  await bad({ meals: [{ items: [{ food: bread.food, portion: { label: 'bucket' } }] }] }, /not a portion of .*Its portions/, 'unknown portion lists the real ones');
  await bad({ meals: [{ items: [{ food: bread.food, grams: 0 }] }] }, /Give grams/, 'zero grams');
  await bad({ meals: [{ items: [{ food: bread.food, grams: 9000 }] }] }, /at most 5000/, 'absurd amount');
  await bad({ meals: [{ items: [] }] }, /at least one food/, 'empty meal');
  await bad({ meals: [] }, /at least one meal/, 'no meals');
  await bad({ date: '1 Nov', meals: [{ items: [{ food: bread.food, grams: 10 }] }] }, /date must be a real day/, 'bad date');
  await bad({ date: '2026-02-30', meals: [{ items: [{ food: bread.food, grams: 10 }] }] }, /date must be a real day/, 'a day that does not exist');
  await bad({ meals: [{ items: [{ food: bread.food, grams: 0.01 }] }] }, /at least 0.1/, 'an amount that rounds to nothing');
  await bad({ meals: Array.from({ length: 9 }, () => ({ items: [{ food: bread.food, grams: 10 }] })) }, /At most 8 meals.*Nothing was saved/, 'too many meals is refused, not cut short');
  await bad({ meals: [{ items: Array.from({ length: 13 }, () => ({ food: bread.food, grams: 10 })) }] }, /At most 12 foods.*Nothing was saved/, 'too many foods in a meal is refused, not cut short');
  ok(JSON.stringify(rows.filter((x) => x.path.startsWith('yc/food/'))) === before, 'a refused meal writes nothing');
  ok(!rows.some((x) => x.user_id === B && x.path.startsWith('yc/food/')), 'nothing written to ben');

  // read
  let g = (await call(T, 'get_food_day')).json;
  ok(g.date === day && g.entries.length === 2 && g.entries[0].id === id1 && g.entries[0].items.length === 4 && g.entries[0].items[0].amount.startsWith('~'), 'get_food_day lists entries in order with items and ~ for estimates');
  ok(!('kcal' in g.totals) && /hidden/.test(g.note) && g.totals.protein_g > 0, 'day totals without calories');
  { const rr = rows.find((x) => x.user_id === A && x.path === 'yc').data; rr.settings = { ...(rr.settings || {}), show_calories: true }; }
  rows.find((x) => x.user_id === A && x.path === 'yc').data.nutrition = { kcal: 2650, protein: 180 };
  g = (await call(T, 'get_food_day')).json;
  ok(g.totals.kcal > 0 && g.entries[0].kcal > 0 && g.targets.kcal === 2650 && g.targets.protein_g === 180 && !g.note, 'calories and targets appear once the person shows them');
  ok((await search('kaas', 1)).results[0].per_100.kcal > 0, 'search shows calories too then');
  ok((await call(T, 'get_food_day', { date: '2026-01-01' })).json.entries.length === 0, 'an empty day is an empty list');
  ok((await call('tok.ben.x', 'get_food_day', { date: day })).json.entries.length === 0, 'ben does not see her food');
  ok((await call(T, 'get_food_day', { date: 'x' })).err, 'bad date');

  // remove
  const sessionsBefore = snapshot();
  for (const odd of ['__proto__', 'constructor', 'hasOwnProperty', 'toString', '']) {
    const before = JSON.stringify(foodRow(A, day).data);
    ok((await call(T, 'remove_food_entry', { date: day, entry_id: odd })).err && JSON.stringify(foodRow(A, day).data) === before, 'an id that is not an entry ("' + odd + '") is refused and changes nothing');
  }
  ok((await call(T, 'remove_food_entry', { date: '2026-13-01', entry_id: id1 })).err, 'remove needs a real day');
  r = await call(T, 'remove_food_entry', { date: day, entry_id: id1 });
  ok(!r.err && r.json.removed.id === id1 && r.json.day.entries.length === 1 && !foodRow(A, day).data.entries[id1], 'an entry is removed and the rest stays');
  ok((await call(T, 'remove_food_entry', { date: day, entry_id: id1 })).err, 'removing it twice fails');
  ok((await call(T, 'remove_food_entry', { date: '2026-01-01', entry_id: 'x' })).err, 'nothing to remove on an empty day');
  ok((await call('tok.ben.x', 'remove_food_entry', { date: day, entry_id: Object.entries(foodRow(A, day).data.entries).find(([, e]) => e)[0] })).err, 'ben can not remove her entry');
  ok(Object.values(foodRow(A, day).data.entries).filter(Boolean).length === 1 && snapshot() === sessionsBefore, 'her other entry and her logged sessions are untouched');

  // the food tables not loading is a tool error that recovers
  let down = true;
  const h3 = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' }, async (u, i) => (down && String(u).includes('/site/') ? new Response('', { status: 503 }) : fetch(u, i)));
  const ask = async () => (await (await h3(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer ' + T }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'search_foods', arguments: { query: 'kaas' } } }) }))).json()).result;
  const out = await ask();
  ok(out.isError && /could not be loaded/.test(out.content[0].text), 'tables down -> tool error');
  down = false;
  ok(!(await ask()).isError, 'and it works again once they load, without a restart');
}

// ---- food: things that went wrong in review, each one checked
{
  const T = 'tok.anna.x';
  const foodRow = (d) => rows.find((x) => x.user_id === A && x.path === 'yc/food/' + d);
  const one = async (q) => (await call(T, 'search_foods', { query: q, limit: 1 })).json.results[0].food;
  const bread = await one('tarwebrood bruin'), egg = await one('ei gekookt');
  const meal = (name, food) => ({ name, items: [{ food, grams: 50 }, { food: bread, grams: 35 }] });

  // two calls at the same moment on an empty day: both meals stay
  let rs = await Promise.all([call(T, 'log_meals', { date: '2026-10-20', meals: [meal('Breakfast', egg)] }), call(T, 'log_meals', { date: '2026-10-20', meals: [meal('Lunch', egg)] })]);
  ok(rs.every((x) => !x.err), rs.map((x) => x.text).join(' | '));
  ok(Object.values(foodRow('2026-10-20').data.entries).map((e) => e.name).sort().join() === 'Breakfast,Lunch', 'parallel meals on a new day are both kept: ' + Object.values(foodRow('2026-10-20').data.entries).map((e) => e.name));
  ok(foodRow('2026-10-20').data.date === '2026-10-20', 'the new day has its date');

  // removing while another meal is logged: the removal and the new meal both land
  const keepId = Object.entries(foodRow('2026-10-20').data.entries).find(([, e]) => e.name === 'Breakfast')[0];
  rs = await Promise.all([call(T, 'remove_food_entry', { date: '2026-10-20', entry_id: keepId }), call(T, 'log_meals', { date: '2026-10-20', meals: [meal('Dinner', egg)] })]);
  const names = Object.values(foodRow('2026-10-20').data.entries).filter(Boolean).map((e) => e.name).sort().join();
  ok(rs.every((x) => !x.err) && names === 'Dinner,Lunch', 'a removal and a new meal at the same moment both land: ' + names);
  ok(foodRow('2026-10-20').data.entries[keepId] === null, 'a removed entry is emptied in place, in one step');
  ok((await call(T, 'get_food_day', { date: '2026-10-20' })).json.entries.length === 2, 'and the day no longer lists it');
  ok((await call(T, 'remove_food_entry', { date: '2026-10-20', entry_id: keepId })).err, 'an emptied entry can not be removed twice');

  // the app adds an entry right after a removal has read the day: the app's entry must survive the removal
  await call(T, 'log_meals', { date: '2026-10-21', meals: [meal('Gone soon', egg)] });
  const goneId = Object.keys(foodRow('2026-10-21').data.entries)[0];
  let inject = true;
  const h4 = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' }, async (u, i) => {
    const res = await fetch(u, i);
    if (inject && (!i || !i.method || i.method === 'GET') && decodeURIComponent(String(u)).includes('yc/food/2026-10-21')) { inject = false; foodRow('2026-10-21').data.entries.app1 = { name: 'Added in the app', p: 1, at: 9 }; }
    return res;
  });
  const rm = await (await h4(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer ' + T }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'remove_food_entry', arguments: { date: '2026-10-21', entry_id: goneId } } }) }))).json();
  const left = foodRow('2026-10-21').data.entries;
  ok(!rm.result.isError && !inject && left.app1 && left.app1.name === 'Added in the app' && left[goneId] === null, 'an entry the app adds while a removal runs is kept: ' + JSON.stringify(left).slice(0, 120));

  // today is the person's own day
  const rootRow = rows.find((x) => x.user_id === A && x.path === 'yc').data;
  const utc = new Date().toISOString().slice(0, 10);
  const far = new Date().getUTCHours() >= 10 ? 'Pacific/Kiritimati' : 'Etc/GMT+12'; // UTC+14 or UTC-12: a different date from UTC right now
  const local = new Intl.DateTimeFormat('en-GB', { timeZone: far, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date());
  const localDay = ['year', 'month', 'day'].map((t) => local.find((x) => x.type === t).value).join('-');
  rootRow.settings = { ...(rootRow.settings || {}), tz: far };
  let r = await call(T, 'log_meals', { meals: [meal('Late snack', egg)] });
  ok(!r.err && localDay !== utc && r.json.day.date === localDay && foodRow(localDay) && Object.values(foodRow(localDay).data.entries).some((e) => e && e.name === 'Late snack'), 'without a date the meal lands on the person\'s own today (' + localDay + '), not UTC\'s (' + utc + ')');
  ok((await call(T, 'get_food_day')).json.date === localDay, 'reading the day uses the same today');
  // no saved time zone (a person who connected before opening the app, or a broken value): no guess at their day, the date is asked for
  const before = JSON.stringify(rows.filter((x) => x.path.startsWith('yc/food/')));
  for (const bad of [undefined, 'Not/AZone', '']) {
    if (bad === undefined) delete rootRow.settings.tz; else rootRow.settings.tz = bad;
    r = await call(T, 'get_food_day'); const r2 = await call(T, 'log_meals', { meals: [meal('No day', egg)] });
    ok(r.err && r2.err && /time zone is not saved/.test(r.text) && /YYYY-MM-DD/.test(r2.text), 'time zone "' + bad + '": the date is asked for, not guessed: ' + r.text.slice(0, 60));
  }
  ok(JSON.stringify(rows.filter((x) => x.path.startsWith('yc/food/'))) === before, 'and nothing was written to a guessed day');
  ok(!(await call(T, 'get_food_day', { date: '2026-10-20' })).err && !(await call(T, 'log_meals', { date: '2026-10-22', meals: [meal('With a date', egg)] })).err, 'with the date given it works without a saved time zone');
  rootRow.settings.tz = 'Europe/Amsterdam';

  // several searches in one call
  r = await call(T, 'search_foods', { queries: [{ query: 'tarwebrood bruin' }, { query: 'goudse', type: 'Cheese' }, { query: 'ei gekookt' }, { query: 'zzzqqq' }] });
  const ss = r.json && r.json.searches;
  ok(!r.err && ss.length === 4 && ss[0].results.length <= 6 && ss[0].results.length > 0 && ss[1].results.every((x) => x.type === 'Cheese') && /Goudse/.test(ss[1].results[0].name), 'four foods in one search call, groups per search: ' + r.text.slice(0, 200));
  ok(ss[3].results.length === 0 && /Nothing matched/.test(ss[3].note) && ss[0].query === 'tarwebrood bruin', 'each search says what it was and whether it found anything');
  ok((await call(T, 'search_foods', { queries: Array.from({ length: 9 }, () => ({ query: 'kaas' })) })).err, 'at most 8 searches at once');
  ok((await call(T, 'search_foods', { queries: [{ query: 'kaas' }, { query: ' ' }] })).err, 'an empty search in the list is refused');
  ok((await call(T, 'search_foods', {})).err, 'no query at all is refused');

  // whatever is stored, reading a day does not break
  seed(A, 'yc/food/2026-09-01', { date: '2026-09-01', entries: { a: null, b: 'x', c: { name: 42, p: 5 }, d: { name: 'Odd meal', p: '5', kcal: 'lots', items: [null, 'x', { name: 'Ok', g: 10, p: 1 }] }, e: { name: 'Fine', p: 2, at: 2 } } });
  r = await call(T, 'get_food_day', { date: '2026-09-01' });
  ok(!r.err && r.json.entries.map((e) => e.name).sort().join() === 'Fine,Odd meal' && r.json.totals.protein_g === 2 && r.json.entries.find((e) => e.name === 'Odd meal').items.length === 1, 'malformed entries are skipped and text is never added up as a number: ' + r.text.slice(0, 160));
}

// ---- the person's own foods, portion sizes and saved meals
{
  const T = 'tok.anna.x', TB = 'tok.ben.x';
  rowA('yc').data.settings = { ...(rowA('yc').data.settings || {}), show_calories: false }; // earlier checks switched calories on
  const mineRows = (u = A) => rows.filter((x) => x.user_id === u && x.path.startsWith('yc/myfoods/') && x.data && !x.data.gone);
  const first = async (q, tok = T) => (await call(tok, 'search_foods', { query: q, limit: 1 })).json.results[0];
  const pb = await first('pindakaas'), bread = await first('tarwebrood bruin'), egg = await first('ei gekookt');
  ok(pb && !pb.yours, 'peanut butter has not been logged yet, so it is not "yours": ' + JSON.stringify(pb && pb.name));

  // a food is remembered when it is logged, with the word the person used
  let r = await call(T, 'log_meals', { meals: [{ items: [{ food: pb.food, grams: 15, said: 'Pindakaas ' }] }] });
  ok(!r.err, r.text);
  let doc = mineRows().find((x) => x.data.food === pb.food);
  ok(doc && doc.data.n === 1 && doc.data.aka.pindakaas === 1 && doc.data.name === pb.name && doc.data.last > 0, 'logging remembers the food, how often and the word: ' + JSON.stringify(doc && doc.data));
  r = await call(T, 'log_meals', { meals: [{ items: [{ food: pb.food, grams: 20, said: 'PB' }] }] });
  doc = mineRows().find((x) => x.data.food === pb.food);
  ok(doc.data.n === 2 && doc.data.aka.pb === 1 && doc.data.aka.pindakaas === 1, 'again: counted twice, both words kept: ' + JSON.stringify(doc.data));
  let s1 = (await call(T, 'search_foods', { query: 'pb' })).json.results;
  ok(s1[0].food === pb.food && s1[0].yours === true && s1[0].times_logged === 2 && s1[0].said.includes('pb'), 'a search for her word puts her food first: ' + JSON.stringify(s1[0]));
  s1 = (await call(T, 'search_foods', { query: 'pindakaas', limit: 10 })).json.results;
  ok(s1.filter((x) => x.food === pb.food).length === 1 && s1[0].yours, 'her food is listed once, at the top, not again from the tables');
  ok((await call(TB, 'search_foods', { query: 'pb' })).json.results.every((x) => !x.yours), 'another person does not get her foods');
  // her multigrain bread, logged as "bread", comes first for "brood bruin": the end of a Dutch compound counts for her foods too
  const mg = await first('meergranenbrood bruin');
  r = await call(T, 'log_meals', { meals: [{ items: [{ food: mg.food, portion: { label: 'snee', count: 2 }, said: 'bread' }] }] });
  ok(!r.err, r.text);
  s1 = (await call(T, 'search_foods', { query: 'brood bruin', limit: 3 })).json.results;
  ok(s1.slice(0, 2).some((x) => x.food === mg.food && x.yours) && s1[0].yours, 'her Meergranenbrood is among her foods at the top for "brood bruin" (her Tarwebrood, logged more often, leads): ' + s1.map((x) => x.name));
  ok(!(await call(T, 'search_foods', { query: 'oo', limit: 3 })).json.results.some((x) => x.yours && x.food === mg.food), 'a two-letter end does not match her bread');
  await call(T, 'remove_saved', { food: mg.food }).catch(() => null);
  s1 = (await call(T, 'search_foods', { query: 'pb', type: 'Cheese' })).json.results;
  ok(s1.every((x) => !x.yours), 'a group filter keeps her foods in their own group');

  // her own portion sizes
  r = await call(T, 'save_my_food', { food: pb.food, said: ['peanut butter'], portions: [{ label: 'Spoon', grams: 12 }] });
  ok(!r.err && r.json.saved.portions.Spoon === 12 && r.json.saved.said.includes('peanut butter') && r.json.saved.said.includes('pb'), 'portion sizes and words are saved, the old words stay: ' + r.text);
  s1 = (await call(T, 'search_foods', { query: 'peanut butter' })).json.results[0];
  ok(s1.food === pb.food && s1.portions[0].label === 'Spoon' && s1.portions[0].grams === 12 && s1.portions[0].yours === true && /own portion sizes first/.test(s1.portions_are), 'her portion sizes come first in the result');
  r = await call(T, 'log_meals', { meals: [{ items: [{ food: pb.food, portion: { label: 'spoon', count: 2 } }] }] });
  const lastE = Object.values(r.json ? rowA('yc/food/' + r.json.day.date).data.entries : {}).filter(Boolean).sort((a, b) => b.at - a.at)[0];
  ok(!r.err && lastE.g === 24 && lastE.est === true, 'her portion times the count gives the grams, case-insensitively: ' + r.text.slice(0, 120));
  r = await call(T, 'log_meals', { meals: [{ items: [{ food: pb.food, portion: { label: 'bucket' } }] }] });
  ok(r.err && /Spoon \(12 g\)/.test(r.text), 'an unknown portion lists her own first: ' + r.text);
  r = await call(T, 'save_my_food', { food: pb.food, portions: [{ label: 'spoon', grams: 10 }] });
  ok(!r.err && Object.keys(rowA('yc/myfoods/' + doc.path.split('/').pop()).data.portions).length === 2, 'a portion with the same name in another case is a new key, not a crash');
  ok((await call(T, 'save_my_food', { food: 'nevo:99999999' })).err, 'unknown food refused');
  ok((await call(T, 'save_my_food', { food: pb.food, portions: [{ label: 'x', grams: 0 }] })).err, 'a portion without grams refused');
  ok((await call(T, 'save_my_food', { food: pb.food, portions: [{ label: 'x', grams: 99999 }] })).err, 'an absurd portion refused');
  for (let i = 0; i < 6; i += 1) await call(T, 'save_my_food', { food: pb.food, portions: [{ label: 'p' + i, grams: 5 + i }] });
  ok((await call(T, 'save_my_food', { food: pb.food, portions: [{ label: 'one too many', grams: 5 }] })).err, 'at most 8 portion sizes per food');
  ok(!(await call(T, 'save_my_food', { food: pb.food, portions: [{ label: 'p0', grams: 7 }] })).err, 'but an existing one can be changed');

  // words: at most 12 per food
  for (let i = 0; i < 14; i += 1) await call(T, 'log_meals', { meals: [{ items: [{ food: egg.food, grams: 50, said: 'ei' + i }] }] });
  const eggDoc = mineRows().find((x) => x.data.food === egg.food);
  ok(Object.keys(eggDoc.data.aka).length === 12 && eggDoc.data.n >= 14, 'a food keeps at most 12 words but still counts every use: ' + Object.keys(eggDoc.data.aka).length);

  // her own foods: numbers per 100 g or 100 ml that she typed in, not from the tables
  r = await call(T, 'save_custom_food', { name: "Mama's lasagne", kcal_per_100: 165, protein_per_100: 9.5, carbs_per_100: 14, fat_per_100: 8, portions: [{ label: 'plate', grams: 350 }], said: ['lasagna'] });
  ok(!r.err && r.json.saved.food === 'own:mama-s-lasagne' && r.json.saved.per_100.protein_g === 9.5 && r.json.saved.unit === 'g' && r.json.replaced === false, 'a custom food is saved: ' + r.text);
  s1 = (await call(T, 'search_foods', { query: 'lasagne' })).json.results[0];
  ok(s1.food === 'own:mama-s-lasagne' && s1.yours === true && s1.unit === undefined && s1.per_100.protein_g === 9.5 && s1.per_100.carbs_g === 14 && s1.portions[0].label === 'plate', 'search finds her own food first with her numbers and portion: ' + JSON.stringify(s1));
  ok((await call(T, 'search_foods', { query: 'lasagna' })).json.results[0].food === 'own:mama-s-lasagne', 'and by the other word she uses');
  ok((await call(TB, 'search_foods', { query: 'lasagne' })).json.results.every((v) => v.food !== 'own:mama-s-lasagne'), 'another person does not get her custom food');
  r = await call(T, 'log_meals', { meals: [{ items: [{ food: 'own:mama-s-lasagne', grams: 200 }] }] });
  let own1 = Object.values(r.json ? rowA('yc/food/' + r.json.day.date).data.entries : {}).filter(Boolean).sort((a, b) => b.at - a.at)[0];
  ok(!r.err && own1.kcal === 330 && own1.p === 19 && own1.c === 28 && own1.f === 16 && own1.src === 'own' && own1.ref === 'mama-s-lasagne' && own1.g === 200, 'logging by grams scales her numbers: ' + JSON.stringify(own1));
  r = await call(T, 'log_meals', { meals: [{ items: [{ food: 'own:mama-s-lasagne', portion: { label: 'plate' } }] }] });
  own1 = Object.values(r.json ? rowA('yc/food/' + r.json.day.date).data.entries : {}).filter(Boolean).sort((a, b) => b.at - a.at)[0];
  ok(!r.err && own1.g === 350 && own1.kcal === 578, 'and by her own portion: ' + JSON.stringify(own1));
  ok(rowA('yc/myfoods/own-mama-s-lasagne').data.n === 2, 'logging it counts the use');
  r = await call(T, 'save_custom_food', { name: "Mama's lasagne", kcal_per_100: 180, protein_per_100: 10, carbs_per_100: 14, fat_per_100: 9 });
  ok(!r.err && r.json.replaced === true && rowA('yc/myfoods/own-mama-s-lasagne').data.own.kcal === 180 && rowA('yc/myfoods/own-mama-s-lasagne').data.n === 2 && rowA('yc/myfoods/own-mama-s-lasagne').data.portions.plate === 350, 'saving it again replaces the numbers and keeps the uses and portions');
  r = await call(T, 'save_custom_food', { name: 'Oat drink', unit: 'ml', kcal_per_100: 46, protein_per_100: 1, carbs_per_100: 6.7, fat_per_100: 1.5 });
  ok(!r.err && (await call(T, 'search_foods', { query: 'oat drink' })).json.results[0].unit === 'ml', 'a drink is kept in millilitres');
  ok((await call(T, 'save_custom_food', { name: 'No numbers', kcal_per_100: 100 })).err, 'numbers that are missing are refused, not guessed');
  ok((await call(T, 'save_custom_food', { name: 'Too much', kcal_per_100: 100, protein_per_100: 120, carbs_per_100: 0, fat_per_100: 0 })).err, 'more than 100 g of protein in 100 g is refused');
  ok((await call(T, 'save_custom_food', { name: 'Too much 2', kcal_per_100: 100, protein_per_100: 60, carbs_per_100: 40, fat_per_100: 30 })).err, 'macros adding up to more than 100 g are refused');
  ok((await call(T, 'save_custom_food', { name: 'Hot', kcal_per_100: 1200, protein_per_100: 1, carbs_per_100: 1, fat_per_100: 1 })).err, 'an absurd calorie number is refused');
  ok((await call(T, 'save_custom_food', { name: '!!!', kcal_per_100: 10, protein_per_100: 1, carbs_per_100: 1, fat_per_100: 1 })).err, 'a name without letters is refused');
  // a name with accents gets the same id the app gives it, so one food saved from both sides is one food
  r = await call(T, 'save_custom_food', { name: 'Crème fraîche', kcal_per_100: 292, protein_per_100: 2.4, carbs_per_100: 2.9, fat_per_100: 30 });
  ok(!r.err && r.json.saved.food === 'own:creme-fraiche' && rowA('yc/myfoods/own-creme-fraiche'), 'accents are folded in the food id: ' + r.text);
  // a product looked up on the internet by the person's AI: the page it used is kept with the food
  r = await call(T, 'save_custom_food', { name: 'Skyr vanille', kcal_per_100: 63, protein_per_100: 11, carbs_per_100: 4, fat_per_100: 0.2, source: 'https://www.example.nl/producten/skyr-vanille?x=1' });
  ok(!r.err && r.json.saved.source === 'https://www.example.nl/producten/skyr-vanille?x=1' && !r.json.check, 'a source page is kept and shown: ' + r.text);
  ok(rowA('yc/myfoods/own-skyr-vanille').data.source === 'https://www.example.nl/producten/skyr-vanille?x=1', 'the source is stored with the food');
  r = await call(T, 'save_custom_food', { name: 'Skyr vanille', kcal_per_100: 64, protein_per_100: 11, carbs_per_100: 4.5, fat_per_100: 0.2 });
  ok(!r.err && rowA('yc/myfoods/own-skyr-vanille').data.source == null && r.json.saved.source === undefined, 'new numbers without a source drop the old source');
  r = await call(T, 'save_custom_food', { name: 'Package label', kcal_per_100: 100, protein_per_100: 5, carbs_per_100: 15, fat_per_100: 2, source: 'package label' });
  ok(!r.err && rowA('yc/myfoods/own-package-label').data.source === 'package label', 'a short note works as a source');
  r = await call(T, 'save_custom_food', { name: 'Bad link', kcal_per_100: 100, protein_per_100: 5, carbs_per_100: 15, fat_per_100: 2, source: 'https://' });
  ok(!r.err && (rowA('yc/myfoods/own-bad-link').data.source == null), 'an address that is not one is dropped, the food is still saved');
  r = await call(T, 'save_custom_food', { name: 'Long source', kcal_per_100: 100, protein_per_100: 5, carbs_per_100: 15, fat_per_100: 2, source: 'x'.repeat(500) });
  ok(!r.err && rowA('yc/myfoods/own-long-source').data.source.length <= 120, 'a note is cut to 120 characters');
  // a per-serving calorie number slipped in for a per-100 g one: saved, with a note to check it
  r = await call(T, 'save_custom_food', { name: 'Cereal bar', kcal_per_100: 110, protein_per_100: 6, carbs_per_100: 55, fat_per_100: 14 });
  ok(!r.err && /add up to about 370 kcal/.test(r.json.check || '') && r.json.saved.per_100.kcal === 110, 'calories that do not fit the macros come back with a check note: ' + r.text);
  r = await call(T, 'save_custom_food', { name: 'Lager', unit: 'ml', kcal_per_100: 43, protein_per_100: 0.5, carbs_per_100: 3.6, fat_per_100: 0 });
  ok(!r.err && !r.json.check, 'alcohol does not trigger the note: ' + r.text);
  r = await call(T, 'save_my_food', { food: 'own:mama-s-lasagne', portions: [{ label: 'slice', grams: 120 }] });
  ok(!r.err && r.json.saved.portions.slice === 120 && r.json.saved.portions.plate === 350, 'portions can be added to a custom food');
  r = await call(T, 'log_meals', { meals: [{ name: 'Lasagne dinner', items: [{ food: 'own:mama-s-lasagne', grams: 250 }, { food: egg.food, grams: 50 }] }] });
  ok(!r.err, 'a custom food can be part of a meal with table foods: ' + r.text.slice(0, 160));
  r = await call(T, 'remove_saved', { food: 'own:oat-drink' });
  ok(!r.err && (await call(T, 'search_foods', { query: 'oat drink' })).json.results.every((v) => v.food !== 'own:oat-drink'), 'a custom food can be forgotten');

  // saved meals
  const items = [{ food: bread.food, portion: { label: bread.portions[0].label, count: 2 } }, { food: egg.food, grams: 50, estimated: false }, { food: pb.food, grams: 15 }];
  r = await call(T, 'save_meal', { name: 'My usual breakfast', items });
  ok(!r.err && r.json.saved.id === 'my-usual-breakfast' && r.json.saved.items.length === 3 && r.json.saved.protein_g > 0 && r.json.replaced === false && !('kcal' in r.json.saved), 'a meal is saved with its foods and totals: ' + r.text.slice(0, 160));
  const mealDoc = rowA('yc/meals/my-usual-breakfast').data;
  ok(mealDoc.name === 'My usual breakfast' && mealDoc.items.length === 3 && mealDoc.items[0].g === bread.portions[0].grams * 2 && mealDoc.items[0].est === true && !('est' in mealDoc.items[1]) && mealDoc.n === 0, 'stored like the items of an entry');
  r = await call(T, 'save_meal', { name: ' my USUAL breakfast', items: items.slice(0, 2) });
  ok(!r.err && r.json.replaced === true && r.json.saved.id === 'my-usual-breakfast' && rowA('yc/meals/my-usual-breakfast').data.items.length === 2, 'the same name replaces it');
  r = await call(T, 'save_meal', { name: 'My usual breakfast!', items: items.slice(0, 1) });
  ok(!r.err && r.json.saved.id === 'my-usual-breakfast-2', 'a different name with the same slug gets its own id: ' + r.text.slice(0, 100));
  ok((await call(T, 'save_meal', { name: '', items })).err && (await call(T, 'save_meal', { name: 'x' })).err && (await call(T, 'save_meal', { name: 'x', items: [] })).err, 'a name and foods are needed');
  ok((await call(T, 'save_meal', { name: 'x', items: Array.from({ length: 13 }, () => items[1]) })).err, 'at most 12 foods in a saved meal');

  // from an entry already in the log
  const logged = (await call(T, 'log_meals', { meals: [{ name: 'Lunch', items: items.slice(0, 2) }, { items: [{ food: egg.food, grams: 60 }] }] })).json;
  const day = logged.day;
  const [lunch, single] = logged.saved;
  r = await call(T, 'save_meal', { name: 'Usual lunch', from_entry: { date: day.date, entry_id: lunch.id } });
  ok(!r.err && r.json.saved.items.length === 2 && r.json.saved.id === 'usual-lunch', 'a logged meal is saved as it was: ' + r.text.slice(0, 120));
  r = await call(T, 'save_meal', { name: 'Just an egg', from_entry: { date: day.date, entry_id: single.id } });
  ok(!r.err && r.json.saved.items.length === 1 && rowA('yc/meals/just-an-egg').data.items[0].g === 60, 'a single food entry is saved as one food');
  seed(A, 'yc/food/2026-08-01', { date: '2026-08-01', entries: { hand: { name: 'Typed by hand', kcal: 100, p: 3, at: 1 } } });
  ok((await call(T, 'save_meal', { name: 'Hand', from_entry: { date: '2026-08-01', entry_id: 'hand' } })).err, 'an entry typed by hand has no foods to save');
  ok((await call(T, 'save_meal', { name: 'Hand', from_entry: { date: '2026-08-01', entry_id: 'constructor' } })).err, 'only real entries');
  ok((await call(T, 'save_meal', { name: 'Hand', from_entry: { date: '2026-13-01', entry_id: 'x' } })).err, 'a real date');

  // reading them back
  const mine = (await call(T, 'get_my_foods')).json;
  ok(mine.foods[0].times_logged >= mine.foods[mine.foods.length - 1].times_logged && mine.foods.some((f) => f.food === pb.food && f.portions.Spoon === 12), 'foods most used first, with portions');
  ok(mine.meals.map((m) => m.id).sort().join() === 'just-an-egg,my-usual-breakfast,my-usual-breakfast-2,usual-lunch' && !('kcal' in mine.meals[0]) && /hidden/.test(mine.calories), 'meals listed, no calories while hidden');

  // logging a saved meal
  r = await call(T, 'log_meals', { date: '2026-10-25', meals: [{ saved: 'usual-lunch' }, { saved: 'usual-lunch', name: 'Lunch at work' }, { saved: 'just-an-egg' }] });
  const ents = Object.values(rowA('yc/food/2026-10-25').data.entries).sort((a, b) => a.at - b.at);
  ok(!r.err && ents.length === 3 && ents[0].name === 'Usual lunch' && ents[1].name === 'Lunch at work' && ents[0].items.length === 2 && JSON.stringify(ents[0].items) === JSON.stringify(rowA('yc/meals/usual-lunch').data.items) && ents[2].src && ents[2].g === 60, 'a saved meal is logged with its foods; one food becomes a normal entry: ' + r.text.slice(0, 120));
  ok(rowA('yc/meals/usual-lunch').data.n === 2 && rowA('yc/meals/just-an-egg').data.n === 1, 'and counted');
  ok((await call(T, 'log_meals', { meals: [{ saved: 'nope' }] })).err && (await call(TB, 'log_meals', { meals: [{ saved: 'usual-lunch' }] })).err, 'an unknown id, or someone else\'s saved meal, is refused');
  ok((await call(T, 'log_meals', { meals: [{}] })).err, 'a meal needs foods or a saved meal');
  ok((await call(TB, 'get_my_foods')).json.meals.length === 0 && mineRows(B).length === 0 && !rows.some((x) => x.user_id === B && x.path.startsWith('yc/meals/')), 'another person has none of it');

  // a food of her own that she corrected goes in with its present numbers, also from a meal saved before that
  await call(T, 'save_custom_food', { name: 'Test bar', kcal_per_100: 400, protein_per_100: 10, carbs_per_100: 50, fat_per_100: 15 });
  r = await call(T, 'save_meal', { name: 'Bar and egg', items: [{ food: 'own:test-bar', grams: 50 }, { food: egg.food, grams: 50 }] });
  ok(!r.err && rowA('yc/meals/bar-and-egg').data.items[0].p === 5, 'a meal with a food of her own: ' + r.text.slice(0, 160));
  rowA('yc/myfoods/own-test-bar').data.own.p = 30;
  r = await call(T, 'log_meals', { date: '2026-10-26', meals: [{ saved: 'bar-and-egg' }] });
  const told = (await call(T, 'get_my_foods')).json.meals.find((m) => m.id === 'bar-and-egg');
  const bar = Object.values(rowA('yc/food/2026-10-26').data.entries).find((e) => e.name === 'Bar and egg') || {};
  ok(!r.err && bar.items && bar.items[0].p === 15 && bar.items[0].g === 50 && rowA('yc/meals/bar-and-egg').data.items[0].p === 5, 'logged with the numbers it has now: ' + JSON.stringify(bar).slice(0, 200));
  ok(told.protein_g === bar.p, 'and the meal is told with those numbers too: ' + told.protein_g + ' ' + bar.p);
  await call(T, 'remove_saved', { meal: 'bar-and-egg' }); await call(T, 'remove_saved', { food: 'own:test-bar' });

  // removing: forgotten foods and removed meals go away, and a forgotten food can come back
  ok((await call(T, 'remove_saved', {})).err && (await call(T, 'remove_saved', { food: pb.food, meal: 'usual-lunch' })).err, 'exactly one of food or meal');
  ok((await call(T, 'remove_saved', { food: 'nevo:123456' })).err && (await call(T, 'remove_saved', { meal: 'nope' })).err && (await call(T, 'remove_saved', { meal: 'constructor' })).err, 'unknown ones are refused');
  r = await call(T, 'remove_saved', { food: pb.food });
  ok(!r.err && r.json.removed.food === pb.food && (await first('pb'))?.yours !== true, 'a forgotten food is no longer "yours"');
  ok(!(await call(T, 'get_my_foods')).json.foods.some((f) => f.food === pb.food), 'nor listed');
  await call(T, 'log_meals', { meals: [{ items: [{ food: pb.food, grams: 10, said: 'pb' }] }] });
  const back = (await call(T, 'search_foods', { query: 'pb' })).json.results[0];
  ok(back.yours === true && back.times_logged === 1 && !back.portions.some((x) => x.yours), 'logging it again brings it back, starting from one, without the old portions');
  r = await call(T, 'remove_saved', { meal: 'usual-lunch' });
  ok(!r.err && !(await call(T, 'get_my_foods')).json.meals.some((m) => m.id === 'usual-lunch') && (await call(T, 'log_meals', { meals: [{ saved: 'usual-lunch' }] })).err, 'a removed meal is gone and can not be logged');
  ok(!(await call(T, 'save_meal', { name: 'Usual lunch', items: items.slice(0, 1) })).err && (await call(T, 'get_my_foods')).json.meals.some((m) => m.id === 'usual-lunch'), 'and can be saved again');
  ok((await call(T, 'get_food_day', { date: '2026-10-25' })).json.entries.length === 3, 'entries already logged stay when a saved meal is removed');

  // whatever is stored
  seed(A, 'yc/myfoods/zzz', { food: 5 }); seed(A, 'yc/myfoods/yyy', { food: 'nevo:99999999', name: 'Ghost', n: 9 }); seed(A, 'yc/myfoods/xxx', 'text'); seed(A, 'yc/myfoods/www', { food: egg.food, name: 'Egg', n: 'lots', aka: { a: 'x', b: -1 }, portions: { big: 'huge', ok: 50 } });
  seed(A, 'yc/meals/bad', { name: 'Bad meal', items: [null, 'a', { name: 'x' }] }); seed(A, 'yc/meals/bad2', { name: 5, items: [] }); seed(A, 'yc/meals/bad3', 7);
  r = await call(T, 'get_my_foods');
  ok(!r.err && !r.json.meals.some((m) => /bad/i.test(m.id)) && r.json.foods.every((f) => typeof f.times_logged === 'number' && Object.values(f.portions || {}).every((g) => typeof g === 'number')), 'malformed saved data is skipped, not shown or added up: ' + r.text.slice(0, 120));
  r = await call(T, 'search_foods', { query: 'ghost' });
  ok(!r.err && !r.json.results.some((x) => x.name === 'Ghost'), 'a remembered food that is no longer in the tables is not offered');

  // remembering is best effort: with the list unreadable the meal is still logged
  const flaky = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' }, async (u, i) => (decodeURIComponent(String(u)).includes('yc/myfoods') || String((i && i.body) || '').includes('yc/myfoods') ? new Response('{}', { status: 500 }) : fetch(u, i)));
  const askF = async (name, args) => (await (await flaky(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer ' + T }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } }) }))).json()).result;
  const before = Object.keys(rowA('yc/food/2026-10-26') ? rowA('yc/food/2026-10-26').data.entries : {}).length;
  const lf = await askF('log_meals', { date: '2026-10-26', meals: [{ name: 'While the list is down', items: [{ food: egg.food, grams: 50, said: 'ei' }] }] });
  ok(!lf.isError && Object.keys(rowA('yc/food/2026-10-26').data.entries).length === before + 1, 'the meal is logged although the remembered foods can neither be read nor written: ' + JSON.stringify(lf).slice(0, 120));
  ok(!(await askF('search_foods', { query: 'kaas' })).isError, 'and search still works');

  // at most 500 remembered foods
  for (let i = 0; i < 500; i += 1) seed(B, 'yc/myfoods/f' + i, { food: 'nevo:' + (1000 + i), name: 'F' + i, n: 1, last: 1 });
  const cheese2 = (await call(TB, 'search_foods', { query: 'kaas goudse 48+', limit: 1 })).json.results[0];
  r = await call(TB, 'log_meals', { date: '2026-10-28', meals: [{ items: [{ food: cheese2.food, grams: 20 }] }] });
  ok(!r.err && mineRows(B).length === 500, 'a full list stays at 500 and the meal is still logged: ' + mineRows(B).length);

  // two meals at once that remember the same new food
  const ham = await first('rookvlees');
  const rs = await Promise.all([call(T, 'log_meals', { date: '2026-10-27', meals: [{ items: [{ food: ham.food, grams: 30, said: 'ham' }] }] }), call(T, 'log_meals', { date: '2026-10-27', meals: [{ items: [{ food: ham.food, grams: 40, said: 'ham' }] }] })]);
  ok(rs.every((x) => !x.err) && mineRows().filter((x) => x.data.food === ham.food).length === 1 && Object.keys(rowA('yc/food/2026-10-27').data.entries).length === 2, 'two calls at once remember the food once and keep both meals');

  // the database rule lets a connected app write these places
  const sql = readFileSync(new URL('../../connector.sql', import.meta.url), 'utf8');
  ok((sql.match(/yc\/myfoods\/%/g) || []).length === 3 && (sql.match(/yc\/meals\/%/g) || []).length === 3 && !/for delete[\s\S]{0,80}yc\/(food|meals|myfoods)/.test(sql), 'connector.sql allows insert and update on both, and still no deletes');
}

// ---- "I ate something": an entry with no details is shown as a placeholder and counts for nothing
{
  const T = 'tok.anna.x';
  const at0 = Date.parse('2026-09-15T12:32:00Z');
  seed(A, 'yc/food/2026-09-15', { date: '2026-09-15', entries: { q1: { name: 'Ate something', quick: true, at: at0, p: null, c: null, f: null }, r1: { name: 'Apple', p: 0.3, c: 14, f: 0.2, kcal: 62, at: at0 + 1 }, q2: { name: 'Ate something', quick: true, at: 'soon' } } });
  let r = await call(T, 'get_food_day', { date: '2026-09-15' });
  const q1 = r.json.entries.find((e) => e.id === 'q1');
  ok(!r.err && r.json.entries.length === 3 && q1.placeholder === true && q1.logged_at === '2026-09-15T12:32:00.000Z', 'a placeholder is listed, flagged and timed: ' + JSON.stringify(q1));
  ok(r.json.entries.find((e) => e.id === 'q2').logged_at === undefined && !r.json.entries.find((e) => e.id === 'r1').placeholder, 'a bad time is left out, a normal entry is not flagged');
  ok(r.json.totals.protein_g === 0.3 && r.json.totals.carbs_g === 14, 'the totals leave placeholders out');
  r = await call(T, 'remove_food_entry', { date: '2026-09-15', entry_id: 'q1' });
  ok(!r.err && r.json.removed.placeholder === true && !(await call(T, 'get_food_day', { date: '2026-09-15' })).json.entries.some((e) => e.id === 'q1'), 'once the person says what it was, the placeholder can be removed');
  const bread = (await call(T, 'search_foods', { query: 'tarwebrood bruin', limit: 1 })).json.results[0].food;
  r = await call(T, 'log_meals', { date: '2026-09-15', meals: [{ name: 'Sandwich', items: [{ food: bread, grams: 70 }] }] });
  ok(!r.err && r.json.day.totals.protein_g > 0.3 && (await call(T, 'get_food_day', { date: r.json.day.date })).json.entries.some((e) => e.id === 'q2' && e.placeholder), 'logging a meal on a day with placeholders adds to the totals and leaves them listed');
}

// ---- things found in review, each checked
{
  const T = 'tok.anna.x';
  const settings = rowA('yc').data.settings;
  const first = async (q) => (await call(T, 'search_foods', { query: q, limit: 1 })).json.results[0];
  const egg = (await first('ei gekookt')).food;

  // a rough entry has no calories: they are unknown, not zero, and it says it is rough
  settings.show_calories = true;
  seed(A, 'yc/food/2026-07-01', { date: '2026-07-01', entries: { rough: { name: 'Big lunch', p: 25, c: null, f: null, kcal: null, rough: true, at: 1 }, full: { name: 'Apple', p: 0.3, c: 14, f: 0.2, kcal: 62, at: 2 } } });
  let r = await call(T, 'get_food_day', { date: '2026-07-01' });
  const rough = r.json.entries.find((e) => e.id === 'rough');
  ok(rough.kcal === undefined && rough.rough === true && rough.protein_g === 25 && r.json.entries.find((e) => e.id === 'full').kcal === 62, 'a missing calorie figure is left out, not 0, and a rough entry is flagged: ' + JSON.stringify(rough));
  ok(/1 entry has no calories/.test(r.json.calories_note) && r.json.totals.kcal === 62 && r.json.totals.protein_g === 25.3, 'the day says its calorie total is a minimum: ' + JSON.stringify(r.json.calories_note));
  settings.show_calories = false;
  r = await call(T, 'get_food_day', { date: '2026-07-01' });
  ok(!('kcal' in r.json.entries[0]) && !('calories_note' in r.json) && r.json.entries.find((e) => e.id === 'rough').rough === true, 'with calories hidden there is nothing about calories, the flag stays');

  // search: a synonym ranks below real names and drops out when three real ones exist (the app's rule); it still finds its food alone
  const names = (await call(T, 'search_foods', { query: 'mosterd', limit: 15 })).json.results.map((x) => x.name);
  ok(names.includes('Mosterd') && !names.some((n) => /^Amsoi|^Soep gebonden/.test(n)), 'mustard: real matches only, no vegetable or soup: ' + names);
  const nevo = JSON.parse(readFileSync(new URL('../../foods-nevo.json', import.meta.url), 'utf8')).foods;
  const usda = JSON.parse(readFileSync(new URL('../../foods-usda.json', import.meta.url), 'utf8')).foods;
  const fold = (x) => String(x).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const words = (x) => fold(x).split(/[^a-z0-9]+/).filter(Boolean);
  const seen = new Set(); nevo.forEach((rw) => { words(rw[1]).forEach((w) => seen.add(w)); words(rw[2] || '').forEach((w) => seen.add(w)); }); usda.forEach((rw) => words(rw[1]).forEach((w) => seen.add(w)));
  let synRow = null, synWord = null;
  for (const rw of nevo) { const own = new Set([...words(rw[1]), ...words(rw[2] || '')]); const w = words(rw[3] || '').find((x) => x.length >= 7 && !own.has(x) && ![...seen].some((s) => s.startsWith(x))); if (w) { synRow = rw; synWord = w; break; } }
  ok(synRow && (await call(T, 'search_foods', { query: synWord })).json.results.some((x) => x.name === synRow[1]), 'a word that only a synonym has still finds its food (' + synWord + ')');

  // remembering is skipped, not reset, when the remembered foods can not be read
  const mine = () => rows.filter((x) => x.user_id === A && x.path.startsWith('yc/myfoods/') && x.data && x.data.food === egg)[0];
  for (let i = 0; i < 3; i += 1) await call(T, 'log_meals', { date: '2026-07-02', meals: [{ items: [{ food: egg, grams: 50 }] }] });
  const nBefore = mine().data.n;
  const readsFail = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' }, async (u, i) => (decodeURIComponent(String(u)).includes('yc/myfoods') && (!i || !i.method || i.method === 'GET') ? new Response('{}', { status: 500 }) : fetch(u, i)));
  const lg = (await (await readsFail(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer ' + T }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'log_meals', arguments: { date: '2026-07-02', meals: [{ items: [{ food: egg, grams: 50 }] }] } } }) }))).json()).result;
  ok(!lg.isError && nBefore >= 3 && mine().data.n === nBefore, 'a meal logged while the list is unreadable does not reset how often the food was used: ' + nBefore + ' -> ' + mine().data.n);

  // a saved meal item with no real food is not remembered
  const mineBefore = rows.filter((x) => x.user_id === A && x.path.startsWith('yc/myfoods/')).map((x) => x.path).sort().join();
  seed(A, 'yc/meals/junk', { name: 'Junk meal', items: [{ name: 'Mystery', g: 50, kcal: 10, p: 1 }, { name: 'Ghost', src: 'nevo', ref: '99999999', g: 10, kcal: 1 }] });
  r = await call(T, 'log_meals', { date: '2026-07-03', meals: [{ saved: 'junk' }] });
  ok(!r.err && r.json.saved[0].items.length === 2 && rows.filter((x) => x.user_id === A && x.path.startsWith('yc/myfoods/')).map((x) => x.path).sort().join() === mineBefore, 'a saved meal item the tables do not know is logged but not remembered: ' + r.text.slice(0, 120));

  // a null food is a clear error, not a crash
  for (const [tool, args] of [['log_meals', { date: '2026-07-04', meals: [{ items: [null] }] }], ['save_meal', { name: 'Null', items: [null] }]]) {
    r = await call(T, tool, args);
    ok(r.err && /Each food needs/.test(r.text), tool + ' with a null food says what is wrong: ' + r.text);
  }

  // forgotten and removed items stay behind as { gone: true }: they must not push live ones out of the list
  const sizeBefore = rows.length;
  for (let i = 0; i < 650; i += 1) { if (i < 450) seed(A, 'yc/meals/aaa' + String(i).padStart(4, '0'), { gone: true }); seed(A, 'yc/myfoods/aaa' + String(i).padStart(4, '0'), { gone: true }); } // more than the old read limits (200 meals, 600 foods)
  seed(A, 'yc/meals/zzz-live', { name: 'Last in the list', items: [{ name: 'Bread', src: 'nevo', ref: '1', g: 35, kcal: 80, p: 3 }], n: 1, last: 1 });
  seed(A, 'yc/myfoods/zzz-live', { food: 'nevo:' + egg.split(':')[1], name: 'Live food', n: 1, last: 1 });
  r = await call(T, 'get_my_foods');
  ok(r.json.meals.some((m) => m.id === 'zzz-live') && r.json.foods.some((f) => f.name === 'Live food' || f.food === egg), 'live meals and foods are listed past 450 removed meals and 650 forgotten foods');
  ok((await call(T, 'save_meal', { name: 'Last in the list', items: [{ food: egg, grams: 50 }] })).json.replaced === true, 'and saving under the same name replaces the live meal instead of overwriting it as a new one');
  for (let k = rows.length - 1; k >= sizeBefore; k -= 1) if (/yc\/(meals|myfoods)\/(aaa|zzz-live)/.test(rows[k].path)) rows.splice(k, 1);
  settings.show_calories = false;
}

// ---- the log: sets can be added and removed, never edited, and a removed set is gone from every read
{
  const T = 'tok.anna.x';
  const sessionRow = (path) => rows.find((x) => x.user_id === A && x.path === path);
  const list = (await call(T, 'get_sessions', { from: '2026-10-01', to: '2026-10-01', detail: true })).json[0];
  ok(list.session_id === '2026-10-01' && list.exercises[0].sets.map((st) => st.set_id).sort().join() === 'a,b,w', 'reads carry session_id and set_id: ' + JSON.stringify(list).slice(0, 200));
  const idOfRep = (reps) => list.exercises[0].sets.find((st) => st.reps === reps).set_id;

  // removing
  let before = JSON.stringify(sessionRow('yc/sessions/2026-10-01').data);
  let r = await call(T, 'remove_sets', { session_id: '2026-10-01', set_ids: ['bench_1', 'nope_9'] });
  ok(r.err && /nope_9/.test(r.text) && JSON.stringify(sessionRow('yc/sessions/2026-10-01').data) === before, 'an unknown set id refuses the whole call and changes nothing');
  r = await call(T, 'remove_sets', { session_id: '2026-10-01' });
  ok(r.err, 'needs set_ids or exercise_id');
  r = await call(T, 'remove_sets', { session_id: '2026-10-01', set_ids: ['bench_1'], exercise_id: 'bench' });
  ok(r.err, 'not both');
  r = await call(T, 'remove_sets', { session_id: '2026-10-02', set_ids: ['bench_1'] });
  ok(r.err && /No session/.test(r.text), 'unknown session');
  r = await call(T, 'remove_sets', { session_id: 'nonsense', set_ids: ['bench_1'] });
  ok(r.err, 'bad session id');
  r = await call(T, 'remove_sets', { session_id: '2026-10-01', set_ids: [idOfRep(6)] });
  const gone = sessionRow('yc/sessions/2026-10-01').data.sets.b;
  ok(!r.err && r.json.removed === 1 && r.json.sets[0].load === 65 && r.json.sets[0].reps === 6 && gone.removed === true && gone.done === false && gone.reps === 6, 'one set removed the way the app flags it, numbers kept: ' + r.text.slice(0, 200));
  ok((await call(T, 'get_sessions', { from: '2026-10-01', to: '2026-10-01' })).json[0].exercises[0].sets === 'warmup 10@30, 8@60', 'it is gone from the session read (warm-up and the 8 stay)');
  const h = (await call(T, 'get_exercise_history', { exercise_id: 'bench' })).json;
  ok(h.sessions.find((x) => x.date === '2026-10-01').best.load === 60 && h.sessions.find((x) => x.date === '2026-10-01').working_sets === 1, 'and from the exercise history');
  r = await call(T, 'remove_sets', { session_id: '2026-10-01', set_ids: [idOfRep(6)] });
  ok(r.err, 'a set cannot be removed twice');

  // adding
  r = await call(T, 'add_sets', { date: '2026-10-01', exercise_id: 'bench', sets: [{ reps: 5, load: 70 }] });
  ok(!r.err && r.json.set_ids.join() === 'bench_4', 'a new set takes the next row, never a removed one: ' + r.text.slice(0, 200));
  const added = sessionRow('yc/sessions/2026-10-01').data.sets.bench_4;
  ok(added.ex === 'bench' && added.n === 4 && added.done === true && added.kind === 'work' && added.load === 70 && added.reps === 5 && added.unit === 'kg:total' && added.via === 'connector' && added.order > sessionRow('yc/sessions/2026-10-01').data.sets.z.order, 'stored like a ticked set: ' + JSON.stringify(added));
  ok(sessionRow('yc/sessions/2026-10-01').data.sets.a.reps === 8 && sessionRow('yc/sessions/2026-10-01').data.sets.z.done === false, 'the other sets are as they were');

  r = await call(T, 'add_sets', { date: '2026-10-20', exercise_id: 'row', day_id: 'day-2', sets: [{ reps: 10, load: 40 }, { reps: 10, load: 40 }, { reps: 8, load: 42.5, rir: 2, note: 'knee on the bench' }] });
  const made = sessionRow('yc/sessions/2026-10-20');
  ok(!r.err && made && made.data.template === 'day-2' && made.data.label === 'Pull' && made.data.split === 'Back' && made.data.finished_at && Object.keys(made.data.sets).join() === 'row_1,row_2,row_3', 'a date without a session gets one from the training day, complete because it is in the past: ' + r.text.slice(0, 200));
  ok(r.json.session.exercises.length === 1 && r.json.session.exercises[0].sets === '10@40, 10@40, 8@42.5 rir2 "knee on the bench"', 'the reply shows the sets, one line: ' + r.json.session.exercises[0].sets);
  r = await call(T, 'add_sets', { date: '2026-10-20', exercise_id: 'row', sets: [{ reps: 6, load: 45 }] });
  ok(!r.err && r.json.set_ids.join() === 'row_4' && Object.keys(sessionRow('yc/sessions/2026-10-20').data.sets).length === 4, 'adding again continues the numbering');
  r = await call(T, 'add_sets', { date: '2026-10-08', session_id: '2026-10-08~day-1', exercise_id: 'pullup', sets: [{ reps: 7 }] });
  ok(!r.err && sessionRow('yc/sessions/2026-10-08~day-1').data.sets.pullup_2 && !sessionRow('yc/sessions/2026-10-08'), 'a second session on a date is addressed by its session_id');

  // the user's case: curls logged as rows, taken out and logged as curls
  await call(T, 'create_exercise', { name: 'Curl' });
  await call(T, 'add_sets', { date: '2026-10-21', exercise_id: 'row', sets: [{ reps: 10, load: 10 }, { reps: 10, load: 10 }, { reps: 10, load: 10 }] });
  r = await call(T, 'remove_sets', { session_id: '2026-10-21', exercise_id: 'row' });
  ok(!r.err && r.json.removed === 3 && r.json.sets.every((x) => x.load === 10 && x.exercise_id === 'row'), 'all sets of an exercise go at once, with their numbers in the reply');
  r = await call(T, 'add_sets', { date: '2026-10-21', exercise_id: 'curl', sets: r.json.sets.map((x) => ({ reps: x.reps, load: x.load })) });
  const day21 = (await call(T, 'get_sessions', { from: '2026-10-21', to: '2026-10-21' })).json[0];
  ok(!r.err && day21.exercises.length === 1 && day21.exercises[0].exercise === 'Curl' && day21.exercises[0].sets.split(', ').length === 3, 'the same sets now stand under the right exercise');
  ok((await call(T, 'get_exercise_history', { exercise_id: 'row' })).json.sessions.every((x) => x.date !== '2026-10-21'), 'and the row history no longer has them');

  // checks on what is added
  const bad = async (args, re, what) => { const x = await call(T, 'add_sets', { exercise_id: 'bench', date: '2026-10-01', ...args }); ok(x.err && re.test(x.text), what + ': ' + x.text.slice(0, 120)); };
  await bad({ date: '2999-01-01', sets: [{ reps: 5 }] }, /today or earlier/, 'future date');
  await bad({ date: '2026-02-31', sets: [{ reps: 5 }] }, /real day/, 'not a date');
  await bad({ exercise_id: 'nope', sets: [{ reps: 5 }] }, /No exercise is called "nope"/, 'unknown exercise');
  await bad({ sets: [] }, /at least one/, 'no sets');
  await bad({ sets: Array.from({ length: 21 }, () => ({ reps: 5 })) }, /At most 20/, 'too many');
  await bad({ sets: [{ load: 50 }] }, /Set 1: reps are needed/, 'reps missing');
  await bad({ sets: [{ reps: 5.3 }] }, /whole or half number/, 'reps in thirds');
  await bad({ sets: [{ reps: 0 }] }, /reps has to be/, 'no reps');
  r = await call(T, 'add_sets', { date: '2026-10-27', exercise_id: 'bench', sets: [{ reps: 8.5, load: 60 }, { reps: 7.5, load: 60 }] });
  ok(!r.err && r.json.session.exercises[0].sets === '8.5@60, 7.5@60' && sessionRow('yc/sessions/2026-10-27').data.sets.bench_1.reps === 8.5, 'half reps are taken as 8.5 and 7.5: ' + r.text.slice(0, 200));
  await bad({ sets: [{ reps: 5, load: -3 }] }, /load/, 'negative load');
  await bad({ sets: [{ reps: 5, rir: 11 }] }, /rir/, 'rir out of range');
  await bad({ day_id: 'nope', date: '2026-10-25', sets: [{ reps: 5 }] }, /Unknown day id/, 'unknown day');
  await bad({ session_id: '2026-10-02', sets: [{ reps: 5 }] }, /start with the date/, 'session id from another date');
  ok(!rows.some((x) => x.user_id === A && x.path === 'yc/sessions/2026-10-25') && !rows.some((x) => x.user_id === A && x.path === 'yc/sessions/2026-02-31'), 'a refused call leaves no session behind');
  await call(T, 'create_exercise', { name: 'Plank', unit: 'min' });
  r = await call(T, 'add_sets', { date: '2026-10-22', exercise_id: 'plank', sets: [{ reps: 5 }] });
  ok(r.err && /minutes/.test(r.text), 'an exercise counted in minutes needs minutes');
  r = await call(T, 'add_sets', { date: '2026-10-22', exercise_id: 'plank', sets: [{ minutes: 2.5 }] });
  ok(!r.err && sessionRow('yc/sessions/2026-10-22').data.sets.plank_1.minutes === 2.5, 'and takes them');
  r = await call(T, 'add_sets', { date: '2026-10-23', exercise_id: 'bench', sets: [{ reps: 8, load: 50, type: 'warmup' }, { reps: 8, load: 60, type: 'bogus' }] });
  ok(!r.err && sessionRow('yc/sessions/2026-10-23').data.sets.bench_1.kind === 'warmup' && sessionRow('yc/sessions/2026-10-23').data.sets.bench_2.kind === 'work', 'set types are kept, an unknown one becomes work');

  // a whole dictated workout in one call, by the names the person says
  await call(T, 'create_exercise', { name: 'Incline bench press' });
  r = await call(T, 'add_sets', { date: '2026-10-24', exercises: [
    { exercise: 'Row', sets: [{ reps: 10, load: 50 }, { reps: 9, load: 50 }] },
    { exercise: 'incline bench', sets: [{ reps: 8, load: 40 }] },
    { exercise: 'pull-up', sets: [{ reps: 7 }] },
    { exercise: 'row', sets: [{ reps: 8, load: 50 }] }] });
  const d24 = sessionRow('yc/sessions/2026-10-24');
  ok(!r.err && r.json.added === 5 && r.json.set_ids.join() === 'row_1,row_2,incline-bench-press_1,pullup_1,row_3' && Object.keys(d24.data.sets).length === 5, 'several exercises go in with one call and one write: ' + (r.text || '').slice(0, 200));
  ok(r.json.session.exercises.find((x) => x.exercise_id === 'row').sets === '10@50, 9@50, 8@50' && r.json.session.exercises.find((x) => x.exercise_id === 'pullup').sets === '7', 'the reply is one short line per exercise: ' + JSON.stringify(r.json.session.exercises));
  ok(r.text.length < 420, 'and it is small: ' + r.text.length + ' characters');
  let before24 = JSON.stringify(d24.data);
  r = await call(T, 'add_sets', { date: '2026-10-24', exercises: [{ exercise: 'row', sets: [{ reps: 8, load: 50 }] }, { exercise: 'press', sets: [{ reps: 8, load: 60 }] }] });
  ok(r.err && /Several exercises fit "press"/.test(r.text) && /incline-bench-press \(Incline bench press\)/.test(r.text) && JSON.stringify(sessionRow('yc/sessions/2026-10-24').data) === before24, 'a name that fits two is asked back with both, and nothing of the call is saved: ' + r.text.slice(0, 200));
  r = await call(T, 'add_sets', { date: '2026-10-24', exercises: [{ exercise: 'Bench press', sets: [{ reps: 8, load: 60 }] }] });
  ok(!r.err && r.json.set_ids.join() === 'bench_1', 'the full name is exact, so it is taken');
  r = await call(T, 'add_sets', { date: '2026-10-24', exercises: [{ exercise: 'inclined benchpress', sets: [{ reps: 8, load: 60 }] }] });
  ok(r.err && /No exercise is called/.test(r.text) && /Closest: .*incline-bench-press/.test(r.text), 'a near miss comes back with the closest ones: ' + r.text.slice(0, 200));
  r = await call(T, 'add_sets', { date: '2026-10-24', exercises: [{ exercise: 'row', sets: [{ reps: 8, load: 50 }] }, { exercise: 'pull-up', sets: [{ load: 5 }] }] });
  ok(r.err && /Pull-up, set 1: reps are needed/.test(r.text) && JSON.stringify(sessionRow('yc/sessions/2026-10-24').data).includes('"row_3"') && !JSON.stringify(sessionRow('yc/sessions/2026-10-24').data).includes('"row_4"'), 'a wrong set in the second exercise refuses the first one too: ' + r.text.slice(0, 120));
  r = await call(T, 'add_sets', { exercise: 'row', sets: [{ reps: 8, load: 50 }] });
  const todayNl = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Amsterdam' }).format(new Date());
  ok(!r.err && r.json.session.date === todayNl && sessionRow('yc/sessions/' + todayNl), 'without a date it is today where the person lives');

  // people stay apart
  r = await call('tok.ben.x', 'remove_sets', { session_id: '2026-10-01', exercise_id: 'bench' });
  ok(r.err && sessionRow('yc/sessions/2026-10-01').data.sets.a.removed !== true, 'another person cannot reach her log');
  ok(!rows.some((x) => x.user_id === B && x.path.startsWith('yc/sessions/')), 'and adding for ben goes to ben only');
  // the database file allows exactly this: sessions written, nothing deleted
  const sql = readFileSync(new URL('../../connector.sql', import.meta.url), 'utf8');
  ok((sql.match(/path like 'yc\/sessions\/%'/g) || []).length === 3 && /no deletes[\s\S]*not public\.is_oauth_client\(\)/.test(sql), 'connector.sql opens yc/sessions for insert and update, and still refuses deletes');
}

// ---- weight steps: the person's own jump is readable, and can be set when an exercise is made
{
  const T = 'tok.anna.x';
  rowA('yc/exercises/bench').data.inc = 2.3;
  const list = (await call(T, 'list_exercises')).json;
  ok(list.find((x) => x.id === 'bench').weight_step === 2.3 && list.find((x) => x.id === 'bench').weight_step_from === 'set', 'list_exercises carries the person\'s own weight_step');
  ok(list.find((x) => x.id === 'row').weight_step === 2.5 && list.find((x) => x.id === 'row').weight_step_from === 'usual', 'without one, the usual jump is given and named as such: ' + JSON.stringify(list.find((x) => x.id === 'row')));
  ok(list.find((x) => x.id === 'pullup').weight_step === undefined && list.find((x) => x.id === 'pullup').weight_step_from === undefined, 'a bodyweight exercise has no step');
  const plan = (await call(T, 'get_plan')).json;
  ok(plan.days.find((d) => d.id === 'day-1').exercises[0].weight_step === 2.3, 'and so does the plan');
  let r = await call(T, 'create_exercise', { name: 'Hack squat', weight_step: 2.3 });
  ok(!r.err && rowA('yc/exercises/' + r.json.id).data.inc === 2.3, 'create_exercise saves the step the way the app stores it');
  r = await call(T, 'create_exercise', { name: 'Sissy squat', weight_step: -4 });
  ok(!r.err && rowA('yc/exercises/' + r.json.id).data.inc === undefined, 'a step that makes no sense is left out');
  const tl = (await rpc(T, 'tools/list')).body.result.tools;
  ok(/weight_step/.test(tl.find((t) => t.name === 'list_exercises').description) && /82\.3/.test(tl.find((t) => t.name === 'list_exercises').description), 'list_exercises says how weights go up, once');
  rowA('yc/exercises/bench').data.inc = undefined;
}

// ---- the step is learned from the log, and a plan change can say up, hold or down instead of a weight
{
  const T = 'tok.anna.x';
  {
    await call(T, 'create_exercise', { name: 'Leg press machine' });
    // recent dates: progress up holds after more than two weeks off, as the app does
    // a machine that goes in fives: 100 and 105 each used twice, one slip at 101
    await call(T, 'add_sets', { date: daysAgo(6), exercise_id: 'leg-press-machine', sets: [{ reps: 10, load: 100 }, { reps: 10, load: 100 }, { reps: 10, load: 101 }] });
    await call(T, 'add_sets', { date: daysAgo(4), exercise_id: 'leg-press-machine', sets: [{ reps: 10, load: 105 }, { reps: 10, load: 105 }, { reps: 10, load: 105 }, { reps: 9, load: 100 }, { reps: 12, load: 60, type: 'warmup' }] });
  }
  const lp = (await call(T, 'list_exercises')).json.find((x) => x.id === 'leg-press-machine');
  ok(lp.weight_step === 5 && lp.weight_step_from === 'log', 'the step comes from the weights that were lifted: ' + JSON.stringify(lp));
  const one = (over) => ({ name: 'Step day', exercises: [{ exercise_id: 'leg-press-machine', sets: 3, reps: '10', ...over }] });
  let r = await call(T, 'save_training_day', one({ progress: 'up' }));
  const dayId = r.json.day.id;
  ok(!r.err && r.json.day.exercises[0].target_kg === '110' && r.json.day.exercises[0].last_load === 105 && r.json.weights[0].target_kg === '110' && r.json.weights[0].weight_step === 5, 'up: one step over the last working weight, and the reply says so: ' + JSON.stringify(r.json.weights));
  ok(rowA('yc/templates/' + dayId).data.items[0].target === '110', 'stored as a plain target the app already understands');
  r = await call(T, 'save_training_day', { id: dayId, ...one({ progress: 'hold' }) });
  ok(!r.err && r.json.day.exercises[0].target_kg === '105', 'hold: the last working weight');
  r = await call(T, 'save_training_day', { id: dayId, ...one({ progress: 'down', target_kg: '300' }) });
  ok(!r.err && r.json.day.exercises[0].target_kg === '100', 'down: one step under it, whatever target_kg said');
  r = await call(T, 'save_training_day', { id: dayId, ...one({ progress: 'auto', target_kg: '300' }) });
  ok(!r.err && r.json.day.exercises[0].target_kg === undefined && !r.json.weights, 'auto: left to the app');
  r = await call(T, 'save_training_day', { id: dayId, ...one({ target_kg: '112' }) });
  ok(!r.err && r.json.day.exercises[0].target_kg === '110' && r.json.weights[0].asked_kg === 112, 'a weight that cannot be loaded moves to the nearest one that can: ' + JSON.stringify(r.json.weights));
  r = await call(T, 'save_training_day', { id: dayId, ...one({ target_kg: '115' }) });
  ok(!r.err && r.json.day.exercises[0].target_kg === '115' && !r.json.weights, 'a weight on the grid is kept as it is');
  // a usual step is a guess, so a number is taken as given; and with no history there is nothing to move from
  await call(T, 'create_exercise', { name: 'Face pull new' });
  r = await call(T, 'save_training_day', { id: dayId, name: 'Step day', exercises: [{ exercise_id: 'row', sets: 3, reps: '10', target_kg: '51' }, { exercise_id: 'face-pull-new', sets: 3, reps: '10', progress: 'up', target_kg: 'light' }, { exercise_id: 'pullup', sets: 3, reps: 'max', progress: 'up' }] });
  const got = r.json.day.exercises.map((x) => x.target_kg);
  ok(!r.err && got[0] === '51', 'a guessed step moves nothing: ' + got);
  ok(r.json.weights.length === 2 && r.json.weights.every((x) => /No working weight/.test(x.note)) && got[1] === 'light' && got[2] === undefined, 'no weight to move from is said, not guessed: ' + JSON.stringify(r.json.weights));
  // an assisted machine: heavier is less help
  await call(T, 'create_exercise', { name: 'Assisted dip', unit: 'assist' });
  await call(T, 'add_sets', { date: daysAgo(3), exercise_id: 'assisted-dip', sets: [{ reps: 8, load: 30 }, { reps: 8, load: 30 }, { reps: 8, load: 30 }] });
  r = await call(T, 'save_training_day', { id: dayId, name: 'Step day', exercises: [{ exercise_id: 'assisted-dip', sets: 3, reps: '8', progress: 'up' }] });
  ok(!r.err && r.json.day.exercises[0].target_kg === '25', 'up on an assisted machine takes help away: ' + r.json.day.exercises[0].target_kg);
  // small plates: a bar goes up by two of the smallest plate
  rowA('yc/exercises/bench').data.library_id = 'l04';
  rowA('yc').data.settings = { ...(rowA('yc').data.settings || {}), plates: [20, 10, 5, 0.5] };
  ok((await call(T, 'list_exercises')).json.find((x) => x.id === 'bench').weight_step === 1, 'a barbell lift steps by two of the smallest plate the person has');
  delete rowA('yc').data.settings.plates; delete rowA('yc/exercises/bench').data.library_id;
  const sd = JSON.stringify((await rpc(T, 'tools/list')).body.result.tools.find((t) => t.name === 'save_training_day'));
  ok(/no target_kg needed/.test(sd) && /held, with the reason in weights/.test(sd), 'save_training_day says the weights are worked out, and when up is held');
  const init = (await rpc(T, 'initialize', {})).body.result.instructions;
  ok(init.split(/\s+/).length <= 260 && /previous/.test(init) && /remove_sets/.test(init) && /measured/i.test(init) && /estimate/.test(init) && /pin/.test(init), 'the instructions are short and say undo, measured and estimated, units: ' + init.split(/\s+/).length + ' words');
}

// ---- meals by the words the person said: no search in between when the word can only mean one food
{
  const T = 'tok.anna.x', day = '2026-08-03';
  const dayRow = () => rows.find((x) => x.user_id === A && x.path === 'yc/food/' + day);
  let r = await call(T, 'log_meals', { date: day, meals: [{ name: 'fruit', items: [{ name: 'banaan', portion: { count: 2 } }] }] });
  const banana = r.json && r.json.matched && r.json.matched[0];
  ok(!r.err && banana.said === 'banaan' && /^nevo:/.test(banana.food) && banana.name === 'Banaan', 'a name that is exactly one food is taken, and the reply says which: ' + r.text.slice(0, 200));
  const first = Object.values(dayRow().data.entries)[0];
  ok(first.g > 0 && first.g % 2 === 0 && first.est === true, 'a count without a label is that many everyday portions, marked as a guess: ' + JSON.stringify(first).slice(0, 160));
  ok(r.text.length < 480, 'the reply is small: ' + r.text.length);
  r = await call(T, 'log_meals', { date: day, meals: [{ items: [{ name: 'banaan' }] }] });
  ok(!r.err && r.json.matched[0].name === 'Banaan' && Object.keys(dayRow().data.entries).length === 2, 'no amount at all is one everyday portion, and a food logged before is found by its word');
  const before = JSON.stringify(dayRow().data);
  r = await call(T, 'log_meals', { date: day, meals: [{ name: 'lunch', items: [{ name: 'banaan', grams: 100 }, { name: 'yoghurt', grams: 150 }, { name: 'qwertyzz', grams: 5 }] }] });
  ok(r.err && /Nothing was saved/.test(r.text) && /"yoghurt": nevo:\d+ Yoghurt/.test(r.text) && /"qwertyzz": nothing found/.test(r.text) && !/"banaan"/.test(r.text) && JSON.stringify(dayRow().data) === before, 'a word that fits several foods saves nothing and gives the closest ones with ids, all at once: ' + r.text.slice(0, 160));
  const pickId = r.text.match(/"yoghurt": (nevo:\d+)/)[1];
  r = await call(T, 'log_meals', { date: day, meals: [{ name: 'lunch', items: [{ name: 'banaan', grams: 100 }, { food: pickId, grams: 150, said: 'yoghurt' }] }] });
  ok(!r.err && r.json.matched.length === 1 && r.json.saved[0].items.length === 2, 'names and ids go together in one meal');
  r = await call(T, 'log_meals', { date: day, meals: [{ items: [{ name: 'yoghurt', grams: 200 }] }] });
  ok(!r.err && r.json.matched[0].food === pickId, 'once chosen, the word is enough next time: ' + r.text.slice(0, 200));
  r = await call(T, 'log_meals', { date: day, meals: [{ items: [{ grams: 200 }] }] });
  ok(r.err && /name or a "food" id/.test(r.text), 'a food with neither name nor id is refused');
}

// ---- connector correctness: parallel and repeated writes, names, schedule, dates, last weight, sizes
{
  const T = 'tok.cleo.x', C = 'u-cleo';
  const rowC = (path) => rows.find((x) => x.user_id === C && x.path === path);
  const dayIn = (tz, plus = 0) => new Intl.DateTimeFormat('en-CA', { timeZone: tz }).format(new Date(Date.now() + plus * 864e5));
  seed(C, 'yc', { app: 'yes-coach', profile: { goal: 'strength', days_per_week: 2, experience: 'some' }, schedule: { enabled: true, mode: 'rotation', days: ['Mon', 'Wed', 'Fri'], rotation: ['day-1', 'day-2'], per_week: 2 }, settings: { tz: 'Europe/Amsterdam', claude_plan: 'propose' }, intro_seen: true, nutrition: { kcal: 2000, protein: 120 } });
  [['squat', 'Squat', 'Legs'], ['romanian-deadlift', 'Romanian deadlift', 'Legs'], ['assisted-dips', 'Assisted dips', 'Chest', 'assist'], ['machine-chest-press', 'Machine chest press', 'Chest'],
    ['pull-up', 'Pull-up', 'Back', 'bw'], ['free-bench', 'Free weight bench press', 'Chest'], ['incline-db-bench', 'Incline dumbbell bench press', 'Chest'], ['overhead-press', 'Overhead press', 'Shoulders'],
    ['lat-pulldown', 'Lat pulldown', 'Back', 'stack'], ['shoulder-rotation', 'Full shoulder rotation', 'Shoulders'], ['curl', 'Curl', 'Arms']].forEach(([id, name, group, unit]) => seed(C, 'yc/exercises/' + id, ex(name, group, unit || 'kg')));
  seed(C, 'yc/templates/day-1', { name: 'Legs', order: 1, kind: 'Legs', focus: '', items: [{ ex: 'squat', order: 1, sets: 3, reps: '8', target: '', rest_s: 120, note: null }, { ex: 'shoulder-rotation', order: 2, sets: 2, reps: '10', target: '', rest_s: 30, note: null }, { ex: 'curl', order: 3, sets: 3, reps: '10', target: '', rest_s: 60, note: null }] });
  seed(C, 'yc/templates/day-2', { name: 'Upper', order: 2, kind: 'Push', focus: '', items: [{ ex: 'lat-pulldown', order: 1, sets: 4, reps: '10', target: '', rest_s: 90, note: null }, { ex: 'free-bench', order: 2, sets: 3, reps: '8', target: '', rest_s: 90, note: null }] });
  const sets = (path) => Object.entries(rowC(path).data.sets);
  const setCount = (path, exId) => sets(path).filter(([, st]) => st.ex === exId && !st.removed).length;
  const rpcAs = (handlerX, name, args) => handlerX(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer ' + T }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } }) })).then((x) => x.json());

  // C-01: two calls at once for one exercise keep both sets
  const [p1, p2] = await Promise.all([call(T, 'add_sets', { date: '2026-11-02', exercise_id: 'squat', sets: [{ reps: 5, load: 100 }] }), call(T, 'add_sets', { date: '2026-11-02', exercise_id: 'squat', sets: [{ reps: 6, load: 100 }] })]);
  ok(!p1.err && !p2.err && setCount('yc/sessions/2026-11-02', 'squat') === 2 && [p1.json.set_ids[0], p2.json.set_ids[0]].sort().join() === 'squat_1,squat_2' && sets('yc/sessions/2026-11-02').map(([, st]) => st.reps).sort().join() === '5,6', 'two add_sets at once for one exercise keep both sets: ' + JSON.stringify(sets('yc/sessions/2026-11-02')));
  const batch = await post(T, [1, 2, 3].map((k) => ({ jsonrpc: '2.0', id: 100 + k, method: 'tools/call', params: { name: 'add_sets', arguments: { date: '2026-11-03', exercise_id: 'squat', sets: [{ reps: k, load: 80 }] } } })));
  await batch.json();
  ok(setCount('yc/sessions/2026-11-03', 'squat') === 3, 'and so do three in one batch');

  // C-02: a retry with the same request_id adds nothing; without one, the same sets are new sets
  const asked = { date: '2026-11-04', exercise_id: 'squat', request_id: 'req-1', sets: [{ reps: 5, load: 90 }, { reps: 5, load: 90 }] };
  let r = await call(T, 'add_sets', asked);
  const again = await call(T, 'add_sets', asked);
  ok(!r.err && !again.err && again.json.already_saved === true && again.json.added === 0 && again.json.set_ids.join() === r.json.set_ids.join() && setCount('yc/sessions/2026-11-04', 'squat') === 2, 'add_sets retried with its request_id writes nothing and returns the same set_ids: ' + again.text.slice(0, 200));
  ok(sets('yc/sessions/2026-11-04').every(([, st]) => st.request_id === 'req-1'), 'the request_id is kept with the sets');
  r = await call(T, 'add_sets', { ...asked, request_id: 'req-2' });
  ok(!r.err && setCount('yc/sessions/2026-11-04', 'squat') === 4, 'another request_id is a new request');
  const plain = { date: '2026-11-05', exercise_id: 'squat', sets: [{ reps: 5, load: 90 }] };
  await call(T, 'add_sets', plain); await call(T, 'add_sets', plain);
  ok(setCount('yc/sessions/2026-11-05', 'squat') === 2, 'without request_id two identical calls are two sets, as before');

  // C-05: names
  const say = (exercise) => call(T, 'add_sets', { date: '2026-11-06', exercises: [{ exercise, sets: [{ reps: 5, load: 20 }] }] });
  const day6 = () => (rowC('yc/sessions/2026-11-06') ? sets('yc/sessions/2026-11-06').length : 0);
  for (const [said, id] of [['squats', 'squat'], ['pull ups', 'pull-up'], ['pullups', 'pull-up'], ['Pull-up', 'pull-up'], ['RDL', 'romanian-deadlift'], ['OHP', 'overhead-press'], ['romanian deadlifts', 'romanian-deadlift']]) {
    const n = day6();
    r = await say(said);
    ok(!r.err && r.json.session.exercises[0].exercise_id === id && day6() === n + 1, '"' + said + '" is ' + id + ': ' + r.text.slice(0, 160));
  }
  for (const [said, id] of [['deadlift', 'romanian-deadlift'], ['dips', 'assisted-dips'], ['chest press', 'machine-chest-press']]) {
    const n = day6();
    r = await say(said);
    ok(r.err && r.text.includes(id) && /Ask the person/.test(r.text) && /Nothing was saved/.test(r.text) && day6() === n, '"' + said + '" comes back as a question about ' + id + ', nothing saved: ' + r.text.slice(0, 200));
  }
  r = await say('bench press');
  ok(r.err && /Several exercises fit/.test(r.text), 'two benches are still asked back');
  r = await say('assisted-dips');
  ok(!r.err, 'an id is taken as it is');

  // C-10: set_schedule
  const sched = (extra) => call(T, 'set_schedule', { mode: 'rotation', weekdays: ['Mon', 'Wed', 'Fri'], day_ids: ['day-1', 'day-2'], ...extra });
  r = await sched({});
  ok(!r.err && rowC('yc').data.schedule.per_week === 2 && r.json.schedule.sessions_per_week === 2, 'without sessions_per_week the 2 a week stays: ' + r.text.slice(0, 200));
  ok(rowC('yc').data.profile.days_per_week === 2 && rowC('yc').data.schedule_before === undefined, 'About you stays 2 (it is what the schedule says), and an unchanged schedule leaves no undo copy');
  r = await sched({ sessions_per_week: 3 });
  const before3 = JSON.stringify(rowC('yc').data.schedule_before);
  ok(!r.err && rowC('yc').data.schedule_before.per_week === 2 && rowC('yc').data.profile.days_per_week === 3, 'a changed schedule keeps the one it replaced for undo, and About you follows it');
  r = await sched({ sessions_per_week: 3 });
  ok(!r.err && JSON.stringify(rowC('yc').data.schedule_before) === before3, 'sending the same schedule again does not push the original out of the undo copy');
  r = await sched({ weekdays: ['Mon', 'Wed', 'Thr'] });
  ok(r.err && /"Thr" is not a weekday/.test(r.text) && rowC('yc').data.schedule.days.join() === 'Mon,Wed,Fri', 'an unknown weekday fails and changes nothing: ' + r.text);
  r = await sched({ weekdays: ['monday', 'Thursday', 'friday'], sessions_per_week: 3 });
  ok(!r.err && rowC('yc').data.schedule.days.join() === 'Mon,Thu,Fri', 'full and lower-case weekday names are understood');
  r = await call(T, 'set_schedule', { mode: 'fixed', week: { Mon: 'day-1', Fry: 'day-2' } });
  ok(r.err && /"Fry"/.test(r.text), 'an unknown weekday in a fixed week fails too');
  r = await call(T, 'set_schedule', { mode: 'fixed', week: { Mon: 'day-1', Thu: 'day-2' } });
  ok(!r.err && rowC('yc').data.schedule.per_week == null && rowC('yc').data.schedule.days == null && rowC('yc').data.schedule.week.Thu === 'day-2' && rowC('yc').data.profile.days_per_week === 2, 'a fixed week replaces the rotation, with nothing of it left over');
  // the app saves settings between the read and the write: a patch keeps them
  {
    const h2 = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' }, async (u, i) => {
      const res = await fetch(u, i);
      if (String(u).includes('/rest/v1/docs') && /path=eq\.yc(&|$)/.test(String(u))) rowC('yc').data.settings = { ...rowC('yc').data.settings, claude_plan: 'change', sched_v: 2 };
      return res;
    });
    const j = await rpcAs(h2, 'set_schedule', { mode: 'rotation', weekdays: ['Tue', 'Thu'], day_ids: ['day-1', 'day-2'] });
    ok(!j.result.isError && rowC('yc').data.settings.claude_plan === 'change' && rowC('yc').data.settings.sched_v === 2 && rowC('yc').data.settings.tz === 'Europe/Amsterdam' && rowC('yc').data.schedule.days.join() === 'Tue,Thu', 'a settings change made in the app meanwhile is not lost: ' + JSON.stringify(rowC('yc').data.settings));
  }
  await sched({ sessions_per_week: 3 });

  // C-11: a day edited in the app after it was read here is not overwritten; what the app keeps on the day stays
  rowC('yc/templates/day-2').data.weekday = 'Tue';
  r = await call(T, 'save_training_day', { id: 'day-2', name: 'Upper', exercises: [{ exercise_id: 'free-bench', sets: 3, reps: '8' }] });
  ok(!r.err && rowC('yc/templates/day-2').data.weekday === 'Tue' && rowC('yc/templates/day-2').data.items.length === 1, 'the day is merged: a field the app keeps on it stays');
  {
    const h2 = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' }, async (u, i) => {
      const res = await fetch(u, i);
      if (String(u).includes('/rest/v1/docs') && /templates/.test(decodeURIComponent(String(u)))) rowC('yc/templates/day-2').data.name = 'Upper (app edit)';
      return res;
    });
    const j = await rpcAs(h2, 'save_training_day', { id: 'day-2', name: 'Upper', exercises: [{ exercise_id: 'free-bench', sets: 4, reps: '8' }] });
    ok(j.result.isError && /changed in the app/.test(j.result.content[0].text) && rowC('yc/templates/day-2').data.name === 'Upper (app edit)' && rowC('yc/templates/day-2').data.items[0].sets === 3, 'an app edit between the read and the write is kept, and the call says so: ' + j.result.content[0].text);
  }
  rowC('yc/templates/day-2').data.name = 'Upper';
  await call(T, 'save_training_day', { id: 'day-2', name: 'Upper', exercises: [{ exercise_id: 'lat-pulldown', sets: 4, reps: '10' }, { exercise_id: 'free-bench', sets: 3, reps: '8' }] });

  // C-12: one today, the person's own
  for (const tz of ['Pacific/Pago_Pago', 'Pacific/Kiritimati']) {
    rowC('yc').data.settings.tz = tz;
    const local = dayIn(tz);
    for (const d of [dayIn(tz, -1), local]) { const i = rows.findIndex((x) => x.user_id === C && x.path === 'yc/sessions/' + d); if (i >= 0) rows.splice(i, 1); } // the other zone's loop may have made these
    r = await call(T, 'add_sets', { date: dayIn(tz, 1), exercise_id: 'squat', sets: [{ reps: 5 }] });
    ok(r.err && /today or earlier/.test(r.text), tz + ': tomorrow there is refused: ' + r.text.slice(0, 100));
    r = await call(T, 'add_sets', { date: local, exercise_id: 'curl', sets: [{ reps: 5, load: 10 }] });
    ok(!r.err && !rowC('yc/sessions/' + local).data.finished_at, tz + ': today there is a session that is still going');
    r = await call(T, 'add_sets', { date: dayIn(tz, -1), exercise_id: 'curl', sets: [{ reps: 5, load: 10 }] });
    ok(!r.err && rowC('yc/sessions/' + dayIn(tz, -1)).data.finished_at, tz + ': yesterday there is a finished one');
    ok((await call(T, 'get_overview')).json.today === local, tz + ': get_overview says their today');
    ok((await call(T, 'get_food_day', { date: dayIn(tz, 1) })).err, tz + ': reading a food day after today is refused');
    ok((await call(T, 'get_food_day')).json.date === local, tz + ': and the default day is theirs');
  }
  rowC('yc').data.settings.tz = 'Europe/Amsterdam';
  ok((await call(T, 'log_meals', { date: dayIn('Europe/Amsterdam', 5), meals: [{ items: [{ name: 'banaan' }] }] })).err, 'meals for next week are refused');
  ok((await call(T, 'log_meals', { date: '2019-01-01', meals: [{ items: [{ name: 'banaan' }] }] })).err, 'and meals from years back');

  // C-02 for food: the same request_id twice is one entry
  const foodDay = dayIn('Europe/Amsterdam', -2);
  const meal = { date: foodDay, request_id: 'meal-1', meals: [{ items: [{ name: 'banaan' }] }] };
  r = await call(T, 'log_meals', meal);
  const r2 = await call(T, 'log_meals', meal);
  ok(!r.err && !r2.err && r2.json.already_saved === true && r2.json.saved[0].id === r.json.saved[0].id && Object.keys(rowC('yc/food/' + foodDay).data.entries).length === 1, 'log_meals retried with its request_id writes nothing: ' + r2.text.slice(0, 200));
  await call(T, 'log_meals', { ...meal, request_id: undefined }); await call(T, 'log_meals', { ...meal, request_id: undefined });
  ok(Object.keys(rowC('yc/food/' + foodDay).data.entries).length === 3, 'without request_id the same meal twice is two entries, as before');

  // C-21: choices carry their numbers; wrong arguments name the argument
  r = await call(T, 'log_meals', { date: foodDay, meals: [{ items: [{ name: 'yoghurt', grams: 100 }] }] });
  ok(r.err && /nevo:\d+ Yoghurt[^|]*\(per 100 [gml]+: \d+ kcal, [\d.]+ g protein\)/.test(r.text), 'options to choose from carry kcal and protein per 100 g: ' + r.text.slice(0, 300));
  r = await call(T, 'add_sets', { date: '2026-11-07', exercises: 'squat' });
  ok(r.err && /"exercises" has to be a list/.test(r.text), 'a text where a list belongs names the argument: ' + r.text);
  r = await call(T, 'add_sets', { date: '2026-11-07', exercises: [{ exercise: 'squat', sets: 'five' }] });
  ok(r.err && /"exercises\[0\]\.sets" has to be a list/.test(r.text), 'and the place inside it: ' + r.text);
  r = await call(T, 'get_sessions', { limit: 'many' });
  ok(r.err && /"limit" has to be a number/.test(r.text), 'a number that is not one: ' + r.text);
  r = await call(T, 'get_notes', { only_waiting: 'sure' });
  ok(r.err && /"only_waiting" has to be true or false/.test(r.text), 'a flag that is not one: ' + r.text);

  // C-18: the last weight of a ramp is not its top set
  seed(C, 'yc/sessions/2026-11-20', { date: '2026-11-20', label: 'Upper', template: 'day-2', finished_at: 1, sets: { a: { ex: 'lat-pulldown', n: 1, order: 1, kind: 'work', reps: 10, load: 45, done: true }, b: { ex: 'lat-pulldown', n: 2, order: 2, kind: 'work', reps: 10, load: 47.3, done: true }, c: { ex: 'lat-pulldown', n: 3, order: 3, kind: 'work', reps: 10, load: 52, done: true }, d: { ex: 'lat-pulldown', n: 4, order: 4, kind: 'work', reps: 5, load: 59, done: true }, e: { ex: 'free-bench', n: 1, order: 5, kind: 'work', reps: 8, load: 60, done: true }, f: { ex: 'free-bench', n: 2, order: 6, kind: 'work', reps: 8, load: 60, done: true }, g: { ex: 'free-bench', n: 3, order: 7, kind: 'work', reps: 6, load: 60, done: true } } });
  const lastLoads = async () => Object.fromEntries((await call(T, 'get_plan')).json.days.find((d) => d.id === 'day-2').exercises.map((e) => [e.exercise_id, e.last_load]));
  let ll = await lastLoads();
  ok(ll['lat-pulldown'] === 52 && ll['free-bench'] === 60, 'a ramp 45, 47.3, 52 and 5 reps at 59 for 10 reps gives 52, not 59; straight sets give their weight: ' + JSON.stringify(ll));
  rowC('yc/templates/day-2').data.items[0].reps = 'max';
  ll = await lastLoads();
  ok(ll['lat-pulldown'] === 47.3, 'with no reps to measure by it is the median working weight: ' + ll['lat-pulldown']);
  rowC('yc/templates/day-2').data.items[0].reps = '8 to 10';
  ok((await lastLoads())['lat-pulldown'] === 52, 'a range counts from its low end');
  ok(/median/.test((await rpc(T, 'tools/list')).body.result.tools.find((t) => t.name === 'get_plan').description), 'the plan description says which weight last_load is');

  // C-14 and C-20: sizes, stubs, units
  for (let d = 1; d <= 20; d += 1) {
    const date = '2026-09-' + String(d).padStart(2, '0');
    const sts = Object.fromEntries([1, 2, 3].map((k) => ['free-bench_' + k, { ex: 'free-bench', n: k, order: k, kind: 'work', reps: 8, load: 60, done: true }]));
    if (d === 5) sts['assisted-dips_1'] = { ex: 'assisted-dips', n: 1, order: 9, kind: 'work', reps: 8, load: 20, done: true };
    seed(C, 'yc/sessions/' + date, { date, label: 'Upper', template: 'day-2', finished_at: 1, sets: sts });
  }
  seed(C, 'yc/sessions/2026-09-25', { date: '2026-09-25', label: 'Upper', template: 'day-2', sets: {} });
  seed(C, 'yc/sessions/2026-09-26', { date: '2026-09-26', label: 'Upper', template: 'day-2', sets: { x: { ex: 'free-bench', n: 1, order: 1, kind: 'work', reps: 8, load: 60, done: false } } });
  r = await call(T, 'get_sessions', { from: '2026-09-01', to: '2026-09-30', limit: 60, detail: true });
  ok(!r.err && r.json.length === 16 && r.json.slice(0, 15).every((x) => x.session_id) && /Showing the 15 newest of 20 sessions/.test(r.json[15].note) && /to: 2026-09-05\./.test(r.json[15].note) && r.json[0].date === '2026-09-20', 'detail stops at 15 sessions, without the empty stubs, and says how to get the earlier ones: ' + (r.json[15] && r.json[15].note));
  const earlier = await call(T, 'get_sessions', { from: '2026-09-01', to: '2026-09-05', limit: 60, detail: true });
  ok(earlier.json.length === 5 && earlier.json[4].date === '2026-09-01', 'and asking with that date gets them');
  r = await call(T, 'get_sessions', { from: '2026-09-05', to: '2026-09-05' });
  ok(r.json[0].exercises.find((e) => e.exercise_id === 'assisted-dips').unit === 'assist' && r.json[0].exercises.find((e) => e.exercise_id === 'free-bench').unit === undefined, 'the unit is given once per exercise, only when it is not kg: ' + r.text.slice(0, 300));
  r = await call(T, 'get_sessions', { from: '2026-09-25', to: '2026-09-26' });
  ok(r.json.length === 0, 'a session with no done set is left out');
  seed(C, 'yc/myfoods/nevo-1', { food: 'nevo:1', name: 'Bread', aka: {}, n: 2, last: 1, portions: {} });
  r = await call(T, 'get_my_foods');
  ok(r.json.foods.length === 2 && r.json.foods.every((f) => !('portions' in f)) && r.json.meals.length === 0, 'an empty portions object is not sent: ' + r.text);

  // C-19: the plan check
  const chk = (await call(T, 'get_plan')).json.check;
  ok(chk && !chk.findings.some((f) => /and \d+ more/.test(f)) && !chk.findings.some((f) => /^info: (A fixed number of reps|Counted from)/.test(f)), 'the two "and N more" info lines are gone: ' + JSON.stringify(chk && chk.findings));
  ok(chk.findings.some((f) => /Full shoulder rotation looks like a warm-up/.test(f) && /Fix: save the day with warmup true/.test(f)), 'the warm-up finding says how to fix it: ' + JSON.stringify(chk && chk.findings));
}

// ---- database errors surface as tool errors, not crashes, and each class says what to do
{
  const failing = async (status) => {
    const h2 = createHandler({ url: base, anonKey: 'anon', publicUrl: PUB, siteUrl: base + '/site/' }, async (u, i) => (String(u).includes('/rest/') ? new Response('{}', { status }) : fetch(u, i)));
    const r = await h2(new Request(PUB, { method: 'POST', headers: { authorization: 'Bearer tok.anna.x' }, body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'get_plan', arguments: {} } }) }));
    const j = await r.json();
    return { status: r.status, err: j.result.isError, text: j.result.content[0].text };
  };
  let f = await failing(500);
  ok(f.status === 200 && f.err && /Try again in a minute/.test(f.text) && !/sign in/i.test(f.text), '5xx: try again in a minute: ' + f.text);
  f = await failing(401);
  ok(f.err && /Sign in to the connector again/.test(f.text), '401: sign in again: ' + f.text);
  f = await failing(403);
  ok(f.err && /does not allow this change/.test(f.text) && /app owner/.test(f.text) && !/sign in/i.test(f.text), '403: the database does not allow it, tell the app owner: ' + f.text);
  f = await failing(418);
  ok(f.err && /database said no \(418\)/.test(f.text), 'another status keeps its number');
}

// ---- which day is next, editing one day, undo for plan writes, and "up" held the way the app holds it
{
  const T = 'tok.dina.x', D = 'u-dina';
  const rowD = (path) => rows.find((x) => x.user_id === D && x.path === path);
  seed(D, 'yc', { app: 'yes-coach', settings: { tz: 'Europe/Amsterdam' }, intro_seen: true });
  seed(D, 'yc/exercises/bench', ex('Bench press', 'Chest'));
  seed(D, 'yc/exercises/press', ex('Shoulder press', 'Shoulders'));
  seed(D, 'yc/exercises/fly', ex('Chest fly', 'Chest'));
  seed(D, 'yc/exercises/dip', ex('Dip', 'Chest'));
  seed(D, 'yc/exercises/row', ex('Row', 'Back'));
  seed(D, 'yc/exercises/curl', { ...ex('Dumbbell curl', 'Arms'), inc: 2 });
  seed(D, 'yc/exercises/squat', ex('Squat', 'Legs'));
  const it = (exId, extra = {}) => ({ ex: exId, order: 1, sets: 3, reps: '8', target: '', target_at: '2026-01-01', rest_s: 90, note: null, ...extra });
  seed(D, 'yc/templates/a', { name: 'Push', order: 1, kind: 'Push', focus: 'Chest', items: [it('bench', { target: '60', note: 'Slow down', group: 'S', order: 1 }), it('press', { group: 'S', order: 2, extra_field: 'keep me' }), it('fly', { order: 3, kind: 'warmup', sets: 2 }), it('squat', { order: 4, sets: 10 })] });
  seed(D, 'yc/templates/b', { name: 'Pull', order: 2, kind: 'Pull', focus: 'Back', items: [it('row', { order: 1 })] });
  seed(D, 'yc/templates/c', { name: 'Legs', order: 3, kind: 'Legs', focus: 'Legs', items: [it('squat', { order: 1 })] });
  const did = (date, template, extra = {}) => seed(D, 'yc/sessions/' + date, { date, template, label: template, sets: { x_1: { ex: 'row', n: 1, kind: 'work', reps: 8, load: 40, done: true } }, ...extra });

  // no schedule and no log: the first day; after a logged day, the next one in the list
  let ov = (await call(T, 'get_overview')).json;
  ok(ov.next_day.id === 'a' && ov.next_day.name === 'Push' && ov.next_day.why && ov.training_days.every((d) => d.last_trained === undefined), 'no log: the first day is next, nothing trained: ' + JSON.stringify(ov.next_day));
  did('2026-11-02', 'a'); did('2026-11-04', 'b');
  ov = (await call(T, 'get_overview')).json;
  ok(ov.next_day.id === 'c' && /after Pull/.test(ov.next_day.why), 'no schedule: the day after the last one trained: ' + JSON.stringify(ov.next_day));
  ok(ov.training_days.find((d) => d.id === 'a').last_trained === '2026-11-02' && ov.training_days.find((d) => d.id === 'b').last_trained === '2026-11-04' && ov.training_days.find((d) => d.id === 'c').last_trained === undefined, 'last_trained per day');

  // a rolling week: the day trained longest ago, never-trained first, whatever the dates of the log say about the list order
  rowD('yc').data.schedule = { enabled: true, mode: 'rotation', days: ['Mon', 'Wed', 'Fri'], rotation: ['a', 'b', 'c'] };
  ov = (await call(T, 'get_overview')).json;
  ok(ov.next_day.id === 'c' && /not trained yet/.test(ov.next_day.why), 'rotation: a day not trained yet comes first: ' + JSON.stringify(ov.next_day));
  did('2026-11-06', 'c'); did('2026-11-09~day-1', 'a', { date: '2026-11-09' });
  ov = (await call(T, 'get_overview')).json;
  ok(ov.next_day.id === 'b' && /2026-11-04/.test(ov.next_day.why), 'rotation: Push, Pull, Legs, Push: Pull was trained longest ago: ' + JSON.stringify(ov.next_day));
  // a session with nothing ticked does not count as trained
  seed(D, 'yc/sessions/2026-11-11', { date: '2026-11-11', template: 'b', sets: { x_1: { ex: 'row', n: 1, kind: 'work', reps: 8, load: 40, done: false } } });
  ok((await call(T, 'get_overview')).json.next_day.id === 'b', 'rotation: an empty session does not count');
  // the same rule as the app after a day was given another workout (schedhist.js): the order goes on from it, or the two trade places
  seed(D, 'yc/weeks/2026-11-09', { week: '2026-11-09', moves: { 'repl:b@2026-11-12': '2026-11-12' }, adds: { '2026-11-12': ['c'] } });
  did('2026-11-12', 'c');
  ov = (await call(T, 'get_overview')).json;
  ok(ov.next_day.id === 'a' && /after Legs/.test(ov.next_day.why), 'rotation: Legs replaced Pull, so Push follows Legs: ' + JSON.stringify(ov.next_day));
  rowD('yc').data.settings = Object.assign({}, rowD('yc').data.settings, { on_replace: 'swap' });
  did('2026-11-13', 'a');
  ov = (await call(T, 'get_overview')).json;
  ok(ov.next_day.id === 'b', 'rotation, swap: Push as planned, then Pull on the day of Legs: ' + JSON.stringify(ov.next_day));
  delete rowD('yc').data.settings.on_replace;

  // a fixed week: today's weekday has its day, unless it is already done
  const today = (await call(T, 'get_overview')).json.today;
  const dowIdx = (new Date(today + 'T00:00:00Z').getUTCDay() + 6) % 7;
  const names = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const week = Object.fromEntries(names.map((w, i) => [w, ['a', 'b', 'c'][i % 3]]));
  rowD('yc').data.schedule = { enabled: true, mode: 'fixed', week };
  ov = (await call(T, 'get_overview')).json;
  ok(ov.next_day.id === week[names[dowIdx]] && /today/.test(ov.next_day.why), 'fixed: the day for today: ' + JSON.stringify(ov.next_day));
  did(today, 'a');
  ov = (await call(T, 'get_overview')).json;
  ok(ov.next_day.id === week[names[(dowIdx + 1) % 7]] && /Next in the week/.test(ov.next_day.why), 'fixed: today is done, the next weekday follows: ' + JSON.stringify(ov.next_day));
  rows.splice(rows.findIndex((x) => x.user_id === D && x.path === 'yc/sessions/' + today), 1);
  delete rowD('yc').data.schedule;

  // ---- edit_training_day: one change, the rest of the day untouched, and previous undoes it
  const before = JSON.stringify(rowD('yc/templates/a').data);
  let r = await call(T, 'edit_training_day', { day_id: 'a', rename: 'Push day', add: [{ exercise_id: 'curl', sets: 3, reps: '8 to 12', position: 2 }], remove: ['Chest fly'], set: [{ exercise_id: 'bench', target_kg: '62.5', note: 'Pause on the chest' }], replace: [{ from: 'press', to: 'row' }] });
  ok(!r.err && r.json.saved && r.json.day.name === 'Push day', 'edit: saved: ' + r.text.slice(0, 300));
  let items = rowD('yc/templates/a').data.items;
  ok(items.map((x) => x.ex).join() === 'bench,curl,row,squat' && items.map((x) => x.order).join() === '1,2,3,4', 'edit: exercises in the new order, renumbered: ' + items.map((x) => x.ex));
  ok(items[0].target === '62.5' && items[0].note === 'Pause on the chest' && items[0].sets === 3 && items[0].reps === '8' && items[0].rest_s === 90, 'set changes only what was given');
  ok(items[2].ex === 'row' && items[2].sets === 3 && items[2].target === '' && items[2].extra_field === undefined, 'replace: sets, reps and rest stay; a target from another body part does not');
  ok(items[3].sets === 10, 'an exercise that was not touched keeps even a set count above 8 (the app allows 12)');
  ok(!r.json.notes, 'no target on the replaced exercise: no note');
  ok(r.json.previous && r.json.previous.id === 'a' && r.json.previous.exercises.length === 4 && r.json.previous.exercises[0].superset === 'S' && r.json.previous.exercises[2].warmup === true, 'previous is the day as it was');
  // undo: previous goes back into save_training_day as it is
  r = await call(T, 'edit_training_day', { day_id: 'a', set: [{ exercise_id: 'bench', sets: 4 }] });
  const prev = r.json.previous;
  ok(!r.err && prev.exercises[0].sets === 3, 'previous of the second change is the first result');
  r = await call(T, 'save_training_day', { ...prev, id: 'a' });
  ok(!r.err && r.json.previous.exercises[0].sets === 4, 'save_training_day returns previous too: ' + r.text.slice(0, 300));
  items = rowD('yc/templates/a').data.items;
  ok(items.map((x) => x.ex).join() === 'bench,curl,row,squat' && items[0].sets === 3 && items[0].target === '62.5', 'sending previous back restores the day');

  // replace keeps a target for the same body part; and warm-up marks and supersets stay on what was not touched
  rowD('yc/templates/a').data = JSON.parse(before);
  r = await call(T, 'edit_training_day', { day_id: 'a', replace: [{ from: 'bench', to: 'dip' }] });
  items = rowD('yc/templates/a').data.items;
  ok(!r.err && items[0].ex === 'dip' && items[0].target === '60' && items[0].target_at === '2026-01-01' && items[0].group === 'S', 'replace within the same body part keeps the target: ' + r.text.slice(0, 200));
  ok(items[1].ex === 'press' && items[1].extra_field === 'keep me' && items[2].kind === 'warmup', 'the other exercises are as they were, field for field');
  rowD('yc/templates/a').data = JSON.parse(before);
  r = await call(T, 'edit_training_day', { day_id: 'a', replace: [{ from: 'Bench press', to: 'Row' }] });
  ok(!r.err && rowD('yc/templates/a').data.items[0].target === '' && /Target cleared for Row/.test(r.json.notes[0]), 'replace with another body part clears the target and says so: ' + r.text.slice(0, 200));
  rowD('yc/templates/a').data = JSON.parse(before);
  // refused: nothing is saved
  for (const [args, re] of [[{ day_id: 'zz', rename: 'x' }, /Unknown day id/], [{ day_id: 'a' }, /Nothing to change/], [{ day_id: 'a', remove: ['row'] }, /not in Push/], [{ day_id: 'a', set: [{ exercise_id: 'bench', sets: 13 }] }, /sets has to be/], [{ day_id: 'a', remove: ['bench', 'press', 'fly', 'squat'] }, /at least one exercise/], [{ day_id: 'a', add: [{ exercise_id: 'curl', sets: 3 }] }, /reps is needed/]]) {
    r = await call(T, 'edit_training_day', args);
    ok(r.err && re.test(r.text) && JSON.stringify(rowD('yc/templates/a').data) === before, 'refused with nothing saved: ' + JSON.stringify(args) + ' ' + r.text.slice(0, 120));
  }
  // removing one of two supersetted exercises leaves no lone label
  r = await call(T, 'edit_training_day', { day_id: 'a', remove: ['press'] });
  ok(!r.err && rowD('yc/templates/a').data.items.every((x) => !x.group), 'a superset label left alone is dropped');
  rowD('yc/templates/a').data = JSON.parse(before);

  // ---- set_schedule says what it replaced
  r = await call(T, 'set_schedule', { mode: 'rotation', weekdays: ['Mon', 'Thu'], day_ids: ['a', 'b'], sessions_per_week: 2 });
  ok(!r.err && r.json.previous === undefined, 'no schedule before: no previous');
  r = await call(T, 'set_schedule', { mode: 'fixed', week: { Mon: 'a', Fri: 'c' } });
  ok(!r.err && r.json.previous.mode === 'rotation' && r.json.previous.weekdays.join() === 'Mon,Thu' && r.json.previous.day_ids.join() === 'a,b' && r.json.previous.sessions_per_week === 2, 'previous schedule in the shape set_schedule takes: ' + JSON.stringify(r.json.previous));
  r = await call(T, 'set_schedule', r.json.previous);
  ok(!r.err && r.json.schedule.mode === 'rotation' && r.json.previous.mode === 'fixed' && r.json.previous.week.Fri === 'c', 'sending previous back restores it');

  // ---- progress up follows the app: held for a big jump and for sets close to failure, with the reason
  await call(T, 'add_sets', { date: daysAgo(3), exercise_id: 'curl', sets: [{ reps: 12, load: 8 }, { reps: 12, load: 8 }, { reps: 12, load: 8 }] });
  r = await call(T, 'save_training_day', { name: 'Arms', exercises: [{ exercise_id: 'curl', sets: 3, reps: '8 to 12', progress: 'up' }] });
  ok(!r.err && r.json.day.exercises[0].target_kg === '8' && r.json.weights[0].held === true && /big one/.test(r.json.weights[0].why), 'a big jump (8 to 10 kg) is held and asked for more reps: ' + JSON.stringify(r.json.weights));
  await call(T, 'add_sets', { date: daysAgo(2), exercise_id: 'bench', sets: [{ reps: 8, load: 60, rir: 0 }, { reps: 8, load: 60, rir: 0 }, { reps: 8, load: 60, rir: 1 }] });
  r = await call(T, 'save_training_day', { name: 'Hard', exercises: [{ exercise_id: 'bench', sets: 3, reps: '8', progress: 'up' }] });
  ok(!r.err && r.json.day.exercises[0].target_kg === '60' && r.json.weights[0].held === true && /close to failure/.test(r.json.weights[0].why), 'sets close to failure: up is held: ' + JSON.stringify(r.json.weights));
  await call(T, 'add_sets', { date: daysAgo(1), exercise_id: 'squat', sets: [{ reps: 8, load: 100 }, { reps: 8, load: 100 }, { reps: 8, load: 100 }, { reps: 8, load: 102.5 }] });
  r = await call(T, 'save_training_day', { name: 'Legs two', exercises: [{ exercise_id: 'squat', sets: 3, reps: '8', progress: 'up' }] });
  ok(!r.err && r.json.weights[0].held === undefined && Number(r.json.day.exercises[0].target_kg) > 100, 'an easy week still goes up: ' + JSON.stringify(r.json.weights));
}

// ---- protocol versions, structuredContent, build stamp
{
  const T = 'tok.anna.x';
  let r = await rpc(T, 'initialize', { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 't', version: '1' } });
  ok(r.body.result.protocolVersion === '2025-11-25' && r.body.result.capabilities.tools && /^\d{4}-\d\d-\d\d\.\d+$/.test(r.body.result.serverInfo.version), '2025-11-25 is answered with itself, and serverInfo.version is a build stamp: ' + r.body.result.serverInfo.version);
  r = await rpc(T, 'initialize', { protocolVersion: '2031-01-01' });
  ok(r.body.result.protocolVersion === '2025-11-25', 'an unknown future version is answered with the newest this server speaks');
  const list = await rpc(T, 'tools/list');
  ok(list.body.result.tools.some((t) => t.name === 'edit_training_day'), 'tools/list has the new tool');
  const res = await rpc(T, 'tools/call', { name: 'get_overview', arguments: {} });
  const sc = res.body.result.structuredContent;
  ok(sc && sc.today && JSON.stringify(sc) === JSON.stringify(JSON.parse(res.body.result.content[0].text)), 'structuredContent is the same object as the text');
  const arr = await rpc(T, 'tools/call', { name: 'list_exercises', arguments: {} });
  ok(Array.isArray(arr.body.result.structuredContent.items), 'a list result is wrapped in an object for structuredContent');
  const bad = await rpc(T, 'tools/call', { name: 'get_plan', arguments: 'x' });
  ok(bad.body.result.isError && bad.body.result.structuredContent === undefined, 'an error has no structuredContent');
}

// ---- body weight: get_overview reads yc/body/<date> = { kg }, the latest, the change over about 4 weeks and recent entries; nothing writes it
{
  const A2 = 'u-anna', E = 'u-eve';
  seed(A2, 'yc/body/' + daysAgo(40), { kg: 86 });
  seed(A2, 'yc/body/' + daysAgo(30), { kg: 85 });
  seed(A2, 'yc/body/' + daysAgo(2), { kg: 83.4 });
  seed(A2, 'yc/body/' + daysAgo(1), { kg: 83 });
  seed(A2, 'yc/body/notadate', { kg: 70 }); // not a day: left out
  seed(A2, 'yc/body/' + daysAgo(3), { kg: 'heavy' }); // not a number: left out
  seed('u-ben', 'yc/body/' + daysAgo(1), { kg: 99 });
  const o = (await call('tok.anna.x', 'get_overview')).json;
  const bw = o.body_weight;
  ok(bw && bw.latest_kg === 83 && bw.date === daysAgo(1), 'overview: the latest weight and its date: ' + JSON.stringify(bw));
  ok(bw.change_kg === -2 && bw.since === daysAgo(30), 'overview: the change against the entry nearest to 4 weeks before the latest: ' + JSON.stringify(bw));
  ok(bw.recent.length === 4 && bw.recent[0].date === daysAgo(1) && bw.recent[3].kg === 86 && !JSON.stringify(bw).includes('heavy'), 'overview: recent entries newest first, bad ones left out');
  ok(!JSON.stringify(o.body_weight).includes('99'), 'overview: no weight of another person');
  ok((await call('tok.ben.x', 'get_overview')).json.body_weight.latest_kg === 99, 'overview: each person their own');
  // only two weeks of entries: the change says since when
  seed(E, 'yc', { profile: { weight_kg: 60 } });
  seed(E, 'yc/body/' + daysAgo(15), { kg: 61.5 });
  seed(E, 'yc/body/' + daysAgo(0), { kg: 60.2 });
  const ev = (await call('tok.eve.x', 'get_overview')).json.body_weight;
  ok(ev.change_kg === -1.3 && ev.since === daysAgo(15), 'overview: fewer than 3 weeks logged: the change since the oldest entry a week or more back: ' + JSON.stringify(ev));
  rows.splice(rows.findIndex((r) => r.user_id === E && r.path === 'yc/body/' + daysAgo(15)), 1);
  const one = (await call('tok.eve.x', 'get_overview')).json.body_weight;
  ok(one.latest_kg === 60.2 && one.change_kg === undefined && one.since === undefined, 'overview: one recent entry: no change');
  rows.splice(0, rows.length, ...rows.filter((r) => !(r.user_id === E && r.path.startsWith('yc/body/'))));
  ok((await call('tok.eve.x', 'get_overview')).json.body_weight === undefined, 'overview: none logged: no body_weight');
  const init = (await rpc('tok.anna.x', 'initialize', {})).body.result.instructions;
  ok(/body weight/.test(init), 'the instructions say get_overview has the body weight');
  const tools = (await rpc('tok.anna.x', 'tools/list')).body.result.tools;
  ok(!tools.some((t) => /body|weight/.test(t.name)), 'no tool writes body weight');
}

// ---- review pass: ids that are not ours, paging by date, a second session on one date, schedule and day names
{
  const T = 'tok.finn.x', F = 'u-finn';
  seed(F, 'yc', { app: 'yes-coach', schedule: { enabled: false }, settings: { tz: 'UTC' } });
  seed(F, 'yc/exercises/bench', ex('Bench press', 'Chest'));
  seed(F, 'yc/templates/day-1', { name: 'Push', order: 1, kind: 'Push', focus: '', items: [{ ex: 'bench', order: 1, sets: 3, reps: '8', target: '', rest_s: 90, note: null }] });
  seed(F, 'yc/templates/day-2', { name: 'Pull', order: 2, kind: 'Pull', focus: '', items: [{ ex: 'bench', order: 1, sets: 3, reps: '8', target: '', rest_s: 90, note: null }] });
  let r = await call(T, 'add_sets', { date: '2026-02-01', exercise: 'constructor', sets: [{ reps: 5, load: 50 }] });
  ok(r.err && /No exercise is called/.test(r.text), 'an exercise id that is an object property is unknown: ' + r.text);
  r = await call(T, 'edit_training_day', { day_id: 'toString', rename: 'X' });
  ok(r.err && /Unknown day id/.test(r.text), 'a day id that is an object property is unknown');
  r = await call(T, 'create_exercise', { name: 'Constructor' });
  ok(!r.err && r.json.id === 'constructor' && r.json.created, 'an exercise may be called constructor: ' + r.text);
  // dates that do not exist
  r = await call(T, 'get_sessions', { from: '2026-02-30' });
  ok(r.err && /real day/.test(r.text), 'get_sessions: impossible from date refused: ' + r.text);
  r = await call(T, 'get_notes', { date: '2026-13-01' });
  ok(r.err && /real day/.test(r.text), 'get_notes: impossible date refused');
  {
    // an unanswered note behind 250 newer answered ones, and a dated note far back, are still found
    const U = 'tok.gus.x';
    const many = Array.from({ length: 250 }, (_, i) => ({ path: 'yc/notes/2026-11-' + String(1 + (i % 28)).padStart(2, '0') + '_x' + String(i).padStart(3, '0'), data: { date: '2026-11-01', text: 'n' + i, reply: 'ok', status: 'done' } }));
    [...many, { path: 'yc/notes/2026-01-05_old', data: { date: '2026-01-05', text: 'old one', status: 'new' } }].forEach((x) => seed('u-gus', x.path, x.data));
    r = await call(U, 'get_notes');
    ok(!r.err && r.json.length === 1 && r.json[0].text === 'old one', 'get_notes: an old waiting note behind 250 answered ones: ' + r.text);
    r = await call(U, 'get_notes', { only_waiting: false, date: '2026-01-05' });
    ok(!r.err && r.json.length === 1, 'get_notes: a dated note far back');
    r = await call(U, 'get_notes', { only_waiting: false, limit: 100 });
    ok(!r.err && r.json.length === 100 && new Set(r.json.map((x) => x.note_id)).size === 100, 'get_notes: a full page, no repeats');
  }
  // paging with detail never skips or repeats a session that shares a date
  const set = { a: { ex: 'bench', n: 1, order: 1, kind: 'work', reps: 5, load: 50, done: true } };
  for (let d = 20; d >= 7; d -= 1) seed(F, 'yc/sessions/2026-03-' + String(d).padStart(2, '0'), { date: '2026-03-' + String(d).padStart(2, '0'), template: 'day-1', sets: set });
  seed(F, 'yc/sessions/2026-03-06', { date: '2026-03-06', template: 'day-1', sets: set });
  seed(F, 'yc/sessions/2026-03-06~day-2', { date: '2026-03-06', template: 'day-2', sets: set });
  seed(F, 'yc/sessions/2026-03-05', { date: '2026-03-05', template: 'day-1', sets: set });
  const p1 = (await call(T, 'get_sessions', { limit: 60, detail: true })).json;
  const note = p1[p1.length - 1].note;
  const to = (note.match(/to: (\d{4}-\d{2}-\d{2})/) || [])[1];
  ok(p1.length === 15 && to === '2026-03-06', 'page one stops before the shared date and names it: ' + p1.length + ' ' + note);
  const p2 = (await call(T, 'get_sessions', { limit: 60, detail: true, to })).json;
  const ids = [...p1.slice(0, -1), ...p2].map((x) => x.session_id);
  ok(ids.length === 17 && new Set(ids).size === 17 && ids.includes('2026-03-06~day-2') && ids.includes('2026-03-06'), 'both pages together hold every session once: ' + ids.length);
  // a session_id alone names the date; a day that is not the one already logged is a second session
  r = await call(T, 'add_sets', { session_id: '2026-02-10~day-2', exercise: 'bench', sets: [{ reps: 5, load: 40 }] });
  ok(!r.err && r.json.session.session_id === '2026-02-10~day-2' && r.json.session.date === '2026-02-10', 'add_sets: session_id without date: ' + r.text);
  r = await call(T, 'add_sets', { date: '2026-02-11', day_id: 'day-1', exercise: 'bench', sets: [{ reps: 5, load: 40 }] });
  ok(!r.err && r.json.session.session_id === '2026-02-11', 'add_sets: first session of the date');
  r = await call(T, 'add_sets', { date: '2026-02-11', day_id: 'day-2', exercise: 'bench', sets: [{ reps: 6, load: 40 }] });
  ok(!r.err && r.json.session.session_id === '2026-02-11~day-2' && r.json.session.day === 'Pull', 'add_sets: another day on the same date is a second session: ' + r.text);
  r = await call(T, 'add_sets', { date: '2026-02-11', day_id: 'day-1', exercise: 'bench', sets: [{ reps: 7, load: 40 }] });
  ok(!r.err && r.json.session.session_id === '2026-02-11' && r.json.session.exercises[0].sets.split(',').length === 2, 'add_sets: the first day goes on in its own session');
  // schedule
  r = await call(T, 'set_schedule', { mode: 'rotation', weekdays: ['Mon', 'Wed'], day_ids: ['day-1', 'day-2'], sessions_per_week: 4 });
  ok(r.err && /only 2 weekdays/.test(r.text) && !rows.some((x) => x.user_id === F && x.path === 'yc' && x.data.schedule.enabled), 'set_schedule: more sessions than weekdays refused, nothing saved: ' + r.text);
  // a retry of a new day does not make a second one
  r = await call(T, 'save_training_day', { name: 'Legs', exercises: [{ exercise_id: 'bench', sets: 3, reps: '5' }] });
  ok(!r.err && r.json.created, 'a new day');
  const legs = r.json.day.id, days0 = rows.filter((x) => x.user_id === F && x.path.startsWith('yc/templates/')).length;
  r = await call(T, 'save_training_day', { name: 'legs', exercises: [{ exercise_id: 'bench', sets: 3, reps: '5' }] });
  ok(r.err && r.text.includes('already exists (id ' + legs + ')') && rows.filter((x) => x.user_id === F && x.path.startsWith('yc/templates/')).length === days0, 'save_training_day: same name again is refused with the id: ' + r.text);
  r = await call(T, 'save_meal', { name: 'x', items: [{ food: '' }] });
  ok(r.err && /like "nevo:123"/.test(r.text), 'a food without an id says what to send: ' + r.text);
}

// ---- the schedule history and the partial rule where the connector writes (schedhist.js)
{
  const T = 'tok.hal.x', H = 'u-hal';
  const rowH = (path) => rows.find((x) => x.user_id === H && x.path === path);
  const todayH = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Amsterdam' }).format(new Date());
  const item = (exId, sets, extra = {}) => ({ ex: exId, order: 1, sets, reps: '8', target: '', rest_s: 90, note: null, ...extra });
  // no schedule: each training day falls on its own weekday. The history says Monday only; a Wednesday day exists that it does not know of
  seed(H, 'yc', { app: 'yes-coach', profile: {}, settings: { tz: 'Europe/Amsterdam' }, intro_seen: true, sched_hist: { '2026-01-05': { v: 1, mode: 'fixed', days: ['Mon'], src: 'initial', at: 1 } } });
  seed(H, 'yc/exercises/bench', ex('Bench press', 'Chest'));
  seed(H, 'yc/exercises/row', ex('Row', 'Back'));
  seed(H, 'yc/templates/day-1', { name: 'Push', order: 1, kind: 'Push', focus: '', weekday: 'Monday', items: [item('bench', 3)] });
  seed(H, 'yc/templates/day-2', { name: 'Pull', order: 2, kind: 'Pull', focus: '', weekday: 'Wednesday', items: [item('row', 4), item('bench', 2, { kind: 'warmup', order: 2 })] });
  let r = await call(T, 'save_training_day', { id: 'day-1', name: 'Push', exercises: [{ exercise_id: 'bench', sets: 4, reps: '8' }] });
  let hk = Object.keys(rowH('yc').data.sched_hist).sort();
  ok(!r.err && hk.join() === '2026-01-05,' + todayH, 'a day written through the connector brings the history up to date, dated today: ' + hk.join());
  ok(rowH('yc').data.sched_hist[todayH].days.join() === 'Mon,Wed' && rowH('yc').data.sched_hist[todayH].src === 'connector', 'it holds what the training days ask now: ' + JSON.stringify(rowH('yc').data.sched_hist[todayH]));
  ok(rowH('yc').data.sched_hist['2026-01-05'].days.join() === 'Mon' && rowH('yc').data.sched_hist['2026-01-05'].at === 1, 'and the earlier entry is as it was');
  const at1 = rowH('yc').data.sched_hist[todayH].at;
  r = await call(T, 'edit_training_day', { day_id: 'day-2', rename: 'Pull day' });
  ok(!r.err && Object.keys(rowH('yc').data.sched_hist).length === 2 && rowH('yc').data.sched_hist[todayH].at === at1, 'a day edited with nothing changed in the week adds no entry and restamps none');
  r = await call(T, 'save_training_day', { name: 'Core', exercises: [{ exercise_id: 'bench', sets: 3, reps: '8' }] });
  ok(!r.err && Object.keys(rowH('yc').data.sched_hist).length === 2, 'a new day with no weekday adds no entry either');
  // an account that never had a history gets its first entry from the first day written
  seed('u-hal2', 'yc', { app: 'yes-coach', profile: {}, settings: { tz: 'Europe/Amsterdam' }, intro_seen: true });
  seed('u-hal2', 'yc/exercises/bench', ex('Bench press', 'Chest'));
  seed('u-hal2', 'yc/templates/day-1', { name: 'Push', order: 1, kind: 'Push', focus: '', weekday: 'Tuesday', items: [item('bench', 3)] });
  r = await call('tok.hal2.x', 'edit_training_day', { day_id: 'day-1', rename: 'Push day' });
  const h2 = rows.find((x) => x.user_id === 'u-hal2' && x.path === 'yc').data.sched_hist;
  ok(!r.err && h2 && Object.keys(h2).join() === todayH && h2[todayH].src === 'initial' && h2[todayH].days.join() === 'Tue', 'the first entry of an account without history: ' + JSON.stringify(h2));

  // a workout logged for a training day carries the working sets the day planned (plan_sets), so one set of nine is partial and a
  // later change of the plan never reclassifies it. Counted as the app's sessionTally does: the rows of a warm-up item of the day are
  // in the number (4 row + 2 warm-up bench); only a row of a working item logged as a warm-up is taken off
  r = await call(T, 'add_sets', { date: '2026-02-02', day_id: 'day-2', exercise_id: 'row', sets: [{ reps: 8, load: 40 }] });
  ok(!r.err && rowH('yc/sessions/2026-02-02').data.plan_sets === 6, 'a new session from a training day records the rows the app counts, warm-up item included: ' + JSON.stringify(rowH('yc/sessions/2026-02-02').data.plan_sets));
  await call(T, 'save_training_day', { id: 'day-2', name: 'Pull day', exercises: [{ exercise_id: 'row', sets: 8, reps: '8' }] });
  r = await call(T, 'add_sets', { date: '2026-02-02', exercise_id: 'row', sets: [{ reps: 8, load: 40 }] });
  ok(!r.err && rowH('yc/sessions/2026-02-02').data.plan_sets === 6, 'adding sets later, or changing the day, leaves it as it was');
  seed(H, 'yc/templates/day-4', { name: 'Back', order: 4, kind: 'Pull', focus: '', items: [item('row', 4, { order: 1 })] });
  r = await call(T, 'add_sets', { date: '2026-02-04', day_id: 'day-4', exercise_id: 'row', sets: [{ reps: 10, load: 20, type: 'warmup' }, { reps: 8, load: 40 }] });
  ok(!r.err && rowH('yc/sessions/2026-02-04').data.plan_sets === 3, 'a row of a working item logged as a warm-up is not a planned working set: ' + JSON.stringify(rowH('yc/sessions/2026-02-04').data.plan_sets));
  r = await call(T, 'add_sets', { date: '2026-02-03', exercise_id: 'row', sets: [{ reps: 8, load: 40 }] });
  ok(!r.err && !('plan_sets' in rowH('yc/sessions/2026-02-03').data), 'a session with no training day plans nothing: no plan_sets');
}

// ---- the plan: two changes at once, undo, an exercise once a day, new ids, empty values
{
  const T = 'tok.ivy.x', I = 'u-ivy';
  const rowI = (path) => rows.find((x) => x.user_id === I && x.path === path);
  const day1 = () => rowI('yc/templates/day-1').data, day3 = () => rowI('yc/templates/day-3').data;
  const todayI = new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Amsterdam' }).format(new Date());
  seed(I, 'yc', { app: 'yes-coach', profile: {}, settings: { tz: 'Europe/Amsterdam' }, intro_seen: true });
  for (const [id, name, group] of [['bench', 'Bench press', 'Chest'], ['row', 'Row', 'Back'], ['lat', 'Lateral raise', 'Shoulders'], ['curl', 'Curl', 'Arms'], ['squat', 'Squat', 'Legs']]) seed(I, 'yc/exercises/' + id, ex(name, group));
  const long = 'Elbows in. '.repeat(15).trim(); // the app has no limit on a note
  const items0 = [
    { ex: 'bench', order: 1, sets: 3, reps: '8', target: '61', target_at: '2026-11-23', rest_s: 700, note: long },
    { ex: 'row', order: 2, sets: 3, reps: '10', target: '', note: null },
  ];
  seed(I, 'yc/templates/day-1', { name: 'Push', order: 1, kind: 'Push', items: items0, weekday: 'Monday' });
  seed(I, 'yc/templates/day-2', { name: 'Pull', order: 2, kind: 'Pull', focus: 'Back', items: [{ ex: 'row', order: 1, sets: 3, reps: '8', target: '', rest_s: 90, note: null }] });
  seed(I, 'yc/templates/day-3', { name: 'Mix', order: 3, kind: 'Other', focus: '', items: [{ ex: 'bench', order: 1, sets: 3, reps: '8', target: '55', target_at: '2026-11-23', rest_s: 120, note: 'Slow down' }, { ex: 'row', order: 2, sets: 3, reps: '8', target: '', target_at: '2026-11-23', rest_s: 90, note: null }], weekday: 'Friday' });
  for (const k of [3, 6]) seed(I, 'yc/sessions/' + daysAgo(k), { date: daysAgo(k), template: 'day-1', finished_at: 1, sets: { bench_1: { ex: 'bench', n: 1, order: 1, kind: 'work', reps: 8, load: k === 3 ? 60 : 57.5, done: true }, bench_2: { ex: 'bench', n: 2, order: 2, kind: 'work', reps: 8, load: k === 3 ? 60 : 57.5, done: true } } });
  const start = JSON.parse(JSON.stringify(day1())), start3 = JSON.parse(JSON.stringify(day3()));
  const restore = () => { for (const [id, d] of [['day-1', start], ['day-3', start3]]) Object.assign(rowI('yc/templates/' + id), { data: JSON.parse(JSON.stringify(d)), updated_at: stamp() }); };

  // two edits of one day at the same moment: both land, on top of each other
  let two = await Promise.all([call(T, 'edit_training_day', { day_id: 'day-3', set: [{ exercise_id: 'bench', sets: 5 }] }), call(T, 'edit_training_day', { day_id: 'day-3', add: [{ exercise_id: 'lat', sets: 3, reps: '12' }] })]);
  ok(two.every((x) => !x.err) && day3().items.map((x) => x.ex + x.sets).join() === 'bench5,row3,lat3', 'two edits of a day sent together: neither is lost: ' + day3().items.map((x) => x.ex + x.sets) + ' ' + two.map((x) => x.text.slice(0, 120)).join(' | '));
  ok(day3().weekday === 'Friday', 'and what the app keeps on the day stays');
  // the whole day sent twice at the same moment: one is saved, the other is refused, not silently replaced
  restore();
  const whole = (id, sets) => call(T, 'save_training_day', { id: 'day-3', name: 'Mix', exercises: [{ exercise_id: id, sets, reps: '8' }] });
  two = await Promise.all([whole('bench', 4), whole('squat', 6)]);
  const won = two.find((x) => !x.err), lost = two.find((x) => x.err);
  ok(won && lost && /changed in the app or by another call .*Read the plan again.*Nothing was saved/.test(lost.text) && day3().items.length === 1 && day3().items[0].ex === won.json.day.exercises[0].exercise_id, 'a whole day sent by two calls at once: the second is told to read again: ' + two.map((x) => x.text.slice(0, 140)).join(' | '));

  // undo: previous sent back as it is gives the day back as it was, field for field
  restore();
  let r = await call(T, 'save_training_day', { id: 'day-1', name: 'Push', focus: 'Chest day', exercises: [{ exercise_id: 'bench', sets: 3, reps: '8', target_kg: '80' }, { exercise_id: 'row', sets: 3, reps: '10', warmup: true }] });
  ok(!r.err && day1().focus === 'Chest day' && day1().items[1].kind === 'warmup', 'a change with a focus, a target and a warm-up mark');
  r = await call(T, 'save_training_day', r.json.previous);
  const back = (d) => JSON.stringify(jsonb({ ...d, focus: d.focus || '', items: d.items.map((x) => ({ ...x, note: x.note || null })) }));
  ok(!r.err && back(day1()) === back(start), 'undo gives back the focus, the target with its date, the warm-up mark, the long note and the long rest: ' + r.text.slice(0, 200) + ' ' + back(day1()));
  // a value that is not sent is not checked either, and stays as it is
  r = await call(T, 'edit_training_day', { day_id: 'day-1', set: [{ exercise_id: 'bench', sets: 4 }] });
  ok(!r.err && day1().items[0].sets === 4 && day1().items[0].note === long && day1().items[0].rest_s === 700 && day1().items[0].target === '61' && day1().items[0].target_at === '2026-11-23', 'an exercise with a long note and rest from the app can have its sets changed: ' + r.text.slice(0, 200));
  ok((await call(T, 'edit_training_day', { day_id: 'day-1', set: [{ exercise_id: 'bench', note: long }] })).err, 'a long note that is sent is still refused');
  r = await call(T, 'edit_training_day', { day_id: 'day-1', replace: [{ from: 'bench', to: 'squat' }] });
  ok(!r.err && day1().items[0].ex === 'squat' && day1().items[0].note === long && day1().items[0].rest_s === 700, 'and swapped for another');
  // a day of the app that holds an exercise twice: an undo is not refused for it
  rowI('yc/templates/day-1').data.items = [...items0, { ...items0[0], order: 3, reps: '5' }]; rowI('yc/templates/day-1').updated_at = stamp();
  r = await call(T, 'edit_training_day', { day_id: 'day-1', rename: 'Push A' });
  r = await call(T, 'save_training_day', r.json.previous);
  ok(!r.err && day1().name === 'Push' && day1().items.length === 3, 'undo of a day with a repeat from before: ' + r.text.slice(0, 200));
  // no schedule before: the answer says there is nothing to go back to
  r = await call(T, 'set_schedule', { mode: 'rotation', weekdays: ['Mon', 'Thu'], day_ids: ['day-1', 'day-2'] });
  ok(!r.err && r.json.previous === undefined && /no schedule before/.test(r.json.note), 'set_schedule without an earlier schedule says so: ' + r.text.slice(-200));

  // an empty value is not a value: null keeps what is there and takes the default
  restore();
  r = await call(T, 'edit_training_day', { day_id: 'day-3', set: [{ exercise_id: 'bench', sets: 4, reps: null, target_kg: null, rest_s: null, note: null }] });
  ok(!r.err && JSON.stringify(jsonb(day3().items[0])) === JSON.stringify(jsonb({ ...start3.items[0], sets: 4 })), 'null in a change keeps the value: ' + JSON.stringify(day3().items[0]));
  r = await call(T, 'edit_training_day', { day_id: 'day-3', set: [{ exercise_id: 'bench', note: '', target_kg: '' }] });
  ok(!r.err && day3().items[0].note == null && day3().items[0].target === '', 'an empty text still clears a note and a target');
  ok((await call(T, 'get_sessions', { limit: null })).json.length === 2 && (await call(T, 'get_exercise_history', { exercise_id: 'bench', limit: null })).json.sessions.length === 2, 'limit null is the default, not 1');

  // an exercise stands in a day once
  restore();
  const nDays = () => rows.filter((x) => x.user_id === I && x.path.startsWith('yc/templates/')).length, days0 = nDays();
  r = await call(T, 'save_training_day', { name: 'Heavy', exercises: [{ exercise_id: 'bench', sets: 1, reps: '5' }, { exercise_id: 'row', sets: 3, reps: '8' }, { exercise_id: 'bench', sets: 3, reps: '8' }] });
  ok(r.err && /Bench press would be in this day twice/.test(r.text) && /once with all its sets/.test(r.text) && nDays() === days0, 'the same exercise twice in a new day is refused, with what to send: ' + r.text);
  for (const args of [{ add: [{ exercise_id: 'bench', sets: 3, reps: '5' }] }, { add: [{ exercise_id: 'curl', sets: 3, reps: '5' }, { exercise_id: 'curl', sets: 3, reps: '8' }] }, { replace: [{ from: 'bench', to: 'row' }] }]) {
    r = await call(T, 'edit_training_day', { day_id: 'day-3', ...args });
    ok(r.err && /in this day twice/.test(r.text) && JSON.stringify(day3()) === JSON.stringify(start3), 'and so is a change that would repeat one: ' + JSON.stringify(args) + ' ' + r.text.slice(0, 120));
  }
  r = await call(T, 'edit_training_day', { day_id: 'day-3', remove: ['bench'], add: [{ exercise_id: 'bench', sets: 4, reps: '5, then 8', position: 1 }] });
  ok(!r.err && day3().items.map((x) => x.ex).join() === 'bench,row' && day3().items[0].reps === '5, then 8', 'taken out and put in again is fine, and so is the text the message names');

  // a new day never takes the id of a day that is gone
  const made = [];
  for (const name of ['Arms', 'Arms again', 'Arms once more']) { r = await call(T, 'save_training_day', { name, exercises: [{ exercise_id: 'curl', sets: 3, reps: '8' }] }); made.push(r.json.day.id); rows.splice(rows.findIndex((x) => x.user_id === I && x.path === 'yc/templates/' + r.json.day.id), 1); }
  ok(new Set(made).size === 3 && made.every((x) => /^day-[a-z0-9]{8,}$/.test(x)), 'a day made after another was deleted gets an id of its own: ' + made);

  // sets of several new exercises keep the order they were done in
  seed(I, 'yc/exercises/barbell-back-squat', ex('Barbell back squat', 'Legs'));
  seed(I, 'yc/exercises/leg-press', ex('Leg press', 'Legs'));
  r = await call(T, 'add_sets', { date: '2026-03-02', exercises: [{ exercise: 'barbell-back-squat', sets: [{ reps: 5, load: 100 }, { reps: 5, load: 100 }] }, { exercise: 'leg-press', sets: [{ reps: 10, load: 150 }] }, { exercise: 'curl', sets: [{ reps: 12, load: 20 }] }] });
  ok(!r.err && r.json.session.exercises.map((x) => x.exercise_id).join() === 'barbell-back-squat,leg-press,curl', 'a workout is read back in the order done, not by the length of the ids: ' + r.text.slice(0, 300));
  r = await call(T, 'add_sets', { date: '2026-03-02', exercises: [{ exercise: 'leg-press', sets: [{ reps: 9, load: 150 }] }, { exercise: 'lat', sets: [{ reps: 12, load: 8 }] }, { exercise: 'row', sets: [{ reps: 12, load: 8 }] }] });
  r = await call(T, 'get_sessions', { from: '2026-03-02', to: '2026-03-02' });
  ok(r.json[0].exercises.map((x) => x.exercise_id).join() === 'barbell-back-squat,leg-press,curl,lat,row', 'and more of it comes after what was there: ' + r.text.slice(0, 300));

  // a workout of a training day on a date that has a session without one: that session becomes the workout of the day
  seed(I, 'yc/exercises/run', { ...ex('Run', 'Legs', 'min'), category: 'cardio' });
  await call(T, 'add_sets', { exercises: [{ exercise: 'run', sets: [{ minutes: 20, distance_km: 3 }] }] });
  ok(rowI('yc/sessions/' + todayI).data.template === null, 'a run without a day');
  r = await call(T, 'add_sets', { day_id: 'day-2', exercises: [{ exercise: 'row', sets: [{ reps: 8, load: 60 }, { reps: 8, load: 60 }, { reps: 8, load: 60 }] }] });
  const s = rowI('yc/sessions/' + todayI).data, o = (await call(T, 'get_overview')).json;
  ok(!r.err && s.template === 'day-2' && s.label === 'Pull' && s.split === 'Back' && s.plan_sets === 3 && Object.keys(s.sets).length === 4, 'the day, its name and its planned sets are kept with the workout: ' + JSON.stringify({ ...s, sets: 0 }));
  ok(o.training_days.find((d) => d.id === 'day-2').last_trained === todayI && o.next_day.id === 'day-1', 'so the day counts as trained: ' + JSON.stringify(o.next_day));
  seed(I, 'yc/sessions/2026-03-04', { date: '2026-03-04', source: 'import', template: null, label: 'Evening back', split: 'Back', sets: {} });
  await call(T, 'add_sets', { date: '2026-03-04', day_id: 'day-2', exercise: 'row', sets: [{ reps: 8, load: 60 }] });
  ok(rowI('yc/sessions/2026-03-04').data.template === 'day-2' && rowI('yc/sessions/2026-03-04').data.label === 'Evening back', 'a name the session had stays');
}

// ---- pounds, a changed measure and an easier week: what the numbers mean
{
  const T = 'tok.jan.x', J = 'u-jan', LB = 0.45359237;
  const rowJ = (path) => rows.find((x) => x.user_id === J && x.path === path);
  const lbOf = (kg) => Math.round((kg / LB) * 10) / 10; // as the app shows it
  const last = async (name, args = {}) => { const c = (await rpc(T, 'tools/call', { name, arguments: args })).body.result.content; return c[c.length - 1].text; };
  const set = (exId, k, load, reps, more = {}) => ({ [exId + '_' + k]: { ex: exId, n: k, order: k, kind: 'work', reps, load, done: true, ...more } });
  const did = (k, exId, load, reps, more = {}, times = 3) => { const d = daysAgo(k), p = 'yc/sessions/' + d; if (!rowJ(p)) seed(J, p, { date: d, template: 'day-1', finished_at: 1, sets: {} }); for (let i = 1; i <= times; i += 1) Object.assign(rowJ(p).data.sets, set(exId, i, load, reps, more)); };
  seed(J, 'yc', { app: 'yes-coach', profile: {}, settings: { tz: 'Europe/Amsterdam', weight_unit: 'lb' }, intro_seen: true });
  seed(J, 'yc/exercises/bench', ex('Bench press', 'Chest'));
  seed(J, 'yc/exercises/bar', { ...ex('Barbell row', 'Back'), inc: 2.26796 }); // 5 lb
  seed(J, 'yc/exercises/pin', ex('Leg curl', 'Legs', 'stack'));
  seed(J, 'yc/exercises/lat', { ...ex('Lat pulldown', 'Back'), prev_unit: 'stack', unit_since: daysAgo(4) });
  seed(J, 'yc/exercises/db', { ...ex('Dumbbell press', 'Chest'), load_basis: 'total', prev_unit: 'kg:per_side', unit_since: daysAgo(4) });
  seed(J, 'yc/exercises/squat', ex('Squat', 'Legs'));
  const it = (exId, i) => ({ ex: exId, order: i, sets: 3, reps: '8', target: '', rest_s: 90, note: null });
  seed(J, 'yc/templates/day-1', { name: 'All', order: 1, kind: 'Other', focus: '', items: ['bench', 'bar', 'pin', 'lat', 'db', 'squat'].map((x, i) => it(x, i + 1)) });
  for (const k of [10, 7]) { did(k, 'bench', 135 * LB, 9); did(k, 'bar', 95 * LB, 9); did(k, 'pin', 7, 9, { unit: 'stack' }); did(k, 'lat', 12, 9, { unit: 'stack' }); did(k, 'db', 22, 9, { unit: 'kg:per_side' }); did(k, 'squat', 100, 9); }

  let o = (await call(T, 'get_overview')).json;
  ok(o.weight_unit === 'lb' && (await call('tok.ivy.x', 'get_overview')).json.weight_unit === 'kg', 'get_overview says what the person counts in');
  const init = (await rpc(T, 'initialize', {})).body.result.instructions;
  for (const line of [await last('get_plan'), await last('get_sessions', { date: 'x', from: 'x' }), init]) ok(/counts in lb\. Loads here are kg.*135 lb is 61\.23/.test(line), 'every answer, a refusal and the instructions say that loads are kg for someone who counts in lb: ' + line.slice(-220));
  ok(!/ lb/.test(await (async () => { const c = (await rpc('tok.ivy.x', 'tools/call', { name: 'get_plan', arguments: {} })).body.result.content; return c.map((x) => x.text).join(); })()), 'nothing about lb for a person who counts in kg');
  let p = (await call(T, 'get_plan')).json.days[0].exercises;
  const of = (id) => p.find((x) => x.exercise_id === id);
  ok(of('bench').last_load === 61.23 && of('bench').last_load_lb === 135 && of('bench').weight_step_lb === 5 && of('bench').weight_step === 2.27, 'the plan has the last weight and the step in kg and in lb: ' + JSON.stringify(of('bench')));
  ok(of('pin').last_load === 7 && of('pin').weight_step === 1 && of('pin').last_load_lb === undefined, 'a pin number stays a number: ' + JSON.stringify(of('pin')));
  let s = (await call(T, 'get_sessions', { limit: 1 })).json[0].exercises;
  const line = (id) => s.find((x) => x.exercise_id === id).sets;
  ok(line('bench') === '9@61.23 (135 lb), 9@61.23 (135 lb), 9@61.23 (135 lb)' && line('pin') === '9@7, 9@7, 9@7', 'logged sets show both: ' + line('bench') + ' ' + line('pin'));
  // heavier: a weight that exists in lb, as the app picks it
  let r = await call(T, 'edit_training_day', { day_id: 'day-1', set: [{ exercise_id: 'bench', progress: 'up' }, { exercise_id: 'bar', progress: 'up' }, { exercise_id: 'pin', progress: 'up' }] });
  const target = (id) => rowJ('yc/templates/day-1').data.items.find((x) => x.ex === id).target;
  ok(!r.err && lbOf(target('bench')) === 140 && lbOf(target('bar')) === 100 && target('pin') === '8', 'up from 135 lb is 140 lb, from 95 lb 100 lb, from pin 7 pin 8: ' + ['bench', 'bar', 'pin'].map(target) + ' ' + r.text.slice(0, 200));
  ok(r.json.weights.find((x) => x.exercise_id === 'bench').target_lb === '140', 'and the answer says it in lb: ' + JSON.stringify(r.json.weights));
  r = await call(T, 'edit_training_day', { day_id: 'day-1', set: [{ exercise_id: 'bench', progress: 'down' }, { exercise_id: 'bar', target_kg: '43.09' }] });
  ok(!r.err && lbOf(target('bench')) === 130 && target('bar') === '43.09' && !r.json.weights.some((x) => x.exercise_id === 'bar'), 'down is 130 lb, and 95 lb sent as kg is taken as it is: ' + JSON.stringify(r.json.weights));
  r = await call(T, 'edit_training_day', { day_id: 'day-1', set: [{ exercise_id: 'bench', progress: 'hold' }, { exercise_id: 'bar', target_kg: '46.3' }] });
  ok(!r.err && lbOf(target('bench')) === 135 && lbOf(target('bar')) === 100, 'hold is 135 lb, and 102 lb goes to the nearest one they can load: ' + JSON.stringify(r.json.weights));

  // an exercise that counts in another measure now: the old numbers are not its weights
  ok(of('lat').last_load === undefined && of('db').last_load === undefined, 'no last weight from before the measure changed (pin 12 is not 12 kg): ' + JSON.stringify([of('lat'), of('db')]));
  r = await call(T, 'edit_training_day', { day_id: 'day-1', set: [{ exercise_id: 'lat', progress: 'up' }, { exercise_id: 'db', progress: 'hold' }] });
  ok(!r.err && target('lat') === '' && target('db') === '' && /No working weight/.test(JSON.stringify(r.json.weights)), 'and no target made from them: ' + JSON.stringify(r.json.weights));
  let h = (await call(T, 'get_exercise_history', { exercise_id: 'lat' })).json;
  ok(h.sessions.length === 0 && /Left out: 2 sessions/.test(h.note), 'the history leaves them out and says so: ' + JSON.stringify(h));
  ok(/^9@12 \(pin number\)/.test(line('lat')) && /^9@22 \(48\.5 lb, kg per side\)/.test(line('db')), 'a session shows the measure they were logged in: ' + line('lat') + ' ' + line('db'));
  ok((await call(T, 'get_sessions', { limit: 1, detail: true })).json[0].exercises.find((x) => x.exercise_id === 'lat').sets[0].unit === 'pin number', 'with detail too');
  did(2, 'lat', 40, 9, { unit: 'kg:total' });
  p = (await call(T, 'get_plan')).json.days[0].exercises; h = (await call(T, 'get_exercise_history', { exercise_id: 'lat' })).json;
  ok(of('lat').last_load === 40 && h.sessions.length === 1 && h.sessions[0].best.load === 40, 'the first session in the new measure counts');
  rowJ('yc/exercises/bench').data.trend_since = daysAgo(8);
  h = (await call(T, 'get_exercise_history', { exercise_id: 'bench' })).json;
  ok(h.sessions.length === 1 && h.sessions[0].date === daysAgo(7) && /Left out: 1 session /.test(h.note), 'a fresh trend starts where the person set it: ' + JSON.stringify(h));

  // an easier week is half the sets on purpose: it does not hold the next weight back
  rowJ('yc').data.easy = { from: daysAgo(3), to: daysAgo(1) };
  did(1, 'squat', 80, 9, {}, 1);
  p = (await call(T, 'get_plan')).json.days[0].exercises;
  ok(of('squat').last_load === 100, 'the last weight is the one before the easier week: ' + JSON.stringify(of('squat')));
  r = await call(T, 'edit_training_day', { day_id: 'day-1', set: [{ exercise_id: 'squat', progress: 'up' }] });
  ok(!r.err && Number(target('squat')) > 100 && !r.json.weights[0].held, 'and up goes up from there: ' + JSON.stringify(r.json.weights));
}

// ---- the next weight: one that can be loaded, not held back by a heavier set, and a heavy and a light day each from their own log
{
  const T = 'tok.lou.x', L = 'u-lou', LB = 0.45359237;
  const rowL = (path) => rows.find((x) => x.user_id === L && x.path === path);
  const did = (k, day, exId, sets) => seed(L, 'yc/sessions/' + daysAgo(k) + '_' + day, { date: daysAgo(k), template: day, finished_at: 1, sets: Object.fromEntries(sets.map(([load, reps], i) => [exId + '_' + (i + 1), { ex: exId, n: i + 1, order: i, kind: 'work', reps, load, done: true, unit: 'kg:total' }])) });
  const it = (exId, i, reps, more = {}) => ({ ex: exId, order: i, sets: 3, reps, target: '', target_at: null, rest_s: 90, note: null, ...more });
  seed(L, 'yc', { app: 'yes-coach', profile: {}, settings: { tz: 'Europe/Amsterdam' }, intro_seen: true, schedule: { enabled: true, mode: 'rotation', days: ['Mon', 'Thu'], rotation: ['heavy', 'light'] } });
  for (const [id, name, more] of [['bench', 'Bench press', { plates: true }], ['ohp', 'Overhead press', { plates: true }], ['row', 'Row', { plates: true }], ['curl', 'Curl', {}]]) seed(L, 'yc/exercises/' + id, { ...ex(name, 'Chest'), ...more });
  seed(L, 'yc/templates/heavy', { name: 'Heavy', order: 1, kind: 'Push', focus: '', items: [it('bench', 1, '5 to 8'), it('ohp', 2, '8'), it('row', 3, '8'), it('curl', 4, '8 bis 12')] });
  seed(L, 'yc/templates/light', { name: 'Light', order: 2, kind: 'Push', focus: '', items: [it('bench', 1, '12 to 15'), it('row', 2, '8')] });
  did(9, 'heavy', 'bench', [[100, 8], [100, 8], [100, 8]]);
  const target = (day, id) => rowL('yc/templates/' + day).data.items.find((x) => x.ex === id).target;
  const move = (day, id, progress = 'up') => call(T, 'edit_training_day', { day_id: day, set: [{ exercise_id: id, progress }] });
  // the light day was never done: the heavy day is no weight to move from
  let r = await move('light', 'bench');
  ok(!r.err && target('light', 'bench') === '' && /with these reps/.test(r.json.weights[0].note), 'nothing done with these reps yet: no weight is made from the heavy day: ' + JSON.stringify(r.json.weights));
  did(6, 'light', 'bench', [[65, 15], [65, 15], [65, 15]]);
  did(3, 'heavy', 'bench', [[102.5, 6], [102.5, 6], [102.5, 5]]);
  let days = (await call(T, 'get_plan')).json.days;
  const lastOf = (day, id) => days.find((d) => d.id === day).exercises.find((x) => x.exercise_id === id).last_load;
  ok(lastOf('light', 'bench') === 65 && lastOf('heavy', 'bench') === 102.5, 'each day has its own last weight: ' + lastOf('light', 'bench') + ' ' + lastOf('heavy', 'bench'));
  r = await move('light', 'bench');
  ok(!r.err && target('light', 'bench') === '67.5', 'up on the light day is a step over the light day: ' + JSON.stringify(r.json.weights));
  r = await move('heavy', 'bench');
  ok(!r.err && target('heavy', 'bench') === '102.5' && r.json.weights[0].held === true && /one more rep/.test(r.json.weights[0].why), 'and the light day is no missed rep on the heavy one: ' + JSON.stringify(r.json.weights));
  // the same reps on both days: every time counts, as before
  did(5, 'light', 'row', [[70, 8], [70, 8], [70, 8]]);
  r = await move('heavy', 'row');
  ok(!r.err && target('heavy', 'row') === '72.5', 'one range on two days shares its log: ' + JSON.stringify(r.json.weights));
  // out of the week: the light day splits nothing any more
  rowL('yc').data.schedule.rotation = ['heavy'];
  days = (await call(T, 'get_plan')).json.days;
  ok(lastOf('light', 'bench') === 102.5 && lastOf('heavy', 'bench') === 102.5, 'with the other day out of the week every time counts');

  // three working sets and one heavier with few reps
  did(4, 'heavy', 'ohp', [[50, 8], [50, 8], [50, 8], [55, 3]]);
  r = await move('heavy', 'ohp');
  ok(!r.err && target('heavy', 'ohp') === '52.5', 'a heavier set on top does not hold the weight: ' + JSON.stringify(r.json.weights));
  // 135 lb in the log of someone who counts in kg: the plates make 65 (up) and 57.5 (down), not 63.73 and 58.73
  did(2, 'heavy', 'ohp', [[135 * LB, 8], [135 * LB, 8], [135 * LB, 8]]);
  r = await move('heavy', 'ohp');
  ok(!r.err && target('heavy', 'ohp') === '65', 'up from 61.23 kg is a weight the plates make: ' + JSON.stringify(r.json.weights));
  r = await move('heavy', 'ohp', 'down');
  ok(!r.err && target('heavy', 'ohp') === '57.5', 'and so is down: ' + JSON.stringify(r.json.weights));
  // a range typed in German: 8 is its bottom, not the goal
  did(1, 'heavy', 'curl', [[12, 8], [12, 8], [12, 8]]);
  r = await move('heavy', 'curl');
  ok(!r.err && target('heavy', 'curl') === '12' && r.json.weights[0].held === true, 'a range in another language is a range: ' + JSON.stringify(r.json.weights));
  ok(!/fixed number of reps/.test(JSON.stringify((await call(T, 'get_plan')).json.check.findings.filter((f) => /Curl/.test(f)))), 'also for the check of the week');
}

// ---- food: a word is taken when it is the food's own name or word, and two products with a long name are two foods
{
  const T = 'tok.kim.x', K = 'u-kim';
  const mineK = () => rows.filter((x) => x.user_id === K && x.path.startsWith('yc/myfoods/') && !x.data.gone);
  seed(K, 'yc', { app: 'yes-coach', profile: {}, settings: { tz: 'Europe/Amsterdam', show_calories: true }, intro_seen: true });
  for (const [first, said] of [[{ food: 'nevo:3325', grams: 20, said: 'rice cakes' }, { name: 'rice', grams: 200 }], [{ food: 'nevo:5236', grams: 100, said: 'apple pie' }, { name: 'apple', grams: 100 }], [{ food: 'nevo:455', grams: 15, said: 'peanut butter' }, { name: 'butter', grams: 20 }]]) {
    ok(!(await call(T, 'log_meals', { meals: [{ items: [first] }] })).err, first.said + ' logged once');
    const words = () => JSON.stringify(mineK().map((x) => x.data.aka)), w0 = words();
    let r = await call(T, 'log_meals', { meals: [{ items: [said] }] });
    ok(r.err && /Nothing was saved/.test(r.text) && r.text.includes(first.food) && words() === w0, said.name + ' is not ' + first.said + ': it is asked, with that food among the choices: ' + r.text.slice(0, 260));
    r = await call(T, 'log_meals', { meals: [{ items: [{ name: first.said, grams: 20 }] }] });
    ok(!r.err && mineK().find((x) => x.data.food === first.food).data.n === 2, 'the word they used is still enough: ' + first.said);
  }
  // an exact name in the tables is taken, also when a food they had before fits it in part
  ok(!(await call(T, 'log_meals', { meals: [{ items: [{ food: 'nevo:3325', grams: 20, said: 'banaan wafel' }] }] })).err, 'a food with the word in it');
  let r = await call(T, 'log_meals', { meals: [{ items: [{ name: 'banaan', grams: 100 }] }] });
  ok(!r.err && /^Banaan/.test(r.json.saved[0].name || JSON.stringify(r.json.saved[0])), 'banaan is the banana of the tables: ' + r.text.slice(0, 200));

  // own foods whose names start the same
  const own = (name, kcal) => call(T, 'save_custom_food', { name, unit: 'ml', kcal_per_100: kcal, protein_per_100: 1, carbs_per_100: 7, fat_per_100: 1 });
  const oat = 'Albert Heijn Terra plantaardige drink haver ongezoet', soy = 'Albert Heijn Terra plantaardige drink soja vanille';
  const a = await own(oat, 42), b = await own(soy, 45);
  const docs = () => mineK().filter((x) => x.data.own);
  ok(!a.err && !b.err && b.json.replaced === false && docs().length === 2 && docs().map((x) => x.data.name).sort().join() === [oat, soy].sort().join() && a.json.saved.food !== b.json.saved.food, 'two products with the same first 36 letters are two foods: ' + b.text.slice(0, 160));
  ok(docs().every((x) => x.path === 'yc/myfoods/own-' + x.data.food.slice(4) && x.path.split('/')[2].length <= 40), 'and the app finds each by its food id: ' + docs().map((x) => x.path + ' ' + x.data.food));
  r = await own(soy.toUpperCase(), 50);
  ok(!r.err && r.json.replaced === true && r.json.saved.food === b.json.saved.food && docs().length === 2 && docs().find((x) => x.data.food === b.json.saved.food).data.own.kcal === 50, 'the same name again replaces that one: ' + r.text.slice(0, 160));
  const both = await Promise.all([own('Jumbo high protein skyr yoghurt vanille groot', 60), own('Jumbo high protein skyr yoghurt vanille klein', 61)]);
  ok(both.every((x) => !x.err) && both[0].json.saved.food !== both[1].json.saved.food && docs().length === 4, 'also when both are saved at the same moment: ' + docs().map((x) => x.data.name));
  r = await own('Albert Heijn Terra plantaardige drink haver ongezoet voordeelpak', 42);
  ok(r.err && /at most 60 characters/.test(r.text) && docs().length === 4, 'a name that would be cut is refused: ' + r.text);
  // a food saved before: its food id is longer than its document, and one ends in a hyphen there
  seed(K, 'yc/myfoods/own-de-zaanse-hoeve-magere-kwark-naturel', { food: 'own:de-zaanse-hoeve-magere-kwark-naturel-gro', name: 'De Zaanse Hoeve magere kwark naturel groot', aka: {}, n: 1, last: 1, portions: {}, own: { kcal: 55, p: 9, c: 4, f: 0, u: 'g' } });
  seed(K, 'yc/myfoods/own-the-protein-works-vegan-wondershake-', { food: 'own:the-protein-works-vegan-wondershake-vani', name: 'The Protein Works vegan wondershake vanille', aka: {}, n: 1, last: 1, portions: {}, own: { kcal: 380, p: 70, c: 9, f: 6, u: 'g' } });
  for (const [q, path] of [['zaanse kwark', 'own-de-zaanse-hoeve-magere-kwark-naturel'], ['wondershake', 'own-the-protein-works-vegan-wondershake-']]) {
    const hit = (await call(T, 'search_foods', { query: q })).json.results.find((x) => x.food.startsWith('own:'));
    const at = () => rows.filter((x) => x.user_id === K && x.path.startsWith('yc/myfoods/' + path.slice(0, 20))), name = at()[0].data.name;
    r = await call(T, 'save_my_food', { food: hit.food, said: ['mine'] });
    ok(!r.err && at().length === 1 && at()[0].path === 'yc/myfoods/' + path && at()[0].data.aka.mine === 1, 'an own food from before still takes a word: ' + r.text.slice(0, 160));
    r = await own(name, 77);
    ok(!r.err && r.json.replaced === true && at().length === 1 && at()[0].data.own.kcal === 77, 'and new numbers, in its own document: ' + r.text.slice(0, 160));
    r = await call(T, 'remove_saved', { food: hit.food });
    ok(!r.err && at().length === 1 && at()[0].data.gone === true, 'and can be removed: ' + r.text);
  }
}

console.log(n + ' checks passed');
mock.close();
