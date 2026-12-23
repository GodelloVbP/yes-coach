// The service worker (sw.js) run against stand-ins for its environment: it keeps the words it is sent, shows them on a push,
// opens or focuses the app on a click, and answers from its copy of the app only when the network fails. Run: node tests/sw.test.mjs
import vm from 'node:vm';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const handlers = {};
const shown = [];
const focused = [];
let clients = [];
const opened = [];
const self = {
  location: { href: 'https://x.test/app/sw.js', origin: 'https://x.test' },
  addEventListener: (type, fn) => { handlers[type] = fn; },
  skipWaiting: () => {},
  clients: { claim: async () => {}, matchAll: async () => clients, openWindow: async (u) => { opened.push(u); } },
  registration: { showNotification: async (title, opts) => { shown.push({ title, opts }); } },
};
// named caches of address -> response, like the browser's Cache API (the push store keeps its words under the key 'text')
const named = new Map();
const keyOf = (r) => (typeof r === 'string' ? r : r.url);
const cacheOf = (name) => {
  if (!named.has(name)) named.set(name, new Map());
  const m = named.get(name);
  return {
    put: async (req, res) => { const body = await res.text(); const copy = new Response(body, { status: res.status }); Object.defineProperty(copy, 'type', { value: 'basic' }); m.set(keyOf(req), copy); },
    match: async (req) => { const r = m.get(keyOf(req)); return r ? r.clone() : undefined; },
    keys: async () => [...m.keys()].map((url) => ({ url })),
    delete: async (req) => m.delete(keyOf(req)),
  };
};
const caches = { open: async (name) => cacheOf(name) };
class Req { constructor(u) { this.url = u; } } // a browser resolves a relative address against the worker's own; here it is only a key
const net = { up: true, delay: 0, status: 200, files: {} }; // the network stand-in
const fakeFetch = async (r) => {
  const url = typeof r === 'string' ? r : r.url;
  if (net.delay) await new Promise((ok) => setTimeout(ok, net.delay));
  if (!net.up || (net.lost && url.endsWith(net.lost))) throw new TypeError('Failed to fetch');
  const res = new Response(net.files[url.split('?')[0]] ?? ('body of ' + url), { status: net.status });
  Object.defineProperty(res, 'type', { value: 'basic' });
  return res;
};
// the wait before the stored page is shown is shortened for the test; the code only passes it to setTimeout
vm.runInNewContext(readFileSync(new URL('../sw.js', import.meta.url), 'utf8'), { self, caches, Request: Req, Response, JSON, URL, Promise, Set, fetch: fakeFetch, setTimeout: (f) => setTimeout(f, 60) });

let n = 0; const ok = (c, m) => { n += 1; assert.ok(c, m); };
const run = async (type, ev) => { let p; handlers[type]({ ...ev, waitUntil: (x) => { p = x; } }); await p; };

ok(['install', 'activate', 'fetch', 'message', 'push', 'notificationclick'].every((t) => typeof handlers[t] === 'function'), 'handles install, activate, fetch, message, push, click');
await run('push', {});
ok(shown.length === 1 && shown[0].title === 'Rest is over' && shown[0].opts.body === 'Time for the next set.', 'a push before any words were sent still says something: ' + JSON.stringify(shown[0]));
await run('message', { data: { type: 'text', title: 'Die Pause ist vorbei', body: 'Zeit für den nächsten Satz.' } });
await run('push', {});
ok(shown[1].title === 'Die Pause ist vorbei' && shown[1].opts.body === 'Zeit für den nächsten Satz.', 'the words the app sent are used');
ok(shown[1].opts.tag === 'yc-rest' && shown[1].opts.renotify === true, 'one notification at a time, it rings again');
await run('message', { data: { type: 'other', title: 'x', body: 'y' } });
await run('message', { data: { type: 'text', title: 5, body: 'y' } });
await run('push', {});
ok(shown[2].title === 'Die Pause ist vorbei', 'a wrong message changes nothing');
await run('message', { data: { type: 'text', title: 'x'.repeat(500), body: 'y'.repeat(500) } });
await run('push', {});
ok(shown[3].title.length === 80 && shown[3].opts.body.length === 160, 'long words are cut');
let closed = 0;
clients = [];
await run('notificationclick', { notification: { close: () => { closed += 1; } } });
ok(closed === 1 && opened.join() === './', 'a click with no window open starts the app');
clients = [{ focus: async () => { focused.push(1); } }];
await run('notificationclick', { notification: { close: () => { closed += 1; } } });
ok(focused.length === 1 && opened.length === 1, 'a click with the app open focuses it');

