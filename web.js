// Yes Coach! on the web: sign-in, and the same storage interface the app uses inside claude.ai (window.claude.use),
// backed by Supabase. The app does not know which one it runs on, apart from window.YC_WEB for web-only screens.
(() => {
  'use strict';
  const cfg = window.YC_CONFIG || {};
  window.YC_WEB = true;
  const $ = (s) => document.querySelector(s);
  const EMAIL_RE = /^\S+@\S+\.\S+$/;
  // The link in the confirmation and reset emails comes back here as #access_token=... (implicit flow: it works on any device, because the link
  // itself carries the session; PKCE would need the browser that signed up) or, when it is used up or expired, as #error=...&error_description=...
  // Supabase signs the person in from the first and clears the address bar; the second it leaves in place, so it is read and removed here.
  let linkError = false;
  let otherLink = false; // a sign-in link for another account than the one signed in here
  // the person stored on this device (also for an opening with no signal, when the saved token has run out and cannot be renewed yet)
  const storedUser = () => {
    try { const k = Object.keys(localStorage).find((x) => /^sb-.+-auth-token$/.test(x)); const s = k && JSON.parse(localStorage.getItem(k)); return s && s.user && s.user.id && s.refresh_token ? s.user : null; } catch (e) { return null; }
  };
  let stravaBack = false; // Strava brought the person back, and connecting it still has to be finished (strava.js)
  let recoveryLink = false; // the reset link: the new-password form must be up before anything else signs the person in
  try {
    const q = new URLSearchParams(location.hash.replace(/^#/, '') + '&' + location.search.replace(/^\?/, ''));
    // Someone can send you a link that signs you in to THEIR account, and what you log next would be theirs to read. So while a person is signed in,
    // a link for anybody else is dropped before the sign-in code sees it.
    // Every token in the address has to be theirs: with two of them, the sign-in code takes the last.
    const mine = q.get('access_token') && storedUser();
    if (mine) {
      const sub = (tok) => { try { return JSON.parse(atob(tok.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).sub; } catch (e) { return null; } };
      if (q.getAll('access_token').some((tok) => sub(tok) !== mine.id)) { otherLink = true; q.delete('access_token'); history.replaceState(null, '', location.pathname); }
    }
    stravaBack = q.get('strava') === 'finish';
    recoveryLink = q.get('type') === 'recovery' && !!q.get('access_token');
    if (q.get('error') || q.get('error_description') || q.get('error_code')) {
      linkError = true;
      history.replaceState(null, '', location.pathname);
    }
  } catch (e) { /* no address bar to read: nothing to do */ }
  // On a first visit the language question comes first and choosing one loads the page again. By then the address is clean, so what the link was for
  // is kept for this tab: the reset until the password is saved (or put off), the dead link for one more load.
  const tab = {
    get: (k) => { try { return sessionStorage.getItem(k); } catch (e) { return null; } },
    set: (k, on) => { try { if (on) sessionStorage.setItem(k, '1'); else sessionStorage.removeItem(k); } catch (e) { /* storage off: only this load knows */ } },
  };
  if (recoveryLink) tab.set('yc-reset', true); else if (tab.get('yc-reset') && storedUser()) recoveryLink = true;
  if (linkError) { let first = false; try { first = !localStorage.getItem('yc-lang'); } catch (e) { /* no storage, no question */ } tab.set('yc-deadlink', first); }
  else if (tab.get('yc-deadlink')) { linkError = true; tab.set('yc-deadlink', false); }
  const sb = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseAnonKey, { auth: { flowType: 'implicit', persistSession: true, autoRefreshToken: true, detectSessionInUrl: true } });
  // visible text goes through the same dictionary as the rest of the app; {0}, {1} are filled in first so a whole sentence is looked up
  const t = (s, ...a) => {
    let o = String(s);
    a.forEach((v, i) => { o = o.split('{' + i + '}').join(v); });
    return (window.YC_I18N && window.YC_I18N.t && window.YC_I18N.t(o)) || o;
  };
  let uid = null;
  let email = '';
  let lost = false; // the session ended (signed out elsewhere, or the token could not be renewed) while this page was open
  let resolveSignedIn;
  const signedIn = new Promise((r) => { resolveSignedIn = r; });

  // ------------------------------------------------------------------ documents: an in-memory copy of the user's rows, kept live
  const cache = new Map(); // path -> data
  const subs = new Set(); // {kind: 'doc'|'col', path, cb}
  const clone = (o) => (o === undefined ? undefined : JSON.parse(JSON.stringify(o)));
  const merge = (a, b) => {
    Object.keys(b).forEach((k) => {
      if (k === '__proto__' || k === 'constructor' || k === 'prototype') return; // a crafted key must never reach Object.prototype
      const v = b[k];
      if (v && typeof v === 'object' && !Array.isArray(v) && a[k] && typeof a[k] === 'object' && !Array.isArray(a[k])) merge(a[k], v);
      else a[k] = v;
    });
    return a;
  };
  // the app addresses data as data/users/<id>/yc/...; the table stores it as yc/... per user
  const strip = (p) => p.replace(/^data\/users\/[^/]+\//, '');
  // a subscriber hears about a write only when its own document, or a document directly inside its collection, was touched
  const touches = (l, p) => {
    if (l.kind === 'doc') return l.path === p;
    const pre = l.path + '/';
    return p.startsWith(pre) && !p.slice(pre.length).includes('/');
  };
  const fire = (l) => {
    if (l.kind === 'doc') { const d = cache.get(l.path); l.cb({ exists: d !== undefined, data: () => clone(d) }); return; }
    const pre = l.path + '/';
    const docs = [];
    cache.forEach((d, p) => { if (touches(l, p)) docs.push({ id: p.slice(pre.length), data: () => clone(d) }); });
    l.cb({ docs });
  };
  let queued = false;
  let changed = new Set(); // paths written since the last round; null means anything may have changed
  const notify = (p) => {
    if (uid) mirrorSoon();
    if (p === undefined) changed = null; else if (changed) changed.add(p);
    if (queued) return;
    queued = true;
    setTimeout(() => {
      queued = false;
      const paths = changed;
      changed = new Set();
      subs.forEach((l) => { if (!paths || [...paths].some((p) => touches(l, p))) fire(l); });
    }, 0);
  };
  // network trouble reads as code 'unavailable', which the app retries quietly
  const asError = (e) => {
    const err = new Error((e && e.message) || 'Something went wrong');
    const net = !navigator.onLine || (e && (e.name === 'TypeError' || e.name === 'AuthRetryableFetchError' || /fetch|network|load failed/i.test(e.message || '')));
    err.code = net ? 'unavailable' : e && e.code === 'P0002' ? 'not-found' : e && (e.status === 401 || /jwt/i.test(e.message || '')) ? 'auth' : (e && e.code) || 'error';
    err.status = (e && e.status) || 0;
    return err;
  };
  // Not a refusal: no signal, no sign-in, or a server that cannot do it right now (restarting, too busy, a time-out, read-only while its disk is full).
  // The same write can go through later. An account that is full (54000) and a missing document also come with a 5xx status, and those are final.
  const later = (e) => ['unavailable', 'auth', '57014', '25006'].includes(e.code) || ((e.status >= 500 || e.status === 429) && e.code !== '54000' && e.code !== 'not-found');
  // a rejected token: try to renew it once; if that fails too, say so (the app keeps unsent sets and shows Sign in)
  const authLost = () => { if (lost || !started) return; lost = true; window.dispatchEvent(new Event('yc-auth')); };
  let renewing = null;
  const renew = () => renewing || (renewing = sb.auth.refreshSession().then((r) => !r.error && !!(r.data && r.data.session), () => false).finally(() => { renewing = null; }));
  let leaving = false; // this page is about to load again: somebody else signed in here, or the person signs out
  // Whether there is a sign-in to send with. Without one the server takes a request for a visitor's: it refuses a write and shows no rows.
  const session = async () => {
    let r;
    try { r = await sb.auth.getSession(); } catch (e) { r = { error: e }; }
    if (r.data && r.data.session) return !uid || r.data.session.user.id === uid ? 'yes' : 'later';
    return r.error && asError(r.error).code === 'unavailable' ? 'later' : 'no';
  };
  const call = async (q) => {
    // a query is lazy: re-running it after a renewed token sends it again with the new token
    // no signal: say so at once instead of letting the client retry for half a minute
    if (!navigator.onLine) throw asError(new TypeError('Failed to fetch (offline)'));
    if (uid) { // before sign-in only the public things are asked
      const s = await session();
      if (s === 'no') authLost();
      if (s !== 'yes') { const e = new Error('No sign-in'); e.code = s === 'no' ? 'auth' : 'unavailable'; throw e; }
    }
    const once = async () => {
      if (leaving) return { error: new TypeError('Failed to fetch (leaving)') }; // nothing of the first person goes out under the other one's sign-in
      let r;
      try { r = await q; } catch (e) { r = { error: e }; }
      if (r.error && r.status) { try { r.error.status = r.status; } catch (e) { r.error = Object.assign({}, r.error, { message: r.error.message, status: r.status }); } }
      return r;
    };
    let res = await once();
    if (res.error && asError(res.error).code === 'auth') {
      if (await renew()) res = await once(); else authLost();
    }
    if (res.error) { const e = asError(res.error); if (e.code === 'auth') authLost(); throw e; }
    if (lost) { lost = false; window.dispatchEvent(new Event('yc-auth')); } // the token works again
    return res.data;
  };
  // The last copy of this person's rows is kept on the device (the Cache API, apart from the cache of the app files), so the app can open with no signal.
  // Only the rows of the signed-in person; it is removed on sign out and when the account is deleted.
  const MIRROR = 'yc-data';
  const mirrorKey = () => new Request('docs-' + uid);
  let mirrorTimer = null;
  const saveMirror = () => {
    clearTimeout(mirrorTimer);
    mirrorTimer = null;
    if (!uid || !window.caches || leaving) return; // leaving: the copy was just removed, and this page can still run for a moment
    const rows = [];
    cache.forEach((d, p) => rows.push({ path: p, data: d }));
    caches.open(MIRROR).then((c) => c.put(mirrorKey(), new Response(JSON.stringify(rows)))).catch(() => {});
  };
  const mirrorSoon = () => { if (!mirrorTimer && window.caches) mirrorTimer = setTimeout(saveMirror, 4000); };
  const loadMirror = async () => {
    if (!window.caches) return false;
    try {
      const r = await (await caches.open(MIRROR)).match(mirrorKey());
      const rows = r ? await r.json() : null;
      if (!Array.isArray(rows) || !rows.length) return false;
      rows.forEach((x) => { if (x && typeof x.path === 'string') cache.set(x.path, x.data); });
      notify();
      return true;
    } catch (e) { return false; }
  };
  // Writes other than a workout's sets (those have the app's own queue): the plan, the week, exercises, notes, food. With no signal they are kept here,
  // per account, in the order they were made, and sent when the signal is back; until then the change shows from the cache, and a resync keeps it.
  // The app can be open twice (two tabs, or a tab and the installed app) and both share the stored list: each change has an id (i), and a tab only adds
  // its own and takes away what it sent. A change that could not be stored (private mode, storage full) is kept until the page closes.
  const OUTBOX = () => 'yc-outbox-' + uid;
  let outbox = [];
  const unstored = new Set();
  const gone = new Set(); // sent or given up in this tab: the stored list can still have them when the storage was full
  const opId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
  const readBox = () => {
    let kept = null;
    try { kept = JSON.parse(localStorage.getItem(OUTBOX()) || '[]'); } catch (e) { outbox = outbox.filter((o) => !gone.has(o.i)); return; } // no storage: the list in memory is the only one
    if (!Array.isArray(kept)) kept = [];
    kept = kept.filter((o) => o && o.p && !gone.has(o.i));
    const there = new Set(kept.map((o) => o.i));
    outbox = kept.concat(outbox.filter((o) => unstored.has(o.i) && !there.has(o.i) && !gone.has(o.i)));
  };
  const saveBox = () => {
    try {
      if (outbox.length) localStorage.setItem(OUTBOX(), JSON.stringify(outbox)); else localStorage.removeItem(OUTBOX());
      unstored.clear();
    } catch (e) { outbox.forEach((o) => unstored.add(o.i)); }
    window.dispatchEvent(new Event('yc-outbox'));
  };
  // changes kept by a version without ids; that one also wrote the first food of a day as a whole document, over what another device had logged
  const loadOutbox = () => { readBox(); if (outbox.some((o) => !o.i)) { outbox.forEach((o) => { if (o.i) return; o.i = opId(); if (o.op === 'set' && /^(yc\/)?food\//.test(o.p)) o.op = 'merge'; }); saveBox(); } };
  const keepOp = (o) => { readBox(); outbox.push(o); saveBox(); };
  const dropOp = (o) => {
    gone.add(o.i);
    readBox();
    saveBox();
    if (!unstored.size) return;
    // full: what is stored without what was sent is shorter, so that fits; what did not fit gets another try after it
    try {
      const kept = JSON.parse(localStorage.getItem(OUTBOX()) || '[]').filter((x) => !gone.has(x.i));
      if (kept.length) localStorage.setItem(OUTBOX(), JSON.stringify(kept)); else localStorage.removeItem(OUTBOX());
    } catch (e) { /* storage off */ }
    saveBox();
  };
  // signed out in another tab with no signal: nobody else says so
  window.addEventListener('storage', (ev) => { if (ev.newValue === null && /^sb-.+-auth-token$/.test(ev.key || '')) signedOut(); });
  window.addEventListener('storage', (ev) => { if (uid && ev.key === OUTBOX()) { readBox(); window.dispatchEvent(new Event('yc-outbox')); } });
  const boxed = (p) => !/^(yc\/)?sessions\//.test(p); // yc/sessions/<date> has the app's own queue
  // The server answers an update with its whole document. That copy is taken only when nothing newer was written to the document in the meantime and no
  // other write to it is still on its way: the answer to an older update does not have the newer change yet and would put the old state back on screen.
  const flying = new Map(); // per document: how many writes are on their way, and the number of the newest
  // A read of all rows can be answered after a change that it does not have yet. Every read under way hears which documents were touched since it was
  // asked, and leaves those as they are here (see resync).
  const reads = new Set();
  const touch = (p) => reads.forEach((r) => r.add(p));
  const patchDoc = (o) => call(sb.rpc('yc_update', { p_path: o.p, p_patch: o.d }));
  const putDoc = (o, keep) => call(sb.from('docs').upsert({ user_id: uid, path: o.p, data: o.d, updated_at: new Date().toISOString() }, { onConflict: 'user_id,path', ignoreDuplicates: !!keep }));
  // 'merge' adds to a document that may not be there yet: made when it is missing, and never put over one that another device or the connector made
  const mergeDoc = async (o) => {
    try { return await patchDoc(o); } catch (e) { if (e.code !== 'not-found') throw e; }
    await putDoc(o, true);
    return patchDoc(o);
  };
  const sendOp = async (o) => {
    const f = flying.get(o.p) || { n: 0, last: 0 };
    flying.set(o.p, f);
    f.n += 1;
    const mine = f.last += 1;
    let d;
    try {
      d = await (o.op === 'set' ? putDoc(o) : o.op === 'update' ? patchDoc(o) : o.op === 'merge' ? mergeDoc(o) : call(sb.from('docs').delete().eq('path', o.p)));
    } finally { f.n -= 1; touch(o.p); }
    if ((o.op === 'update' || o.op === 'merge') && !f.n && mine === f.last && !outbox.some((x) => x.p === o.p && x.i !== o.i)) { cache.set(o.p, d); notify(o.p); }
  };
  const applyOp = (o) => {
    if (o.op === 'set') cache.set(o.p, clone(o.d));
    else if (o.op === 'update' || o.op === 'merge') { if (cache.has(o.p) || o.op === 'merge') cache.set(o.p, merge(clone(cache.get(o.p)) || {}, clone(o.d))); }
    else cache.delete(o.p);
    notify(o.p);
  };
  // A whole document that waited here (hours, or days) was made from the copy this device had then (o.b). What another device or the connector changed since
  // stays: field by field, a field only one side changed takes that change, and one that both changed keeps the server's.
  // (The database gives the fields of a document back in an order of its own, so the order says nothing.)
  const sorted = (v) => (Array.isArray(v) ? v.map(sorted) : v && typeof v === 'object' ? Object.keys(v).sort().map((k) => [k, sorted(v[k])]) : v);
  const same = (a, b) => a === b || JSON.stringify(a) === JSON.stringify(b) || JSON.stringify(sorted(a)) === JSON.stringify(sorted(b));
  const plain = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
  const mergeLate = (was, mine, now) => {
    let clash = false;
    const out = {};
    new Set([...Object.keys(now), ...Object.keys(mine)]).forEach((k) => {
      if (k === '__proto__' || k === 'constructor' || k === 'prototype') return;
      let v = now[k];
      if (same(now[k], mine[k]) || same(mine[k], was[k])) v = now[k];
      else if (same(now[k], was[k])) v = mine[k];
      else if (plain(now[k]) && plain(mine[k])) { const r = mergeLate(plain(was[k]) ? was[k] : {}, mine[k], now[k]); v = r.doc; clash = clash || r.clash; } else if (k !== 'updated_at' && k !== 'at') clash = true;
      if (v !== undefined) out[k] = v;
    });
    return { doc: out, clash };
  };
  const sendLate = async (o) => {
    if (o.op !== 'set' || !o.b) return sendOp(o);
    const rows = await call(sb.from('docs').select('data').eq('path', o.p).limit(1));
    if (!rows.length || same(rows[0].data, o.b)) return sendOp(o);
    const r = mergeLate(o.b, o.d, rows[0].data);
    if (r.clash && window.YC_TOAST) window.YC_TOAST(r.doc.name ? t('{0} was also changed on another device. That version is kept.', r.doc.name) : t('This was also changed on another device. That version is kept.'));
    await sendOp(Object.assign({}, o, { d: r.doc }));
    if (!outbox.some((x) => x.p === o.p && x.i !== o.i)) { cache.set(o.p, r.doc); notify(o.p); }
  };
  let synced = false; // the server's rows have been read at least once since sign-in
  window.YC_SYNCED = () => synced;
  let flushing = null;
  let stuck = false; // the server is there but cannot take the waiting changes right now
  const setStuck = (on) => { if (stuck === on) return; stuck = on; window.dispatchEvent(new Event('yc-outbox')); };
  const sendBox = async () => {
    for (readBox(); outbox.length; readBox()) {
      const o = outbox[0];
      try { await sendLate(o); } catch (e) {
        if (later(e)) { setStuck(e.code !== 'unavailable' && e.code !== 'auth'); return false; } // everything stays, in the same order
        console.error('A change kept on this phone was refused and is dropped', o.p, e); // it would never go through, and would hold up the rest
        if (e.code !== 'not-found' && window.YC_TOAST) window.YC_TOAST('A change made earlier could not be saved.'); // not found: what it changed was deleted since
        setTimeout(() => resync().catch(() => {}), 0); // the screen still shows it
      }
      dropOp(o);
      setStuck(false);
    }
    return true;
  };
  // One tab sends at a time. A tab that holds the turn but was put to sleep must not keep the others waiting for good: after three tries they go ahead.
  let refused = 0;
  const flush = () => flushing || (flushing = (navigator.locks && refused < 3
    ? navigator.locks.request(OUTBOX(), { ifAvailable: true }, (lock) => { if (!lock) { refused += 1; return false; } refused = 0; return sendBox(); })
    : sendBox().finally(() => { refused = 0; })).finally(() => { flushing = null; }));
  // a write: sent now, or kept for later when that cannot be done now (or older ones are still waiting, so the order holds)
  const write = async (o) => {
    touch(o.p);
    if (boxed(o.p) && outbox.length) { keepOp(o); flush(); return; }
    try { await sendOp(o); } catch (e) {
      if (boxed(o.p) && later(e)) { keepOp(o); return; }
      resync().catch(() => {}); throw e;
    }
  };
  setInterval(() => { if (started && outbox.length && navigator.onLine && !lost) flush(); }, 20000);
  window.YC_OUTBOX = () => outbox.length;
  window.YC_STUCK = () => stuck && outbox.length > 0;
  window.YC_FLUSH = () => { if (outbox.length) flush(); };
  // what this device keeps for the person who is leaving: the copy of the rows, the open workout and its rest. Unsent changes and typed values stay, under their account.
  const wipeMirror = () => {
    leaving = true;
    try { ['yc-active', 'yc-rest'].forEach((k) => localStorage.removeItem(k)); } catch (e) { /* storage off: nothing was kept */ }
    return window.caches ? caches.delete(MIRROR).catch(() => {}) : Promise.resolve();
  };
  let readNo = 0, readDone = 0, readAt = 0;
  const resync = async () => {
    // a session that could not be renewed offline must not read as an empty account: without a token the server answers with no rows at all
    if (!navigator.onLine) { const e = new Error('Offline'); e.code = 'unavailable'; throw e; } // the client would retry its token for half a minute
    if (await session() !== 'yes') { const e = new Error('No session'); e.code = 'unavailable'; throw e; }
    if (outbox.length) await flush();
    const rows = [];
    const since = new Set();
    const n = readNo += 1;
    readAt = Date.now();
    reads.add(since);
    try {
      for (let from = 0; ; from += 1000) {
        const page = await call(sb.from('docs').select('path,data').order('path').range(from, from + 999));
        rows.push(...page);
        if (page.length < 1000) break;
      }
    } finally { reads.delete(since); }
    if (n < readDone) return; // a later read was answered first
    readDone = n;
    // tell only the subscribers whose documents differ from what we held
    const old = new Map(cache);
    const ours = (p) => since.has(p) || (flying.get(p) || { n: 0 }).n > 0; // written here, or heard of, after the read was asked: newer than its answer
    cache.clear();
    rows.forEach((r) => { if (!ours(r.path)) cache.set(r.path, r.data); });
    old.forEach((d, p) => { if (ours(p)) cache.set(p, d); });
    outbox.forEach((o) => applyOp(o)); // changes still waiting stay what the person sees
    old.forEach((d, p) => { if (!cache.has(p)) notify(p); });
    cache.forEach((d, p) => { if (!old.has(p) || !same(old.get(p), d)) notify(p); });
    if (!synced) { synced = true; notify(); } // the first answer of the server: the app may now tell a new account from a slow line
    saveMirror();
  };
  const listen = (kind, path, cb, onErr) => { const l = { kind, path, cb, onErr }; subs.add(l); setTimeout(() => fire(l), 0); return () => subs.delete(l); };
  const docRef = (full) => {
    const p = strip(full);
    return {
      get: async () => {
        const rows = await call(sb.from('docs').select('data').eq('path', p).limit(1));
        touch(p);
        if (rows.length && !same(cache.get(p), rows[0].data)) { cache.set(p, rows[0].data); notify(p); }
        return { exists: rows.length > 0, data: () => clone(rows.length ? rows[0].data : undefined) };
      },
      set: async (d) => {
        const b = cache.get(p);
        cache.set(p, clone(d));
        notify(p);
        await write(Object.assign({ i: opId(), op: 'set', p, d: clone(d) }, b === undefined ? {} : { b }));
      },
      // add to the document, which is made when it is not there yet
      merge: async (patch) => {
        const o = { i: opId(), op: 'merge', p, d: clone(patch) };
        applyOp(o);
        await write(o);
      },
      update: async (patch) => {
        if (cache.has(p)) { cache.set(p, merge(clone(cache.get(p)), clone(patch))); notify(p); }
        await write({ i: opId(), op: 'update', p, d: clone(patch) });
      },
      delete: async () => {
        cache.delete(p);
        notify(p);
        await write({ i: opId(), op: 'delete', p });
      },
      onSnapshot: (cb, onErr) => listen('doc', p, cb, onErr),
      collection: (name) => colRef(full + '/' + name),
    };
  };
  const colRef = (full) => ({ doc: (id) => docRef(full + '/' + id), onSnapshot: (cb, onErr) => listen('col', strip(full), cb, onErr) });
  const startSync = () => {
    sb.channel('docs-' + uid)
      .on('postgres_changes', { event: '*', schema: 'public', table: 'docs', filter: 'user_id=eq.' + uid }, (ev) => {
        touch((ev.eventType === 'DELETE' ? ev.old : ev.new || {}).path);
        if (ev.eventType === 'DELETE') { if (ev.old && ev.old.path) cache.delete(ev.old.path); } else if (ev.new && ev.new.path) { cache.set(ev.new.path, ev.new.data); outbox.forEach((o) => { if (o.p === ev.new.path) applyOp(o); }); }
        notify(ev.eventType === 'DELETE' ? ev.old && ev.old.path : ev.new && ev.new.path);
      })
      .subscribe();
    // catch up after the phone slept or lost signal
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') resync().catch(() => {}); else if (mirrorTimer) saveMirror(); });
    window.addEventListener('online', () => resync().catch(() => {}));
    // deletions made on another device are not sent (schema.sql): a window that stays open beside others looks again when it is used, at most once a minute
    window.addEventListener('focus', () => { if (Date.now() - readAt > 60000) resync().catch(() => {}); });
  };

  // ------------------------------------------------------------------ what the app asks for
  const saveFile = ({ filename, data }) => {
    const url = URL.createObjectURL(new Blob([data], { type: /\.json$/.test(filename) ? 'application/json' : /\.csv$/.test(filename) ? 'text/csv' : 'text/plain' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    return Promise.resolve();
  };
  // for the screens that talk to the database themselves (tickets.js); they wait for sign-in through window.claude.use
  window.YC_API = { sb, call, uid: () => uid, email: () => email };
  // how many people have an account, for the Home page; null when it cannot be read
  window.YC_USERS = async () => { try { return await call(sb.rpc('user_count')); } catch (e) { return null; } };
  window.claude = {
    use: async (what) => {
      await signedIn;
      if (what === 'db') return { doc: docRef };
      if (what === 'user') return { id: async () => uid, isOwner: async () => true, canEdit: async () => true, can: async () => true };
      if (what === 'downloads') return { save: saveFile };
      return null; // no in-page Claude on the web: the plan builder uses copy and paste instead
    },
  };

  // ------------------------------------------------------------------ sign-in screen
  let mode = recoveryLink ? 'newpass' : 'in'; // in | up | reset | newpass | sent (an email is on its way: a page of its own)
  const COPY = {
    in: { h: 'Welcome back', go: 'Sign in', alt: 'I am new here' },
    up: { h: 'Make an account', go: 'Create account', alt: 'I have an account' },
    reset: { h: 'Reset your password', go: 'Send reset link', alt: 'Back to sign in' },
    newpass: { h: 'Choose a new password', go: 'Save password', alt: 'Not now' },
    sent: { h: 'Check your email', go: 'I opened the link', alt: 'Use another address' },
    sentReset: { h: 'Check your email', go: 'Back to sign in', alt: '' },
  };
  const say = (msg, bad, good, extra) => {
    const m = $('#au-msg');
    m.textContent = msg ? t(msg) : '';
    m.classList.toggle('bad', !!bad);
    m.classList.toggle('good', !!good);
    if (extra) m.append(' ', extra);
  };
  let sentTo = ''; // the address a confirmation email went to, for Send the email again
  let sentFor = 'up'; // what the email is for: 'up' (confirm the new account) or 'reset' (a new password)
  const twice = () => mode === 'up' || mode === 'newpass'; // where a password is chosen it is typed twice
  const paint = () => {
    const sent = mode === 'sent';
    const c = COPY[sent && sentFor === 'reset' ? 'sentReset' : mode];
    $('#au-h').textContent = t(c.h);
    $('#au-go span').textContent = t(c.go);
    $('#au-alt').textContent = t(c.alt);
    $('#au-alt').hidden = !c.alt;
    $('#au-email-f').hidden = mode === 'newpass' || sent;
    $('#au-pass-f').hidden = mode === 'reset' || sent;
    $('#au-show').hidden = mode === 'reset' || sent;
    $('#au-pass2-f').hidden = !twice();
    $('#au-pass2').value = '';
    $('#au-sent').hidden = !sent;
    if (sent) {
      $('#au-sent-l').textContent = t(sentFor === 'reset' ? 'Email' : 'Link sent to');
      $('#au-sent-m').textContent = sentTo;
      // an app on the home screen of a phone does not share its sign-in with the browser the link opens in: there the button below finishes it
      $('#au-sent-t').textContent = t(sentFor === 'reset' ? 'If this address has an account, a link for a new password is on its way. Nothing there? Look in your spam folder.'
        : onHomeScreen() ? 'Open the link in that email, then come back here. Nothing there? Look in your spam folder.' : 'Open the link in that email and you are in. Nothing there? Look in your spam folder.');
    }
    $('#au-forgot').hidden = mode !== 'in';
    $('#au-back').disabled = mode === 'newpass';
    $('#au-pass').autocomplete = mode === 'in' ? 'current-password' : 'new-password';
    $('#au-pw-hint').hidden = !twice();
    $('#au-resend').hidden = !(sent && sentFor === 'up');
    // a new mode starts with the password hidden again
    $('#au-pass').type = $('#au-pass2').type = 'password';
    $('#au-show').setAttribute('aria-pressed', 'false');
    $('#au-show').textContent = t('Show password');
    say('');
  };
  const onHomeScreen = () => { try { return navigator.standalone === true || window.matchMedia('(display-mode: standalone)').matches; } catch (e) { return false; } };
  // the email is on its way: a new page, from the top, and a screen reader starts at its title
  const showSent = (what, address) => {
    mode = 'sent'; sentFor = what; sentTo = address;
    paint();
    window.scrollTo({ top: 0 });
    $('#au-h').tabIndex = -1;
    $('#au-h').focus({ preventScroll: true });
  };
  // the reset is done or put off
  const resetDone = () => { tab.set('yc-reset', false); recoveryLink = false; mode = 'in'; history.replaceState(null, '', location.pathname); };
  const closeAuth = () => { document.body.classList.remove('signed-out', 'authing'); $('#auth').hidden = true; };
  const showNewPass = () => { mode = 'newpass'; paint(); $('#auth').hidden = false; document.body.classList.add('signed-out'); openAuth(); };
  // signed out, people see Home first; the sign-in form opens from its buttons
  const openAuth = () => {
    $('#auth').hidden = false;
    document.body.classList.add('authing');
    YC_CAPTCHA.mount($('#au-cap'));
    window.scrollTo({ top: 0 });
  };
  $('#hm-login').addEventListener('click', () => { mode = 'in'; paint(); openAuth(); $('#au-email').focus(); });
  $('#hm-signup').addEventListener('click', () => { mode = 'up'; paint(); openAuth(); $('#au-email').focus(); });
  // Create an account to start training, under the plan built before an account
  window.YC_OPEN_AUTH = (m) => { mode = m === 'in' ? 'in' : 'up'; paint(); openAuth(); $('#au-email').focus(); };
  $('#au-back').addEventListener('click', () => {
    if (started) closeAuth(); // back to the app, the waiting sets and the bar
    else { document.body.classList.remove('authing'); if (window.YC_HOME) window.YC_HOME(); } // from the plan built before an account too: Home
    window.scrollTo({ top: 0 });
  });
  $('#au-alt').addEventListener('click', () => {
    if (mode === 'newpass') { // Not now: into the app with the old password; it can be changed under More, Account
      resetDone();
      paint();
      if (started) closeAuth(); else sb.auth.getSession().then(({ data }) => { if (data && data.session) start(data.session.user); });
      return;
    }
    mode = mode === 'in' || mode === 'sent' ? 'up' : 'in';
    paint();
  });
  $('#au-forgot').addEventListener('click', () => { mode = 'reset'; paint(); });
  $('#au-show').addEventListener('click', () => {
    const on = $('#au-pass').type === 'password';
    $('#au-pass').type = $('#au-pass2').type = on ? 'text' : 'password';
    $('#au-show').setAttribute('aria-pressed', String(on));
    $('#au-show').textContent = t(on ? 'Hide password' : 'Show password');
  });
  $('#au-resend').addEventListener('click', async () => {
    const b = $('#au-resend');
    const typed = $('#au-email').value.trim();
    if (!sentTo || (typed && typed !== sentTo)) {
      if (!EMAIL_RE.test(typed)) { say('Enter your email address.', true); $('#au-email').focus(); return; }
      sentTo = typed;
    }
    b.disabled = true;
    say('One moment…');
    let res;
    try {
      const captchaToken = await YC_CAPTCHA.get();
      res = await sb.auth.resend({ type: 'signup', email: sentTo, options: { emailRedirectTo: cfg.appUrl, captchaToken } });
    } catch (e) { res = { error: e }; }
    YC_CAPTCHA.spent();
    b.disabled = false;
    if (res && res.error) say(/rate limit/i.test(res.error.message || '') ? 'Too many tries. Wait a few minutes and try again.' : 'The email could not be sent. Try again in a minute.', true);
    else say('Sent again to ' + sentTo + '. Check your spam folder too.', false, true);
  });
  $('#au-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const pw = $('#au-pass').value;
    // under "Check your email": sign in with what was just filled in, or go to the sign-in form when there is nothing to do it with
    const opened = mode === 'sent' && sentFor === 'up' && !!pw;
    if (mode === 'sent' && !opened) { mode = 'in'; paint(); $('#au-email').value = sentTo; $('#au-pass').focus(); return; }
    const em = opened ? sentTo : $('#au-email').value.trim();
    if (mode !== 'newpass' && !EMAIL_RE.test(em)) { say('Enter your email address.', true); $('#au-email').focus(); return; }
    if (mode !== 'reset' && pw.length < 8) { say('Use a password of at least 8 characters.', true); $('#au-pass').focus(); return; }
    if (twice() && pw !== $('#au-pass2').value) { say('The two passwords are not the same.', true); $('#au-pass2').focus(); return; }
    const go = $('#au-go');
    go.disabled = true;
    say('One moment…');
    let res;
    let captchaToken;
    if (mode !== 'newpass') {
      const slow = setTimeout(() => say('Tick the box above to continue.'), 3000);
      try { captchaToken = await YC_CAPTCHA.get(); clearTimeout(slow); } catch (e) {
        clearTimeout(slow);
        go.disabled = false;
        say(e && e.message === 'captcha-timeout' ? 'The human check did not finish. Reload the page and try again.' : 'The human check could not run. Turn off content blockers for this site and try again.', true);
        YC_CAPTCHA.mount($('#au-cap'));
        return;
      }
    }
    // a request that never answers must not lock the form
    let timer;
    const stuck = new Promise((r) => { timer = setTimeout(() => r({ error: { message: 'timeout' } }), window.YC_AUTH_TIMEOUT || 18000); });
    try {
      let req;
      if (mode === 'in' || opened) req = sb.auth.signInWithPassword({ email: em, password: pw, options: { captchaToken } });
      else if (mode === 'up') req = sb.auth.signUp({ email: em, password: pw, options: { emailRedirectTo: cfg.appUrl, captchaToken } });
      else if (mode === 'reset') req = sb.auth.resetPasswordForEmail(em, { redirectTo: cfg.appUrl, captchaToken });
      else req = sb.auth.updateUser({ password: pw });
      res = await Promise.race([req, stuck]);
    } catch (e) { res = { error: e }; }
    clearTimeout(timer);
    if (mode !== 'newpass') YC_CAPTCHA.spent();
    go.disabled = false;
    if (res.error) {
      const m = res.error.message || '';
      if (/not confirmed/i.test(m)) { showSent('up', em); say('Not confirmed yet. Open the link in the email first.', true); return; } // also for someone who comes back later and signs in
      // a second try within a minute: the email of the first one is on its way
      if ((mode === 'up' || mode === 'reset') && /only request this after/i.test(m)) { showSent(mode, em); return; }
      const wrong = /invalid login/i.test(m);
      let extra = null;
      if (wrong) { // the way out sits next to the message, not two rows lower
        extra = document.createElement('button');
        extra.type = 'button';
        extra.className = 'textbtn';
        extra.id = 'au-msg-forgot';
        extra.textContent = t('Forgot password?');
        extra.addEventListener('click', () => { mode = 'reset'; paint(); });
      }
      say(wrong ? 'That email or password is not right.' : /different from the old/i.test(m) ? 'That is your password now. Choose another one.' : m === 'timeout' && mode === 'up' ? 'That is taking too long. Look in your email first: the link may be there already.' : m === 'timeout' ? 'That is taking too long. Check your connection and try again.' : /already registered/i.test(m) ? 'That email already has an account. Sign in instead.' : /captcha/i.test(m) ? 'The human check failed. Try again.' : /rate limit/i.test(m) ? 'Too many tries. Wait a few minutes and try again.' : !navigator.onLine ? 'No connection. Try again when you are online.' : 'That did not work. Try again in a moment.', true, false, extra);
      return;
    }
    if (mode === 'reset') { showSent('reset', em); return; }
    if (mode === 'up' && !(res.data && res.data.session)) {
      const u = res.data && res.data.user;
      // Supabase sends nothing to an address that already has an account, and says so with an empty list: without this the person waits for an email that never comes
      if (u && Array.isArray(u.identities) && !u.identities.length) { mode = 'in'; paint(); say('That email already has an account. Sign in instead.', true); $('#au-pass').focus(); return; }
      showSent('up', em);
      return;
    }
    if (mode === 'newpass') { resetDone(); if (started) closeAuth(); else start(res.data.user); }
  });

  // ------------------------------------------------------------------ account section in Settings
  // who is signed in, then a row for each thing you can do; deleting the account stands apart at the end
  const accountRows = (sec) => {
    const make = (tag, cls, text) => { const e = document.createElement(tag); e.className = cls; if (text) e.textContent = text; return e; };
    const who = $('#acct-who');
    const mail = make('p', 'acct-mail', email);
    mail.translate = false;
    who.className = 'lab';
    who.textContent = t('Signed in as');
    who.after(mail);
    const rows = make('div', 'gorows');
    const pass = make('button', 'gorow');
    pass.type = 'button';
    pass.id = 'acct-pass';
    pass.append(make('b', 'gr-t', t('Change password')));
    pass.setAttribute('aria-expanded', 'false');
    const out = $('#acct-out');
    out.className = 'gorow';
    const form = make('form', 'acct-form');
    form.noValidate = true; // the message under the field says it, in your language
    form.hidden = true;
    const f = make('label', 'ed-f');
    const inp = make('input', '');
    inp.type = 'password'; inp.id = 'acct-newpass'; inp.autocomplete = 'new-password'; inp.minLength = 8;
    f.append(make('span', 'lab', t('New password')), inp);
    const save = make('button', 'skew pop');
    save.append(make('span', '', t('Save')));
    const say = make('p', 'note');
    say.setAttribute('role', 'status');
    form.append(f, save, say);
    pass.addEventListener('click', () => { form.hidden = !form.hidden; pass.setAttribute('aria-expanded', String(!form.hidden)); if (!form.hidden) inp.focus(); });
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      if (inp.value.length < 8) { say.textContent = t('At least 8 characters.'); inp.focus(); return; }
      save.disabled = true;
      let r;
      try { r = await sb.auth.updateUser({ password: inp.value }); } catch (e) { r = { error: e }; }
      save.disabled = false;
      say.textContent = !r.error ? t('Your password is changed.') : /different from the old/i.test(r.error.message || '') ? t('That is your password now. Choose another one.') : t('Not changed. Sign out and use Forgot password.');
      if (!r.error) inp.value = '';
    });
    rows.append(pass, form, out);
    $('#acct-ask').before(rows);
    $('#acct-ask').after($('#acct-del'));
    $('#acct-del').className = 'textbtn acct-del';
    sec.querySelector('.ex-acts').remove();
    sec.querySelector('a.link').closest('p').remove(); // Privacy is a row of its own under More
  };
  const accountSection = () => {
    const wrap = $('#v-settings .set-wrap');
    if (!wrap || $('#acct')) return;
    const sec = document.createElement('section');
    sec.id = 'acct';
    sec.setAttribute('aria-labelledby', 'h-acct');
    sec.innerHTML = '<h2 id="h-acct"></h2><p class="note" id="acct-who"></p>'
      + '<div class="ex-acts"><button class="skew" type="button" id="acct-out"><span></span></button>'
      + '<button class="skew danger" type="button" id="acct-del"><span></span></button></div>'
      + '<div id="acct-ask"></div><p class="note" id="acct-msg" aria-live="polite"></p><p class="note"><a class="link" href="privacy.html"></a></p>';
    wrap.prepend(sec);
    $('#h-acct').textContent = t('Account');
    $('#acct-out span').textContent = t('Sign out');
    $('#acct-del span').textContent = t('Delete my account');
    sec.querySelector('a.link').textContent = t('Privacy');
    accountRows(sec);
    // a question under the buttons, in the app's own confirm panel
    const ask = (opts, by) => {
      const box = $('#acct-ask');
      by.after(box);
      window.YC_CONFIRM(opts, box);
      box.className = 'confirm';
      box.scrollIntoView({ block: 'nearest' });
      return box;
    };
    const close = () => { const box = $('#acct-ask'); box.replaceChildren(); box.className = ''; box.removeAttribute('role'); };
    const within = (p, ms) => Promise.race([Promise.resolve(p).catch(() => {}), new Promise((r) => setTimeout(r, ms))]);
    // Signing out has to work with no signal too, and when the server does not answer: the sign-in kept on this device is removed here in any case.
    const leave = async () => {
      leaving = true;
      if (navigator.onLine) await within(sb.auth.signOut(), 8000);
      try { Object.keys(localStorage).filter((k) => /^sb-.+-auth-token/.test(k)).forEach((k) => localStorage.removeItem(k)); } catch (e) { /* storage off: nothing was kept */ }
      await wipeMirror();
      location.reload();
    };
    const signOut = async () => {
      $('#acct-msg').textContent = t('One moment…');
      if (navigator.onLine && window.YC_PUSH) await within(window.YC_PUSH.forget(), 4000); // this device gets no more rest alerts of this account
      await leave();
    };
    $('#acct-out').addEventListener('click', () => {
      const n = window.YC_PENDING ? window.YC_PENDING() : 0;
      if (!n && !outbox.length) { signOut(); return; }
      // unsent sets, or plan and food changes made with no signal: they stay on this phone under this account and are sent when it signs in again
      const text = !n ? 'Some changes are not saved yet. Sign out anyway? They stay on this phone and are sent when you sign in again.'
        : n === 1 ? '1 set is not saved yet. Sign out anyway? It stays on this phone and is sent when you sign in again.'
        : '{0} sets are not saved yet. Sign out anyway? They stay on this phone and are sent when you sign in again.';
      ask({ label: t('Sign out'), text: t(text, n), yes: t('Sign out anyway'), keep: t('Stay signed in'), onYes: signOut, onKeep: close, yesId: 'acct-out-yes' }, $('#acct-out'));
    });
    let busy = false;
    $('#acct-del').addEventListener('click', () => {
      if (busy || $('#acct-ask').firstChild) return; // a second tap on the same spot does nothing
      $('#acct-msg').textContent = '';
      const box = ask({
        label: t('Delete my account'),
        text: t('This deletes your account, log, plan and notes for good. Make a Full backup first to keep a copy.'),
        yes: t('Delete everything'), keep: t('Keep my account'), danger: true, yesId: 'acct-del-yes', onKeep: close,
        onYes: async () => {
          if (busy || box.go.disabled) return;
          busy = true;
          box.go.disabled = true;
          $('#acct-msg').textContent = t('Deleting…');
          try {
            if (window.YC_STRAVA && window.YC_STRAVA.enabled()) await within(window.YC_STRAVA.disconnect(), 10000); // Yes Coach! also leaves the person's list of apps at Strava
            await call(sb.rpc('delete_me'));
            outbox = []; saveBox();
            await leave();
          } catch (e) { busy = false; box.go.disabled = false; $('#acct-msg').textContent = t('Account not deleted: {0}', e.message); }
        },
      }, $('#acct-del'));
      // a short lock: a double-tap cannot reach Delete everything
      box.go.disabled = true;
      setTimeout(() => { if (!busy) box.go.disabled = false; }, 2000);
      const bk = document.createElement('button');
      bk.type = 'button';
      bk.className = 'textbtn';
      bk.id = 'acct-backup';
      bk.textContent = t('Go to Full backup');
      bk.addEventListener('click', () => {
        const b = $('#ex-json');
        if (!b) return;
        if (window.YC_SETTING) window.YC_SETTING(b); // a page of its own under More
        b.focus({ preventScroll: true });
      });
      box.insertBefore(bk, box.lastChild);
    });
  };

  // ------------------------------------------------------------------ start
  let started = false;
  const start = async (user) => {
    if (started || !user) return;
    started = true;
    uid = user.id;
    email = user.email || '';
    loadOutbox();
    closeAuth();
    window.dispatchEvent(new Event('yc-start'));
    // the first copy of the rows comes from the server; when it does not answer within a few seconds (no signal, a bad line) the copy of the last visit
    // is used, and the server's answer replaces it when it arrives. The app queues writes and retries them.
    let asked = 0; // when the read that is still coming in was asked for
    const ask = () => { asked = Date.now(); return resync().finally(() => { asked = 0; }); };
    const first = await Promise.race([ask().then(() => true, () => false), new Promise((r) => setTimeout(() => r(false), 5000))]);
    if (!first && !cache.size && await loadMirror()) outbox.forEach((o) => applyOp(o));
    startSync();
    // the first read failed (a server that is starting up, a line that broke): ask again until there is an answer, the app shows Loading until then.
    // One that is still coming in on a slow line gets a minute: asking twice makes both slower.
    const again = setInterval(() => { if (synced) clearInterval(again); else if (Date.now() - asked > 60000) ask().catch(() => {}); }, 10000);
    accountSection();
    resolveSignedIn();
    if (otherLink && window.YC_TOAST) { otherLink = false; setTimeout(() => window.YC_TOAST('That link is for another account. Sign out first, then use it.'), 600); }
    setTimeout(warm, 8000);
  };
  // Files the app loads only when they are first needed, stored now while there is signal so they are there offline too: the charts, the dictionary of
  // the person's language and, for someone who logs food, the food tables. Only on a working line and not in data saver mode; each once per release.
  const warm = async () => {
    if (!window.caches || !navigator.onLine || (navigator.connection && navigator.connection.saveData)) return;
    const v = ((document.querySelector('meta[name="yc-build"]') || {}).content || '').replace(/\D/g, '');
    if (!v) return;
    const lang = (document.documentElement.lang || 'en').slice(0, 2);
    const files = ['vendor/d3.min.js'];
    if (lang !== 'en') files.push('i18n/' + lang + '.json');
    if ([...cache.keys()].some((p) => /^(yc\/)?food\//.test(p))) {
      files.push(...(window.YC_FOOD_FILES || ['foods-nevo.json', 'foods-usda.json', 'portions-nevo.json']));
      if (['de', 'fr', 'es', 'it'].includes(lang)) files.push('foods-names-' + lang + '.json');
    }
    try {
      const c = await caches.open('yc-app');
      for (const f of files) {
        const u = new URL(f + '?v=' + v, location.href).href;
        if (!(await c.match(u))) { const r = await fetch(u); if (r.ok) await c.put(u, r); }
      }
    } catch (e) { /* not stored: it is fetched when it is first needed, as before */ }
  };
  // signed out in another tab, or the token could not be renewed: unsent sets stay; with none, go back to the start
  const signedOut = () => {
    if (!started || leaving) return;
    if ((window.YC_PENDING && window.YC_PENDING()) || outbox.length) authLost(); else wipeMirror().then(() => location.reload());
  };
  const openSignIn = () => { mode = 'in'; paint(); document.body.classList.add('signed-out'); openAuth(); $('#au-email').focus(); };
  window.YC_LOST = () => lost;
  window.YC_SIGN_IN = openSignIn; // the Sign in button of the "You were signed out" bar: the form opens, the queue stays
  // a rejected token that could not be renewed, found outside the save queue (the connections list): the same state and form, nothing signed out
  window.YC_REAUTH = () => { authLost(); openSignIn(); };
  // the first person's changes stay on the phone under their own account, so there is nothing to ask before the page loads again for the other one
  window.addEventListener('beforeunload', (ev) => { if (leaving) ev.stopImmediatePropagation(); });
  sb.auth.onAuthStateChange((event, sess) => {
    // every open tab hears of a reset link; only the one it was opened in asks for the password, the others go on
    if (event === 'PASSWORD_RECOVERY') { if (recoveryLink) showNewPass(); return; }
    if (event === 'SIGNED_OUT') { signedOut(); return; }
    if (sess && started) {
      if (sess.user.id !== uid) { wipeMirror().then(() => location.reload()); return; } // another account: its own data, this one's sets stay untouched on the phone
      if (lost) { // the same person is back: the form closes and the waiting sets go out (the app retries on 'online')
        lost = false;
        closeAuth();
        window.dispatchEvent(new Event('yc-auth'));
        window.dispatchEvent(new Event('online'));
      }
      return;
    }
    if (!sess || mode === 'newpass') return;
    // The link was opened while this page waits for it: the password typed here is the one that counts. When somebody had tried this address before, the
    // account can still have theirs. (Not from inside this callback: the client waits for it.)
    const pw = mode === 'sent' && sentFor === 'up' && sess.user.email && sess.user.email.toLowerCase() === sentTo.toLowerCase() ? $('#au-pass').value : '';
    if (pw) setTimeout(() => sb.auth.updateUser({ password: pw }).catch(() => {}), 0);
    start(sess.user);
  });
  if (!navigator.onLine && storedUser()) start(storedUser()); // no signal: do not wait for the client to try renewing an old token
  sb.auth.getSession().then(({ data, error }) => {
    if (data && data.session) { if (mode === 'newpass') showNewPass(); else start(data.session.user); } else if (!started) {
      if (mode === 'newpass') { resetDone(); linkError = !error || asError(error).code !== 'unavailable'; } // the reset link gave no sign-in to change the password with
      const u = storedUser();
      if (u && mode !== 'newpass' && !linkError && (!navigator.onLine || (error && asError(error).code === 'unavailable'))) start(u); // no signal: the app opens on the last copy of the data, the token is renewed when the signal is back
      else {
        $('#auth').hidden = false; paint();
        if (stravaBack && !linkError) { mode = 'in'; paint(); openAuth(); say('Sign in to finish connecting Strava.', false, true); }
        if (linkError) { // an email link that was used already (mail scanners open links too) or has expired
          mode = 'in'; paint(); openAuth();
          say('That link no longer works. Try signing in. If that fails, send the email again or use Forgot password.', true);
          $('#au-resend').hidden = false;
        }
      }
    }
  });
  // the service worker (sw.js) lets the app open with no signal; it is also what shows the rest alert
  if ('serviceWorker' in navigator) window.addEventListener('load', () => { navigator.serviceWorker.register('sw.js').catch(() => {}); });
})();
