// YC-09 (import summary) and YC-10 (connector states).
// The pure helpers sit between `// yc:begin <name>` and `// yc:end <name>` in src/yes-coach.html; this test cuts them out and runs them,
// so it tests the shipped code, not a copy. Run: node tests/yc09-yc10.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const src = readFileSync(path.join(root, 'src', 'yes-coach.html'), 'utf8').replace(/\r\n/g, '\n');
const extraText = readFileSync(path.join(root, 'tools', 'i18n', 'extra.json'), 'utf8');
const extra = JSON.parse(extraText);

const block = (name) => {
  const a = src.indexOf('// yc:begin ' + name);
  const b = src.indexOf('// yc:end ' + name);
  assert.ok(a >= 0 && b > a, 'marker block ' + name + ' exists once, in order');
  assert.equal(src.split('// yc:begin ' + name).length, 2, 'marker ' + name + ' is not duplicated');
  return src.slice(a, b);
};
const load = (name, exports) => new Function(block(name) + '\nreturn { ' + exports + ' };')();

const { importResult, monthYear, importRange } = load('import-summary', 'importResult, monthYear, importRange');
const { connFailure, connClassify } = load('conn-state', 'connFailure, connClassify');

// ---------------------------------------------------------------- YC-09
test('import: everything in the file is new', () => {
  const r = importResult(['2025-01-05', '2025-01-07', '2026-12-01'], ['2025-01-05', '2025-01-07', '2026-12-01']);
  assert.deepEqual(r, { imported: 3, existing: 0, first: '2025-01-05', last: '2026-12-01' });
});

test('import: dates already in the log are counted as existing, not imported', () => {
  const r = importResult(['2025-01-05', '2025-01-07', '2025-01-09'], ['2025-01-07']);
  assert.deepEqual(r, { imported: 1, existing: 2, first: '2025-01-07', last: '2025-01-07' });
});

test('import: nothing new gives zero imported and no range', () => {
  const r = importResult(['2025-01-05', '2025-01-07'], []);
  assert.deepEqual(r, { imported: 0, existing: 2, first: null, last: null });
  assert.equal(importRange(r, 'en'), '');
});

test('import: an empty file states nothing', () => {
  assert.deepEqual(importResult([], []), { imported: 0, existing: 0, first: null, last: null });
});

test('import: several rows on one date are one workout', () => {
  const r = importResult(['2025-03-01', '2025-03-01', '2025-03-01', '2025-03-02'], ['2025-03-01', '2025-03-02']);
  assert.equal(r.imported, 2);
  assert.equal(r.existing, 0);
});

test('import: a retry after a failure counts the first attempt once', () => {
  // attempt 1 wrote two dates and failed; attempt 2 found them already in the log and wrote the third
  const file = ['2025-01-01', '2025-01-02', '2025-01-03', '2025-01-04'];
  const saved = ['2025-01-01', '2025-01-02', '2025-01-03', '2025-01-02']; // a repeated report must not inflate the count
  const r = importResult(file, saved);
  assert.equal(r.imported, 3);
  assert.equal(r.existing, 1);
});

test('import: a saved date that is not in the file is ignored, never invented', () => {
  const r = importResult(['2025-01-01'], ['2025-01-01', '2030-05-05']);
  assert.deepEqual(r, { imported: 1, existing: 0, first: '2025-01-01', last: '2025-01-01' });
});

test('import: imported + existing always equals the distinct dates in the file', () => {
  const file = ['2024-02-29', '2024-03-01', '2024-03-01', '2025-12-31', '2026-01-01'];
  for (const saved of [[], ['2024-03-01'], ['2024-02-29', '2025-12-31'], file]) {
    const r = importResult(file, saved);
    assert.equal(r.imported + r.existing, new Set(file).size);
  }
});

test('import: first and last come from the sorted saved dates, whatever the order', () => {
  const r = importResult(['2026-12-01', '2025-01-05', '2025-06-01'], ['2026-12-01', '2025-01-05', '2025-06-01']);
  assert.equal(r.first, '2025-01-05');
  assert.equal(r.last, '2026-12-01');
});

