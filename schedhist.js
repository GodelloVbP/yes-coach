// Schedule history, personal consistency and the week that is planned. Pure: no page, no storage. Used by the app (window.YC_SCHEDHIST), by the connector
// (supabase/functions/mcp/index.ts, between the SCHEDHIST markers), kept the same by tools/sync_plancheck.py and tests/schedhist.test.mjs.
//
// root.sched_hist is a map { 'YYYY-MM-DD': entry }. An entry says what a week asked of the person from that date on:
//   { v: 1, mode: 'fixed' | 'rotation' | 'none', days: ['Mon', ...], per: n (rotation only), src: 'initial' | 'app' | 'connector' | 'reconcile' | 'restore', at: ms }
// Only the effective date of today is ever written, so a change made today can never rewrite a week that is over. Maps merge key by
// key in the database, so two devices cannot lose each other's entries; a null value stands for "no entry" (an undone change).
// Nothing is reconstructed for the time before the first entry.
(function (root) {
  'use strict';
  var WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  var DATE = /^\d{4}-\d\d-\d\d$/;

  // ---- local calendar dates as 'YYYY-MM-DD' strings, counted in whole days (no time zones: the app hands in the person's own dates)
  function addDays(iso, n) { var d = new Date(iso + 'T12:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); }
  function dowIndex(iso) { return (new Date(iso + 'T12:00:00Z').getUTCDay() + 6) % 7; } // Mon 0 .. Sun 6
  function mondayOf(iso) { return addDays(iso, -dowIndex(iso)); }
  var isDate = function (s) { return typeof s === 'string' && DATE.test(s); };

  // ---- the schedule the app really plans from (active, below), cut down to what sets obligations
  // tpls: { id: { adhoc, weekday } } (the training days). A schedule that names days which no longer exist is no schedule.
  function effective(sc, tpls) {
    tpls = tpls || {};
    var none = { v: 1, mode: 'none', days: [] };
    if (!sc || !sc.enabled) {
      // no schedule: every training day falls on its own weekday, if it has one
      // week: which training day each weekday asks for (the template's id). Exercise edits never touch it; reassigning a weekday does.
      var lw = {};
      var legacy = WD.filter(function (w) { return Object.keys(tpls).some(function (id) { var t = tpls[id]; if (t && !t.adhoc && String(t.weekday || '').slice(0, 3) === w) { if (!lw[w]) lw[w] = id; return true; } return false; }); });
      return legacy.length ? { v: 1, mode: 'fixed', days: legacy, week: lw } : none;
    }
    if (sc.mode === 'fixed') {
      var fixed = WD.filter(function (w) { return sc.week && sc.week[w] && tpls[sc.week[w]]; });
      var fw = {};
      fixed.forEach(function (w) { fw[w] = sc.week[w]; });
      return fixed.length ? { v: 1, mode: 'fixed', days: fixed, week: fw } : none;
    }
    var rot = (sc.rotation || []).filter(function (id) { return tpls[id]; });
    var days = WD.filter(function (w) { return (sc.days || []).indexOf(w) >= 0; });
    if (!days.length || !rot.length) return none;
    var per = Math.round(Number(sc.per_week) || 0);
    per = per >= 1 && per <= 7 ? Math.min(per, days.length) : days.length;
    return { v: 1, mode: 'rotation', days: days, per: per };
  }
  function same(a, b) {
    if (!a || !b) return !a && !b;
    // per belongs to a rotation only: a stale one left on a fixed or none entry (the database merges maps key by key) says nothing
    if (!(a.mode === b.mode && (a.days || []).join() === (b.days || []).join() && (a.mode !== 'rotation' || (a.per || 0) === (b.per || 0)))) return false;
    // which training day a fixed weekday asks for counts only when both entries say (an entry from before it was kept names none: no new
    // version for that alone). A null value is an absent one (the database merges maps key by key).
    if (a.mode === 'fixed' && a.week && b.week) return a.days.every(function (w) { return (a.week[w] || null) === (b.week[w] || null); });
    return true;
  }
  var valid = function (e) { return !!(e && typeof e === 'object' && (e.mode === 'fixed' || e.mode === 'rotation' || e.mode === 'none')); };
  // the dates that hold an entry, oldest first (null and malformed entries are not entries)
  function dates(hist) {
    return Object.keys(hist || {}).filter(function (k) { return isDate(k) && valid(hist[k]); }).sort();
  }
  // the entry in force on a date: the latest one dated on or before it, or null before the first
  function entryAt(hist, date) {
    var ks = dates(hist), found = null;
    for (var i = 0; i < ks.length && ks[i] <= date; i += 1) found = hist[ks[i]];
    return found;
  }
  // what to write so the latest entry equals the effective schedule today: a patch { [today]: entry | null } or null for nothing.
  // The first entry is the initial one (never one for "no schedule" alone). A change undone on the same day removes today's entry.
  function reconcile(hist, eff, today, src, now) {
    var ks = dates(hist);
    if (ks.length && ks[ks.length - 1] > today) return null; // an entry from a clock ahead of this one: leave the history alone
    var cur = ks.indexOf(today) >= 0 ? hist[today] : null;
    // A patch is merged key by key, so a key of today's entry that the new one lacks (per, after a rotation became fixed) would survive:
    // each such key is written as null, which reads as absent.
    var stamp = function (type) {
      var o = { v: 1, mode: eff.mode, days: eff.days.slice(), src: type, at: now || Date.now() };
      if (eff.mode === 'rotation' && eff.per) o.per = eff.per;
      if (eff.mode === 'fixed' && eff.week) {
        o.week = Object.assign({}, eff.week);
        // the week map merges key by key too: a weekday that no longer asks for a day is written as null
        if (cur && cur.week) Object.keys(cur.week).forEach(function (w) { if (!(w in o.week) && cur.week[w] != null) o.week[w] = null; });
      }
      if (cur) Object.keys(cur).forEach(function (k) { if (!(k in o) && cur[k] != null) o[k] = null; });
      var p = {}; p[today] = o; return p;
    };
    var gone = function () { var p = {}; p[today] = null; return p; };
    var before = ks.filter(function (k) { return k < today; });
    var prev = before.length ? hist[before[before.length - 1]] : null;
    if (!ks.length) return eff.mode === 'none' ? null : stamp('initial');
    if (cur) {
      if (!prev) return eff.mode === 'none' ? gone() : same(cur, eff) ? null : stamp(cur.src === 'initial' ? 'initial' : src);
      if (same(prev, eff)) return gone();
      return same(cur, eff) ? null : stamp(src);
    }
    return same(hist[ks[ks.length - 1]], eff) ? null : stamp(src);
  }
  // Entries of a backup that may be added to the history here: dated before the first entry this account has, never over one, and
  // never later than the day the backup was made (cut) or than today. The backup says nothing about the time after cut, so its last
  // entry must not stay in force until this account's own first entry: a 'none' entry dated the day after cut closes that gap, and
  // weekPlan reads a week with such a day as unknown. cut: the backup's date as 'YYYY-MM-DD'; without it, the backup's latest entry date.
  function restoreEntries(have, backup, cut, today, now) {
    var ks = dates(have), first = ks.length ? ks[0] : null, bk = dates(backup), out = {}, n = 0;
    if (!bk.length) return null;
    if (!isDate(cut)) cut = bk[bk.length - 1];
    bk.forEach(function (k) { if (k <= cut && (!isDate(today) || k <= today) && (!first || k < first) && !(have || {})[k]) { out[k] = backup[k]; n += 1; } });
    if (!n) return null;
    var gap = addDays(cut, 1);
    // no gap before the account's own history starts at or before it, and none after today (reconcile refuses a history dated ahead)
    if ((!first || gap < first) && (!isDate(today) || gap <= today) && !(have || {})[gap] && !out[gap]) out[gap] = { v: 1, mode: 'none', days: [], src: 'restore', at: now || Date.now() };
    return out;
  }

  // ---- complete or partial: the finish screen's rule, in one place. Fewer than half of the planned working sets is partial.
  function isPartial(done, planned) { return planned > 0 && done * 2 < planned; }

  // ---- consistency
  // The first week that is counted: the Monday on or after the first entry (a week only part covered is not a week).
  function coverageStart(hist) {
    var ks = dates(hist);
    if (!ks.length) return null;
    return mondayOf(ks[0]) === ks[0] ? ks[0] : addDays(mondayOf(ks[0]), 7);
  }
  // What a week asked of the person, from the entries in force on its days; null when that cannot be known (before the first entry,
  // or a day with no valid schedule). The week keeps what its Monday established; a change made midweek applies from the next Monday:
  //   rotation on Monday: the week's target is that entry's number, whatever the entries say later in the week (also a switch to fixed);
  //   fixed on Monday: each weekday counts under the latest fixed entry in force up to that date. A fixed to fixed change applies from its
  //   day on; a switch to rotation midweek leaves the days after it under the last fixed entry (the rotation starts next Monday).
  // plan.slots: the weekday indexes that ask for a workout (fixed weeks); plan.rot: the week is a rotation week.
  function weekPlan(hist, ws) {
    var cov = coverageStart(hist);
    if (!cov || ws < cov) return null;
    var ents = [], srcs = [], slots = [], tpls = {}, last = null, n = 0, i;
    for (i = 0; i < 7; i += 1) {
      var e = entryAt(hist, addDays(ws, i));
      if (!e || e.mode === 'none') return null;
      ents.push(e);
    }
    var rot = ents[0].mode === 'rotation';
    if (rot) n = ents[0].per || ents[0].days.length;
    else for (i = 0; i < 7; i += 1) {
      if (ents[i].mode === 'fixed') last = ents[i];
      srcs.push(last);
      if (last.days.indexOf(WD[i]) >= 0) { slots.push(i); n += 1; tpls[i] = (last.week && last.week[WD[i]]) || null; }
    }
    return { ws: ws, ents: ents, srcs: srcs, rot: rot, slots: slots, planned: n, tpls: tpls };
  }
  // The planned workout a key of S.weeks[ws].moves stands for: 'tpl@Mon' (a fixed day), 'tpl@2027-01-04' (the date a rotation workout was
  // planned on) or a training day's id (no schedule). Gives the weekday index of the slot, -1 when any open slot of the week is meant,
  // and null for what is not a planned workout of that week: extras ('add:...'), markers ('repl:...'), a weekday the week does not ask
  // for, a date outside the week. A date key counts in a rotation week, and in a fixed week on a day a rotation entry covers.
  function keySlot(plan, key) {
    if (/^(add|repl):/.test(key)) return null;
    var m = /@([^@]+)$/.exec(key);
    if (!m) return plan.rot ? null : -1;
    var x = m[1], i = WD.indexOf(x);
    if (i >= 0) return !plan.rot && plan.slots.indexOf(i) >= 0 ? i : null;
    if (!isDate(x) || mondayOf(x) !== plan.ws) return null;
    if (plan.rot) return -1;
    i = dowIndex(x);
    return plan.ents[i].mode === 'rotation' && plan.slots.indexOf(i) >= 0 ? i : null;
  }
  // What a week's own moves do to it. Each is { key, slot, kind: 'skip' } (removed on purpose) or { key, slot, kind: 'move', to } (the
  // workout is asked for on another date, in this week or another). A replaced workout (marker 'repl:<key>', a date) is a move to the
  // date of the workout that replaced it, not a removal: the new workout is done in its place, in whichever week that date is.
  // One fate for a planned slot, and never more than the week asked for, so stale keys cannot make a negative week.
  // skipped: how many were removed; out: the moves that leave this week; inweek: those that stay in it.
  // weeks (optional): the week documents by Monday. The replacement is looked up on its date, in whichever week that is: if it was
  // removed there it is a removal (the person took the workout out of the plan), if it was moved on, the workout follows it.
  // Several workouts added on that date: any that stays keeps the obligation there, so nothing is erased on a guess.
  function replFate(r, weeks) {
    if (!weeks) return { kind: 'move', to: r };
    var wk = weeks[mondayOf(r)] || {}, adds = (wk.adds || {})[r] || [], mv = wk.moves || {}, dest = null, i;
    if (!adds.length) return { kind: 'move', to: r };
    for (i = 0; i < adds.length; i += 1) {
      var v = mv['add:' + adds[i] + ':' + r];
      if (v === 'skip') continue;
      if (isDate(v) && v !== r) { dest = dest || v; continue; }
      return { kind: 'move', to: r };
    }
    return dest ? { kind: 'move', to: dest } : { kind: 'skip' };
  }
  function weekMoves(plan, wk, weeks) {
    var moves = (wk && wk.moves) || {}, used = {}, all = [];
    Object.keys(moves).sort().forEach(function (k) {
      var slot = keySlot(plan, k);
      if (slot === null || (slot >= 0 && used[slot])) return;
      var v = moves[k], r = moves['repl:' + k], f = null;
      if (v === 'skip') { if (r == null || r === '') f = { kind: 'skip' }; else if (isDate(r)) f = replFate(r, weeks); }
      else if (isDate(v)) f = { kind: 'move', to: v };
      if (!f) return;
      if (slot >= 0) used[slot] = 1;
      f.key = k; f.slot = slot;
      var tm = /^(.+)@[^@]+$/.exec(k); f.tpl = tm ? tm[1] : (slot < 0 && !/@/.test(k) ? k : null);
      all.push(f);
    });
    var fates = all.filter(function (f) { return f.kind === 'skip'; }).concat(all.filter(function (f) { return f.kind === 'move'; })).slice(0, plan.planned);
    var moved = fates.filter(function (f) { return f.kind === 'move'; });
    return {
      fates: fates,
      skipped: fates.length - moved.length,
      out: moved.filter(function (f) { return mondayOf(f.to) !== plan.ws; }),
      inweek: moved.filter(function (f) { return mondayOf(f.to) === plan.ws; }),
    };
  }
  // The planned workouts of one week after its own moves, as slots { date: the date it is asked for, null when no date is known }:
  // fixed weeks: one slot on each day that asks for a workout; rotation weeks: as many undated slots as the week's number.
  function weekSlots(plan, mv) {
    var base = [], i;
    if (plan.rot) for (i = 0; i < plan.planned; i += 1) base.push({ date: null });
    else plan.slots.forEach(function (d) { base.push({ idx: d, date: addDays(plan.ws, d), tpl: (plan.tpls || {})[d] || null }); });
    // a fate that names its day first, so one that names none (a training day's id, no schedule) never takes a day another one names
    mv.fates.filter(function (f) { return f.slot >= 0; }).concat(mv.fates.filter(function (f) { return f.slot < 0; })).forEach(function (f) {
      var at = -1;
      if (f.slot >= 0) for (i = 0; i < base.length; i += 1) if (base[i].idx === f.slot && !base[i].fate) { at = i; break; }
      if (at < 0) for (i = 0; i < base.length; i += 1) if (!base[i].fate) { at = i; break; }
      if (at >= 0) base[at].fate = f;
    });
    var out = [];
    base.forEach(function (b) {
      var mk = function (date, tpl) { var s = { date: date }; if (tpl) s.tpl = tpl; return s; };
      if (!b.fate) out.push(mk(b.date, b.tpl));
      else if (b.fate.kind === 'move' && mondayOf(b.fate.to) === plan.ws) out.push(mk(b.fate.to, b.tpl || b.fate.tpl));
    });
    return out;
  }
  // The consistency of the n weeks before the current one. opts: { hist, weeks: {ws: {moves}}, sessions: [{date, tpl, adhoc, work, planned}],
  // today, n }. sessions are the workouts with something ticked. Every one of the weeks must be known, or there is no figure:
  // { ok: false, covered: how many of the latest weeks are known }.
  // Per week the planned workouts are slots (weekSlots): what the history asked, less those removed on purpose or handed to another
  // week, plus those handed to this one (a moved or replaced workout is a slot on the date it was moved or replaced to). Each logged
  // workout fills at most one slot, and a slot is filled by at most one workout:
  //   1. a workout on the date of a slot fills it;
  //   2. a workout left over fills a slot of its own week that is still open (the app treats a workout of the week as covering the
  //      planned one, as weekSettled does), unless it is an extra: a workout the person put on a date with "adds" for itself
  //      (Change today's workout, a day added on a rest day) fills no open slot. It counts only where a slot was put on its date,
  //      which is what a replacement does. In a rotation week, whose slots have no dates, an added workout on one of the days the
  //      rotation can use takes the place of a rotation workout and counts.
  // So extras add nothing: neither a surplus in one week nor an added workout covers a miss. A workout is counted once per date and
  // training day. A partial one is below half of the sets it planned (isPartial) and fills its slot as partial, not completed.
  function consistency(opts) {
    var n = opts.n || 4, hist = opts.hist || {}, weeks = opts.weeks || {};
    var cur = mondayOf(opts.today);
    var list = [], i;
    for (i = n; i >= 1; i -= 1) list.push(addDays(cur, -7 * i));
    var plans = {};
    list.forEach(function (ws) { plans[ws] = weekPlan(hist, ws); });
    var covered = 0;
    for (var j = list.length - 1; j >= 0 && plans[list[j]]; j -= 1) covered += 1;
    if (covered < n) return { ok: false, covered: covered, n: n };
    // workouts handed over by any week (also those outside the window), by the week that receives them
    var incoming = {};
    Object.keys(weeks).forEach(function (src) {
      var sp = isDate(src) && mondayOf(src) === src ? weekPlan(hist, src) : null;
      if (!sp) return; // a week with no known history asked for nothing we can show
      weekMoves(sp, weeks[src], weeks).out.forEach(function (o) { var d = mondayOf(o.to), s = { date: o.to }; if (o.tpl) s.tpl = o.tpl; (incoming[d] = incoming[d] || []).push(s); });
    });
    // the workouts with something done, each date and training day once (the most complete one when a date is listed twice)
    var byId = {};
    (opts.sessions || []).forEach(function (s) {
      if (!s || !s.tpl || s.adhoc || !(s.work >= 0) || !isDate(s.date)) return;
      var id = s.date + '|' + s.tpl;
      if (!byId[id] || s.work > byId[id].work) byId[id] = s;
    });
    var sessions = Object.keys(byId).sort().map(function (id) {
      var s = byId[id], wk = weeks[mondayOf(s.date)] || {};
      return { date: s.date, tpl: s.tpl, partial: isPartial(s.work, s.planned || 0), added: ((wk.adds || {})[s.date] || []).indexOf(s.tpl) >= 0, used: false };
    }).sort(function (a, b) { return a.partial === b.partial ? 0 : a.partial ? 1 : -1; }); // complete ones first
    var tot = { planned: 0, completed: 0, partial: 0, missed: 0, skipped: 0 };
    list.forEach(function (ws) {
      var plan = plans[ws], mv = weekMoves(plan, weeks[ws], weeks);
      var slots = weekSlots(plan, mv).concat(incoming[ws] || []);
      var mine = sessions.filter(function (s) { return mondayOf(s.date) === ws; });
      var fill = function (sl, ok) {
        for (var k = 0; k < mine.length; k += 1) {
          var s = mine[k];
          if (s.used || !ok(s)) continue;
          s.used = true; sl.by = s;
          return;
        }
      };
      slots.forEach(function (sl) { if (sl.date) fill(sl, function (s) { return s.date === sl.date; }); });
      slots.forEach(function (sl) {
        if (sl.by) return;
        // a fixed slot that names its training day (the entry kept it) is made up by that day only, as weekSettled covers a planned
        // day by a logged one of the same template; Legs trained early does not cover a missed Push
        fill(sl, function (s) { return (!sl.tpl || s.tpl === sl.tpl) && (!s.added || (plan.rot && plan.ents[0].days.indexOf(WD[dowIndex(s.date)]) >= 0)); });
      });
      var c = 0, p = 0;
      slots.forEach(function (sl) { if (sl.by) { if (sl.by.partial) p += 1; else c += 1; } });
      tot.planned += slots.length; tot.completed += c; tot.partial += p; tot.missed += slots.length - c - p; tot.skipped += mv.skipped;
    });
    return { ok: true, n: n, from: list[0], to: addDays(cur, -1), planned: tot.planned, completed: tot.completed, partial: tot.partial, missed: tot.missed, skipped: tot.skipped };
  }

  // ---- a rolling order: which workout comes next (the app's week and the connector's next_day both ask here).
  // rot: the order, as ids (one may be in it more than once). The line holds the places of the order, the next one first. A place that is
  // trained goes to the back, so whatever waited longest is next. Putting another workout on a day uses up the place of that day, and then
  //   how 'on' (the default): the order goes on from the workout that was chosen;
  //   how 'swap': the two trade places, once. Every other day stays as it was.
  // A chosen workout that is not in the order just takes the place of the one it replaces.
  function rolling(rot, how) {
    var q = rot.map(function (_, i) { return i; }), lent = {}; // lent: a place that has the workout of another place this round
    var own = function (i) { return lent[i] == null ? i : lent[i]; }; // the place whose workout is trained here
    var on = function (i) { return rot[own(i)]; };
    var find = function (tpl, not) { for (var k = 0; k < q.length; k += 1) if (k !== not && on(q[k]) === tpl) return k; return -1; };
    var use = function (k) { var i = q[k], o = own(i); q = q.slice(0, k).concat(q.slice(k + 1), [i]); delete lent[i]; return o; };
    return { // take and replace return the place in the order of the workout that is trained, -1 for one that is not in it
      take: function (tpl) { var k = find(tpl); return k < 0 ? -1 : use(k); },
      replace: function (old, tpl) {
        var r = Math.max(0, find(old));
        if (old === tpl) return use(r);
        var c = find(tpl, how === 'swap' ? r : -1);
        if (c < 0) { use(r); return -1; }
        if (how === 'swap') { var o = own(q[c]); lent[q[c]] = own(q[r]); use(r); return o; }
        lent = {};
        var i = q[c];
        q = q.slice(c + 1).concat(q.slice(0, c + 1));
        return i;
      },
      // the next workout, passing over the ones in avoid (an object by id) while there is another
      next: function (avoid) { for (var k = 0; k < q.length; k += 1) if (!avoid || !avoid[on(q[k])]) return on(q[k]); return on(q[0]); },
    };
  }
  // What makes two workouts the same day: push, pull or legs, or else the name without its letter or number (Upper A and Upper B).
  function groupOf(kind, name) {
    if (kind === 'push' || kind === 'pull' || kind === 'legs') return kind;
    var n = String(name || '').toLowerCase().replace(/\([^)]*\)\s*$/, '').trim(), base = n.replace(/(?:[\s._–-]+(?:[a-f]|i{1,3}|iv)|[\s._–-]*\d{1,2})$/, '').trim();
    return 'name:' + (base || n);
  }
  // The workouts of the order to keep off the day after tpl: the same day again (group: id -> groupOf). Two that stand right after each
  // other in the order itself are the person's own choice and stay, and so does an order that is one and the same day (Full body A, B, C).
  function notAfter(rot, group, tpl) {
    var k = group(tpl), out = {};
    if (rot.every(function (id) { return group(id) === k; })) return out;
    rot.forEach(function (id) { if (group(id) === k && !rot.some(function (x, i) { return x === tpl && rot[(i + 1) % rot.length] === id; })) out[id] = true; });
    return out;
  }
  // The workout that tpl took the place of on a date, or null: the marker 'repl:<workout>@<date it was planned on>' in the week's moves,
  // beside the added workout itself: the first of the day in adds, for a workout trained on top of it comes after it. A workout that was
  // moved on or removed after that replaces nothing.
  function replacedOn(weeks, date, tpl) {
    var wk = (weeks || {})[mondayOf(date)] || {}, mv = wk.moves || {}, old = null;
    if (((wk.adds || {})[date] || [])[0] !== tpl || mv['add:' + tpl + ':' + date]) return null;
    Object.keys(mv).sort().forEach(function (k) { var m = /^repl:(.+)@\d{4}-\d\d-\d\d$/.exec(k); if (m && mv[k] === date && !old) old = m[1]; });
    return old;
  }
  // Workouts moved to a later date that is still to come: [{ tpl, was, date }]. Each has had its turn on the date it was planned on, so the
  // order goes on without it until its new date.
  function movedOn(rot, weeks, from) {
    var out = [];
    Object.keys(weeks || {}).sort().forEach(function (w) {
      var mv = (weeks[w] || {}).moves || {};
      Object.keys(mv).sort().forEach(function (k) { var m = /^(.+)@(\d{4}-\d\d-\d\d)$/.exec(k); if (m && isDate(mv[k]) && rot.indexOf(m[1]) >= 0 && mv[k] > m[2] && mv[k] >= from) out.push({ tpl: m[1], was: m[2], date: mv[k] }); });
    });
    return out;
  }
  // the line after everything that was trained. done: [{ date, tpl }], oldest first
  function rollingAfter(rot, done, weeks, how) {
    var L = rolling(rot, how);
    done.forEach(function (s) { var old = replacedOn(weeks, s.date, s.tpl); if (old) L.replace(old, s.tpl); else L.take(s.tpl); });
    return L;
  }

  // ---- the week: which workout is planned on which date. One piece of logic for Train, the week, the month and the calendar of the app
  // (weekModel in src/yes-coach.html) and for next_day of the connector, so they can never name different workouts.
  // c: { sc: active(...), tpls: the training days by id, done: [{ date, tpl }] every workout with something ticked, weeks: { monday: { moves,
  // adds } }, today, how: 'on' | 'swap' }.
  // A planned workout is { key, tpl, date }: key is its name in the moves of its week. It can also have: rolling and placed (from a rolling
  // order: its date is where it ends up already), old (what it replaced), src (the week that holds its move, when that is another one).
  var DAY_KEY = /^(.+)@(\d{4}-\d\d-\d\d)$/, REPL_KEY = /^repl:(.+)@(\d{4}-\d\d-\d\d)$/;
  // The schedule to plan from: null when there is none (each workout on its own weekday), without the workouts that were deleted. An order
  // with no days or no workouts left is a week with nothing in it.
  function active(sc, tpls) {
    if (!sc || !sc.enabled) return null;
    if (sc.mode === 'fixed') return sc;
    var rot = (sc.rotation || []).filter(function (id) { return tpls[id] && !tpls[id].adhoc; });
    return (sc.days || []).length && rot.length ? Object.assign({}, sc, { rotation: rot }) : { enabled: true, mode: 'fixed', week: {} };
  }
  // the workouts of the plan, in the order of the list
  function listed(tpls) { return Object.keys(tpls).filter(function (id) { return tpls[id] && !tpls[id].adhoc; }).sort(function (a, b) { return (tpls[a].order || 0) - (tpls[b].order || 0); }); }
  function groupIn(tpls) { return function (id) { var t = tpls[id] || {}; return groupOf(String(t.kind || '').toLowerCase(), t.name); }; }
  var dayNo = function (iso) { return Math.floor(Date.parse(iso + 'T00:00:00Z') / 864e5); };
  // Which n of the days to train, so that the workouts are as far apart as they can be: the smallest number of days between two of them as
  // large as possible, then the next smallest and so on; then the fewest times three days in a row; then the earliest days. Days are
  // numbers, rising. fixed: days of the same week that are used already. before and after: the last days before it and the first ones after
  // it; without after, the week is followed by itself.
  function spread(days, n, fixed, before, after) {
    var best = [], score = null;
    (function pick(from, got) {
      var i, all, line, g = [], three = 0;
      if (got.length < n) { for (i = from; i <= days.length - (n - got.length); i += 1) pick(i + 1, got.concat(days[i])); return; }
      all = fixed.concat(got).sort(function (a, b) { return a - b; });
      line = before.concat(all, (after || all.map(function (x) { return x + 7; })).slice(0, 2));
      for (i = 1; i < line.length; i += 1) {
        if (i >= before.length && i <= before.length + all.length) g.push(line[i] - line[i - 1]);
        if (i > 1 && line[i] - line[i - 2] === 2) three += 1;
      }
      g.sort(function (a, b) { return a - b; }).push(-three);
      for (i = 0; score && i < g.length && g[i] === score[i];) i += 1;
      if (!score || g[i] > score[i]) { best = got; score = g; }
    })(0, []);
    return best;
  }
  // What was done to a rolling order by hand, in the documents of every week (a workout moved here can be written in a later week).
  // pins: the workouts that were put on a date (moved there, put there as a replacement, or added), oldest document first: { key, tpl, date,
  //   src, in: it is in the order, old, was: the date it was moved from }
  // shut: dates the order gives nothing to any more, because their workout was moved, skipped or replaced
  // used: dates that count as one of the workouts of their week: what was trained, and what was moved, skipped or replaced. A workout that
  //   was added on top does not count, and neither does one that was moved or replaced and then missed: it is still to do.
  function byHand(c) {
    var rot = c.sc.rotation, pins = [], shut = {}, used = {}, own = {}, did = {};
    c.done.forEach(function (s) { if (s.tpl) (did[s.date] = did[s.date] || {})[s.tpl] = 1; });
    var isDone = function (p) { return !!(did[p.date] && did[p.date][p.tpl]); };
    var put = function (p, slots) {
      p.done = isDone(p);
      if (p.done) own[p.date + '|' + p.tpl] = 1;
      if (p.done || p.date >= c.today) slots.forEach(function (d) { used[d] = 1; });
      pins.push(p);
    };
    Object.keys(c.weeks).filter(isDate).sort().forEach(function (ws) {
      var wk = c.weeks[ws] || {}, mv = wk.moves || {}, adds = wk.adds || {}, stood = {}; // stood: by date, the dates of the workouts replaced there
      Object.keys(mv).forEach(function (k) {
        var r = REPL_KEY.exec(k), m = r ? null : DAY_KEY.exec(k), v = mv[k];
        // a replaced day is used, also when its new workout was skipped or moved on; not when that workout is deleted
        if (r && adds[v] && c.tpls[adds[v][0]]) {
          shut[v] = 1;
          // what stood there had been added by hand itself (the app leaves its 'skip' beside the mark): not one of the workouts of the week
          if (r[2] !== v || (!mv['add:' + r[1] + ':' + v] && c.sc.days.indexOf(WD[dowIndex(v)]) >= 0)) (stood[v] = stood[v] || []).push(r[2]);
        }
        if (!m || rot.indexOf(m[1]) < 0) return;
        shut[m[2]] = 1;
        if (v === 'skip') used[m[2]] = 1;
        else if (isDate(v)) put({ key: k, tpl: m[1], date: v, src: ws, in: true, old: null, was: m[2] }, [m[2]]);
      });
      Object.keys(adds).forEach(function (d) {
        (adds[d] || []).forEach(function (tpl, i) {
          var k = 'add:' + tpl + ':' + d, to = mv[k] || d, slots = (!i && stood[d]) || [];
          if (!c.tpls[tpl]) return;
          if (!isDate(to)) slots.forEach(function (x) { used[x] = 1; });
          else put({ key: k, tpl: tpl, date: to, src: ws, in: rot.indexOf(tpl) >= 0, old: replacedOn(c.weeks, d, tpl), was: null }, slots);
        });
      });
    });
    c.done.forEach(function (s) { if (s.tpl && !(c.tpls[s.tpl] || {}).adhoc && !own[s.date + '|' + s.tpl]) used[s.date] = 1; });
    return { pins: pins, shut: shut, used: used };
  }
  // The dates a rolling order has a workout on, from one date to another. sc.days are the days the person can train, sc.per_week how many
  // workouts a week. As many workouts as days (or no number): every one of the days. Fewer: they are spread, week after week. In a week that is
  // going, what was done counts and the rest goes on the days that are left, so a missed day is made up while there are days for it. A day
  // that was changed by hand leaves the other days where they were.
  function orderDates(c, hand, from, upto) {
    var per = Math.round(Number(c.sc.per_week) || 0), all = !(per >= 1 && per < c.sc.days.length), out = {}, idx = [], pinned = {}, i;
    for (i = 0; i < 7; i += 1) if (c.sc.days.indexOf(WD[i]) >= 0) idx.push(i);
    hand.pins.forEach(function (p) { if (!p.done) pinned[p.date] = 1; });
    var used = Object.keys(hand.used).sort().map(dayNo), usual = all ? [] : spread(idx, per, [], [], null).map(function (x) { return x + 7; });
    var ws = mondayOf(from), last = used.filter(function (x) { return x < dayNo(ws) && x >= dayNo(ws) - 7; }).slice(-2); // the last days of the week before
    if (!last.length) last = usual.slice(-2).map(function (x) { return x - 14 + dayNo(ws); }); // nothing then: as if it had been a usual week
    for (; ws <= upto; ws = addDays(ws, 7)) {
      var mon = dayNo(ws), can = idx.filter(function (x) { var d = addDays(ws, x); return d >= from && !hand.shut[d] && (all || !pinned[d]); });
      var fixed = used.map(function (x) { return x - mon; }).filter(function (x) { return x >= 0 && x < 7; });
      can = all ? can : can.filter(function (x) { return fixed.indexOf(x) < 0; });
      var got = all ? can : spread(can, Math.max(0, Math.min(can.length, per - fixed.length)), fixed, last.map(function (x) { return x - mon; }), usual);
      got.forEach(function (x) { out[addDays(ws, x)] = 1; });
      last = last.concat(fixed.concat(got).sort(function (a, b) { return a - b; }).map(function (x) { return x + mon; })).slice(-2);
    }
    return out;
  }
  // The rolling order from today on, over the whole log: the next date gets the workout trained longest ago; workouts never trained come first,
  // in the order of the list. A workout put on a date by hand counts on that date, and the days after it follow on from it. One that was moved
  // leaves its old date free. The order keeps the same workout off the two days before such a date, and two workouts for the same muscles off
  // two days in a row, unless the order itself has them so. A workout that replaces the planned one uses up that day: nothing is pushed back.
  // The order then goes on from the new workout, or the two trade places (how 'swap').
  function orderPlan(c, upto) {
    var rot = c.sc.rotation, group = groupIn(c.tpls), hand = byHand(c), out = [], today = c.today;
    var from = c.done.some(function (s) { return s.date === today; }) ? addDays(today, 1) : today;
    var line = rollingAfter(rot, c.done.filter(function (s) { return s.tpl; }).sort(function (a, b) { return a.date < b.date ? -1 : a.date > b.date ? 1 : 0; }), c.weeks, c.how);
    var trained = {}, chosen = {}; // what is trained or planned on a date, for the day after it; what was put on a date by hand, also for the day before
    var on = function (m, d, tpl) { (m[d] = m[d] || []).push(tpl); };
    // What was put on today by hand stays there until it is trained, also when something else was trained today. Not what replaced today's own
    // workout: the day is used by what was trained instead.
    var open = hand.pins.filter(function (p) { return p.date >= today && !p.done && !(p.old && from > today && p.key.slice(-10) === today); });
    open.forEach(function (p) { on(trained, p.date, p.tpl); if (!p.old) on(chosen, p.date, p.tpl); });
    c.done.forEach(function (s) { if (s.tpl && s.date >= addDays(from, -1)) on(trained, s.date, s.tpl); });
    var dates = orderDates(c, hand, from, upto), later = movedOn(rot, c.weeks, today).filter(function (p) { return open.some(function (o) { return o.was === p.was && o.tpl === p.tpl; }); });
    later.filter(function (p) { return p.was < today; }).forEach(function (p) { line.take(p.tpl); });
    for (var d = today; d <= upto; d = addDays(d, 1)) {
      var here = open.filter(function (p) { return p.in && p.date === d; }), off = {};
      later.filter(function (p) { return p.was === d; }).forEach(function (p) { line.take(p.tpl); }); // it has had its turn: tomorrow is for the next one
      // src: the week whose document holds the pin's move, so Move, Remove and drag write there and not to the week being looked at
      here.forEach(function (p) { out.push({ key: p.key, tpl: p.tpl, date: d, rolling: true, placed: true, idx: p.old ? line.replace(p.old, p.tpl) : line.take(p.tpl), src: p.src, old: p.old }); });
      open.filter(function (p) { return !p.in && p.old && p.date === d; }).forEach(function (p) { line.replace(p.old, p.tpl); });
      if (here.length || !dates[d]) continue;
      open.forEach(function (p) { if (p.in && !p.old && p.date > d && p.date <= addDays(d, 2)) off[p.tpl] = true; }); // a replaced day changes the days after it, never the ones before
      var soon = Object.assign({}, off);
      (trained[addDays(d, -1)] || []).forEach(function (x) { Object.assign(off, notAfter(rot, group, x)); });
      (chosen[addDays(d, 1)] || []).forEach(function (x) { rot.forEach(function (id) { if (group(id) === group(x)) off[id] = true; }); });
      var tpl = line.next(off);
      if (off[tpl]) tpl = line.next(soon); // nothing else in the order
      on(trained, d, tpl);
      out.push({ key: tpl + '@' + d, tpl: tpl, date: d, rolling: true, placed: true, idx: line.take(tpl) });
    }
    return out;
  }
  // The planned workouts of one week before the moves of that week. away: only what a move of that week can put in another one (the moves of a
  // rolling order are in orderPlan already).
  function weekItems(c, ws, away) {
    var out = [], sun = addDays(ws, 6), sc = c.sc, roll = !!sc && sc.mode === 'rotation';
    if (roll) { if (!away) out = orderPlan(c, sun).filter(function (p) { return p.date >= ws; }); }
    else if (sc) WD.forEach(function (w, i) { var id = (sc.week || {})[w]; if (id && c.tpls[id]) out.push({ key: id + '@' + w, tpl: id, date: addDays(ws, i) }); });
    else listed(c.tpls).forEach(function (id) { var i = WD.indexOf(String(c.tpls[id].weekday || '').slice(0, 3)); if (i >= 0) out.push({ key: id, tpl: id, date: addDays(ws, i) }); });
    // a workout put on a date by hand (Replace, Another workout, or on a rest day) is one of its own; one from the order is in orderPlan
    var adds = (c.weeks[ws] || {}).adds || {};
    Object.keys(adds).forEach(function (d) {
      (adds[d] || []).forEach(function (tpl) {
        if (!c.tpls[tpl] || d < ws || d > sun || (roll && sc.rotation.indexOf(tpl) >= 0)) return;
        var p = { key: 'add:' + tpl + ':' + d, tpl: tpl, date: d }, old = roll ? replacedOn(c.weeks, d, tpl) : null;
        if (old) p.old = old; // it stands for a workout of the order
        out.push(p);
      });
    });
    return out;
  }
  // Where the planned workouts of a week go, and which of them a finished workout covers: { own, here }, lists of { p, to, skip, done }. own: the
  // workouts of this week, also those that a move took to another one. here: those another week moved into this one.
  // A finished workout covers the one that was planned on its own date first, after the moves. One that is left over then covers another planned
  // day of its week with the same workout, so a day trained early or late is not asked for again. A workout put on a date by hand is covered on
  // that date only: the same workout on another day is not the one that was asked for.
  function weekSettled(c, ws) {
    var sun = addDays(ws, 6), inWeek = function (d) { return d >= ws && d <= sun; };
    var placed = function (w, away) {
      var mv = (c.weeks[w] || {}).moves || {};
      return weekItems(c, w, away).map(function (p) { var v = p.placed ? null : mv[p.key]; return { p: p, to: isDate(v) ? v : p.date, skip: v === 'skip', done: false }; });
    };
    var own = placed(ws), here = [];
    Object.keys(c.weeks).forEach(function (w) {
      var mv = (c.weeks[w] || {}).moves || {};
      if (w === ws || !isDate(w) || !Object.keys(mv).some(function (k) { return isDate(mv[k]) && inWeek(mv[k]); })) return;
      placed(w, true).forEach(function (x) { if (!x.skip && inWeek(x.to)) here.push(Object.assign(x, { p: Object.assign({}, x.p, { src: w }) })); });
    });
    var list = own.concat(here).filter(function (x) { return !x.p.placed; });
    c.done.filter(function (s) { return s.tpl && inWeek(s.date); }).filter(function (s) {
      var on = list.filter(function (x) { return !x.skip && x.to === s.date && x.p.tpl === s.tpl; });
      on.forEach(function (x) { x.done = true; }); // a date has a workout once: two of the same that were put on it are one
      return !on.length;
    }).forEach(function (s) {
      var x = list.filter(function (y) { return !y.done && y.p.tpl === s.tpl && !/^add:/.test(y.p.key); })[0];
      if (x) x.done = true;
    });
    return { own: own, here: here };
  }
  // what is planned in a week and not done yet: { date: [workouts] } for its seven dates
  function weekPlanned(c, ws) {
    var out = {}, w = weekSettled(c, ws), i;
    for (i = 0; i < 7; i += 1) out[addDays(ws, i)] = [];
    w.own.forEach(function (x) { if (!x.done && !x.skip && out[x.to]) out[x.to].push(x.p); });
    w.here.forEach(function (x) {
      // moved here from another week, and trained in that week after all
      if (!x.done && !weekSettled(c, x.p.src).own.some(function (y) { return y.p.key === x.p.key && y.done; })) out[x.to].push(x.p);
    });
    return out;
  }
  // the first planned workout from a date on, within two weeks: { date, tpl, key, ... } or null
  function nextPlanned(c, from) {
    var seen = {}, i, d, ws, p;
    for (i = 0; i < 14; i += 1) {
      d = addDays(from, i); ws = mondayOf(d);
      p = (seen[ws] = seen[ws] || weekPlanned(c, ws))[d][0];
      if (p) return Object.assign({}, p, { date: d });
    }
    return null;
  }
  // Nothing planned at all (no training days chosen): the workout after the last one trained in the list, else the one for today's weekday, else
  // the first. { tpl, after: the last one trained, or null }, null without workouts.
  function nextInList(c) {
    var ids = listed(c.tpls), last = null;
    c.done.forEach(function (s) { if (ids.indexOf(s.tpl) >= 0 && (!last || s.date >= last.date)) last = s; });
    if (last) return { tpl: ids[(ids.indexOf(last.tpl) + 1) % ids.length], after: last.tpl };
    var fit = ids.filter(function (id) { return String(c.tpls[id].weekday || '').slice(0, 3) === WD[dowIndex(c.today)]; })[0];
    return ids.length ? { tpl: fit || ids[0], after: null } : null;
  }

  root.YC_SCHEDHIST = { rolling: rolling, groupOf: groupOf, notAfter: notAfter, movedOn: movedOn, replacedOn: replacedOn, rollingAfter: rollingAfter, WD: WD, addDays: addDays, mondayOf: mondayOf, effective: effective, same: same, dates: dates, entryAt: entryAt, reconcile: reconcile, restoreEntries: restoreEntries, isPartial: isPartial, coverageStart: coverageStart, weekPlan: weekPlan, weekMoves: weekMoves, weekSlots: weekSlots, consistency: consistency, active: active, spread: spread, orderPlan: orderPlan, weekPlanned: weekPlanned, nextPlanned: nextPlanned, nextInList: nextInList };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.YC_SCHEDHIST;
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this));
