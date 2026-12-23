// Progression: the weight and reps to suggest for the next session of one exercise, from what was logged before.
// Pure: no page, no storage. Used by the app (window.YC_PROGRESSION) and by tests/progression.test.mjs.
(function (root) {
  'use strict';

  // Reason lines. English templates; the app shows them as written and the translation tables carry the same text with {0}, {1}, {2}.
  var R = {
    up: '+{0}: all {1} sets reached {2} last time',
    less_help: '-{0}: all {1} sets reached {2} last time',
    up_one: '+{0}: your set reached {1} last time', // one set, so no 'all'
    less_help_one: '-{0}: your set reached {1} last time',
    at_limit: 'Same weight: your last sets were close to failure',
    short: 'Same weight again: not every set reached {0}',
    stuck: 'Stuck at {0}: same weight again',
    deload: 'Down to {0}: you missed reps at this weight three sessions in a row',
    rep_up: 'Same weight, aim for one more rep',
    back: 'Back after {0} days: same weight as last time',
    long_off: 'Down to {0}: {1} days since your last session',
    deload_help: 'More help, {0}: you missed reps at this weight three sessions in a row', // assistance goes up to make it easier
    long_off_help: 'More help, {0}: {1} days since your last session',
    fewer_sets: 'Same weight: last time you did {0} of {1} sets',
    max: 'Beat last time: {0} reps',
    bw_up: 'One more rep on each set',
    bw_load: 'You reached {0} reps on every set: add some weight',
    bw_assist: 'Under 5 reps two sessions in a row: try an assisted version (band or machine) to build up',
    big_jump: 'Same weight: the next step (+{0}) is a big one, so {1} reps on every set first'
  };

  var INC_DEFAULT = 2.5;
  var BARBELL = /barbell|ez-bar|trap bar|safety squat/i;

  var round2 = function (x) { return Math.round(x * 100) / 100; };
  var numStr = function (x) { return String(round2(x)); };
  var fill = function (tpl, args) { return tpl.replace(/\{(\d)\}/g, function (_, i) { return args[Number(i)]; }); };

  // Weights come in these steps. A log or an own step made in the other unit reads 5.51 lb (2.5 kg) or 2.27 kg (5 lb): take the nearest.
  var LB_STEPS = [1, 2.5, 5, 7.5, 10, 12.5, 15, 20, 25];
  var KG_STEPS = [0.5, 1, 1.25, 2, 2.5, 4, 5, 7.5, 10];
  function nearStep(g, steps) { return steps.reduce(function (b, x) { return Math.abs(x - g) < Math.abs(b - g) ? x : b; }); }
  var lbStep = function (g) { return nearStep(g, LB_STEPS); };
  var isOdd = function (v) { return Math.abs(v * 20 - Math.round(v * 20)) > 0.01; }; // no step anyone types or has: made in the other unit
  // the person's own step, or null
  function ownInc(ex) {
    var v = Number(ex.inc);
    if (!(v > 0)) return null;
    return isOdd(v) && ex.unit !== 'stack' ? nearStep(v, ex.lb ? LB_STEPS : KG_STEPS) : round2(v);
  }
  var plateOf = function (ex) { return Number(ex.minPlate) > 0 ? Number(ex.minPlate) : ex.lb ? 2.5 : 1.25; };
  // lifted with a bar and plates. plates: true, the person's own mark on an exercise that is not in the library
  var onBar = function (ex) { return ex.plates === true || BARBELL.test(String(ex.equipment || '')); };

  // The step for one exercise: an own setting wins, else the smallest usual jump for the kind of equipment.
  // ex: { inc, unit, load_basis, equipment, plates, name, group, minPlate, bar, lb }. minPlate: the smallest plate the person has (a bar goes up by two of them).
  // lb: the person works in pounds, and every number here (inc, minPlate, the loads) is in lb: dumbbells and cables go by 5 lb,
  // a bar by two of the smallest plates (2.5 lb, so 5), assistance by 10.
  function defaultInc(ex) {
    ex = ex || {};
    var own = ownInc(ex);
    if (own) return own;
    var lb = !!ex.lb;
    var plate = plateOf(ex);
    if (ex.unit === 'stack') return 1;
    if (ex.unit === 'assist') return lb ? 10 : 5;
    if (ex.unit === 'kg' && ex.load_basis === 'per_side') return plate;
    var eq = String(ex.equipment || '');
    if (/dumbbell|kettlebell/i.test(eq)) return lb ? 5 : 2;
    if (/cable/i.test(eq)) return lb ? 5 : 2.5;
    if (onBar(ex)) return round2(plate * 2);
    return lb ? 5 : INC_DEFAULT;
  }

  // The weights that exist, for a weight the rule makes up: { by, from }, every so much counted from a weight. On a bar that is what the
  // plates make (bar: its weight). In lb it is a multiple of the usual step, since the log may be kg. null: whole steps from the last weight.
  function gridOf(ex) {
    ex = ex || {};
    var unit = ex.unit || 'kg';
    if (unit === 'kg' && ex.load_basis !== 'per_side' && onBar(ex)) {
      var g = { by: round2(plateOf(ex) * 2), from: Number(ex.bar) > 0 ? Number(ex.bar) : ex.lb ? 45 : 20 };
      // also done with dumbbells, a cable or a light EZ-bar: then the bar is not the lightest weight there is (min). ownBar: the person chose the bar for this exercise
      if (!ex.ownBar && /dumbbell|kettlebell|ez-bar|cable|machine/i.test(String(ex.equipment || ''))) g.min = 0;
      return g;
    }
    return ex.lb && (unit === 'kg' || unit === 'assist') ? { by: defaultInc(ex), from: 0 } : null;
  }
  // a kg weight that is a whole or half number of pounds: it was logged in lb, before the person changed to kg
  function wasLb(x) { var p = (x / 0.45359237) * 2; return Math.abs(x * 4 - Math.round(x * 4)) > 0.01 && Math.abs(p - Math.round(p)) < 0.04; }

  // One step heavier (dir 1) or lighter (-1) than L, to a weight that exists. Counted from the grid in lb and for a weight that was logged in lb;
  // any other weight in kg is counted from itself: one the plates cannot make (61 on a 20 kg bar) says the person has a bar or plates the app
  // does not know. The 0.15 forgives a step or a weight that was rounded itself, and a step is never rounded away.
  var baseOf = function (L, grid, lb) { return grid && grid.from != null && (lb || wasLb(L)) ? Number(grid.from) : L; };
  var byOf = function (inc, grid) { return grid && Number(grid.by) > 0 ? Math.min(Number(grid.by), inc) : inc; };
  // the lightest weight to go down to: the bar, unless there is something lighter (min)
  var floorOf = function (L, grid) { var m = grid ? Number(grid.min != null ? grid.min : grid.from) : 0; return m > 0 && L >= m ? m : 0; };
  function oneStep(L, dir, inc, grid, lb) {
    var from = baseOf(L, grid, lb), by = byOf(inc, grid), n = (L + dir * inc - from) / by;
    var to = from === L ? round2(L + dir * inc) : round2(from + by * (dir > 0 ? Math.ceil(n - 0.15) : Math.floor(n + 0.15)));
    return dir > 0 ? to : Math.max(to, floorOf(L, grid));
  }

  // The step the log shows: the smallest gap between two neighbouring weights that were each used for two sets or more.
  // One set at an odd weight (a slip of the finger) proves nothing, and a gap wider than twice the usual jump is a jump over weights, not a step.
  // loads: the load of every working set, repeats included. usual: the jump that applies without this.
  function learnInc(loads, usual) {
    var count = {};
    (loads || []).forEach(function (x) { var v = Number(x); if (x != null && x !== '' && isFinite(v) && v >= 0) count[round2(v)] = (count[round2(v)] || 0) + 1; });
    var seen = Object.keys(count).filter(function (k) { return count[k] >= 2; }).map(Number).sort(function (a, b) { return a - b; });
    var best = null;
    for (var i = 1; i < seen.length; i += 1) {
      var g = round2(seen[i] - seen[i - 1]);
      if (g >= 0.25 && (best == null || g < best)) best = g;
    }
    if (best == null || (Number(usual) > 0 && best > 2 * Number(usual))) return null;
    return best;
  }

  // The step and where it comes from: 'set' (the person's own), 'log' (learned from what they lifted) or 'usual' (the kind of equipment).
  function resolveInc(ex, loads) {
    ex = ex || {};
    if (ownInc(ex)) return { inc: ownInc(ex), from: 'set' };
    var usual = defaultInc(ex);
    var unit = ex.unit || 'kg';
    var learned = unit === 'kg' || unit === 'stack' || unit === 'assist' ? learnInc(loads, usual) : null;
    if (learned != null && ex.lb && unit !== 'stack') learned = lbStep(learned);
    else if (learned != null && unit !== 'stack' && isOdd(learned)) learned = null; // 2.27 kg is 5 lb: it says nothing about the weights in kg
    return learned != null ? { inc: learned, from: 'log' } : { inc: usual, from: 'usual' };
  }

  // Plan reps: "8" or "10 per arm" is fixed, "8-12" is a range, "max" is as many as possible. Anything else gives null.
  // A range is read in every language of the app, since people type it the way it is shown: 8 tot 12, 8 bis 12, 8 a 12, 8 à 12.
  function parseReps(text) {
    var t = String(text == null ? '' : text).toLowerCase().replace(/,/g, '.').trim();
    if (!t) return null;
    if (/m[aá]x|amrap/.test(t)) return { mode: 'max' };
    var nums = (t.match(/\d+(\.\d+)?/g) || []).map(Number);
    if (!nums.length) return null;
    if (nums.length >= 2 && /^\s*\d+(\.\d+)?\s*(-|–|—|to|tot|bis|a|à)\s*\d+/.test(t)) {
      var lo = Math.min(nums[0], nums[1]), hi = Math.max(nums[0], nums[1]);
      return lo === hi ? { mode: 'fixed', n: lo } : { mode: 'range', lo: lo, hi: hi };
    }
    return { mode: 'fixed', n: nums[0] };
  }

  // extra reps before a jump that is more than 10% of the load
  function bigJumpReps(unit, plan, inc, load) {
    if ((unit !== 'kg' && unit !== 'assist') || plan.mode !== 'range' || !(load > 0) || !(inc > 0)) return 0;
    var pct = (inc / load) * 100;
    return pct > 10 ? Math.min(4, Math.max(1, Math.ceil((pct - 10) / 3))) : 0;
  }
  function daysBetween(a, b) {
    var pa = String(a).slice(0, 10).split('-').map(Number), pb = String(b).slice(0, 10).split('-').map(Number);
    return Math.round((Date.UTC(pb[0], pb[1] - 1, pb[2]) - Date.UTC(pa[0], pa[1] - 1, pa[2])) / 864e5);
  }

  var isWork = function (st) { return !!st && (st.kind == null || st.kind === 'work'); };
  var has = function (v) { return v != null && v !== '' && !isNaN(Number(v)); };

  // the load most sets were done at (ties go to the harder one)
  function modeLoad(sets, lowerIsHarder) {
    var count = {};
    sets.forEach(function (s) { count[s.load] = (count[s.load] || 0) + 1; });
    var best = null;
    Object.keys(count).forEach(function (k) {
      var v = Number(k);
      if (best == null || count[k] > count[best] || (count[k] === count[best] && (lowerIsHarder ? v < best : v > best))) best = v;
    });
    return best;
  }

  /* input: {
       unit:    'kg' | 'stack' | 'assist' | 'bw' | 'min'
       reps:    the plan's reps text
       sets:    planned number of sets
       inc:     step for one jump (see defaultInc)
       uw:      unit word shown after a weight ("kg", "pin", "lb")
       lb:      true when every load here (history, inc, grid) is in pounds
       grid:    the weights that exist (see gridOf); left out: whole steps from the last weight
       today:   'YYYY-MM-DD'
       target, targetAt: the plan's own target and the day it was set
       history: sessions of this exercise, newest first: [{ date, sets: [{ n, load, reps, rir, kind }] }]
       seen:    the last day this exercise was done, when that was in a workout that is not in history (see "The same exercise in another
                workout" in the app): time off counts from there
     }
     output: null when the rule has nothing to say (the screen then shows what it always did), else
       { load, reps, repsBySet, kind: 'up' | 'down' | 'same', delta, reason, lastLoad }  */
  function suggest(input) {
    var unit = input.unit || 'kg';
    if (unit === 'min') return null;
    var plan = parseReps(input.reps);
    if (!plan) return null;
    var hist = (input.history || []).map(function (s) { return { date: s.date, sets: (s.sets || []).filter(isWork) }; }).filter(function (s) { return s.sets.length; });
    if (!hist.length) return null;
    var s0 = hist[0];
    // a target the plan set after the last session is the plan's call, not the rule's
    if (String(input.target || '').trim() && (!input.targetAt || String(input.targetAt) > String(s0.date))) return null;

    var uw = input.uw || 'kg';
    var amt = function (x) { return numStr(x) + (uw ? ' ' + uw : ''); };
    var planned = Math.max(1, Number(input.sets) || s0.sets.length);
    var out = function (o) { o.lastLoad = o.lastLoad == null ? null : o.lastLoad; return o; };

    // ---- bodyweight: reps only
    if (unit === 'bw') {
      var last = s0.sets.slice().sort(function (a, b) { return a.n - b.n; });
      var rs = last.map(function (s) { return Number(s.reps) || 0; });
      // two sessions running with no set of 5 reps: say an assisted version exists
      var weak = hist.length >= 2 && hist.slice(0, 2).every(function (s) { return Math.max.apply(null, s.sets.map(function (x) { return Number(x.reps) || 0; })) < 5; });
      if (plan.mode === 'max') {
        var bestBw = Math.max.apply(null, rs);
        return out({ load: null, reps: bestBw + 1, repsBySet: null, kind: 'up', delta: 0, reason: weak ? R.bw_assist : fill(R.max, [bestBw + 1]) });
      }
      var topBw = plan.mode === 'range' ? plan.hi : plan.n;
      if (rs.length >= planned && rs.every(function (r) { return r >= topBw; })) {
        return out({ load: null, reps: topBw, repsBySet: null, kind: 'same', delta: 0, reason: fill(R.bw_load, [topBw]) });
      }
      var per = [];
      for (var i = 0; i < Math.max(planned, rs.length); i += 1) {
        var r0 = i < rs.length ? rs[i] : rs[rs.length - 1];
        per.push(Math.min(topBw, r0 + 1));
      }
      return out({ load: null, reps: per[0], repsBySet: per, kind: 'up', delta: 0, reason: weak ? R.bw_assist : R.bw_up });
    }

    // ---- loaded: kg, pin or assistance
    var assist = unit === 'assist';
    var loaded = function (s) { return { n: s.n, load: has(s.load) ? Number(s.load) : null, reps: has(s.reps) ? Number(s.reps) : 0, rir: has(s.rir) ? Number(s.rir) : null }; };
    var sess = hist.map(function (s) {
      var sets = s.sets.map(loaded).filter(function (x) { return x.load != null; });
      return { date: s.date, sets: sets };
    }).filter(function (s) { return s.sets.length; });
    if (!sess.length) return null;
    var inc = Number(input.inc) > 0 ? Number(input.inc) : INC_DEFAULT;
    var atOrAbove = function (s, L) { return s.sets.filter(function (x) { return assist ? x.load <= L : x.load >= L; }); };
    // the working sets themselves. A heavier set on top fills the number of sets, but its few reps are no miss at the working weight.
    var atLoad = function (s, L) { return s.sets.filter(function (x) { return x.load === L; }); };
    var lowTarget = plan.mode === 'range' ? plan.lo : plan.mode === 'fixed' ? plan.n : 0;
    var L = modeLoad(sess[0].sets, assist);
    var at = atOrAbove(sess[0], L), work = atLoad(sess[0], L);
    var seen = input.seen && String(input.seen) > String(sess[0].date) ? input.seen : sess[0].date;
    var days = daysBetween(seen, input.today || seen);
    // A new weight is one that exists (gridOf), and the reason names that same weight.
    var grid = input.grid || null;
    var by = byOf(inc, grid), from = baseOf(L, grid, input.lb);
    var onto = function (n) { return round2(from + n * by); };
    var nth = function (x) { return (x - from) / by; };
    // ten percent easier: the nearest weight that exists, at least one step away. L itself when there is nothing lighter (an empty bar)
    var easier = function () {
      if (assist) return onto(Math.max(Math.round(nth(L * 1.1)), Math.floor(nth(L) + 1e-6) + 1));
      var x = Math.max(onto(Math.min(Math.ceil(nth(L * 0.9) - 0.5 - 1e-6), Math.ceil(nth(L) - 1e-6) - 1)), floorOf(L, grid));
      return x > 0 && x < L ? x : L;
    };
    var repsFor = function (n) { return plan.mode === 'range' ? plan.lo : plan.mode === 'fixed' ? plan.n : n; };

    // ---- time off
    var back = easier();
    if (days > 28 && back !== L) {
      return out({ load: back, reps: repsFor(0), repsBySet: null, kind: 'down', delta: back - L, reason: fill(assist ? R.long_off_help : R.long_off, [amt(back), days]), lastLoad: L });
    }
    if (days >= 15) {
      return out({ load: L, reps: repsFor(0), repsBySet: null, kind: 'same', delta: 0, reason: fill(R.back, [days]), lastLoad: L });
    }

    // ---- max reps: beat last time at the same weight
    if (plan.mode === 'max') {
      var bestMax = Math.max.apply(null, at.map(function (x) { return x.reps; }));
      return out({ load: L, reps: bestMax + 1, repsBySet: null, kind: 'same', delta: 0, reason: fill(R.max, [bestMax + 1]), lastLoad: L });
    }

    var top = plan.mode === 'range' ? plan.hi : plan.n;
    var rirs = work.filter(function (x) { return x.rir != null; });
    var tooHard = rirs.length > 0 && rirs.reduce(function (a, x) { return a + x.rir; }, 0) / rirs.length < 1;
    var allTop = at.length >= planned && work.every(function (x) { return x.reps >= top; });
    var short = work.some(function (x) { return x.reps < lowTarget; });
    // a heavier weight tried first, missed, and then the sets done lighter: it took the place of a planned set, so the same weight comes again
    var lastWork = Math.max.apply(null, work.map(function (x) { return x.n; }));
    var tried = work.length < planned && at.some(function (x) { return x.load !== L && x.n < lastWork && x.reps < lowTarget; });

    if (allTop && !tried) {
      if (tooHard) return out({ load: L, reps: repsFor(0), repsBySet: null, kind: 'same', delta: 0, reason: R.at_limit, lastLoad: L });
      // a big jump (8 to 10 kg dumbbells is 25%): a few more reps first, about 1 for every 3% above 10%, at most 4.
      // Only for a range on kg or assistance, worked out here each time, nothing stored.
      var up = oneStep(L, assist ? -1 : 1, inc, grid, input.lb), step = Math.abs(up - L);
      if (!step) return out({ load: L, reps: top, repsBySet: null, kind: 'same', delta: 0, reason: fill(R.bw_load, [top]), lastLoad: L }); // no help left to take away
      var extra = bigJumpReps(unit, plan, step, L);
      if (extra && !work.every(function (x) { return x.reps >= top + extra; })) {
        var ordB = work.slice().sort(function (a, b) { return a.n - b.n; });
        var perB = [];
        for (var q = 0; q < Math.max(planned, ordB.length); q += 1) perB.push(Math.min(top + extra, (q < ordB.length ? ordB[q].reps : ordB[ordB.length - 1].reps) + 1));
        return out({ load: L, reps: perB[0], repsBySet: perB, kind: 'same', delta: 0, reason: fill(R.big_jump, [amt(step), top + extra]), lastLoad: L });
      }
      var reached = at.filter(function (x) { return x.reps >= top; }).length;
      return out({ load: up, reps: repsFor(0), repsBySet: null, kind: assist ? 'down' : 'up', delta: up - L, reason: reached === 1 ? fill(assist ? R.less_help_one : R.up_one, [amt(step), top]) : fill(assist ? R.less_help : R.up, [amt(step), reached, top]), lastLoad: L });
    }

    if (short || (allTop && tried)) {
      // sessions in a row that were short at this same weight
      var c = 0;
      for (var j = 0; j < sess.length; j += 1) {
        if (modeLoad(sess[j].sets, assist) !== L) break;
        if (!atLoad(sess[j], L).some(function (x) { return x.reps < lowTarget; })) break;
        c += 1;
      }
      if (c >= 3 && back !== L) {
        return out({ load: back, reps: repsFor(0), repsBySet: null, kind: 'down', delta: back - L, reason: fill(assist ? R.deload_help : R.deload, [amt(back)]), lastLoad: L });
      }
      return out({ load: L, reps: repsFor(0), repsBySet: null, kind: 'same', delta: 0, reason: c >= 2 ? fill(R.stuck, [amt(L)]) : fill(R.short, [lowTarget]), lastLoad: L });
    }

    if (at.length < planned) {
      return out({ load: L, reps: repsFor(0), repsBySet: null, kind: 'same', delta: 0, reason: fill(R.fewer_sets, [at.length, planned]), lastLoad: L });
    }

    // no short sets, not all at the top of the range: one more rep than last time
    if (plan.mode === 'range') {
      var ordered = work.slice().sort(function (a, b) { return a.n - b.n; });
      var per2 = [];
      for (var k = 0; k < Math.max(planned, ordered.length); k += 1) {
        var r1 = k < ordered.length ? ordered[k].reps : ordered[ordered.length - 1].reps;
        per2.push(Math.min(plan.hi, r1 + 1));
      }
      return out({ load: L, reps: per2[0], repsBySet: per2, kind: 'same', delta: 0, reason: R.rep_up, lastLoad: L });
    }
    return out({ load: L, reps: plan.n, repsBySet: null, kind: 'same', delta: 0, reason: fill(R.short, [plan.n]), lastLoad: L }); // not reached for fixed reps: a miss is already a short set
  }

  var api = { suggest: suggest, parseReps: parseReps, defaultInc: defaultInc, learnInc: learnInc, resolveInc: resolveInc, gridOf: gridOf, oneStep: oneStep, bigJumpReps: bigJumpReps, REASONS: R };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.YC_PROGRESSION = api;
})(typeof window !== 'undefined' ? window : this);
