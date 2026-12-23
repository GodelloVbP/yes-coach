// Schedule history and personal consistency. Pure: no page, no storage. Used by the app (window.YC_SCHEDHIST), by the connector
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

  // ---- the schedule the app really plans from (activeSchedule / plannedFor in src/yes-coach.html), cut down to what sets obligations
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
  //      planned one, as resolveWeek does), unless it is an extra: a workout the person put on a date with "adds" for itself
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
        // a fixed slot that names its training day (the entry kept it) is made up by that day only, as resolveWeek covers a planned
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

  root.YC_SCHEDHIST = { rolling: rolling, groupOf: groupOf, notAfter: notAfter, movedOn: movedOn, replacedOn: replacedOn, rollingAfter: rollingAfter, WD: WD, addDays: addDays, mondayOf: mondayOf, effective: effective, same: same, dates: dates, entryAt: entryAt, reconcile: reconcile, restoreEntries: restoreEntries, isPartial: isPartial, coverageStart: coverageStart, weekPlan: weekPlan, weekMoves: weekMoves, weekSlots: weekSlots, consistency: consistency };
  if (typeof module !== 'undefined' && module.exports) module.exports = root.YC_SCHEDHIST;
})(typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis : this));
