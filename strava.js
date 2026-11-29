// Strava for the web app: connect once, then finished workouts are posted as a Weight Training activity with the sets in the description.
// Needs config.js strava: true, strava.sql and the strava function; without that nothing here shows up.
(function () {
  const cfg = window.YC_CONFIG || {};
  const sb = () => window.YC_API && window.YC_API.sb;
  // a new Strava app lets one athlete connect until Strava reviews it: config.js stravaOnly names who sees this
  const only = (cfg.stravaOnly || []).map((e) => String(e).toLowerCase());
  let who = only.length ? null : '*';
  const learn = (session) => { const e = session && session.user && session.user.email; who = e ? String(e).toLowerCase() : ''; };
  const enabled = () => !!cfg.strava && (who === '*' || (!!who && only.indexOf(who) >= 0));
  if (cfg.strava && only.length) { const hear = () => { if (sb()) sb().auth.onAuthStateChange((ev, session) => learn(session)); else setTimeout(hear, 100); }; hear(); }
  let known = { v: null, at: 0 };
  const NONCE = 'yc-strava-nonce';
  const call = async (body) => {
    const { data } = await sb().auth.getSession();
    const token = data && data.session && data.session.access_token;
    if (!token) return { status: 401, json: null };
    const r = await fetch(cfg.supabaseUrl + '/functions/v1/strava', { method: 'POST', headers: { authorization: 'Bearer ' + token, apikey: cfg.supabaseAnonKey, 'content-type': 'application/json' }, body: JSON.stringify(body) });
    return { status: r.status, json: await r.json().catch(() => null) };
  };
  const setKnown = (v) => { known = { v, at: Date.now() }; };
  window.YC_STRAVA = {
    enabled,
    // what was last heard: true, false, or null when not asked yet
    cached: () => known.v,
    status: async () => { if (known.v !== null && Date.now() - known.at < 60000) return known.v; try { const r = await call({ action: 'status' }); setKnown(!!(r.json && r.json.connected)); } catch (e) { /* keep what was known */ } return known.v === true; },
    // the one-time value from "start" stays in this browser; "finish" has to bring it back, so a connection someone else
    // started can not be finished here
    connect: async () => { try { const r = await call({ action: 'start' }); if (r.json && r.json.url) { try { localStorage.setItem(NONCE, r.json.nonce || ''); } catch (e) { /* finish says so */ } window.location.href = r.json.url; return true; } } catch (e) { /* below */ } return false; },
    // back from Strava with a code: {ok} or {ok: false, reason: 'scope' | 'error', why}
    finish: async (p) => {
      let nonce = '';
      try { nonce = localStorage.getItem(NONCE) || ''; localStorage.removeItem(NONCE); } catch (e) { nonce = ''; }
      if (!nonce) return { ok: false, reason: 'error', why: 'started elsewhere' };
      for (let i = 0; i < 100 && !sb(); i++) await new Promise((res) => setTimeout(res, 100));
      if (!sb()) return { ok: false, reason: 'error', why: '' };
      try {
        const r = await call({ action: 'finish', code: p.code, state: p.state, scope: p.scope, nonce });
        if (r.json && r.json.connected) { setKnown(true); return { ok: true }; }
        if (r.status === 401) return { ok: false, reason: 'error', why: 'sign in first' };
        return { ok: false, reason: r.json && r.json.error === 'scope' ? 'scope' : 'error', why: (r.json && r.json.why) || '' };
      } catch (e) { return { ok: false, reason: 'error', why: '' }; }
    },
    disconnect: async () => { try { await call({ action: 'disconnect' }); setKnown(false); return true; } catch (e) { return false; } },
    // {ok, id, url} or {ok: false, reason: 'reconnect' | 'busy' | 'error'}
    post: async (p) => {
      try {
        const r = await call({ action: 'post', ...p });
        if (r.json && r.json.posted) { setKnown(true); return { ok: true, id: r.json.id, url: r.json.url }; }
        if (r.status === 409) { setKnown(false); return { ok: false, reason: 'reconnect' }; }
        return { ok: false, reason: r.status === 429 ? 'busy' : 'error' };
      } catch (e) { return { ok: false, reason: 'error' }; }
    },
  };
})();
