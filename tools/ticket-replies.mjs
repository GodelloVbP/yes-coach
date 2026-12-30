// Answers accepted tickets once the change that handles them is live. .github/workflows/ticket-replies.yml runs it after every merge that
// touches ticket-replies.json. Only entries that are new since the last push are sent, and the database (ticket_answer in tickets.sql) only
// answers tickets that the owner accepted (Planned).
// Check the file:  node tools/ticket-replies.mjs --check
// Send:            YC_TICKET_KEY=... node tools/ticket-replies.mjs <commit before the push>
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

export const FILE = 'ticket-replies.json';
const ANSWERS = ['built', 'fixed', 'thanks', 'question'];
const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const same = (a, b) => a.ticket === b.ticket && a.answer === b.answer && a.text === b.text;

export const parse = (json) => {
  const list = JSON.parse(json);
  if (!Array.isArray(list)) throw new Error(FILE + ' is not a list');
  list.forEach((r, i) => {
    const bad = (why) => { throw new Error(FILE + ', entry ' + (i + 1) + ': ' + why); };
    if (!r || typeof r !== 'object' || Object.keys(r).sort().join() !== 'answer,text,ticket') bad('needs ticket, answer and text, and nothing else');
    if (!UUID.test(r.ticket)) bad('ticket is not the ID of a ticket');
    if (!ANSWERS.includes(r.answer)) bad('answer is one of ' + ANSWERS.join(', '));
    if (typeof r.text !== 'string' || r.text !== r.text.trim() || !r.text || [...r.text].length > 2000) bad('text is 1 to 2000 characters, with no spaces around it');
    if (/\S@\S+\.\S/.test(r.text)) bad('no email addresses: this file is public');
  });
  return list;
};
export const added = (before, now) => {
  const list = now.filter((r) => !before.some((b) => same(b, r)));
  if (new Set(list.map((r) => r.ticket)).size !== list.length) throw new Error(FILE + ': two new answers for one ticket');
  return list;
};

// The site is live when its own copy of the file has these answers: it is published together with the rest of the change.
export const waitLive = async (site, list, { get = fetch, pause = 10000, tries = 90 } = {}) => {
  for (let i = 0; i < tries; i += 1) {
    if (i) await new Promise((r) => setTimeout(r, pause));
    try {
      const res = await get(site + FILE + '?t=' + Date.now(), { signal: AbortSignal.timeout(20000) });
      if (res.ok) { const live = parse(await res.text()); if (list.every((r) => live.some((l) => same(l, r)))) return; }
    } catch (e) { console.log('site not ready: ' + e.message); }
  }
  throw new Error('the change did not come live in time, nothing was sent. Run this job again.');
};

// 'sent', or 'already' when this same answer was there: running the job twice sends nothing twice
export const send = async (cfg, key, r, post = fetch) => {
  const res = await post(cfg.supabaseUrl + '/rest/v1/rpc/ticket_answer', {
    method: 'POST',
    headers: { apikey: cfg.supabaseAnonKey, 'Content-Type': 'application/json' },
    body: JSON.stringify({ p_key: key, p_ticket: r.ticket, p_answer: r.answer, p_text: r.text }),
    signal: AbortSignal.timeout(20000),
  });
  const body = await res.json();
  if (!res.ok) throw new Error('the database answered ' + res.status + ': ' + (body && body.message));
  return body;
};

// one that fails does not hold up the others; the failures are given back
export const sendAll = async (list, one) => {
  const failed = [];
  for (const r of list) {
    let got;
    try { got = await one(r); } catch (e) { got = e.message; }
    console.log(r.ticket + ' ' + r.answer + ': ' + got);
    if (got !== 'sent' && got !== 'already') failed.push(r.ticket);
  }
  return failed;
};

const main = async () => {
  const now = parse(readFileSync(FILE, 'utf8'));
  if (process.argv[2] === '--check') { console.log(FILE + ': ' + now.length + ' answers, all well formed'); return; }
  const from = process.argv[2] || '';
  if (!/^[0-9a-f]{40}$/.test(from)) throw new Error('give the commit before the push');
  const git = (...a) => execFileSync('git', a, { encoding: 'utf8' });
  const before = git('ls-tree', '--name-only', from, FILE).trim() ? parse(git('show', from + ':' + FILE)) : [];
  const list = added(before, now);
  if (!list.length) { console.log('No new answers.'); return; }
  const key = process.env.YC_TICKET_KEY;
  if (!key) throw new Error('the secret YC_TICKET_KEY is missing (README, Ticket replies). Nothing was sent.');
  const win = {};
  new Function('window', readFileSync('config.js', 'utf8'))(win);
  const cfg = win.YC_CONFIG;
  await waitLive(cfg.appUrl, list);
  const failed = await sendAll(list, (r) => send(cfg, key, r));
  if (failed.length) throw new Error('not answered: ' + failed.join(', ') + '. "not accepted" means that the ticket is not Planned in the app.');
};
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) main().catch((e) => { console.error(e.message); process.exit(1); });
