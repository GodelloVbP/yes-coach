// Tests for the database files (schema, tickets, connector, calendar, push, strava): who can reach what, and the limits.
// Runs the real files in a Postgres of its own, in a temporary folder and without a network port, and removes it afterwards.
// Needs Postgres on this machine (initdb, postgres, psql); without it the test says so and passes.
// Run: node supabase/tests/sql.test.mjs
import { execFileSync, spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';

const ROOT = path.resolve(import.meta.dirname, '../..');
const bins = [...(fs.existsSync('/usr/lib/postgresql') ? fs.readdirSync('/usr/lib/postgresql').sort((a, b) => b - a).map((v) => '/usr/lib/postgresql/' + v + '/bin') : []), ...(process.env.PATH || '').split(':'), '/opt/homebrew/bin'];
const BIN = bins.find((d) => ['initdb', 'postgres', 'psql'].every((x) => fs.existsSync(path.join(d, x))));
if (!BIN) { console.log('skipped: no Postgres on this machine (the database files are not checked)'); process.exit(0); }

// Postgres refuses to run as root: there it runs as the user "postgres"
const root = process.getuid && process.getuid() === 0;
const as = (cmd, args) => (root ? ['runuser', ['-u', 'postgres', '--', cmd, ...args]] : [cmd, args]);
const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'yc-sql-'));
if (root) execFileSync('chown', ['postgres', dir]);
const run = (cmd, args, opt = {}) => { const [c, a] = as(path.join(BIN, cmd), args); return execFileSync(c, a, { cwd: '/', encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'], ...opt }); };
run('initdb', ['-D', dir + '/data', '-U', 'postgres', '-A', 'trust', '--no-sync', '-E', 'UTF8', '--locale', 'C']);
const [pc, pa] = as(path.join(BIN, 'postgres'), ['-D', dir + '/data', '-k', dir, '-c', 'listen_addresses=', '-c', 'fsync=off', '-c', 'wal_level=logical']);
const server = spawn(pc, pa, { cwd: '/', stdio: 'ignore' });
const stopped = new Promise((r) => server.on('exit', r));

const sql = (text) => run('psql', ['-h', dir, '-U', 'postgres', '-X', '-q', '-t', '-A', '-v', 'ON_ERROR_STOP=1', '-f', '-'], { input: text }).trim();
let n = 0; const ok = (c, m) => { n += 1; assert.ok(c, m); };

try {
  for (let i = 0; ; i += 1) { try { sql('select 1'); break; } catch (e) { if (i > 100) throw e; await new Promise((r) => setTimeout(r, 50)); } }

  // what Supabase brings: its roles, its accounts, who is asking, and its habit of handing new tables to everyone
  sql(`create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
    create schema auth; create table auth.users (id uuid primary key, email text);
    create function auth.jwt() returns jsonb language sql stable as $$ select coalesce(nullif(current_setting('request.jwt.claims', true), ''), '{}')::jsonb $$;
    create function auth.uid() returns uuid language sql stable as $$ select (auth.jwt() ->> 'sub')::uuid $$;
    grant usage on schema auth, public to anon, authenticated, service_role; grant execute on all functions in schema auth to anon, authenticated, service_role;
    alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
    alter default privileges in schema public grant all on functions to anon, authenticated, service_role;
    create publication supabase_realtime;`);
  const FILES = ['schema.sql', 'tickets.sql', 'connector.sql', 'calendar.sql', 'push.sql', 'strava.sql'];
  const install = (f) => sql(fs.readFileSync(path.join(ROOT, f), 'utf8'));
  FILES.forEach(install);

  const ANNA = '00000000-0000-0000-0000-00000000000a', BEN = '00000000-0000-0000-0000-00000000000b', OWNER = '00000000-0000-0000-0000-00000000000c', CARL = '00000000-0000-0000-0000-00000000000d', DORA = '00000000-0000-0000-0000-00000000000e';
  sql(`insert into auth.users values ('${ANNA}', 'anna@example.com'), ('${BEN}', 'ben@example.com'), ('${OWNER}', 'owner@example.com'); insert into public.admins values ('${OWNER}');`);
  // one request, the way the API makes it: the role and the claims of the token, then the statement
  const req = (who, text) => {
    const role = who ? 'authenticated' : 'anon';
    const claims = who ? JSON.stringify({ sub: who.id || who, role, ...(who.app ? { client_id: 'c-ai' } : {}) }) : JSON.stringify({ role });
    try { return { out: sql(`begin; set local role ${role}; select set_config('request.jwt.claims', '${claims}', true) is null; ${text}; commit;`).replace(/^f\n?/, '') }; } catch (e) { return { error: String(e.stderr || e.message) }; }
  };
  const app = (id) => ({ id, app: true });
  const denied = (r) => !!r.error && /permission denied|row-level security|not allowed/.test(r.error);
  const doc = (p, d = '{"a":1}') => `insert into docs (path, data) values ('${p}', '${d}')`;

  // ---- everyone their own rows
  ok(!req(ANNA, doc('yc')).error && !req(BEN, doc('yc', '{"b":2}')).error, 'both can save');
  ok(req(ANNA, 'select data from docs').out === '{"a": 1}', 'she reads her own rows only');
  ok(denied(req(ANNA, `insert into docs (user_id, path) values ('${BEN}', 'yc/x')`)), 'and can not write into his account');
  ok(req(ANNA, `update docs set data = '{}' where user_id = '${BEN}' returning 1`).out === '' && req(ANNA, `delete from docs where user_id = '${BEN}' returning 1`).out === '', 'nor change or delete his rows');
  ok(denied(req(ANNA, `update docs set user_id = '${BEN}', path = 'yc/y'`)), 'nor hand him one of hers');
  ok(req(ANNA, `select yc_update('yc', '{"c":{"d":3}}')`).out === '{"a": 1, "c": {"d": 3}}', 'a merge into her own row');
  // ---- not signed in: nothing
  for (const t of ['docs', 'tickets', 'ticket_messages', 'admins', 'ticket_bot', 'calendar_feeds', 'push_subs', 'rest_alerts', 'strava_links']) ok(denied(req(null, 'select * from ' + t)), 'not signed in: no access to ' + t);
  for (const f of ['delete_me()', 'is_admin()', `admin_reply('${ANNA}', 'x')`, `admin_delete_ticket('${ANNA}')`, `admin_set_ticket('${ANNA}', 'open')`]) ok(denied(req(null, 'select ' + f)), 'not signed in: no ' + f);
  ok(req(null, 'select user_count()').out === '3', 'the number of people is public on purpose');
  // ---- closed to everyone who comes in through the API
  for (const t of ['admins', 'strava_links']) ok(denied(req(ANNA, 'select * from ' + t)) && denied(req(OWNER, 'select * from ' + t)), t + ' is closed, for the owner too');
  ok(denied(req(ANNA, `insert into admins values ('${ANNA}')`)), 'nobody makes themselves owner');
  ok(sql(`set role service_role; insert into public.strava_links (user_id, access_token, refresh_token, expires_at) values ('${ANNA}', 'a', 'r', now()) returning posted`) === '[]', 'the strava function keeps a link, with nothing posted yet');

  // ---- tickets
  const tid = req(ANNA, "insert into tickets (type, first_name, title, body) values ('bug', 'Anna', 'It broke', 'It broke badly') returning id").out;
  ok(/^[0-9a-f-]{36}$/.test(tid), 'she sends a ticket: ' + tid);
  ok(req(BEN, 'select * from tickets').out === '' && req(OWNER, 'select user_email from tickets').out === 'anna@example.com', 'he does not see it, the owner does, with the address of the account');
  ok(denied(req(ANNA, "insert into tickets (type, title, body, user_email) values ('bug', 'abc', 'abc', 'x@y.z')")) && denied(req(ANNA, "insert into tickets (type, title, body, status) values ('bug', 'abc', 'abc', 'resolved')")), 'address and status are not hers to fill in');
  ok(denied(req(ANNA, "update tickets set status = 'resolved'")), 'nor to change');
  ok(denied(req(BEN, `insert into ticket_messages (ticket_id, author, body) values ('${tid}', 'user', 'hi')`)) && denied(req(ANNA, `insert into ticket_messages (ticket_id, author, body) values ('${tid}', 'admin', 'hi')`)), 'he can not write in her thread, she can not write as the owner');
  ok(denied(req(ANNA, `select admin_set_ticket('${tid}', 'declined')`)) && denied(req(BEN, `select admin_delete_ticket('${tid}')`)) && denied(req(BEN, `select admin_reply('${tid}', 'x')`)), 'the owner functions check who is asking');

  // ---- a connected AI app: reads the log, writes the plan and the log, nothing else
  const ai = (label) => {
    ok(req(app(ANNA), "select count(*) from docs where path = 'yc'").out === '1' && !req(app(ANNA), "select yc_update('yc', '{\"e\":1}')").error, label + 'it reads and writes the plan');
    ok(denied(req(app(ANNA), doc('yc/secret'))) && !req(app(ANNA), doc('yc/notes/n' + n)).error, label + 'only under the paths it is allowed');
    ok(req(app(ANNA), "delete from docs where path = 'yc' returning 1").out === '', label + 'it deletes nothing');
    ok(req(app(ANNA), 'select * from tickets').out === '' && denied(req(app(ANNA), "insert into tickets (type, title, body) values ('bug', 'abc', 'abc')")), label + 'it neither reads nor sends tickets');
    ok(denied(req(app(ANNA), `insert into ticket_messages (ticket_id, author, body) values ('${tid}', 'user', 'hi')`)), label + 'nor writes in a thread');
    ok(req(app(OWNER), 'select is_admin()').out === 'f' && denied(req(app(OWNER), `select admin_delete_ticket('${tid}')`)), label + 'it is never the owner');
    ok(denied(req(app(ANNA), 'select delete_me()')), label + 'it can not delete the account');
  };
  ai('');
  install('tickets.sql'); // run again by itself, as the README says for an update
  ai('after running tickets.sql again: ');
  for (const [t, cols, vals] of [['calendar_feeds', 'token', "'" + 'a'.repeat(48) + "'"], ['push_subs', 'endpoint', "'https://web.push.apple.com/x'"], ['rest_alerts', 'fire_at', 'now()']]) {
    ok(denied(req(app(ANNA), `insert into ${t} (${cols}) values (${vals})`)), 'a connected app can not write ' + t);
    ok(!req(ANNA, `insert into ${t} (${cols}) values (${vals})`).error && req(app(ANNA), 'select * from ' + t).out === '' && req(BEN, 'select * from ' + t).out === '', 'she can; the app and other people do not see it: ' + t);
  }

  // ---- the calendar link: the token is the key
  sql(`update calendar_feeds set ics = 'BEGIN'`);
  ok(req(null, `select calendar_feed('${'a'.repeat(48)}')`).out === 'BEGIN' && req(null, `select calendar_feed('${'b'.repeat(48)}')`).out === '' && req(null, "select calendar_feed('%')").out === '', 'the right token gives the plan, a wrong one nothing');

  // ---- limits
  ok(/push_subs_https/.test(req(ANNA, "insert into push_subs (endpoint) values ('http://10.0.0.1/')").error || ''), 'a device address has to be https');
  const PUSH = (keys) => `insert into push_subs (endpoint, p256dh, auth) values ('https://web.push.apple.com/keys', ${keys})`;
  ok(!req(BEN, PUSH("repeat('k', 88), repeat('a', 24)")).error, 'the keys of a device fit');
  ok(/push_subs_keys/.test(req(ANNA, PUSH("repeat('k', 100000), 'a'")).error || '') && /push_subs_keys/.test(req(ANNA, PUSH("'k', repeat('a', 100000)")).error || ''), 'and have a size limit');
  const FEED = (prefs) => `insert into calendar_feeds (token, prefs) values ('${'c'.repeat(48)}', ${prefs}) on conflict (user_id) do update set prefs = excluded.prefs`;
  ok(!req(BEN, FEED(`'{"time": "18:00", "min": 75}'`)).error && /calendar_feeds_prefs/.test(req(BEN, FEED("jsonb_build_object('t', repeat('x', 100000))")).error || ''), 'the time and length of the calendar link fit, anything big does not');
  ok(/too_many_alerts/.test(req(ANNA, 'insert into rest_alerts select from generate_series(1, 9)').error || ''), 'a handful of rest alerts per person');
  const open = sql(`select string_agg(c.table_name || '.' || c.column_name, ' ') from information_schema.columns c
    where c.table_schema = 'public' and c.data_type in ('text', 'jsonb') and has_column_privilege('authenticated', 'public.' || c.table_name, c.column_name, 'insert')
      and not exists (select 1 from pg_constraint k join pg_attribute a on a.attrelid = k.conrelid and a.attnum = any (k.conkey)
        where k.contype = 'c' and k.conrelid = ('public.' || c.table_name)::regclass and a.attname = c.column_name)`);
  ok(open === '', 'every text a person can save has a limit: ' + open);
  ok(/docs_size/.test(req(BEN, `insert into docs (path, data) select 'yc/big', jsonb_build_object('t', repeat('x', 300000))`).error || ''), 'a document has a size limit');
  ok(/docs_path_len/.test(req(BEN, `insert into docs (path) values (repeat('p', 400))`).error || ''), 'and so has its name');
  const noise = (kb) => `jsonb_build_object('t', (select string_agg(md5(random()::text), '') from generate_series(1, ${kb * 32})))`; // text that does not compress
  const fill = (from, to, kb) => req(BEN, `insert into docs (path, data) select 'yc/f/' || i, ${noise(kb)} from generate_series(${from}, ${to}) i`);
  ok(!fill(1, 120, 240).error, '28 MB in one account goes in');
  ok(/too much data/.test(fill(200, 220, 240).error || ''), 'more than 30 MB does not');
  ok(!req(BEN, `insert into docs (path) values ('yc/small')`).error && !req(BEN, `update docs set data = '{"t": "short"}' where path = 'yc/f/1'`).error, 'small saves and making room still work');
  ok(!req(BEN, `insert into docs (path) select 'yc/s/' || i from generate_series(1, 40) i`).error && /too much data/.test(req(BEN, `update docs set data = ${noise(240)} where path like 'yc/s/%'`).error || ''), 'growing small documents afterwards is not a way around it');
  ok(!req(BEN, `update docs set data = ${noise(150)} where path = 'yc/f/2'`).error && !req(BEN, `select yc_update('yc/small', '{"n": 1}')`).error, 'nor does the limit stop a big document that gets smaller, or a small edit');
  // a day of food packs well: as it comes in it looks bigger than it lies on the disk. Taking one food away has to work in a full account too
  const many = `jsonb_build_object('entries', (select jsonb_object_agg('e' || i, jsonb_build_object('name', 'Wholemeal bread', 'kcal', 100, 'p', 4)) from generate_series(1, 120) i))`;
  ok(!req(BEN, `insert into docs (path, data) values ('yc/food/x', ${many})`).error, 'a day of food');
  for (let k = 240; k >= 1; k = Math.floor(k / 2)) while (!fill(5000 + k * 100 + Math.floor(Math.random() * 90), 0, k).error && !req(BEN, `insert into docs (path, data) values ('yc/g/' || gen_random_uuid(), ${noise(k)})`).error);
  ok(!req(BEN, `select yc_update('yc/food/x', '{"entries": {"e1": null}}')`).error, 'one food less in a full account');
  // what counts is the room a document takes on the disk: text that compresses well takes little, and may not be swapped for text that does not
  const used = (who) => Number(sql(`select sum(pg_column_size(data)) from public.docs where user_id = '${who}'`));
  sql(`insert into auth.users values ('${CARL}', 'carl@example.com'), ('${DORA}', 'dora@example.com')`);
  ok(!req(CARL, `insert into docs (path, data) select 'yc/z/' || i, jsonb_build_object('t', repeat('a', 250000)) from generate_series(1, 160) i`).error && used(CARL) < 1e6, '160 documents of one letter hardly take room: ' + used(CARL));
  const swap = [0, 1, 2, 3].map((k) => req(CARL, `update docs set data = ${noise(240)} where path in (select 'yc/z/' || i from generate_series(${k * 40 + 1}, ${k * 40 + 40}) i)`).error || '');
  ok(swap[0] === '' && /too much data/.test(swap[3]) && used(CARL) <= 31457280, 'swapping them for real text counts: ' + used(CARL) + ' ' + swap.map((x) => x.slice(0, 40)));
  ok(!req(DORA, "insert into docs (path) select 'yc/t/' || i from generate_series(1, 5000) i").error && /too much data/.test(req(DORA, `update docs set data = ${noise(7)}`).error || '') && used(DORA) <= 31457280, 'so does growing thousands of tiny documents a little: ' + used(DORA));
  sql(`delete from auth.users where id in ('${CARL}', '${DORA}')`);
  ok(!req(ANNA, doc('yc/other')).error, 'someone else notices nothing');

  // ---- live sync: a deletion is sent to everyone who listens, whoever it belongs to (row-level security does not apply to it), so it is not sent at all
  sql("select pg_create_logical_replication_slot('live', 'pgoutput')");
  const live = () => { const l = sql("select string_agg(chr(get_byte(data, 0)), '') from pg_logical_slot_get_binary_changes('live', null, null, 'proto_version', '1', 'publication_names', 'supabase_realtime')"); return ['I', 'U', 'D'].map((x) => l.split(x).length - 1).join(' '); };
  req(ANNA, doc('yc/body/2026-12-20')); req(ANNA, `select yc_update('yc/body/2026-12-20', '{"kg": 71}')`);
  ok(live() === '1 1 0', 'her other devices hear of what she adds and changes');
  req(ANNA, "delete from docs where path = 'yc/body/2026-12-20'");
  ok(live() === '0 0 0', 'nobody hears of what she deletes');

  // ---- answers after a merge: the key opens one door only
  {
    const key = sql('select public.ticket_bot_new_key()');
    const send = (title) => req(BEN, `insert into tickets (type, title, body) values ('feature', '${title}', 'Please') returning id`).out;
    const answer = (id, kind, text, k = key, who = null) => req(who, `select ticket_answer('${k}', '${id}', '${kind}', '${text}')`);
    const state = (id) => sql(`select concat_ws('|', status, outcome, resolution_note) from public.tickets where id = '${id}'`);
    const a = send('Dark mode'), d = send('Night mode');
    ok(/^[0-9a-f]{64}$/.test(key) && sql('select key_hash from public.ticket_bot') !== key, 'a long key, and only its hash is kept');
    for (const who of [null, BEN, OWNER]) ok(denied(req(who, 'select ticket_bot_new_key()')) && denied(req(who, `select tickets_set('${a}', 'resolved', 'built', 'x', null)`)), 'nobody makes a key or sets a ticket over the API');
    ok(denied(answer(a, 'built', 'Done', 'wrong')) && denied(req(null, `select ticket_answer(null, '${a}', 'built', 'Done')`)) && denied(answer(a, 'built', 'Done', key, BEN)), 'no key, a wrong key, or a signed-in user: refused');
    ok(answer(a, 'built', 'Done').out === 'not accepted' && state(a) === 'open', 'a ticket that the owner did not accept stays as it is');
    req(OWNER, `select admin_set_ticket('${d}', 'open', null, null, '${a}')`); req(OWNER, `select admin_set_ticket('${a}', 'planned')`);
    ok(!!answer(a, 'declined', 'No').error && !!answer(a, 'built', ' ').error && state(a) === 'planned', 'it declines nothing and sends nothing empty');
    ok(answer(d, 'built', 'Done').out === 'not accepted', 'a duplicate follows its original only');
    ok(answer(a, 'question', 'Which one?').out === 'sent' && state(a) === 'needs_info' && answer(a, 'question', 'Which one?').out === 'already', 'a question, once');
    ok(answer(a, 'built', 'Done').out === 'not accepted', 'not finished while the question is open');
    ok(!req(BEN, `insert into ticket_messages (ticket_id, author, body) values ('${a}', 'user', 'This one')`).error && state(a) === 'open', 'the reply brings it back to the owner');
    req(OWNER, `select admin_set_ticket('${a}', 'planned')`);
    ok(answer(a, 'built', 'Done').out === 'sent' && state(a) === 'resolved|built|Done' && state(d) === 'resolved|built|Done', 'accepted again: finished, with its duplicate');
    ok(answer(a, 'built', 'Done').out === 'already' && answer(a, 'built', 'Other').out === 'not accepted' && state(a) === 'resolved|built|Done', 'a finished ticket keeps its answer');
    const next = sql('select public.ticket_bot_new_key()'); ok(denied(answer(a, 'built', 'Done')) && answer(a, 'built', 'Done', next).out === 'already', 'a new key replaces the old one');
    sql(`delete from public.tickets where id in ('${a}', '${d}')`);
  }

  // ---- two tickets of one person, one linked to the other as a duplicate: the account can still be deleted. In what order Postgres takes the rows depends
  // on the statistics of the table, so this is a table like a live one, with both directions of the link
  sql(`insert into auth.users select gen_random_uuid(), 'p' || i || '@example.com' from generate_series(1, 20) i;
    insert into public.tickets (user_id, type, title, body) select id, 'bug', 'Some title', 'Some text' from auth.users where email like 'p%';`);
  for (const [label, dup, orig] of [['the newer', 1, 0], ['the older', 0, 1]]) {
    sql(`insert into auth.users values ('${CARL}', 'carl@example.com')`);
    const own = ['one', 'two'].map((x) => req(CARL, `insert into tickets (type, title, body) values ('bug', 'Timer ${x}', 'It broke') returning id`).out);
    const other = req(BEN, "insert into tickets (type, title, body) values ('bug', 'Timer too', 'It broke') returning id").out;
    for (const d of [own[dup], other]) ok(req(OWNER, `select status from admin_set_ticket('${d}', 'open', null, null, '${own[orig]}')`).out === 'open', 'linked to ' + own[orig]);
    ok(!req(OWNER, `select admin_set_ticket('${own[orig]}', 'planned')`).error && sql(`select status from public.tickets where id = '${other}'`) === 'planned', 'a duplicate follows its original');
    sql('vacuum analyze public.tickets');
    const gone = req(CARL, 'select delete_me()');
    ok(!gone.error && sql(`select count(*) from auth.users where id = '${CARL}'`) === '0' && sql(`select count(*) from public.tickets where user_id = '${CARL}'`) === '0', label + ' ticket linked: the account and both tickets are gone ' + (gone.error || ''));
    ok(sql(`select status || ' ' || (duplicate_of is null) from public.tickets where id = '${other}'`) === 'open true', "someone else's duplicate is back in the owner's queue, on its own");
    sql(`delete from public.tickets where id = '${other}'`);
  }
  sql("delete from auth.users where email like 'p%'");

  // ---- deleting the account takes everything with it; the files can be run again
  ok(!req(ANNA, 'select delete_me()').error && ['docs', 'tickets', 'calendar_feeds', 'push_subs', 'rest_alerts', 'strava_links'].every((t) => sql(`select count(*) from public.${t} where user_id = '${ANNA}'`) === '0') && sql('select count(*) from auth.users') === '2', 'her account and all her rows are gone, the others stay');
  FILES.forEach(install);
  ok(req(BEN, "select data from docs where path = 'yc'").out === '{"b": 2}', 'all files can be run again, the data stays');
  // rows from before a limit existed do not stop the files, and stay
  sql(`alter table public.calendar_feeds drop constraint calendar_feeds_prefs; alter table public.push_subs drop constraint push_subs_keys;
    update public.calendar_feeds set prefs = jsonb_build_object('t', repeat('x', 5000)) where user_id = '${BEN}'; update public.push_subs set p256dh = repeat('k', 5000) where user_id = '${BEN}';`);
  FILES.forEach(install);
  ok(sql(`select octet_length(prefs::text) > 5000 from public.calendar_feeds where user_id = '${BEN}'`) === 't' && /calendar_feeds_prefs/.test(req(BEN, FEED("jsonb_build_object('t', repeat('x', 5000))")).error || ''), 'also over rows that are too big, and the limit holds from then on');
  console.log(n + ' checks passed');
} finally {
  server.kill('SIGINT'); // under runuser the signal goes on to Postgres
  await Promise.race([stopped, new Promise((r) => setTimeout(r, 4000))]);
  if (server.exitCode === null) { try { execFileSync('kill', ['-9', fs.readFileSync(dir + '/data/postmaster.pid', 'utf8').split('\n')[0]]); } catch (e) { /* it stopped in the meantime */ } }
  fs.rmSync(dir, { recursive: true, force: true });
}