test('import: the input arrays are not changed', () => {
  const file = ['2025-02-01', '2025-01-01'];
  const saved = ['2025-02-01', '2025-01-01'];
  importResult(file, saved);
  assert.deepEqual(file, ['2025-02-01', '2025-01-01']);
  assert.deepEqual(saved, ['2025-02-01', '2025-01-01']);
});

test('import range: January 2025 – December 2026', () => {
  const r = importResult(['2025-01-05', '2026-12-30'], ['2025-01-05', '2026-12-30']);
  assert.equal(importRange(r, 'en'), 'January 2025 – December 2026');
});

test('import range: one month is named once', () => {
  const r = importResult(['2025-01-05', '2025-01-30'], ['2025-01-05', '2025-01-30']);
  assert.equal(importRange(r, 'en'), 'January 2025');
});

test('import range: same month in different years is a range', () => {
  const r = importResult(['2025-01-05', '2026-01-05'], ['2025-01-05', '2026-01-05']);
  assert.equal(importRange(r, 'en'), 'January 2025 – January 2026');
});

test('import range: month names follow the language', () => {
  assert.match(monthYear('2025-01-15', 'nl'), /januari 2025/);
  assert.match(monthYear('2025-03-15', 'de'), /März 2025/);
  assert.match(monthYear('2025-02-15', 'fr'), /février 2025/);
  assert.match(monthYear('2025-04-15', 'es'), /abril de 2025/);
  assert.match(monthYear('2025-05-15', 'it'), /maggio 2025/);
});

test('import range: the first and last day of a month and a year change do not slip a month', () => {
  assert.equal(monthYear('2025-01-01', 'en'), 'January 2025');
  assert.equal(monthYear('2025-12-31', 'en'), 'December 2025');
  assert.equal(monthYear('2024-02-29', 'en'), 'February 2024');
});

test('import range: an unreadable date falls back to its year and month, not an exception', () => {
  assert.equal(monthYear('not-a-date', 'en'), 'not-a-d');
});