// ---------------------------------------------------------------- offline start: network first, the stored copy only when the network fails
const O = 'https://x.test/app/';
const req = (url, o = {}) => ({ url, method: 'GET', mode: 'no-cors', headers: { has: () => false }, ...o });
// a fetch event: the answer (undefined when the worker leaves the request to the browser), after the background work it asked for is done
const fetchEv = async (r) => {
  let answer; const work = [];
  handlers.fetch({ request: r, respondWith: (p) => { answer = Promise.resolve(p); }, waitUntil: (p) => work.push(p) });
  const res = answer && (await answer);
  await Promise.all(work);
  return res;
};
const stored = () => [...(named.get('yc-app') || new Map()).keys()];
const textOf = (u) => named.get('yc-app').get(u).clone().text();
const html = (v) => '<html><script src="web.js?v=' + v + '"></script><link href="icon-192.png?v=3"></html>';
const nav = (u = O + 'index.html') => req(u, { mode: 'navigate' });

ok((await fetchEv(req('https://xyz.supabase.co/rest/v1/docs'))) === undefined, 'a request to another origin is left to the network');
ok((await fetchEv(req(O + 'web.js?v=202601010000', { method: 'POST' }))) === undefined, 'a POST is left to the network');
ok((await fetchEv(nav(O + 'privacy.html'))) === undefined && (await fetchEv(nav(O + 'consent.html'))) === undefined && (await fetchEv(nav(O + 'connect.html'))) === undefined, 'the other pages are left to the network');
ok((await fetchEv(req(O + 'web.js', { headers: { has: (h) => h === 'range' } }))) === undefined, 'a range request is left to the network');
ok((await fetchEv(req(O + 'sw.js'))) === undefined, 'the worker itself is left to the browser');
ok((await fetchEv(req(O + 'data.bin'))) === undefined && stored().length === 0, 'a file type the app does not use is left alone and nothing is stored yet');

// online: the network answer is returned and a copy is kept
net.files[O + 'index.html'] = html('202601010000');
let r = await fetchEv(nav());
ok((await r.text()) === html('202601010000') && stored().sort().join() === [O + 'index.html', O + 'web.js?v=202601010000'].join(), 'online the page comes from the network and is stored with the files it names: ' + stored());
net.files[O + 'foods-usda.json'] = 'x'.repeat(1000);
r = await fetchEv(req(O + 'foods-usda.json?v=202601010000'));
ok((await r.text()).length === 1000 && stored().includes(O + 'foods-usda.json?v=202601010000'), 'online a file comes from the network and is stored');
const size = stored().length;
net.files[O + 'foods-usda.json'] = 'y'.repeat(1000);
r = await fetchEv(req(O + 'foods-usda.json?v=202601010000'));
ok((await r.text()) === 'y'.repeat(1000), 'online the answer is always the network one, never the stored one');
ok((await textOf(O + 'foods-usda.json?v=202601010000')) === 'x'.repeat(1000) && stored().length === size, 'a versioned address that is stored is not stored again');
await fetchEv(req(O + 'manifest.webmanifest'));
net.files[O + 'manifest.webmanifest'] = 'new';
await fetchEv(req(O + 'manifest.webmanifest'));
ok((await textOf(O + 'manifest.webmanifest')) === 'new', 'a file with no version in its address is stored again every time');
net.status = 404;
await fetchEv(req(O + 'missing.json'));
net.status = 200;
ok(!stored().includes(O + 'missing.json'), 'an answer that is not ok is not stored');

// offline: the copy of the last visit
net.up = false;
r = await fetchEv(nav());
ok((await r.text()) === html('202601010000'), 'offline the stored page opens');
r = await fetchEv(nav(O));
ok((await r.text()) === html('202601010000'), 'offline the start address opens the stored page too');
r = await fetchEv(nav(O + '?code=abc'));
ok((await r.text()) === html('202601010000'), 'offline an address with a query opens the stored page');
r = await fetchEv(req(O + 'foods-usda.json?v=202601010000'));
ok((await r.text()) === 'x'.repeat(1000), 'offline a stored file is answered');
r = await fetchEv(req(O + 'plates.js?v=202601010000'));
ok(r.type === 'error', 'offline a file that was never stored fails like the network would');
net.up = true;

