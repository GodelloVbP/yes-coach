// Yes Coach! service worker. Two jobs: shows the "Rest is over" notification when a push arrives, and lets the app open with no signal.
// Offline start is network first: every request of the app's own files goes to the network, and only when that fails (no signal, or the
// page itself takes longer than WAIT) is the copy from the last visit used. Online, nothing is ever served from here, so nobody is stuck on an old release.
// One exception: when the stored page is shown because the new one is slow, its files come from here too. The site ignores ?v=, so the network would
// give that old page the files of the new release.
// The files carry ?v=<release>, so the stored index.html names exactly the files of its own release. A new index.html is stored only after all its
// files are, so what is stored always opens with no signal; then the files of releases older than the previous one are dropped. Cross-origin requests (Supabase, the human check), other methods and
// privacy.html, connect.html and consent.html are never touched.
const STORE = 'yc-push-text';
const read = async () => {
  try { const r = await (await caches.open(STORE)).match(new Request('text')); return r ? await r.json() : null; } catch (e) { return null; }
};
const APP = 'yc-app';
const WAIT = 3500; // ms the page may take before the stored one is shown instead (the fetch goes on and is stored for next time)
const FILE = /\.(?:js|css|json|woff2?|png|svg|webmanifest|ico)$/i; // the app's own files; the other html pages are not in this list
const here = (p) => new URL(p, self.location.href);
const homeKey = () => here('index.html').href;
const release = (url) => { const v = new URL(url).searchParams.get('v'); return v && /^\d{8,}$/.test(v) ? v : null; }; // a build string; icons use ?v=3
// keep this release and the one before it; a page still open on the previous release can still ask for its files
const prune = async (c, cur) => {
  const keys = await c.keys();
  const all = [...new Set(keys.map((k) => release(k.url)).filter(Boolean))].filter((v) => v < cur).sort();
  const keep = new Set([cur, all[all.length - 1]]);
  await Promise.all(keys.filter((k) => { const v = release(k.url); return v && !keep.has(v); }).map((k) => c.delete(k)));
};
// the files of its release that a page names, on this site
const filesOf = (html) => [...new Set([...html.matchAll(/(?:src|href)="([^"#]+\?v=\d{8,})"/g)].map((m) => here(m[1]).href))].filter((u) => new URL(u).origin === self.location.origin && FILE.test(new URL(u).pathname));
const savePage = async (c, res) => {
  const html = await res.clone().text();
  const all = await Promise.all(filesOf(html).map(async (u) => {
    if (await c.match(new Request(u), { ignoreVary: true })) return true;
    try { const r = await fetch(u); if (r.ok) await c.put(new Request(u), r); return r.ok; } catch (e) { return false; }
  }));
  if (all.includes(false)) return; // the signal went away halfway: the page before this one stays, with its files
  await c.put(homeKey(), res);
  const m = /\?v=(\d{8,})/.exec(html);
  if (m) await prune(c, m[1]);
};
const saveFile = async (c, req, res, skipKnown) => {
  if (skipKnown && (await c.match(req, { ignoreVary: true }))) { if (res.body) res.body.cancel().catch(() => {}); return; } // a versioned address always holds the same file
  await c.put(req, res);
};
let old = null; // the release of the stored page, while that one is on screen instead of the network's
// the page: network, but not longer than WAIT when a stored copy exists
const page = (e) => {
  let saved = Promise.resolve();
  const net = fetch(e.request).then((r) => { if (r.ok && !r.redirected) { const copy = r.clone(); saved = caches.open(APP).then((c) => savePage(c, copy)).catch(() => {}); } return r; }, () => null);
  e.waitUntil(net.then(() => saved));
  return (async () => {
    const first = await Promise.race([net, new Promise((r) => setTimeout(() => r(undefined), WAIT))]);
    old = null;
    if (first && first.status < 500) return first;
    const hit = await (await caches.open(APP)).match(homeKey(), { ignoreVary: true });
    const v = hit && /\?v=(\d{8,})/.exec(await hit.clone().text());
    if (v) old = v[1];
    if (first === undefined) return hit || (await net) || Response.error(); // slow: the stored page now, the new one is being stored
    return hit || first || Response.error(); // no network (null) or a server error
  })();
};
const file = (e) => {
  const req = e.request;
  const versioned = new URL(req.url).searchParams.has('v');
  if (old && release(req.url) === old) return caches.open(APP).then((c) => c.match(req, { ignoreVary: true })).then((r) => r || fetch(req).catch(() => Response.error()));
  let saved = Promise.resolve();
  const net = fetch(req).then((r) => { if (r.ok && r.type === 'basic') { const copy = r.clone(); saved = caches.open(APP).then((c) => saveFile(c, req, copy, versioned)).catch(() => {}); } return r; }, () => null);
  e.waitUntil(net.then(() => saved));
  return net.then(async (r) => r || (await (await caches.open(APP)).match(req, { ignoreVary: true })) || Response.error());
};
self.addEventListener('fetch', (e) => {
  const r = e.request;
  if (r.method !== 'GET' || r.headers.has('range')) return;
  const u = new URL(r.url);
  if (u.origin !== self.location.origin) return;
  if (r.mode === 'navigate') { if (/(?:\/|\/index\.html)$/.test(u.pathname)) e.respondWith(page(e)); return; }
  if (FILE.test(u.pathname) && !/\/sw\.js$/.test(u.pathname)) e.respondWith(file(e));
});
// a first visit: the page that started this worker was loaded before it took over, so store it and its files now (their release is in their address)
const warm = async () => {
  const c = await caches.open(APP);
  const res = await fetch(homeKey(), { cache: 'no-cache' });
  if (res.ok && !res.redirected) await savePage(c, res);
};
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim().then(() => warm()).catch(() => {})));
// the app sends the words in the person's language; they are kept here for the next push
self.addEventListener('message', (e) => {
  const d = e.data;
  if (d && d.type === 'text' && typeof d.title === 'string' && typeof d.body === 'string') {
    e.waitUntil(caches.open(STORE).then((c) => c.put(new Request('text'), new Response(JSON.stringify({ title: d.title.slice(0, 80), body: d.body.slice(0, 160) })))));
  }
});
self.addEventListener('push', (e) => {
  e.waitUntil((async () => {
    const t = (await read()) || {};
    await self.registration.showNotification(t.title || 'Rest is over', { body: t.body || 'Time for the next set.', tag: 'yc-rest', renotify: true, icon: 'icon-192.png' });
  })());
});
self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((cs) => (cs.length ? cs[0].focus() : self.clients.openWindow('./'))));
});