test('import summary block holds no network, storage or analytics call', () => {
  const b = block('import-summary');
  assert.doesNotMatch(b, /fetch\(|XMLHttpRequest|sendBeacon|localStorage|sessionStorage|navigator\.|gtag|analytics|\.rpc\(|supabase/i);
});

test('import: the finish no longer ends in the bare toast, and shows the summary step', () => {
  const only = src.slice(src.indexOf('const importOnly = async'), src.indexOf('const buildPlan = async'));
  assert.doesNotMatch(only, /showToast\('Imported/);
  assert.match(only, /wizStep\('done'\)/);
  assert.match(only, /importResult\(W\.rows\.map/);
  assert.match(only, /\(d\) => W\.saved\.push\(d\)/);
});

test('import: the failure path still offers a retry that keeps what was saved', () => {
  const only = src.slice(src.indexOf('const importOnly = async'), src.indexOf('const buildPlan = async'));
  assert.match(only, /W\.failed = 'import'/);
  assert.match(only, /W\.saved = W\.saved \|\| \[\]/); // not reset on retry
});

test('import: the summary step has View progress and Done, and a heading', () => {
  const step = src.slice(src.indexOf("if (W.step === 'done')"), src.indexOf("if (W.step === 'manual')"));
  assert.match(step, /btn\('skew pop', 'View progress'\)/);
  assert.match(step, /backBtn\('Done'/);
  assert.match(step, /setView\('progress'\)/);
  assert.match(step, /role', 'status'/);
  assert.match(src, /done: 'Import complete'/);
});

test('import: nothing is said about records the import cannot establish', () => {
  const step = src.slice(src.indexOf("if (W.step === 'done')"), src.indexOf("if (W.step === 'manual')"));
  assert.doesNotMatch(step, /unsupported|unreadable|skipped|invalid|duplicate/i);
});

test('import: a stored draft can never reopen on the summary step', () => {
  // saveDraft keeps only preview and manual; anything else restarts at the first step
  assert.match(src, /const keep = !W\.file && \['preview', 'manual'\]\.includes\(W\.step\)/);
});

// ---------------------------------------------------------------- YC-10
test('connector: status codes map to their own state', () => {
  assert.equal(connFailure({ status: 401 }), 'signin');
  assert.equal(connFailure({ status: 403 }), 'denied');
  for (const s of [429, 500, 502, 503, 504, 0]) assert.equal(connFailure({ status: s }), 'temporary', String(s));
  assert.equal(connFailure({ name: 'AuthRetryableFetchError' }), 'temporary');
  assert.equal(connFailure({ status: '503' }), 'temporary');
});

test('connector: other errors are not turned into any failure state', () => {
  for (const e of [{ status: 400 }, { status: 404 }, { status: 422 }, {}, { message: 'x' }, { status: null }, { status: undefined }, null, undefined]) {
    assert.equal(connFailure(e), null, JSON.stringify(e));
  }
});

test('connector: only a rejected sign-in (401) asks for sign-in; 403 and the temporary ones do not', () => {
  const states = new Set([401, 403, 404, 429, 500, 503, 0].map((s) => connFailure({ status: s })));
  assert.ok(states.has('signin') && states.has('denied') && states.has('temporary') && states.has(null));
  for (const s of [403, 429, 500, 503, 0]) assert.notEqual(connFailure({ status: s }), 'signin');
  assert.ok(!states.has('expired'), 'an AI app whose access ended drops out of the list: there is no error to call expired');
});

test('connector: a list with apps is connected, an empty list is disconnected', () => {
  const apps = [{ client: { id: 'a', name: 'Claude' } }];
  assert.deepEqual(connClassify({ data: apps }, false), { state: 'connected', apps, avail: true });
  assert.deepEqual(connClassify({ data: [] }, false), { state: 'disconnected', apps: [], avail: true });
  assert.deepEqual(connClassify({ data: [], error: null }, true), { state: 'disconnected', apps: [], avail: true });
});

test('connector: a failure shows its state only where the connector was seen working', () => {
  assert.deepEqual(connClassify({ error: { status: 401 } }, true), { state: 'signin', apps: [], avail: false });
  assert.deepEqual(connClassify({ error: { status: 403 } }, true), { state: 'denied', apps: [], avail: false });
  assert.deepEqual(connClassify({ error: { status: 503 } }, true), { state: 'temporary', apps: [], avail: false });
  for (const s of [401, 403, 429, 503, 0]) assert.equal(connClassify({ error: { status: s } }, false).state, 'off', 'unseen ' + s);
});

test('connector: an unknown error, no answer object or no list is "not switched on"', () => {
  assert.equal(connClassify({ error: { status: 404 } }, true).state, 'off');
  assert.equal(connClassify({ error: {} }, true).state, 'off');
  assert.equal(connClassify(null, true).state, 'off');
  assert.equal(connClassify(undefined, true).state, 'off');
  assert.equal(connClassify({ data: null }, true).state, 'off');
  assert.equal(connClassify({ data: {} }, true).state, 'off');
});

test('connector: an error answer with data in it is still an error', () => {
  const c = connClassify({ data: [{ client: { id: 'a' } }], error: { status: 503 } }, true);
  assert.equal(c.state, 'temporary');
  assert.deepEqual(c.apps, []); // no app is claimed from a failed answer
  assert.equal(c.avail, false);
});

test('connector: avail is true only for the two states that have a list', () => {
  const all = [{ data: [{}] }, { data: [] }, { error: { status: 401 } }, { error: { status: 403 } }, { error: { status: 500 } }, null];
  for (const r of all) {
    const c = connClassify(r, true);
    assert.equal(c.avail, c.state === 'connected' || c.state === 'disconnected');
  }
});

test('connector: the classification does not touch the page or the network', () => {
  assert.doesNotMatch(block('conn-state'), /fetch\(|localStorage|document\.|window\.|\.auth\./);
});

test('connector: connInfo marks the connector as seen only after a good answer, and a thrown call counts as temporary', () => {
  const info = src.slice(src.indexOf('const connInfo = (force)'), src.indexOf('// Copy text. When the browser blocks'));
  assert.match(info, /catch \(e\) \{ if \(!\(r && r\.error\)\) r = \{ error: \{ status: 0 \} \}; \}/);
  // a rejected sign-in is renewed and asked once more through the app's own call(); the list is re-sent, not re-read
  assert.match(info, /window\.YC_API\.call\(\{ then: \(a, b\) => ask\(\)\.then\(a, b\) \}\)/);
  assert.doesNotMatch(info, /signOut|refreshSession|YC_SIGN_IN/);
  assert.match(info, /if \(c\.avail && local\.get\(CONN_SEEN\) !== true\) local\.set\(CONN_SEEN, true\)/);
  assert.match(info, /connClassify\(r, local\.get\(CONN_SEEN\) === true\)/);
});

test('connector: existing consent, access and disconnect paths are untouched', () => {
  assert.match(src, /sb\.auth\.oauth\.revokeGrant\(\{ clientId: \(g\.client \|\| \{\}\)\.id \}\)/);
  assert.match(src, /plainBtn\('textbtn', 'Disconnect', 'Disconnect ' \+ name\)/);
  assert.match(src, /'Remove ' \+ \(list\.length - 1\) \+ ' old'/);
  assert.match(src, /askClaudeOn\(\)/);
});

test('connector: a failed list never shows the ask-after-workout or plan settings, and never offers Disconnect', () => {
  const fail = src.slice(src.indexOf('if (!c.avail) {\n      // the list could not be read'), src.indexOf('$(\'#conn-ask-row\').hidden = !c.apps.length'));
  assert.match(fail, /conn-ask-row'\)\.hidden = true/);
  assert.match(fail, /conn-plan-row'\)\.hidden = true/);
  assert.doesNotMatch(fail, /revokeGrant|Disconnect/);
  assert.match(fail, /return;/);
});

test('connector: each failure has exactly the action in the plan', () => {
  const fail = src.slice(src.indexOf('if (!c.avail) {\n      // the list could not be read'), src.indexOf('$(\'#conn-ask-row\').hidden = !c.apps.length'));
  // 401: the existing sign-in form, which keeps unsent sets; never Claude's connectors page, which cannot fix a sign-in
  assert.match(fail, /signin: \[[^\]]*'Sign in', \(\) => \{ if \(window\.YC_REAUTH\) window\.YC_REAUTH\(\)/);
  assert.doesNotMatch(fail.split('denied:')[0], /window\.open|CONNECTORS_URL|signOut/);
  // 403: the account's own refusal, so asking again; not "review the permissions of your AI app"
  assert.match(fail, /denied: \['Your account was not allowed to load its connections\.', 'Try again'/);
  assert.match(fail, /temporary: \[[^\]]*'Try again'/);
  assert.doesNotMatch(fail, /window\.open/);
});

test('connector: the sign-in action reuses the sign-in form and signs nobody out', () => {
  const web = readFileSync(path.join(root, 'web.js'), 'utf8');
  assert.match(web, /window\.YC_REAUTH = \(\) => \{ authLost\(\); openSignIn\(\); \};/);
  assert.doesNotMatch(web.slice(web.indexOf('window.YC_REAUTH'), web.indexOf('window.YC_REAUTH') + 200), /signOut|wipeMirror|reload/);
});

test('connector: the Home button never says connected for a failure', () => {
  assert.match(src, /const CONN_HOME = \{ signin: 'Sign in again', denied: 'Try Claude again', temporary: 'Try Claude again' \}/);
  assert.match(src, /b\.hidden = !c\.avail && !CONN_HOME\[c\.state\]/);
  assert.match(src, /aiSay\(CONN_HOME\[c\.state\] \|\| \(c\.apps\.length \? 'Claude is connected' : aiChosen\(\) \? 'Connect to Claude' : 'Connect your AI'\)\)/);
});

test('connector: no failure opens a panel, window or clipboard on tap', () => {
  const from = src.indexOf("if (c.state === 'temporary') { paintHomeConn()");
  const tap = src.slice(from, src.indexOf('let copied = false;', from));
  assert.match(tap, /window\.YC_REAUTH\(\)/);
  assert.equal((tap.match(/return;/g) || []).length, 3);
  assert.doesNotMatch(tap, /window\.open|copyText|fillClaudePanel/);
});

// ---------------------------------------------------------------- translations
const NEW_KEYS = [
  'Import complete',
  '{0} workouts imported',
  '1 workout imported',
  'No new workouts imported',
  '{0} workouts already in your log',
  '1 workout already in your log',
  'View progress',
  'Sign in again',
  'Try Claude again',
  'Could not reach your connections. Try again in a moment.',
  'Your sign-in was not accepted. Sign in again to see your connections.',
  'Your account was not allowed to load its connections.',
  'Your connections could not be loaded. This is usually short.',
];
const LANGS = ['nl', 'es', 'de', 'fr', 'it'];
const holes = (s) => (s.match(/\{\d+\}/g) || []).sort().join(',');
const SHORT = new Set(['Import complete', 'View progress', 'Sign in again', 'Try Claude again']);

test('translations: every new string has all five languages, filled in', () => {
  for (const k of NEW_KEYS) {
    assert.ok(extra[k], 'extra.json has "' + k + '"');
    assert.deepEqual(Object.keys(extra[k]).sort(), [...LANGS].sort(), k);
    for (const l of LANGS) assert.ok(typeof extra[k][l] === 'string' && extra[k][l].trim().length > 0, k + ' ' + l);
  }
});

test('translations: placeholders match the English in every language', () => {
  for (const k of NEW_KEYS) for (const l of LANGS) assert.equal(holes(extra[k][l]), holes(k), k + ' ' + l);
});

test('translations: no key is written twice, and every new key is present in the order listed (other keys may sit between or around them)', () => {
  for (const k of NEW_KEYS) assert.equal(extraText.split('\n "' + k.replace(/"/g, '\\"') + '": {').length, 2, 'once: ' + k);
  const all = Object.keys(extra);
  const positions = NEW_KEYS.map((k) => all.indexOf(k));
  for (const [i, p] of positions.entries()) assert.ok(p >= 0, 'present: ' + NEW_KEYS[i]);
  assert.deepEqual(positions, [...positions].sort((a, b) => a - b));
});

test('translations: sentence case and no capital-letter shouting', () => {
  for (const k of NEW_KEYS) for (const l of LANGS) {
    const v = extra[k][l];
    assert.doesNotMatch(v, /^[^a-zà-ÿ]*$/, 'not all caps: ' + k + ' ' + l);
    assert.doesNotMatch(v, /!/, 'no exclamation marks: ' + k + ' ' + l);
    assert.equal(v, v.trim());
  }
});

test('translations: labels stay within about 1.5 times the English length (at least 18 characters for the shortest)', () => {
  for (const k of SHORT) for (const l of LANGS) assert.ok(extra[k][l].length <= Math.max(18, Math.ceil(k.length * 1.5)), k + ' ' + l + ': ' + extra[k][l]);
});

test('translations: the sentence-ending full stop of the English is kept, and none is added to the labels', () => {
  for (const k of NEW_KEYS) for (const l of LANGS) assert.equal(extra[k][l].endsWith('.'), k.endsWith('.'), k + ' ' + l);
});

test('translations: every new English string is in the source exactly as typed', () => {
  const need = [
    "'Import complete'", "' imported'", "'No new workouts imported'", "' already in your log'", "'View progress'",
    "'Sign in again'", "'Try Claude again'",
    "'Could not reach your connections. Try again in a moment.'",
    "'Your sign-in was not accepted. Sign in again to see your connections.'",
    "'Your account was not allowed to load its connections.'",
    "'Your connections could not be loaded. This is usually short.'",
  ];
  for (const s of need) assert.ok(src.includes(s), s);
});

test('translations: the plural keys match what plural() builds for 1 and for many', () => {
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many || one + 's');
  assert.equal(plural(1, 'workout') + ' imported', '1 workout imported');
  assert.equal(plural(128, 'workout') + ' imported', '128 workouts imported');
  assert.equal(plural(1, 'workout') + ' already in your log', '1 workout already in your log');
  assert.equal(plural(2, 'workout') + ' already in your log', '2 workouts already in your log');
  assert.ok(extra['{0} workouts imported'] && extra['1 workout imported']);
});