// a slow page: the stored one is shown after the wait and the new one is stored when it arrives
net.delay = 200; net.files[O + 'index.html'] = html('202601020000');
r = await fetchEv(nav());
ok((await r.text()) === html('202601010000'), 'a page slower than the wait is answered from the stored copy');
ok((await textOf(O + 'index.html')) === html('202601020000'), 'and the slow answer is stored for the next time');
ok(stored().includes(O + 'web.js?v=202601020000'), 'with its files, so it opens with no signal the next time');
net.delay = 0;
// the page on screen is the old one: its files are the old ones too, although the site answers any ?v= with the new release
net.files[O + 'web.js'] = 'new web.js';
r = await fetchEv(req(O + 'web.js?v=202601010000'));
ok((await r.text()) === 'body of ' + O + 'web.js?v=202601010000', 'a stored page that is shown gets the files of its own release');
r = await fetchEv(req(O + 'plates.js?v=202601010000'));
ok((await r.text()) === 'body of ' + O + 'plates.js?v=202601010000', 'and a file of it that is not stored comes from the network');
r = await fetchEv(nav());
r = await fetchEv(req(O + 'web.js?v=202601020000'));
ok((await r.text()) === 'new web.js', 'once the page comes from the network again, so do its files');
delete net.files[O + 'web.js'];
// the signal goes away after the new page came in, before its files did: the page before it stays, because that one opens with no signal
net.files[O + 'index.html'] = html('202601025000'); net.lost = 'web.js?v=202601025000';
r = await fetchEv(nav());
ok((await r.text()) === html('202601025000') && (await textOf(O + 'index.html')) === html('202601020000'), 'a new page whose files did not come in is shown but not stored');
net.lost = '';
net.status = 503; net.files[O + 'index.html'] = 'error page';
r = await fetchEv(nav());
ok((await r.text()) === html('202601020000'), 'a server error on the page falls back to the stored copy');
net.status = 200;
named.delete('yc-app');
net.delay = 200; net.files[O + 'index.html'] = html('202601030000');
r = await fetchEv(nav());
ok((await r.text()) === html('202601030000'), 'with no copy stored the page is waited for');
net.delay = 0;

// releases: the last two stay, older files are dropped; icons (?v=3) and the push words are untouched
named.delete('yc-app');
await run('message', { data: { type: 'text', title: 'Pause', body: 'Weiter' } });
for (const v of ['202601010000', '202601020000', '202601030000']) {
  await fetchEv(req(O + 'web.js?v=' + v)); await fetchEv(req(O + 'icon-192.png?v=3'));
  net.files[O + 'index.html'] = html(v);
  await fetchEv(nav());
}
const left = stored();
ok(!left.some((u) => u.includes('202601010000')) && !left.includes(O + 'web.js?v=202601010000') && left.includes(O + 'web.js?v=202601020000') && left.includes(O + 'web.js?v=202601030000'), 'only the last two releases stay: ' + left);
ok(left.includes(O + 'icon-192.png?v=3') && left.includes(O + 'index.html'), 'icons and the page stay');
await run('push', {});
ok(shown[shown.length - 1].title === 'Pause', 'the push words are untouched by the app cache');
ok([...named.get('yc-push-text').keys()].join() === 'text', 'nothing of the app is stored with the push words');

// a first visit: when the worker takes over it stores the page and the files named in it
named.delete('yc-app');
net.files[O + 'index.html'] = '<html><script src="web.js?v=202601040000"></script><script src="https://cdn.example/x.js?v=202601040000"></script><link href="fonts/fonts.css?v=202601040000"></html>';
await run('activate', {});
ok(stored().includes(O + 'index.html') && stored().includes(O + 'web.js?v=202601040000') && stored().includes(O + 'fonts/fonts.css?v=202601040000'), 'taking over stores the page and its files: ' + stored());
ok(!stored().some((u) => u.includes('cdn.example')), 'but no file of another origin');
console.log(n + ' service worker checks passed');
