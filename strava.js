// Strava for the web app: connect once, then finished workouts are posted as a Weight Training activity with the sets in the description.
// Needs config.js strava: true, strava.sql and the strava function; without that nothing here shows up.
(function () {
  const cfg = window.YC_CONFIG || {};
  const sb = () => window.YC_API && window.YC_API.sb;
  // a new Strava app lets one athlete connect until Strava reviews it: config.js stravaOnly names who sees this, as codes (config.js is public)
  const only = cfg.stravaOnly || [];
  const codeOf = async (mail) => [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode('yes-coach:' + mail)))].map((b) => b.toString(16).padStart(2, '0')).join('');
  let who = only.length ? null : '*';
  let mail = null;
  const learn = (session) => {
    const e = String((session && session.user && session.user.email) || '').toLowerCase();
    if (e === mail) return;
    mail = e;
    who = '';
    if (e) codeOf(e).then((c) => { if (mail === e) who = c; }).catch(() => { /* no code: nothing of Strava shows */ });
  };
  const enabled = () => !!cfg.strava && (who === '*' || (!!who && only.indexOf(who) >= 0));
  if (cfg.strava && only.length) { const hear = () => { if (sb()) sb().auth.onAuthStateChange((ev, session) => learn(session)); else setTimeout(hear, 100); }; hear(); }
  let known = { v: null, at: 0 };
  const call = async (body) => {
    const { data } = await sb().auth.getSession();
    const token = data && data.session && data.session.access_token;
    if (!token) return { status: 401, json: null };
    const r = await fetch(cfg.supabaseUrl + '/functions/v1/strava', { method: 'POST', headers: { authorization: 'Bearer ' + token, apikey: cfg.supabaseAnonKey, 'content-type': 'application/json' }, body: JSON.stringify(body) });
    return { status: r.status, json: await r.json().catch(() => null) };
  };
  const setKnown = (v) => { known = { v, at: Date.now() }; };
  let asking = null; // one question at a time: who asks while it is on its way gets the same answer
  window.YC_STRAVA = {
    enabled,
    // what was last heard: true, false, or null when nothing was heard yet
    cached: () => known.v,
    // an error of the server is not an answer: what was known stays, and the next one who asks asks again
    status: async () => {
      if (known.v !== null && Date.now() - known.at < 60000) return known.v;
      asking = asking || call({ action: 'status' }).then((r) => { if (r.json && typeof r.json.connected === 'boolean') setKnown(r.json.connected); }).catch(() => {}).finally(() => { asking = null; });
      await asking;
      return known.v === true;
    },
    connect: async () => { try { const r = await call({ action: 'start' }); if (r.json && r.json.url) { window.location.href = r.json.url; return true; } } catch (e) { /* below */ } return false; },
    // the last step after Strava sent the person back: hand in what it gave, as the person signed in here (waits for the sign-in when there is none yet)
    finish: async (code, state) => {
      try {
        await window.claude.use('user');
        const r = await call({ action: 'finish', code, state });
        if (r.json && r.json.connected) { setKnown(true); return { ok: true }; }
        return { ok: false, why: String((r.json && r.json.why) || '') };
      } catch (e) { return { ok: false, why: '' }; }
    },
    // true only when the server said so
    disconnect: async () => {
      try { const r = await call({ action: 'disconnect' }); if (r.json && r.json.connected === false) { setKnown(false); return true; } } catch (e) { /* below */ }
      known.at = 0; // it may have gone through: the next status asks
      return false;
    },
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
