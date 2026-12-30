// Answers to tickets after a merge (tools/ticket-replies.mjs): what may stand in the file, which answers go out, and when. Run: node tests/ticketreplies.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { FILE, parse, added, waitLive, send, sendAll } from '../tools/ticket-replies.mjs';

let n = 0; const ok = (c, m) => { n += 1; assert.ok(c, m); };
const throws = (fn, re, m) => { n += 1; assert.throws(fn, re, m); };
const A = '11111111-2222-4333-8444-555555555555', B = '11111111-2222-4333-8444-666666666666';
const r = (ticket, answer = 'built', text = 'Done.') => ({ ticket, answer, text });
const p = (...l) => parse(JSON.stringify(l));

ok(Array.isArray(parse(readFileSync(new URL('../' + FILE, import.meta.url), 'utf8'))), 'the file in the repo is well formed');
ok(p(r(A), r(B, 'question', 'Which one?')).length === 2, 'answers and questions');
for (const [bad, re] of [[r('1'), /not the ID/], [r(A, 'declined'), /one of/], [r(A, 'built', ' '), /1 to 2000/], [r(A, 'built', 'x'.repeat(2001)), /1 to 2000/],
  [r(A, 'built', 'Mail me at a@b.nl'), /public/], [{ ticket: A, text: 'x' }, /nothing else/], [{ ...r(A), name: 'Anna' }, /nothing else/]]) throws(() => p(bad), re, JSON.stringify(bad).slice(0, 80));
throws(() => parse('{}'), /not a list/, 'a list only');

ok(added([r(A)], [r(A), r(B)]).map((x) => x.ticket).join() === B, 'only what is new goes out');
ok(added([r(A, 'question', 'Which?')], [r(A, 'question', 'Which?'), r(A)])[0].answer === 'built', 'after a question the same ticket can get its answer');
throws(() => added([], [r(A), r(A, 'question', 'x')]), /two new answers/, 'one answer per ticket at a time');

// live: the old copy first, then an error, then the new one
let calls = 0;
const get = async () => { calls += 1; if (calls === 2) throw new Error('offline'); return new Response(JSON.stringify(calls < 3 ? [] : [r(A)])); };
await waitLive('https://x.test/', [r(A)], { get, pause: 0 });
ok(calls === 3, 'waits until the site has the change');
await assert.rejects(waitLive('https://x.test/', [r(B)], { get, pause: 0, tries: 3 }), /nothing was sent/); n += 1;

let req;
const post = (status, body) => async (url, o) => { req = { url, ...o }; return new Response(JSON.stringify(body), { status }); };
const cfg = { supabaseUrl: 'https://db.test', supabaseAnonKey: 'pub' };
ok(await send(cfg, 'k', r(A), post(200, 'sent')) === 'sent' && req.url === 'https://db.test/rest/v1/rpc/ticket_answer' && !req.url.includes('k=') && JSON.parse(req.body).p_ticket === A, 'one call, the key in the body');
await assert.rejects(send(cfg, 'k', r(A), post(403, { message: 'not allowed' })), /403: not allowed/); n += 1;
const failed = await sendAll([r(A), r(B)], async (x) => { if (x.ticket === A) throw new Error('no'); return 'sent'; });
ok(failed.join() === A, 'one that fails does not stop the next, and is named');
ok((await sendAll([r(A), r(B)], async (x) => (x.ticket === A ? 'already' : 'not accepted'))).join() === B, 'sent before is fine, not accepted is a failure');
console.log(n + ' checks passed');
